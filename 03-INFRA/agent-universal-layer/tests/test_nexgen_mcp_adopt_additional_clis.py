"""The adoption preview reads OpenClaw and DSH without changing either source."""
from __future__ import annotations

import json

from nexgen_core import i18n
from nexgen_core import renderer_cli
from nexgen_core.mcp_render import dsh
from nexgen_core.paths import dsh_profile_patch


def _manifest(tmp_path):
    path = tmp_path / "manifest.yaml"
    path.write_text("schema_version: 1\nservers: {}\n", encoding="utf-8")
    return path


def test_openclaw_preview_maps_stdio_and_bearer_name_without_applying(tmp_path, monkeypatch, capsys):
    config = tmp_path / "openclaw.json"
    original = """{
      // OpenClaw accepts JSON5: comments, unquoted keys and trailing commas.
      mcp: { servers: {
        outside: { command: 'node', args: ['server.js', '--mode'], env: { API_TOKEN: 'sensitive-value' } },
        remote: { url: 'https://example.invalid/mcp', transport: 'streamable-http',
                  headers: { Authorization: 'Bearer ${ACCESS_TOKEN}', }, },
      }, },
    }"""
    config.write_text(original, encoding="utf-8")
    manifest = _manifest(tmp_path)
    monkeypatch.setattr(renderer_cli, "_cli_config_path", lambda _cli: config)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: manifest)
    monkeypatch.setattr(renderer_cli, "HOME", tmp_path)
    monkeypatch.setattr(renderer_cli, "_manifest_lock_path", lambda: tmp_path / "manifest.lock")

    assert renderer_cli.cmd_adopt("openclaw") == 0

    output = capsys.readouterr().out
    assert '"outside"' in output and 'command: "node"' in output, output
    assert 'args: ["server.js", "--mode"]' in output
    assert '"remote"' in output and 'url: "https://example.invalid/mcp"' in output
    assert '"env": "ACCESS_TOKEN"' in output
    assert "sensitive-value" not in output
    assert "nexgen secret" in output
    assert config.read_text(encoding="utf-8") == original
    assert manifest.read_text(encoding="utf-8") == "schema_version: 1\nservers: {}\n"

    assert renderer_cli.cmd_adopt("openclaw", apply=True) == 0

    assert "sensitive-value" not in capsys.readouterr().out
    adopted = manifest.read_text(encoding="utf-8")
    assert '"outside"' in adopted and '"remote"' in adopted
    assert "sensitive-value" not in adopted
    assert list(tmp_path.glob("manifest.yaml.bak-*"))
    assert config.read_text(encoding="utf-8") == original


def test_dsh_profile_preview_maps_credentials_by_name_and_does_not_apply(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    dsh = home / ".dsh"
    patch = dsh_profile_patch(home, "acp", env={"DSH_HOME": str(dsh)})
    patch.parent.mkdir(parents=True)
    original = (
        "- insert:\n"
        "  - id: mcp-outside\n"
        '    name: "@deepseek-ai/dsh-mcp-client"\n'
        "    config:\n"
        "      serverName: outside-dsh\n"
        "      transport: streamable-http\n"
        "      url: https://example.invalid/mcp\n"
        "      headers:\n"
        "        Authorization: 'Bearer ${credential:ACCESS_TOKEN}'\n"
    )
    patch.write_text(original, encoding="utf-8")
    manifest = _manifest(tmp_path)
    monkeypatch.setattr(renderer_cli, "HOME", home)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: manifest)
    monkeypatch.setattr(renderer_cli, "_manifest_lock_path", lambda: tmp_path / "manifest.lock")
    monkeypatch.delenv("DSH_HOME", raising=False)

    assert renderer_cli.cmd_adopt("dsh") == 0

    output = capsys.readouterr().out
    assert '"outside-dsh"' in output
    assert 'url: "https://example.invalid/mcp"' in output, output
    assert '"env": "ACCESS_TOKEN"' in output
    assert "nexgen secret" in output
    assert patch.read_text(encoding="utf-8") == original
    assert manifest.read_text(encoding="utf-8") == "schema_version: 1\nservers: {}\n"


def test_dsh_generated_profile_with_known_server_is_not_analyzed(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    patch = dsh_profile_patch(home, "headless")
    patch.parent.mkdir(parents=True)
    patch.write_text("[]\n", encoding="utf-8")
    generated = dsh._profile_content(
        None,
        "headless",
        patch,
        {"vault-library": {
            "transport": "http",
            "url": "https://vault.example.invalid/mcp",
            "auth": {"type": "bearer", "env": "VAULT_LIBRARY_TOKEN"},
        }},
        {},
    )
    patch.write_text(generated, encoding="utf-8")
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        "schema_version: 1\nservers:\n  vault-library:\n"
        "    transport: http\n    url: https://vault.example.invalid/mcp\n"
        "    auth: {type: bearer, env: VAULT_LIBRARY_TOKEN}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(renderer_cli, "HOME", home)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: manifest)
    monkeypatch.setattr(renderer_cli, "_manifest_lock_path", lambda: tmp_path / "manifest.lock")

    assert renderer_cli.cmd_adopt("dsh") == 0

    output = capsys.readouterr()
    assert "nothing to adopt" in output.out
    assert "STOP" not in output.err
    assert "process.env.VAULT_LIBRARY_TOKEN" not in output.out
    assert patch.read_text(encoding="utf-8") == generated
    assert "${process.env.VAULT_LIBRARY_TOKEN ?? \"\"}" in generated

    manifest.write_text("schema_version: 1\nservers: {}\n", encoding="utf-8")
    assert renderer_cli.cmd_adopt("dsh") == 0
    proposed = capsys.readouterr()
    assert '"env": "VAULT_LIBRARY_TOKEN"' in proposed.out
    assert "process.env.VAULT_LIBRARY_TOKEN" not in proposed.out


def test_dsh_unreadable_entry_is_skipped_and_other_entries_are_proposed(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    patch = dsh_profile_patch(home, "desktop")
    patch.parent.mkdir(parents=True)
    patch.write_text(
        "- id: mcp-manager\n"
        "  config:\n"
        "    servers:\n"
        "      unreadable:\n"
        "        transport: stdio\n"
        "        command: node\n"
        "        headers:\n"
        "          Authorization: !!js 'readSecret()'\n"
        "      readable:\n"
        "        transport: stdio\n"
        "        command: node\n"
        "        args: [server.js]\n",
        encoding="utf-8",
    )
    manifest = _manifest(tmp_path)
    monkeypatch.setattr(renderer_cli, "HOME", home)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: manifest)
    monkeypatch.setattr(renderer_cli, "_manifest_lock_path", lambda: tmp_path / "manifest.lock")
    monkeypatch.setattr(i18n, "_language", "it")

    assert renderer_cli.cmd_adopt("dsh") == 0

    output = capsys.readouterr()
    assert "unreadable" in output.out
    assert "Voci MCP DSH" in output.out
    assert '"readable"' in output.out
    assert "STOP" not in output.err
    assert "readSecret" not in output.out
    assert manifest.read_text(encoding="utf-8") == "schema_version: 1\nservers: {}\n"


def test_custom_headers_are_refused_by_name_without_printing_values(tmp_path, monkeypatch, capsys):
    config = tmp_path / "openclaw.json"
    config.write_text(json.dumps({"mcp": {"servers": {
        "outside": {"url": "https://example.invalid/mcp", "headers": {
            "X-Api-Key": "sensitive-value", "Authorization": "Bearer ${ACCESS_TOKEN}"
        }}
    }}}), encoding="utf-8")
    monkeypatch.setattr(renderer_cli, "_cli_config_path", lambda _cli: config)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: _manifest(tmp_path))
    monkeypatch.setattr(renderer_cli, "HOME", tmp_path)

    assert renderer_cli.cmd_adopt("openclaw") == 2

    output = capsys.readouterr().err
    assert "X-Api-Key" in output
    assert "sensitive-value" not in output


def test_unsupported_openclaw_http_transport_is_refused(tmp_path, monkeypatch, capsys):
    config = tmp_path / "openclaw.json"
    config.write_text(json.dumps({"mcp": {"servers": {
        "outside": {"url": "https://example.invalid/mcp", "transport": "sse"}
    }}}), encoding="utf-8")
    monkeypatch.setattr(renderer_cli, "_cli_config_path", lambda _cli: config)
    monkeypatch.setattr(renderer_cli, "_manifest_path", lambda: _manifest(tmp_path))
    monkeypatch.setattr(renderer_cli, "HOME", tmp_path)

    assert renderer_cli.cmd_adopt("openclaw") == 2

    assert "cannot represent" in capsys.readouterr().err
