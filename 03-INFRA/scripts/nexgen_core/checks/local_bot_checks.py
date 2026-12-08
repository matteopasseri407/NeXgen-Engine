"""The doctor's line about Orca bots that say they are local: pinned to a model of this computer, and answered by one.

One job: for every bot whose name or folder says `local`, or that a declared chat adapter names, say whether
the OpenCode file in its folder pins a model of this computer and denies every other provider, and whether
what answered since then was that kind of model. It is a failure once this machine declares a chat adapter;
before that it is a warning, because `nexgen update` undoes itself on a new failure and the remedy only
exists in the release that adds this line. It reads the bot's `bot.json`, OpenCode's config files and,
in OpenCode's database, the model fields and the time of the answers: never a message, a title or a key.
A machine with no such bot gets no line.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

from nexgen_core import local_chat
from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_local import llama_cpp
from nexgen_local.models_config import ModelsConfigError, ModelSpec, load_models, models_file

CHECK_ID = "local.bots"
#: `local`, `locale`, `locali` as a word of its own, in any case.
SAYS_LOCAL = re.compile(r"(?i)(?<![a-z])local[ei]?(?![a-z])")
LOOPBACK = ("127.0.0.1", "localhost", "::1")
CONFIGS = ("opencode.json", "opencode.jsonc")
_LAST_ANSWER = """
SELECT json_extract(m.data, '$.model.providerID'), json_extract(m.data, '$.model.id')
FROM session_message AS m JOIN session_v2 AS s ON s.id = m.session_id
WHERE lower(replace(s.directory, char(92), '/')) = ? AND json_extract(m.data, '$.model.id') IS NOT NULL
AND m.time_created > ? ORDER BY m.time_created DESC LIMIT 1
"""


def _providers(document: dict) -> dict[str, bool]:
    """Each provider a config file gives an address to, and whether that address is on this computer."""
    found = {}
    for table in (document.get("provider"), document.get("providers")):
        for name, entry in (table if isinstance(table, dict) else {}).items():
            entry = entry if isinstance(entry, dict) else {}
            address = (entry.get("options") or entry.get("settings") or {}).get("baseURL")
            if isinstance(address, str):
                found[name] = urlparse(address).hostname in LOOPBACK
    return found


def _declared(home: Path) -> list[ModelSpec]:
    if not models_file(home).is_file():
        return []
    try:
        return load_models(models_file(home))
    except ModelsConfigError:  # nexgen: allow reason="the local.models line reports a broken declaration"
        return []


def _local_providers(home: Path, specs: list[ModelSpec]) -> set[str]:
    """Providers whose server is on this computer: OpenCode's loopback ones and the declared models'."""
    names = {spec.opencode_model.split("/")[0] for spec in specs if spec.opencode_model}
    for file in CONFIGS:
        names.update(name for name, here in _providers(local_chat.read_config(home / ".config" / "opencode" / file)).items()
                     if here)
    return names


def _is_local(model: str, local: set[str]) -> bool:
    provider = model.split("/")[0]
    return provider in local or provider.startswith(llama_cpp.PROVIDER_PREFIX)


def _provider_rules(document: dict) -> list[dict]:
    policies = document.get("policies")
    return [rule for rule in policies if isinstance(rule, dict) and rule.get("action") == "provider.use"
            ] if isinstance(policies, list) else []


def _pin(folder: Path, local: set[str]) -> tuple[str, float]:
    """The local model this folder leaves OpenCode no way around, and since when; empty when there is none."""
    for path in (folder / base / file for base in (".opencode", ".") for file in CONFIGS):
        document = local_chat.read_config(path)
        model = document.get("model")
        if not isinstance(model, str):
            continue
        provider, here = model.split("/")[0], _providers(document)
        rules = _provider_rules(document)
        denied = [index for index, rule in enumerate(rules) if rule.get("resource") == "*" and rule.get("effect") == "deny"]
        only = denied and all(rule.get("resource") == provider for rule in rules[denied[-1] + 1:] if rule.get("effect") == "allow")
        if only and _is_local(model, local | {name for name, yes in here.items() if yes}) and here.get(provider, True):
            return model, path.stat().st_mtime
        return "", 0.0
    return "", 0.0


def _lifted(home: Path, pinned: str) -> str:
    """A broader file whose policy lets another provider back in: broader policies outrank the folder's."""
    provider = pinned.split("/")[0]
    for base in (home / ".config" / "opencode", home, home / ".orca", home / ".orca" / "bots"):
        for path in (base / file for file in CONFIGS):
            if any(rule.get("effect") == "allow" and rule.get("resource") != provider
                   for rule in _provider_rules(local_chat.read_config(path))):
                return str(path)
    return ""


def _last_answer(home: Path, folder: Path, since: float) -> str:
    """`provider/model` of the newest OpenCode answer in this bot's folder after `since`, or empty."""
    database = home / ".local" / "share" / "opencode" / "opencode.db"
    if not database.is_file():
        return ""
    try:
        with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as connection:
            row = connection.execute(_LAST_ANSWER, (folder.as_posix().lower(), int(since * 1000))).fetchone()
    except sqlite3.Error:  # nexgen: allow reason="another OpenCode layout leaves only the pinned file to judge"
        return ""
    return f"{row[0]}/{row[1]}" if row else ""


def _wrong(home: Path, name: str, folder: Path, local: set[str]) -> str:
    """Why this bot may not be running a local model, or empty."""
    pinned, since = _pin(folder, local)
    answered = _last_answer(home, folder, since)
    if answered and not _is_local(answered, local):
        return t("{bot} answers from the cloud ({model}), not from a model of this computer", bot=name, model=answered)
    if not pinned:
        return t("{bot} has no model pinned: it can answer from the cloud instead of the local model", bot=name)
    broader = _lifted(home, pinned)
    if broader:
        return t("{bot}: the provider rules in {path} let other providers back in", bot=name, path=broader)
    return ""


def check_local_bots(home: Path) -> CheckOutcome | None:
    """None when no bot says it is local; else green, or warn/broken naming each one not pinned or not local."""
    specs = _declared(home)
    adapted = {folder for spec in specs if spec.chat for folder in local_chat.bot_folders(home, spec)}
    bots = []
    for file in sorted((home / ".orca" / "bots").glob("*/bot.json")):
        name = str(local_chat.read_config(file).get("name") or file.parent.name)
        if SAYS_LOCAL.search(name) or SAYS_LOCAL.search(file.parent.name) or file.parent in adapted:
            bots.append((name, file.parent))
    if not bots:
        return None
    local = _local_providers(home, specs)
    wrong = [line for name, folder in bots if (line := _wrong(home, name, folder, local))]
    if not wrong:
        return CheckOutcome(id=CHECK_ID, severity=Severity.OK,
                            message=t("{count} local bots, each pinned to a model of this computer", count=len(bots)))
    return CheckOutcome(
        id=CHECK_ID, severity=Severity.BROKEN if any(spec.chat for spec in specs) else Severity.WARN,
        message="; ".join(wrong) + ". " + t("Put nothing private there."),
        action=t("Declare `chat: opencode-adapter` for its model in local-models.yaml, then run `nexgen sync` "
                 "(docs/local-models.md)"))
