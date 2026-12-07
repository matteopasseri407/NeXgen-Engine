"""A verb that is gone answers the same way however it is typed: where it went, and exit 2."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core import i18n  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.cli import main  # noqa: E402 - sys.path shim for cloned checkout


@pytest.mark.parametrize("argv, says", [
    (["council"], "use Orca"), (["quota"], "Orca shows"), (["models"], "Orca lists"),
    (["openclaw"], "nothing replaces it"), (["tool", "chrome"], "Playwright Extension"),
])
@pytest.mark.parametrize("extra", [[], ["--anything"], ["run", "--model", "x"]])
def test_a_retired_verb_says_where_it_went_whatever_follows(capsys, argv, says, extra):
    i18n.set_language("en")
    try:
        code = main([*argv, *extra])
    finally:
        i18n.set_language(None)
    out, err = capsys.readouterr()

    assert code == 2
    assert out == ""
    assert says in err and len(err.strip().splitlines()) == 1
