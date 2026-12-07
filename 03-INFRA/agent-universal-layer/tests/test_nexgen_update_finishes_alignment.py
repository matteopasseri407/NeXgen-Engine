"""A run cut off after the merge by an updater that keeps no journal: the next one finishes the alignment."""
from __future__ import annotations

from conftest import REAL_VAULT  # noqa: F401 - puts the engine on the path
from test_nexgen_update_command import _env, _git
from test_nexgen_update_interrupted import _fixture, _load_updater

from nexgen_core import i18n


def test_a_release_already_merged_but_never_aligned_is_finished_once(tmp_path, monkeypatch, capsys):
    i18n.set_language("en")
    _origin, engine = _fixture(tmp_path)
    marker = tmp_path / "marker"
    marker.mkdir()
    monkeypatch.setenv("FIXTURE_MARKER_DIR", str(marker))
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    # What the 3.4.0 updater leaves when it is stopped right after the merge: the new tree, no journal, no sync.
    _git(engine, "fetch", "-q", "--tags", "origin")
    _git(engine, "merge", "-q", "--ff-only", "v0.2.0")
    env = {**_env(engine), "FIXTURE_MARKER_DIR": str(marker)}
    updater = _load_updater()

    assert updater.main(["--yes", "--allow-unverified"], environ=env) == 0

    out = capsys.readouterr().out
    assert (marker / "applied").read_text(encoding="utf-8").split() == ["0.2.0"], out
    assert "no record that this machine finished aligning" in out and "the doctor reports no failures" in out
    assert "nightly" not in out

    assert updater.main(["--yes", "--allow-unverified"], environ=env) == 0
    assert (marker / "applied").read_text(encoding="utf-8").split() == ["0.2.0"], "an aligned machine is left alone"
    assert "no record" not in capsys.readouterr().out


def test_a_check_never_aligns(tmp_path, monkeypatch):
    i18n.set_language("en")
    _origin, engine = _fixture(tmp_path)
    marker = tmp_path / "marker"
    marker.mkdir()
    _git(engine, "fetch", "-q", "--tags", "origin")
    _git(engine, "merge", "-q", "--ff-only", "v0.2.0")

    assert _load_updater().main(["--check"], environ={**_env(engine), "FIXTURE_MARKER_DIR": str(marker)}) == 0
    assert not (marker / "applied").exists()
