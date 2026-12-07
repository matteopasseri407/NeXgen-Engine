"""Permanent guard: every child a Node file of the engine starts hides its console."""
from __future__ import annotations

import re

from test_nexgen_windowless_guard import _sources


def test_every_node_launch_hides_its_console():
    """Measured: without `windowsHide`, a console-less Node opens a window for its child."""
    call = re.compile(r"(?<![.\w])(?:spawn|spawnSync|exec|execSync|execFile|execFileSync|fork)\(")
    found = []
    for name, source in _sources("*.mjs"):
        for match in call.finditer(source):
            if "windowsHide: true" not in source[match.start():source.index(";", match.start())]:
                found.append(f"{name}:{source[:match.start()].count(chr(10)) + 1}")
    assert found == [], "add windowsHide: true to: " + ", ".join(found)
