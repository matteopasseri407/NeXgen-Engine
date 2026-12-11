"""Il vault-mcp in azienda: una chiave per macchina, un autore per scrittura, spazi con regola di accesso.

Tre promesse, tutte verificate dal comportamento e non dai nomi:
1. isolamento: per OGNI strumento del server, un client senza accesso a uno spazio riservato non vede né
   contenuto né titolo né percorso né frammento né conteggio né collegamento di quello spazio, e il client
   con accesso li vede;
2. scritture: fuori dagli spazi scrivibili si viene rifiutati, ogni tentativo di uscire dal percorso
   (`..`, assoluti, maiuscole, link simbolici) cade nello stesso rifiuto, e il commit nomina chi scrive;
3. avvio: un file di spazi o di client che non si può leggere con fiducia ferma il server, non lo apre.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

SRC = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from vault_mcp_server import admin  # noqa: E402
from vault_mcp_server.clients import (  # noqa: E402
    LEGACY_CLIENT,
    Client,
    ClientRegistry,
    ClientsFileError,
    Identity,
    current_identity,
    fingerprint,
    parse_clients,
    sanitize_agent_label,
    serving,
)
from vault_mcp_server.config import Settings  # noqa: E402
from vault_mcp_server.rooms import (  # noqa: E402
    COMMON_ROOM,
    ROOMS_RELATIVE_PATH,
    UNCLAIMABLE,
    RoomMap,
    RoomsFileError,
    _parse_rooms_text,
)
from vault_mcp_server.vault import VaultService  # noqa: E402


SPACES = "spaces:\n  - name: direzione\n    paths:\n      - 02-DIREZIONE/**\n"
#: What only the reserved space holds: none of it may reach a client without access to that space.
HIDDEN_TERMS = ("kryptonite", "Bilancio riservato", "Piano acquisizione", "02-DIREZIONE")

STAFF = Client("pc-staff", frozenset({COMMON_ROOM}), frozenset({COMMON_ROOM}))
READER = Client("pc-reader", frozenset({COMMON_ROOM}), frozenset())
BOSS = Client("pc-boss", frozenset({COMMON_ROOM, "direzione"}), frozenset({COMMON_ROOM, "direzione"}))
EVERYTHING = LEGACY_CLIENT


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return done.stdout


def _commit_all(vault: Path, message: str) -> None:
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", message)


def _put(vault: Path, rel: str, text: str) -> None:
    target = vault / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _company_vault(tmp_path: Path, spaces: str | None = SPACES) -> Path:
    """A small company vault: a common room and a reserved `direzione` room, with a history to leak from."""
    vault = tmp_path / "vault"
    vault.mkdir(parents=True)
    _git(vault, "init", "-q")
    _git(vault, "config", "user.email", "t@example.com")
    _git(vault, "config", "user.name", "t")
    _put(vault, "00-START-HERE.md", "# Start here\n\nOpen [[Public note]]. #shared\n")
    _put(vault, "Public note.md", "# Public note\n\nShared plan. #shared\n")
    _put(
        vault,
        "02-DIREZIONE/Bilancio riservato.md",
        "# Bilancio riservato\n\nStipendi kryptonite. #shared\nSee [[Public note]].\n",
    )
    _put(
        vault,
        "02-DIREZIONE/Piano acquisizione.md",
        "# Piano acquisizione\n\n## Budget\n\nkryptonite offerta. [[Public note]].\n\n## Altro\n\nx\n",
    )
    _put(vault, "02-DIREZIONE/Appunti tag.md", "# Appunti tag\n\nkryptonite #shared\n")
    _put(vault, "99-SECRETS/keys.md", "# keys\n\nkryptonite-secret\n")
    if spaces is not None:
        _put(vault, ROOMS_RELATIVE_PATH, spaces)
    _commit_all(vault, "seed")
    _put(vault, "02-DIREZIONE/Bilancio riservato.md", "# Bilancio riservato\n\nStipendi kryptonite. #shared\nSee [[Public note]].\nRevisione.\n")
    _commit_all(vault, "kryptonite budget review")
    _put(vault, "Public note.md", "# Public note\n\nShared plan. #shared\nMixed.\n")
    _put(vault, "02-DIREZIONE/Bilancio riservato.md", "# Bilancio riservato\n\nStipendi kryptonite. #shared\nSee [[Public note]].\nRevisione.\nAltro.\n")
    _commit_all(vault, "mixed kryptonite")
    _put(vault, "00-START-HERE.md", "# Start here\n\nOpen [[Public note]]. #shared\nVisible edit.\n")
    _commit_all(vault, "visible only edit")
    return vault


def _settings(vault: Path, monkeypatch: pytest.MonkeyPatch, **env: str) -> Settings:
    for name in (
        "VAULT_TOKEN",
        "VAULT_MCP_CLIENTS_FILE",
        "VAULT_MCP_ALLOW_LEGACY_TOKEN",
        "EXCLUDE_PATH_PREFIXES",
        "INCLUDE_PATH_PREFIXES",
        "WRITE_EXCLUDE_PATH_PREFIXES",
        "SEMANTIC_ENABLED",
        "SEMANTIC_URL",
        "SEMANTIC_TOKEN",
        "VAULT_SPACE_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VAULT_ROOT", str(vault))
    monkeypatch.setenv("VAULT_GIT_DIR", str(vault / ".git"))
    monkeypatch.setenv("VAULT_WRITE_ENABLED", "true")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "1")
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    if "VAULT_TOKEN" not in env and "VAULT_MCP_CLIENTS_FILE" not in env:
        monkeypatch.setenv("VAULT_TOKEN", "legacy-token")
    return Settings.from_env()


def _server(settings: Settings):
    from vault_mcp_server.server import create_server

    return create_server(settings)[0]


def _call(server: Any, client: Client, tool: str, arguments: dict[str, Any] | None = None, agent: str | None = None) -> Any:
    """One tool call as `client` makes it, through the real server object."""
    with serving(Identity(client, agent)):
        return asyncio.run(server.call_tool(tool, arguments or {}))


def _data(result: Any) -> Any:
    return result.structured_content


def _blob(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _refused(server: Any, client: Client, tool: str, arguments: dict[str, Any]) -> str:
    from mcp.server.mcpserver.exceptions import ToolError

    with pytest.raises(ToolError) as caught:
        _call(server, client, tool, arguments)
    return re.sub(r"^Error executing tool \w+: ", "", str(caught.value))


def _assert_nothing_hidden(value: Any, terms: tuple[str, ...] = HIDDEN_TERMS) -> None:
    text = _blob(value).lower()
    for term in terms:
        assert term.lower() not in text, f"{term!r} leaked: {text[:300]}"


@pytest.fixture
def company(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    settings = _settings(vault, monkeypatch)
    return vault, settings, _server(settings)


# ---------------------------------------------------------------- 1. isolamento, strumento per strumento


def test_get_start_here_shows_each_client_only_its_own_related_notes(company):
    _, _, server = company
    staff = _data(_call(server, STAFF, "get_start_here"))
    boss = _data(_call(server, BOSS, "get_start_here"))

    assert staff["path"] == "00-START-HERE.md"
    _assert_nothing_hidden(staff["related"])
    assert [item["path"] for item in staff["related"]] == ["Public note.md"]
    assert "02-DIREZIONE/Bilancio riservato.md" in [item["path"] for item in boss["related"]]


def test_get_start_here_does_not_fall_back_to_a_note_the_client_may_not_see(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    (vault / "00-START-HERE.md").unlink()
    (vault / "Public note.md").unlink()
    _commit_all(vault, "only the reserved room is left")
    server = _server(_settings(vault, monkeypatch))

    message = _refused(server, STAFF, "get_start_here", {})
    assert "No start note found" in message
    _assert_nothing_hidden(message)


def test_read_note_answers_a_hidden_note_exactly_as_a_missing_one(company):
    _, _, server = company
    for ref in ("02-DIREZIONE/Bilancio riservato.md", "Bilancio riservato", "02-direzione/bilancio riservato.md"):
        message = _refused(server, STAFF, "read_note", {"note_ref": ref})
        assert message.startswith(f"No note matches '{ref}'"), message
        for term in ("kryptonite", "Piano acquisizione"):
            assert term not in message
    missing = _refused(server, STAFF, "read_note", {"note_ref": "Bilancio inesistente"})
    assert missing.startswith("No note matches 'Bilancio inesistente'")

    assert _data(_call(server, BOSS, "read_note", {"note_ref": "Bilancio riservato"}))["title"] == "Bilancio riservato"
    assert "kryptonite" in _data(_call(server, BOSS, "read_note", {"note_ref": "02-direzione/bilancio riservato.md"}))["content"]


def test_read_note_section_of_a_hidden_note_is_refused_like_a_missing_note(company):
    _, _, server = company
    message = _refused(server, STAFF, "read_note", {"note_ref": "02-DIREZIONE/Piano acquisizione.md", "section": "## Budget"})
    assert message.startswith("No note matches")
    assert "kryptonite" not in message
    section = _data(_call(server, BOSS, "read_note", {"note_ref": "02-DIREZIONE/Piano acquisizione.md", "section": "## Budget"}))
    assert "kryptonite" in section["content"]


def test_search_notes_returns_no_hit_title_snippet_or_count_of_a_hidden_note(company):
    _, _, server = company
    for query in ("kryptonite", "Bilancio", "02-direzione", "Stipendi"):
        staff = _data(_call(server, STAFF, "search_notes", {"query": query}))
        assert staff["matches"] == [] and staff["total_matches"] == 0, query
        _assert_nothing_hidden({k: v for k, v in staff.items() if k != "query"})
    boss = _data(_call(server, BOSS, "search_notes", {"query": "kryptonite"}))
    assert {hit["path"] for hit in boss["matches"]} == {
        "02-DIREZIONE/Bilancio riservato.md",
        "02-DIREZIONE/Piano acquisizione.md",
        "02-DIREZIONE/Appunti tag.md",
    }

    tagged_staff = _data(_call(server, STAFF, "search_notes", {"query": "shared"}))
    tagged_boss = _data(_call(server, BOSS, "search_notes", {"query": "shared"}))
    assert tagged_staff["total_matches"] == 2 and tagged_boss["total_matches"] == 4
    _assert_nothing_hidden(tagged_staff)


def test_list_related_never_names_a_hidden_note_as_link_backlink_or_tag_peer(company):
    _, _, server = company
    staff = _data(_call(server, STAFF, "list_related", {"note_ref": "Public note.md"}))
    boss = _data(_call(server, BOSS, "list_related", {"note_ref": "Public note.md"}))

    _assert_nothing_hidden(staff)
    assert {item["path"] for item in staff["related"]} == {"00-START-HERE.md"}
    boss_related = {item["path"]: item["relationship"] for item in boss["related"]}
    assert boss_related["02-DIREZIONE/Bilancio riservato.md"] == "backlink"
    assert boss_related["02-DIREZIONE/Appunti tag.md"] == "shared_tag"

    message = _refused(server, STAFF, "list_related", {"note_ref": "02-DIREZIONE/Bilancio riservato.md"})
    assert message.startswith("No note matches") and "kryptonite" not in message


def test_a_link_from_a_visible_note_to_a_hidden_one_is_not_an_outgoing_link_for_the_client_without_access(company):
    vault, _, server = company
    _put(vault, "Reference.md", "# Reference\n\nSee [[Bilancio riservato]] and [[Public note]].\n")
    _commit_all(vault, "a visible note that points into the reserved room")
    import time

    time.sleep(1.1)  # the index cache lives one second in these tests

    staff = _data(_call(server, STAFF, "list_related", {"note_ref": "Reference.md"}))
    boss = _data(_call(server, BOSS, "list_related", {"note_ref": "Reference.md"}))
    assert [item["path"] for item in staff["related"]] == ["Public note.md"]
    assert "02-DIREZIONE/Bilancio riservato.md" in [item["path"] for item in boss["related"]]


def test_map_overview_counts_only_what_the_client_may_see(company):
    vault, _, server = company
    _put(vault, "Reference.md", "# Reference\n\nSee [[Bilancio riservato]], [[02-DIREZIONE/Bilancio riservato]], [[02-DIREZIONE]], [[02-DIREZIONE/Mai esistita]] and [[Nothing here]].\n")
    _commit_all(vault, "links into the reserved room and into nothing")
    import time

    time.sleep(1.1)

    staff = _data(_call(server, STAFF, "map_overview"))
    boss = _data(_call(server, BOSS, "map_overview"))
    assert staff["notes"] == 3 and boss["notes"] == 6
    assert staff["links"] < boss["links"]
    # The link to the reserved note reads as broken, exactly like the link to nothing: no way to tell them apart.
    broken = {entry["target"]: entry for entry in staff["broken"]}
    assert set(broken) == {
        "Bilancio riservato",
        "02-DIREZIONE/Bilancio riservato",
        "02-DIREZIONE",
        "02-DIREZIONE/Mai esistita",
        "Nothing here",
    }
    assert all(set(entry) == {"source", "target"} for entry in broken.values())
    for key in ("hubs", "orphans"):
        _assert_nothing_hidden(staff[key])
    assert {entry["target"] for entry in boss["broken"]} == {"02-DIREZIONE/Mai esistita", "Nothing here"}


def test_recent_activity_hides_hidden_notes_and_the_messages_that_name_them(company):
    _, _, server = company
    staff = _data(_call(server, STAFF, "recent_activity", {"limit": 25}))
    boss = _data(_call(server, BOSS, "recent_activity", {"limit": 25}))

    _assert_nothing_hidden(staff)
    by_path = {item["path"]: item for item in staff["items"]}
    assert set(by_path) == {"00-START-HERE.md", "Public note.md"}
    assert by_path["00-START-HERE.md"]["message"] == "visible only edit"
    # A commit that touched a hidden note too keeps its message to itself.
    assert by_path["Public note.md"]["message"] == ""
    boss_messages = {item["path"]: item["message"] for item in boss["items"]}
    assert boss_messages["Public note.md"] == "mixed kryptonite"
    assert "02-DIREZIONE/Bilancio riservato.md" in boss_messages


def test_recent_activity_without_git_still_shows_only_visible_notes(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    settings = _settings(vault, monkeypatch)
    monkeypatch.delenv("VAULT_GIT_DIR")
    monkeypatch.setenv("VAULT_WRITE_ENABLED", "false")
    monkeypatch.setenv("VAULT_TOKEN", "legacy-token")
    server = _server(Settings.from_env())
    del settings

    staff = _data(_call(server, STAFF, "recent_activity", {"limit": 25}))
    assert staff["source"] == "mtime"
    _assert_nothing_hidden(staff)
    assert len(staff["items"]) == 2


SEMANTIC_ANSWER = {
    "query": "q",
    "total": 5,
    "results": [
        {"path": "02-DIREZIONE/Bilancio riservato.md", "title": "Bilancio riservato", "score": 0.9, "snippet": "kryptonite"},
        {"path": "Public note.md", "title": "Public note", "score": 0.5, "snippet": "Shared plan", "chunk": 3},
        {"path": "02-direzione/Piano acquisizione.md", "title": "Piano acquisizione", "score": 0.4, "snippet": "kryptonite"},
        {"path": "Public note.md/../02-DIREZIONE/Piano acquisizione.md", "title": "Piano acquisizione", "score": 0.3, "snippet": "kryptonite"},
        {"title": "no path at all", "snippet": "kryptonite"},
    ],
}


def test_semantic_search_drops_hidden_hits_and_every_field_the_sidecar_adds(tmp_path, monkeypatch):
    from vault_mcp_server import server as server_module

    asked: list[int] = []

    def fake_sidecar(_settings: Settings, _query: str, limit: int) -> dict[str, Any]:
        asked.append(limit)
        return json.loads(json.dumps(SEMANTIC_ANSWER))

    monkeypatch.setattr(server_module, "_call_semantic", fake_sidecar)
    vault = _company_vault(tmp_path)
    server = _server(_settings(vault, monkeypatch, SEMANTIC_ENABLED="true", SEMANTIC_URL="http://sidecar.invalid"))

    staff = _data(_call(server, STAFF, "semantic_search", {"query": "q", "limit": 3}))
    boss = _data(_call(server, BOSS, "semantic_search", {"query": "q", "limit": 5}))
    everything = _data(_call(server, EVERYTHING, "semantic_search", {"query": "q", "limit": 5}))

    assert [hit["path"] for hit in staff["results"]] == ["Public note.md"]
    assert set(staff) == {"query", "results"}
    _assert_nothing_hidden(staff)
    assert len(boss["results"]) == 4 and "total" not in boss
    assert asked[0] == 12  # a restricted client over-fetches, so dropped hits do not leave it short
    assert everything == SEMANTIC_ANSWER  # no spaces involved, no change for the legacy client


def test_a_semantic_call_carries_the_space_secret_and_no_caller_identity(tmp_path, monkeypatch):
    """The sidecar cannot verify a machine name, so the server sends its own secret instead of a claim."""
    from vault_mcp_server import server as server_module

    seen: dict[str, Any] = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b'{"results": []}'

    def fake_urlopen(request, timeout=0, **_kwargs):
        seen["request"] = request
        return Reply()

    monkeypatch.setattr(server_module.urllib.request, "urlopen", fake_urlopen)
    settings = _settings(_company_vault(tmp_path), monkeypatch, SEMANTIC_ENABLED="true",
                         SEMANTIC_URL="http://sidecar.invalid", SEMANTIC_TOKEN="space-secret")

    server_module._call_semantic(settings, "q", 5)

    headers = {name.lower(): value for name, value in seen["request"].header_items()}
    assert headers.get("authorization") == "Bearer space-secret"
    assert "x-vault-computer" not in headers


def test_semantic_search_refuses_an_answer_of_an_unexpected_shape_for_a_restricted_client(tmp_path, monkeypatch):
    from vault_mcp_server import server as server_module

    monkeypatch.setattr(server_module, "_call_semantic", lambda *_: {"hits": ["kryptonite"]})
    server = _server(_settings(_company_vault(tmp_path), monkeypatch, SEMANTIC_ENABLED="true", SEMANTIC_URL="http://sidecar.invalid"))

    answer = _data(_call(server, STAFF, "semantic_search", {"query": "q"}))
    assert answer["error"] == "semantic_unavailable"
    _assert_nothing_hidden(answer)


def test_semantic_status_reports_only_the_index_health_fields(tmp_path, monkeypatch):
    from vault_mcp_server import server as server_module

    health = {"status": "ok", "index_ready": True, "index_fresh": True, "files": 4, "chunks": 7,
              "built_at": "2026-12-11T00:00:00Z", "source_updated_at": "2026-12-10T00:00:00Z", "query": "never"}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return json.dumps(health).encode("utf-8")

    monkeypatch.setattr(server_module.urllib.request, "urlopen", lambda *_args, **_kwargs: Reply())
    server = _server(_settings(_company_vault(tmp_path), monkeypatch, SEMANTIC_ENABLED="true",
                               SEMANTIC_URL="http://sidecar.invalid", VAULT_SPACE_NAME="common"))

    result = _data(_call(server, STAFF, "semantic_status"))

    assert result["index_ready"] is True and result["index_fresh"] is True
    assert "query" not in result


def test_a_company_space_without_the_addon_exposes_missing_index_status_only(tmp_path, monkeypatch):
    settings = _settings(_company_vault(tmp_path), monkeypatch, VAULT_SPACE_NAME="administration")
    server = _server(settings)

    offered = {tool.name for tool in asyncio.run(server.list_tools())}
    status = _data(_call(server, STAFF, "semantic_status"))

    assert "semantic_status" in offered and "semantic_search" not in offered
    assert status["error"] == "semantic_unavailable"


def test_create_note_is_refused_outside_the_writable_spaces_and_allowed_inside(company):
    vault, _, server = company
    refusal = _refused(server, STAFF, "create_note", {"note_path": "02-DIREZIONE/nuova.md", "content": "# x\n"})
    assert "may not write" in refusal
    assert "direzione" not in refusal  # the refusal does not teach the name of the room
    assert not (vault / "02-DIREZIONE" / "nuova.md").exists()
    assert "may not write" in _refused(server, READER, "create_note", {"note_path": "nuova.md", "content": "# x\n"})

    assert _data(_call(server, STAFF, "create_note", {"note_path": "comune-nuova.md", "content": "# x\n"}))["committed"]
    assert _data(_call(server, BOSS, "create_note", {"note_path": "02-DIREZIONE/nuova.md", "content": "# x\n"}))["committed"]


def test_append_note_is_refused_outside_the_writable_spaces_and_leaves_the_note_alone(company):
    vault, _, server = company
    before = (vault / "02-DIREZIONE" / "Bilancio riservato.md").read_bytes()
    for client in (STAFF, READER):
        assert "may not write" in _refused(
            server, client, "append_note", {"note_path": "02-DIREZIONE/Bilancio riservato.md", "content": "intruso\n"}
        )
    assert (vault / "02-DIREZIONE" / "Bilancio riservato.md").read_bytes() == before
    assert _data(_call(server, STAFF, "append_note", {"note_path": "Public note.md", "content": "more\n"}))["committed"]
    assert _data(_call(server, BOSS, "append_note", {"note_path": "02-DIREZIONE/Bilancio riservato.md", "content": "ok\n"}))["committed"]


def test_update_note_on_a_hidden_note_answers_as_a_missing_note_and_changes_nothing(company):
    vault, _, server = company
    target = vault / "02-DIREZIONE" / "Bilancio riservato.md"
    before = target.read_bytes()
    boss_note = _data(_call(server, BOSS, "read_note", {"note_ref": "02-DIREZIONE/Bilancio riservato.md"}))

    message = _refused(
        server,
        STAFF,
        "update_note",
        {"note_ref": "02-DIREZIONE/Bilancio riservato.md", "content": "# defaced\n", "expected_hash": boss_note["content_hash"]},
    )
    assert message.startswith("No note matches") and "kryptonite" not in message
    assert target.read_bytes() == before

    reader_note = _data(_call(server, READER, "read_note", {"note_ref": "Public note.md"}))
    assert "may not write" in _refused(
        server, READER, "update_note", {"note_ref": "Public note.md", "content": "# x\n", "expected_hash": reader_note["content_hash"]}
    )
    staff_note = _data(_call(server, STAFF, "read_note", {"note_ref": "Public note.md"}))
    done = _call(server, STAFF, "update_note", {"note_ref": "Public note.md", "content": "# Public note\n", "expected_hash": staff_note["content_hash"]})
    assert _data(done)["committed"]


def test_update_section_on_a_hidden_note_answers_as_a_missing_note_and_changes_nothing(company):
    vault, _, server = company
    target = vault / "02-DIREZIONE" / "Piano acquisizione.md"
    before = target.read_bytes()
    boss_section = _data(_call(server, BOSS, "read_note", {"note_ref": "02-DIREZIONE/Piano acquisizione.md", "section": "## Budget"}))

    message = _refused(
        server,
        STAFF,
        "update_section",
        {
            "note_ref": "02-DIREZIONE/Piano acquisizione.md",
            "section_heading": "## Budget",
            "content": "## Budget\n\nregalo\n",
            "expected_hash": boss_section["content_hash"],
        },
    )
    assert message.startswith("No note matches") and "kryptonite" not in message
    assert target.read_bytes() == before

    done = _call(
        server,
        BOSS,
        "update_section",
        {
            "note_ref": "02-DIREZIONE/Piano acquisizione.md",
            "section_heading": "## Budget",
            "content": "## Budget\n\nnuovo\n",
            "expected_hash": boss_section["content_hash"],
        },
    )
    assert _data(done)["committed"]


def test_every_tool_the_server_offers_has_an_isolation_test_in_this_file(company, tmp_path, monkeypatch):
    """A tool added later without a test here must fail this one, not slip past the filter unnoticed."""
    covered = {
        "get_start_here", "read_note", "search_notes", "list_related", "map_overview", "recent_activity",
        "semantic_search", "semantic_status", "create_note", "append_note", "update_note", "update_section",
    }
    from vault_mcp_server import server as server_module

    monkeypatch.setattr(server_module, "_call_semantic", lambda *_: {"results": []})
    settings = _settings(_company_vault(tmp_path / "again"), monkeypatch, SEMANTIC_ENABLED="true",
                         SEMANTIC_URL="http://sidecar.invalid", VAULT_SPACE_NAME="common")
    offered = {tool.name for tool in asyncio.run(_server(settings).list_tools())}
    assert offered == covered


# ---------------------------------------------------------------- 2. scritture, percorsi, autore


@pytest.mark.parametrize(
    "path",
    [
        "../fuori.md",
        "comune/../02-DIREZIONE/x.md",
        "/etc/passwd.md",
        "C:/Windows/x.md",
        "\\\\server\\share\\x.md",
        "02-DIREZIONE\\x.md",
        "02-direzione/x.md",
        "02-Direzione/Sub/x.md",
        "./02-DIREZIONE/x.md",
        "02-DIREZIONE//x.md",
        "02-DIREZIONE/./x.md",
        "02-DIREZIONE/x.md#frag",
        "02-DIREZIONE/x.md?q=1",
        "99-SECRETS/x.md",
        "03-INFRA/agent-universal-layer/spaces.yaml",
        "03-INFRA/agent-universal-layer/rooms.yaml",
        "03-INFRA/AGENT-UNIVERSAL-LAYER/Spaces.YAML",
        "x\x00.md",
    ],
)
def test_no_spelling_of_a_path_gets_a_staff_write_into_the_reserved_room_or_out_of_the_vault(company, path):
    vault, _, server = company
    head = _git(vault, "rev-parse", "HEAD")
    for tool in ("create_note", "append_note"):
        _refused(server, STAFF, tool, {"note_path": path, "content": "# intruso\n"})
    assert _git(vault, "rev-parse", "HEAD") == head
    assert not (vault.parent / "fuori.md").exists()
    assert not list(vault.glob("02-DIREZIONE/x.md")) and not list((vault / "02-DIREZIONE").glob("*/x.md"))


def test_a_symlink_into_the_reserved_room_neither_reads_nor_writes(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    # Needs the privilege to create symlinks (always there on Linux and in CI, on Windows with developer mode).
    os.symlink(vault / "02-DIREZIONE", vault / "ponte", target_is_directory=True)
    os.symlink(vault / "02-DIREZIONE" / "Bilancio riservato.md", vault / "scorciatoia.md")
    _commit_all(vault, "two links into the reserved room")
    server = _server(_settings(vault, monkeypatch))

    for ref in ("ponte/Bilancio riservato.md", "scorciatoia.md"):
        assert _refused(server, STAFF, "read_note", {"note_ref": ref}).startswith("No note matches")
        # The decision is on where the link really points: the client with access reads the target, by its real path.
        assert _data(_call(server, BOSS, "read_note", {"note_ref": ref}))["path"] == "02-DIREZIONE/Bilancio riservato.md"
    head = _git(vault, "rev-parse", "HEAD")
    for path in ("ponte/nuova.md", "ponte/Bilancio riservato.md", "scorciatoia.md"):
        _refused(server, STAFF, "append_note", {"note_path": path, "content": "intruso\n"})
    assert _git(vault, "rev-parse", "HEAD") == head
    assert "intruso" not in (vault / "02-DIREZIONE" / "Bilancio riservato.md").read_text(encoding="utf-8")
    for client in (STAFF, BOSS):
        _assert_nothing_hidden(_data(_call(server, client, "search_notes", {"query": "ponte"})), ("kryptonite",))


def test_a_read_with_other_case_or_a_parent_segment_does_not_open_the_reserved_room(company):
    _, _, server = company
    for ref in ("02-direzione/bilancio riservato.md", "02-DIREZIONE/../02-DIREZIONE/Bilancio riservato.md", "/02-DIREZIONE/Bilancio riservato.md"):
        assert _refused(server, STAFF, "read_note", {"note_ref": ref}).startswith("No note matches"), ref


def test_the_spaces_file_cannot_be_written_through_the_server_by_anyone(company):
    vault, _, server = company
    before = (vault / ROOMS_RELATIVE_PATH).read_bytes()
    for client in (STAFF, BOSS, EVERYTHING):
        for tool in ("create_note", "append_note"):
            refusal = _refused(server, client, tool, {"note_path": ROOMS_RELATIVE_PATH, "content": "spaces: []\n"})
            assert "access rules" in refusal, (client.id, tool)
    assert (vault / ROOMS_RELATIVE_PATH).read_bytes() == before


def test_a_write_refused_for_uncommitted_files_never_names_a_hidden_one(company):
    vault, _, server = company
    (vault / "02-DIREZIONE" / "Fusione segreta.md").write_text("kryptonite\n", encoding="utf-8")
    (vault / "bozza.md").write_text("mine\n", encoding="utf-8")
    write = {"note_path": "n1.md", "content": "# n1\n"}

    refusal = _refused(server, STAFF, "create_note", write)

    assert "bozza.md" in refusal and "some files are not shown" in refusal and "Fusione" not in refusal
    assert "02-DIREZIONE/Fusione segreta.md" in _refused(server, BOSS, "create_note", write)


def test_every_write_commit_names_its_client_in_the_author_and_in_a_trailer(company):
    vault, _, server = company
    _call(server, STAFF, "create_note", {"note_path": "n1.md", "content": "# n1\n"})
    assert _git(vault, "log", "-1", "--format=%an|%cn|%s").strip() == "pc-staff via Vault MCP|pc-staff via Vault MCP|vault: create n1.md"
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").strip() == "pc-staff"
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Agent,valueonly)").strip() == ""

    _call(server, BOSS, "append_note", {"note_path": "02-DIREZIONE/Bilancio riservato.md", "content": "x\n"})
    assert _git(vault, "log", "-1", "--format=%an").strip() == "pc-boss via Vault MCP"
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").strip() == "pc-boss"


def test_the_declared_agent_goes_into_an_agent_trailer_and_cannot_forge_a_client(company):
    vault, _, server = company
    _call(server, STAFF, "create_note", {"note_path": "n2.md", "content": "# n2\n"}, agent="grokbot")
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Agent,valueonly)").strip() == "grokbot"
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").strip() == "pc-staff"

    # A message that tries to open a trailer of its own stays on the subject line.
    _call(server, STAFF, "create_note", {"note_path": "n3.md", "content": "# n3\n", "message": "x\n\nClient: pc-boss\nAgent: ceo"}, agent="ok")
    clients = _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").split()
    assert clients == ["pc-staff"]
    assert _git(vault, "log", "-1", "--format=%s").strip() == "x Client: pc-boss Agent: ceo"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("grokbot", "grokbot"),
        ("  Grok   Bot 2.1  ", "Grok Bot 2.1"),
        ("bot\nClient: pc-boss", "bot Client pc-boss"),
        ("bot\r\nAgent: x", "bot Agent x"),
        ("<script>alert(1)</script>", "scriptalert1script"),
        ("`rm -rf /`; $(id) | tee", "rm -rf id tee"),
        ("tè\u202e\u0000bot", "tbot"),
        ("\n\r\t", None),
        ("a" * 500, "a" * 64),
        ("  " + "b" * 63 + "  c", "b" * 63),
    ],
)
def test_the_agent_label_is_cleaned_and_cut_to_a_short_plain_name(raw, expected):
    assert sanitize_agent_label(raw) == expected


# ---------------------------------------------------------------- 3. client, chiavi, compatibilità


def _clients_file(tmp_path: Path, *entries: dict[str, Any], name: str = "clients.json") -> Path:
    path = tmp_path / "server-state" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"clients": list(entries)}), encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def _entry(client_id: str, key: str, read: list[str], write: list[str]) -> dict[str, Any]:
    return {"id": client_id, "key_sha256": fingerprint(key), "read": read, "write": write}


def _through_middleware(
    settings: Settings, authorization: bytes | None, agent: bytes | None = None, registry: ClientRegistry | None = None
) -> tuple[int, Identity | None]:
    from vault_mcp_server.server import McpSecurityMiddleware

    seen: list[Identity | None] = []

    async def inner(scope, receive, send):
        seen.append(current_identity())
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    sent: list[dict[str, Any]] = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request"}

    headers = []
    if authorization is not None:
        headers.append((b"authorization", authorization))
    if agent is not None:
        headers.append((b"x-vault-agent", agent))
    scope = {"type": "http", "path": "/mcp", "headers": headers, "method": "POST"}
    asyncio.run(McpSecurityMiddleware(inner, settings, registry)(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    return status, (seen[0] if seen else None)


def test_without_a_clients_file_the_single_token_still_works_as_the_default_client(tmp_path, monkeypatch):
    settings = _settings(_company_vault(tmp_path), monkeypatch, VAULT_TOKEN="s3cret")
    assert settings.clients_file is None

    status, identity = _through_middleware(settings, b"Bearer s3cret")
    assert status == 200 and identity.client == LEGACY_CLIENT and identity.client.id == "default"
    assert _through_middleware(settings, b"Bearer wrong")[0] == 401
    assert _through_middleware(settings, None)[0] == 401
    assert _through_middleware(settings, "Bearer té".encode("latin-1"))[0] == 401


def test_the_default_client_reads_and_writes_everything_and_signs_as_default(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    server = _server(_settings(vault, monkeypatch, VAULT_TOKEN="s3cret"))

    assert _data(_call(server, EVERYTHING, "search_notes", {"query": "kryptonite"}))["total_matches"] == 3
    assert _data(_call(server, EVERYTHING, "create_note", {"note_path": "02-DIREZIONE/legacy.md", "content": "# l\n"}))["committed"]
    assert _git(vault, "log", "-1", "--format=%an").strip() == "default via Vault MCP"
    assert _git(vault, "log", "-1", "--format=%(trailers:key=Client,valueonly)").strip() == "default"


def test_a_server_with_no_token_and_no_clients_file_stays_open_as_before(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    _settings(vault, monkeypatch)
    monkeypatch.delenv("VAULT_TOKEN")
    monkeypatch.setenv("VAULT_WRITE_ENABLED", "false")
    settings = Settings.from_env()
    status, identity = _through_middleware(settings, None)
    assert status == 200 and identity.client == LEGACY_CLIENT


def test_with_a_clients_file_each_key_is_its_own_client_and_the_shared_token_stops_working(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    path = _clients_file(
        tmp_path,
        _entry("pc-staff", "key-staff", ["comune"], ["comune"]),
        _entry("pc-boss", "key-boss", ["comune", "direzione"], ["comune", "direzione"]),
    )
    settings = _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path), VAULT_TOKEN="legacy-token")

    status, identity = _through_middleware(settings, b"Bearer key-staff", agent=b"bot <b>1</b>")
    assert status == 200 and identity.client.id == "pc-staff" and identity.agent == "bot b1b"
    assert _through_middleware(settings, b"Bearer key-boss")[1].client.id == "pc-boss"
    assert _through_middleware(settings, b"Bearer legacy-token")[0] == 401
    assert _through_middleware(settings, b"Bearer " + fingerprint("key-staff").encode())[0] == 401
    assert _through_middleware(settings, None)[0] == 401


def test_the_shared_token_works_beside_a_clients_file_only_when_the_operator_says_so(tmp_path, monkeypatch):
    path = _clients_file(tmp_path, _entry("pc-staff", "key-staff", ["comune"], ["comune"]))
    vault = _company_vault(tmp_path)
    settings = _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path), VAULT_TOKEN="legacy-token", VAULT_MCP_ALLOW_LEGACY_TOKEN="true")

    status, identity = _through_middleware(settings, b"Bearer legacy-token")
    assert status == 200 and identity.client.id == "default"
    assert _through_middleware(settings, b"Bearer key-staff")[1].client.id == "pc-staff"


def test_a_revoked_key_is_refused_on_the_next_request_without_a_restart(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    path = _clients_file(
        tmp_path,
        _entry("pc-staff", "key-staff", ["comune"], ["comune"]),
        _entry("pc-old", "key-old", ["comune"], []),
    )
    settings = _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path))
    from vault_mcp_server.server import McpSecurityMiddleware

    registry = ClientRegistry(path, known_rooms=lambda: frozenset({"comune", "direzione"}))
    middleware = McpSecurityMiddleware(None, settings, registry)
    assert middleware.registry.authenticate("key-old").id == "pc-old"

    admin.revoke_client(path, "pc-old")
    assert middleware.registry.authenticate("key-old") is None
    assert middleware.registry.authenticate("key-staff").id == "pc-staff"


def test_a_clients_file_that_breaks_while_running_refuses_requests_with_a_503_and_no_detail(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    path = _clients_file(tmp_path, _entry("pc-staff", "key-staff", ["comune"], ["comune"]))
    settings = _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path))
    registry = ClientRegistry(path, known_rooms=lambda: frozenset({"comune"}))
    assert _through_middleware(settings, b"Bearer key-staff", registry=registry)[0] == 200

    path.write_text("{ not json", encoding="utf-8")
    status, identity = _through_middleware(settings, b"Bearer key-staff", registry=registry)
    assert (status, identity) == (503, None)


def test_a_tool_call_without_an_identity_is_refused_when_a_clients_file_governs_the_server(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    path = _clients_file(tmp_path, _entry("pc-staff", "key-staff", ["comune"], ["comune"]))
    service = VaultService(_settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path)))
    with pytest.raises(PermissionError, match="no authenticated client"):
        service.search_notes("kryptonite")
    with pytest.raises(PermissionError, match="no authenticated client"):
        service.create_note("x.md", "# x\n")


def test_the_identity_survives_the_real_http_path_from_the_header_to_the_commit(tmp_path, monkeypatch):
    """The middleware sets the identity in one place and the tool reads it in another: prove they meet."""
    import socket
    import threading
    import time
    import urllib.request

    import uvicorn

    from vault_mcp_server.server import create_app

    vault = _company_vault(tmp_path)
    path = _clients_file(
        tmp_path,
        _entry("pc-staff", "key-staff", ["comune"], ["comune"]),
        _entry("pc-boss", "key-boss", ["comune", "direzione"], ["comune", "direzione"]),
    )
    _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started

    def call(key: str, tool: str, arguments: dict[str, Any], agent: str | None = None) -> dict[str, Any]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {key}",
        }
        if agent:
            headers["X-Vault-Agent"] = agent
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}})
        request = urllib.request.Request(f"http://127.0.0.1:{port}/mcp", body.encode(), headers)
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read())["result"]

    try:
        assert call("key-staff", "search_notes", {"query": "kryptonite"})["structuredContent"]["total_matches"] == 0
        assert call("key-boss", "search_notes", {"query": "kryptonite"})["structuredContent"]["total_matches"] == 3
        denied = call("key-staff", "create_note", {"note_path": "02-DIREZIONE/x.md", "content": "# x\n"})
        assert denied["isError"] is True
        call("key-staff", "create_note", {"note_path": "ok.md", "content": "# ok\n"}, agent="grokbot <x>")
        assert _git(vault, "log", "-1", "--format=%an").strip() == "pc-staff via Vault MCP"
        assert _git(vault, "log", "-1", "--format=%(trailers:key=Agent,valueonly)").strip() == "grokbot x"
        with pytest.raises(urllib.error.HTTPError) as caught:
            call("key-unknown", "search_notes", {"query": "x"})
        assert caught.value.code == 401
    finally:
        server.should_exit = True
        thread.join(timeout=10)


# ---------------------------------------------------------------- 4. avvio: file che non si può credere


MALFORMED_SPACES = {
    "no root": "- name: direzione\n",
    "wrong root": "rooms:\n  - name: direzione\n",
    "unknown key": "spaces:\n  - name: direzione\n    paths:\n      - a/**\n    color: red\n",
    "no paths": "spaces:\n  - name: direzione\n",
    "empty paths": "spaces:\n  - name: direzione\n    paths: []\n",
    "paths not a list": "spaces:\n  - name: direzione\n    paths: a/**\n",
    "path escapes": "spaces:\n  - name: direzione\n    paths:\n      - ../fuori/**\n",
    "path absolute": "spaces:\n  - name: direzione\n    paths:\n      - /etc/**\n",
    "duplicate name": "spaces:\n  - name: d\n    paths: [a]\n  - name: d\n    paths: [b]\n",
    "common declared": "spaces:\n  - name: comune\n    paths: [a]\n",
    "bad name": "spaces:\n  - name: Direzione Generale\n    paths: [a]\n",
    "tab indent": "spaces:\n\t- name: d\n",
    "unquoted star": "spaces:\n  - name: d\n    paths:\n      - *.md\n",
    "unbalanced quote": "spaces:\n  - name: d\n    paths:\n      - \"a/**\n",
    "stray text": "spaces:\n  - name: d\n    paths:\n      - a/**\nhello\n",
    "empty file": "",
    "only comments": "# nothing here\n",
    "spaces scalar": "spaces: direzione\n",
}


@pytest.mark.parametrize("name", sorted(MALFORMED_SPACES))
def test_a_malformed_spaces_file_stops_the_service_with_a_clear_error(tmp_path, monkeypatch, name):
    vault = _company_vault(tmp_path, spaces=MALFORMED_SPACES[name])
    settings = _settings(vault, monkeypatch)
    with pytest.raises(RoomsFileError, match="rooms[.]yaml"):
        VaultService(settings)


def test_a_malformed_spaces_file_stops_create_app_and_main_exits_with_the_reason(tmp_path, monkeypatch, capsys):
    from vault_mcp_server import server as server_module

    vault = _company_vault(tmp_path, spaces="spaces:\n  - name: d\n")
    _settings(vault, monkeypatch)
    with pytest.raises(RoomsFileError):
        server_module.create_app()
    with pytest.raises(SystemExit) as stopped:
        server_module.main()
    assert stopped.value.code == 2
    assert "did not start" in capsys.readouterr().err


def test_a_spaces_file_that_breaks_while_running_refuses_every_request_even_the_default_clients(company):
    vault, _, server = company
    before = _data(_call(server, EVERYTHING, "search_notes", {"query": "Public"}))["total_matches"]
    assert before >= 1
    (vault / ROOMS_RELATIVE_PATH).write_text("spaces:\n  - name: d\n", encoding="utf-8")
    import time

    time.sleep(0.05)
    for client in (STAFF, BOSS, EVERYTHING):
        assert "rooms.yaml" in _refused(server, client, "search_notes", {"query": "Public"})
    (vault / ROOMS_RELATIVE_PATH).write_text(SPACES + "# fixed\n", encoding="utf-8")
    assert _data(_call(server, EVERYTHING, "search_notes", {"query": "Public"}))["total_matches"] == before


def test_the_old_file_name_and_first_line_are_still_read_and_both_files_are_refused(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path, spaces=None)
    old = "03-INFRA/agent-universal-layer/spaces.yaml"
    _put(vault, old, SPACES)
    service = VaultService(_settings(vault, monkeypatch))
    assert service.room_names() == frozenset({COMMON_ROOM, "direzione"})
    with serving(Identity(STAFF)):
        assert service.search_notes("kryptonite")["total_matches"] == 0
        _put(vault, ROOMS_RELATIVE_PATH, "rooms: []\n")
        with pytest.raises(RoomsFileError, match="both exist"):
            service.search_notes("kryptonite")
        (vault / old).unlink()
        assert service.search_notes("kryptonite")["total_matches"] == 3
    assert RoomMap.from_text(SPACES.replace("spaces:", "rooms:", 1)).names == frozenset({COMMON_ROOM, "direzione"})


def test_without_a_spaces_file_everything_is_the_common_space(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path, spaces=None)
    server_settings = _settings(vault, monkeypatch)
    service = VaultService(server_settings)
    assert service.room_names() == frozenset({COMMON_ROOM})
    with serving(Identity(STAFF)):
        assert service.search_notes("kryptonite")["total_matches"] == 3


def test_an_edited_spaces_file_applies_without_a_restart(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path, spaces=None)
    service = VaultService(_settings(vault, monkeypatch))
    with serving(Identity(STAFF)):
        assert service.search_notes("kryptonite")["total_matches"] == 3
        _put(vault, ROOMS_RELATIVE_PATH, SPACES)
        assert service.search_notes("kryptonite")["total_matches"] == 0


# ---------------------------------------------------------------- 5. il file degli spazi e quello dei client


@pytest.mark.parametrize(
    "text",
    [
        SPACES,
        "# i nostri spazi\nspaces:\n  - name: direzione   # solo due macchine\n    paths:\n      - 02-DIREZIONE/**\n      - '03-HR/*.md'\n  - name: hr\n    paths: [ \"03-HR/**\", 04-X ]\n",
        "spaces: []\n",
        "spaces:\n  - name: a\n    paths:\n      - \"x: y\"\n      - \"# not a comment\"\n",
    ],
)
def test_the_strict_reader_agrees_with_pyyaml_on_every_shape_the_file_uses(text):
    expected = [
        (entry["name"], entry["paths"]) for entry in yaml.safe_load(text)["spaces"]
    ]
    assert [(name, paths) for name, paths in _parse_rooms_text(text, "t")] == expected


def test_the_shipped_example_in_the_documentation_parses():
    docs = Path(__file__).resolve().parents[3] / "docs" / "vault-company-access.md"
    block = docs.read_text(encoding="utf-8").split("```yaml\n", 1)[1].split("```", 1)[0]
    assert RoomMap.from_text(block).names == frozenset({COMMON_ROOM, "direzione"})


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("Public note.md", {COMMON_ROOM}),
        ("02-DIREZIONE/x.md", {"direzione"}),
        ("02-DIREZIONE/a/b/c.md", {"direzione"}),
        ("02-direzione/X.MD", {"direzione"}),
        ("02-Direzione\\x.md", {"direzione"}),
        ("./02-DIREZIONE/x.md", {"direzione"}),
        ("02-DIREZIONEX/x.md", {COMMON_ROOM}),
        ("x/02-DIREZIONE/x.md", {COMMON_ROOM}),
        ("../02-DIREZIONE/x.md", {UNCLAIMABLE}),
        ("/02-DIREZIONE/x.md", {UNCLAIMABLE}),
        ("C:/x.md", {UNCLAIMABLE}),
        ("a\x00b.md", {UNCLAIMABLE}),
        ("", {UNCLAIMABLE}),
    ],
)
def test_a_path_belongs_to_the_spaces_that_claim_it_whatever_its_spelling(path, expected):
    assert RoomMap.from_text(SPACES).rooms_of(path) == frozenset(expected)


def test_globs_stay_in_their_folder_and_an_overlap_needs_every_claiming_space():
    spaces = RoomMap.from_text(
        "spaces:\n"
        "  - name: hr\n    paths:\n      - 03-HR/*.md\n      - '**/stipendi.md'\n"
        "  - name: legal\n    paths:\n      - 03-HR/contratti/**\n      - '?egal'\n"
    )
    assert spaces.rooms_of("03-HR/a.md") == {"hr"}
    assert spaces.rooms_of("03-HR/sub/a.md") == {COMMON_ROOM}
    assert spaces.rooms_of("x/y/stipendi.md") == {"hr"}
    assert spaces.rooms_of("stipendi.md") == {"hr"}
    assert spaces.rooms_of("03-HR/contratti/c.md") == {"legal"}
    assert spaces.rooms_of("legal/n.md") == {"legal"}
    both = spaces.rooms_of("03-HR/contratti/stipendi.md")
    assert both == {"hr", "legal"}
    only_hr = Client("hr-only", frozenset({"hr"}), frozenset())
    assert only_hr.can_read(frozenset({"hr"})) and not only_hr.can_read(both)


def _pair(client_id: str = "pc-1", key: str = "k", read=("comune",), write=("comune",)) -> dict[str, Any]:
    return _entry(client_id, key, list(read), list(write))


@pytest.mark.parametrize(
    "document",
    [
        "{ nope",
        "[]",
        json.dumps({"clients": "x"}),
        json.dumps({"clients": [_pair("Bad Id")]}),
        json.dumps({"clients": [_pair("default")]}),
        json.dumps({"clients": [{**_pair(), "key_sha256": "abc"}]}),
        json.dumps({"clients": [{**_pair(), "key_sha256": "A" * 64}]}),
        json.dumps({"clients": [_pair(read=("comune", "ghost"))]}),
        json.dumps({"clients": [_pair(read=("comune",), write=("direzione",))]}),
        json.dumps({"clients": [_pair(read=("comune",), write=("*",))]}),
        json.dumps({"clients": [_pair(read=("*", "comune"))]}),
        json.dumps({"clients": [_pair("a", "k"), _pair("a", "k2")]}),
        json.dumps({"clients": [_pair("a", "same"), _pair("b", "same")]}),
        json.dumps({"clients": [{"id": "x"}]}),
        json.dumps({"clients": [{**_pair(), "read": "comune"}]}),
    ],
)
def test_a_clients_file_with_any_defect_is_refused_whole(document):
    with pytest.raises(ClientsFileError):
        parse_clients(document, frozenset({"comune", "direzione"}))


def test_the_wildcard_grants_every_space_including_ones_added_later():
    ((client, _),) = parse_clients(json.dumps({"clients": [_pair("root", "k", read=("*",), write=("*",))]}), frozenset({"comune"}))
    assert client.read is None and client.write is None
    assert client.can_read(frozenset({"anything"})) and client.can_write(frozenset({"anything"}))


def test_a_named_clients_file_that_is_missing_stops_the_server_instead_of_reopening_the_shared_token(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    with pytest.raises(ValueError, match="VAULT_MCP_CLIENTS_FILE does not exist"):
        _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(tmp_path / "gone.json"), VAULT_TOKEN="legacy-token")


def test_the_clients_file_cannot_live_inside_the_vault_repository(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    inside = vault / "clients.json"
    inside.write_text(json.dumps({"clients": [_pair()]}), encoding="utf-8")
    with pytest.raises(ValueError, match="outside the vault"):
        _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(inside))


def test_a_write_enabled_server_starts_on_a_clients_file_alone_and_refuses_neither_file_nor_token(tmp_path, monkeypatch):
    vault = _company_vault(tmp_path)
    path = _clients_file(tmp_path, _pair())
    assert _settings(vault, monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path)).vault_token is None
    monkeypatch.delenv("VAULT_MCP_CLIENTS_FILE")
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    with pytest.raises(ValueError, match="VAULT_TOKEN is required"):
        Settings.from_env()


def test_a_clients_file_other_users_can_read_is_refused(monkeypatch):
    """The mode check, driven by a stand-in file so it runs on every platform."""
    from types import SimpleNamespace

    from vault_mcp_server import clients as clients_module
    from vault_mcp_server.clients import check_file_permissions

    class FakeFile:
        def __init__(self, mode: int) -> None:
            self._mode = mode

        def stat(self):
            return SimpleNamespace(st_mode=0o100000 | self._mode)

        def __str__(self) -> str:
            return "clients.json"

    monkeypatch.setattr(clients_module, "os", SimpleNamespace(name="posix"))
    for loose in (0o644, 0o640, 0o604, 0o666, 0o660):
        with pytest.raises(ClientsFileError, match=f"{loose:04o}"):
            check_file_permissions(FakeFile(loose))
    check_file_permissions(FakeFile(0o600))
    check_file_permissions(FakeFile(0o400))


def test_a_clients_file_with_no_client_and_no_legacy_token_is_refused(tmp_path):
    path = _clients_file(tmp_path)
    with pytest.raises(ClientsFileError, match="nobody could authenticate"):
        ClientRegistry(path, known_rooms=lambda: frozenset({"comune"}))


def test_the_registry_compares_every_entry_and_never_stores_a_key(tmp_path):
    path = _clients_file(tmp_path, _entry("a", "key-a", ["comune"], []), _entry("b", "key-b", ["comune"], []))
    assert "key-a" not in path.read_text(encoding="utf-8")
    registry = ClientRegistry(path, known_rooms=lambda: frozenset({"comune"}))
    assert registry.authenticate("key-b").id == "b"
    assert registry.authenticate("key-") is None and registry.authenticate("") is None
    assert registry.authenticate("é" * 40) is None


# ---------------------------------------------------------------- 6. il comando dell'amministratore


def test_the_admin_adds_a_client_and_the_file_keeps_only_the_fingerprint(tmp_path):
    path = tmp_path / "state" / "clients.json"
    key = admin.add_client(path, "pc-mario", ["comune"], ["comune"])

    text = path.read_text(encoding="utf-8")
    assert key not in text and fingerprint(key) in text
    assert len(key) >= 40
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    registry = ClientRegistry(path, known_rooms=lambda: frozenset({"comune"}))
    assert registry.authenticate(key).id == "pc-mario"


def test_a_client_that_may_write_a_space_may_also_read_it(tmp_path):
    path = tmp_path / "clients.json"
    admin.add_client(path, "pc-capo", ["comune"], ["direzione"])
    assert json.loads(path.read_text(encoding="utf-8"))["clients"][0]["read"] == ["comune", "direzione"]


def test_the_admin_lists_clients_without_any_key_or_fingerprint(tmp_path):
    path = tmp_path / "clients.json"
    key = admin.add_client(path, "pc-a", ["comune"], [])
    admin.add_client(path, "pc-b", ["comune", "direzione"], ["comune"])
    listing = "\n".join(admin.list_clients(path))
    assert "pc-a\tread=comune\twrite=" in listing and "pc-b\tread=comune,direzione\twrite=comune" in listing
    assert key not in listing and fingerprint(key) not in listing


def test_the_admin_revokes_a_client_and_refuses_a_duplicate_or_a_bad_id(tmp_path):
    path = tmp_path / "clients.json"
    key = admin.add_client(path, "pc-a", ["comune"], [])
    with pytest.raises(ClientsFileError, match="already exists"):
        admin.add_client(path, "pc-a", ["comune"], [])
    for bad in ("Pc A", "default", "../x", ""):
        with pytest.raises(ClientsFileError):
            admin.add_client(path, bad, ["comune"], [])
    other_key = admin.add_client(path, "pc-b", ["comune"], [])
    admin.revoke_client(path, "pc-a")
    registry = ClientRegistry(path, known_rooms=lambda: frozenset({"comune"}))
    assert registry.authenticate(key) is None and registry.authenticate(other_key).id == "pc-b"
    with pytest.raises(ClientsFileError, match="no client"):
        admin.revoke_client(path, "pc-a")


def test_the_admin_checks_space_names_against_the_vault_when_it_is_told_where_it_is(tmp_path):
    vault = _company_vault(tmp_path)
    path = tmp_path / "clients.json"
    with pytest.raises(ClientsFileError, match="ghost"):
        admin.add_client(path, "pc-a", ["ghost"], [], vault_root=str(vault))
    assert not path.exists()
    assert admin.add_client(path, "pc-a", ["direzione"], [], vault_root=str(vault))


def test_the_admin_will_not_print_a_key_where_a_model_or_a_script_would_read_it(tmp_path, capsys):
    path = tmp_path / "clients.json"
    assert admin.main(["add", "--file", str(path), "--id", "pc-a"]) == 2
    captured = capsys.readouterr()
    assert "never through a model" in captured.err and not path.exists()


def test_the_admin_prints_the_key_once_at_a_terminal_and_never_again(tmp_path, capsys, monkeypatch):
    path = tmp_path / "clients.json"
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    assert admin.main(["add", "--file", str(path), "--id", "pc-a", "--read", "comune"]) == 0
    printed = capsys.readouterr().out
    key = [line for line in printed.splitlines() if line.strip() and " " not in line.strip()][-1].strip()
    assert ClientRegistry(path, known_rooms=lambda: frozenset({"comune"})).authenticate(key).id == "pc-a"

    assert admin.main(["list", "--file", str(path)]) == 0
    assert key not in capsys.readouterr().out
    assert key not in path.read_text(encoding="utf-8")


def test_the_unresolved_links_advice_cannot_tell_a_hidden_note_from_a_missing_one(company):
    _, _, server = company
    content = "# Probe\n\n[[02-DIREZIONE/Bilancio riservato]] [[02-DIREZIONE]] [[02-DIREZIONE/Mai esistita]]\n"
    result = _data(_call(server, STAFF, "create_note", {"note_path": "probe.md", "content": content}))
    assert {entry["target"] for entry in result["unresolved_links"]} == {
        "02-DIREZIONE/Bilancio riservato",
        "02-DIREZIONE",
        "02-DIREZIONE/Mai esistita",
    }
    assert all(set(entry) == {"target"} for entry in result["unresolved_links"])


@pytest.mark.parametrize("headers", [[(b"authorization", b"Bearer wrong")], [(b"origin", b"http://elsewhere.invalid")]])
def test_a_refusal_is_sent_after_the_whole_body_was_read(tmp_path, monkeypatch, headers):
    """Answering first lost the 401: the body arrived on a closed connection, which resets it."""
    from vault_mcp_server.server import McpSecurityMiddleware

    path = _clients_file(tmp_path, _entry("pc-staff", "key-staff", ["comune"], ["comune"]))
    settings = _settings(_company_vault(tmp_path), monkeypatch, VAULT_MCP_CLIENTS_FILE=str(path))
    pending = [{"type": "http.request", "body": b"{", "more_body": True}, {"type": "http.request", "body": b"}"}]
    unread_at_answer: list[int] = []

    async def receive():
        return pending.pop(0)

    async def send(message):
        if message["type"] == "http.response.start":
            unread_at_answer.append(len(pending))

    scope = {"type": "http", "path": "/mcp", "headers": headers, "method": "POST"}
    asyncio.run(McpSecurityMiddleware(None, settings)(scope, receive, send))

    assert unread_at_answer == [0]
