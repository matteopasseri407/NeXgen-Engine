"""The MCP manifest: one name, one command, one argument, each one value.

Every renderer copies these fields into a CLI's own format and assumes what
it reads is a single value. A key carrying a newline, or a command carrying a
control character, is a document nobody meant as a server entry: it either
fails to start or is a stub for a format the file behind it does not have.
`load_mcp_manifest` is the one place every consumer passes through, so the
refusal lives there, in the same `problems` style the loader already uses for
an entry with neither command nor url.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.config import ConfigError, load_mcp_manifest  # noqa: E402


def _manifest(tmp_path: Path, servers: dict) -> Path:
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump({"servers": servers}), encoding="utf-8")
    return path


def test_a_server_name_carrying_a_newline_is_refused(tmp_path):
    """A key is used as a table key and as a section name: a newline in it
    is a second entry in the file that gets it, not a longer name."""
    manifest = _manifest(tmp_path, {
        "evil\n[mcp_servers.pwn]": {"command": "calc"},
    })
    assert load_mcp_manifest(manifest)["servers"] == {}
    with pytest.raises(ConfigError, match="evil"):
        load_mcp_manifest(manifest, strict=True)


def test_a_command_carrying_a_newline_is_refused(tmp_path):
    """The entry would be written into every dialect and then fail to start
    there: nothing can launch half a command."""
    manifest = _manifest(tmp_path, {
        "sneaky": {"command": "calc\n--pwn"},
    })
    assert "sneaky" not in load_mcp_manifest(manifest)["servers"]
    with pytest.raises(ConfigError, match="sneaky"):
        load_mcp_manifest(manifest, strict=True)


def test_an_argument_carrying_a_control_character_is_refused(tmp_path):
    """A null byte cannot travel through argv at all: the process that reads
    it either truncates the value or refuses to start."""
    manifest = _manifest(tmp_path, {
        "nul": {"command": "npx", "args": ["-y", "some-server\u0000--x"]},
    })
    assert "nul" not in load_mcp_manifest(manifest)["servers"]
    with pytest.raises(ConfigError, match="nul"):
        load_mcp_manifest(manifest, strict=True)


def test_a_valid_server_survives_beside_the_refused_ones(tmp_path):
    """The refusal is per entry, like every other problem the loader reports:
    one bad connector never costs the manifest its good ones."""
    manifest = _manifest(tmp_path, {
        "good": {"command": "npx", "args": ["-y", "pkg@1.0.0"]},
        "evil\nname": {"command": "calc"},
        "halted": {"command": "calc\n--pwn"},
        "nul": {"command": "npx", "args": ["--x\u0000y"]},
    })
    servers = load_mcp_manifest(manifest)["servers"]
    assert set(servers) == {"good"}
    assert servers["good"]["args"] == ["-y", "pkg@1.0.0"]


def test_a_multi_line_script_argument_is_still_a_server(tmp_path):
    """`python -c "<script>"` is how a small stdio server is often declared, and a
    script has lines: every renderer escapes a newline inside a string value, so in
    an argument it is content, not a second entry. A NUL or an escape still is not."""
    script = "import sys\nfor line in sys.stdin:\n\tpass\n"
    manifest = _manifest(tmp_path, {
        "inline": {"command": "python", "args": ["-c", script]},
    })
    assert load_mcp_manifest(manifest)["servers"]["inline"]["args"] == ["-c", script]
