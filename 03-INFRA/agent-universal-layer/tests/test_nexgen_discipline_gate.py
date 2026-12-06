from discipline_repo import production

from nexgen_core.discipline import cli
from nexgen_core.discipline.config import Config, load, load_gate
from nexgen_core.discipline.gitutil import changes, own_changes
from nexgen_core.discipline.regress import is_critical

BUSY = "def f():\n    return 1\n\n" * 3


def complex_change(repo):
    for i in range(5):
        repo.write(f"m{i}.py", BUSY * 20)
    repo.write("requirements.txt", "left-pad\n")


def test_the_gate_reads_the_head_authorizations_but_the_base_loader_does_not(repo):
    """The split that keeps a unit from authorising its own retirement is the point of the fix."""
    repo.write(".nexgen-discipline.toml", "")
    base = repo.commit("no authorization")
    repo.write(".nexgen-discipline.toml", 'test_removal_ok = ["tests/test_a.py"]\n')
    head = repo.commit("authorize")

    assert load(repo.path, base).test_removal_ok == ()
    assert load_gate(repo.path, base, head).test_removal_ok == ("tests/test_a.py",)


def test_an_authorization_committed_on_the_branch_counts_against_main(repo):
    """A branch that adds the authorization and removes the test must pass against the old base."""
    repo.write("tests/test_a.py", "def test_one():\n    assert True\n")
    base = repo.commit("a test")
    repo.write(".nexgen-discipline.toml", 'test_removal_ok = ["tests/test_a.py"]\n')
    repo.commit("authorize the removal")
    (repo.path / "tests" / "test_a.py").unlink()
    repo.commit("remove the test")
    assert cli.main(["gate", "--base", base]) == 0


def test_staged_check_works_on_first_commit(tmp_path, monkeypatch, capsys):
    """The first commit has no HEAD to compare with: the base is the empty tree."""
    import subprocess
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "big.py").write_text("x = 1\n" * 600)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    assert cli.main(["check", "--staged"]) == 0
    assert "WARN big.py" in capsys.readouterr().out


def test_merging_published_main_hides_no_authored_work(repo):
    production(repo)
    repo.git("checkout", "-q", "-b", "side")
    complex_change(repo)
    repo.commit("work")
    repo.git("checkout", "-q", "main")
    repo.write("other.txt", "x\n")
    base = repo.commit("main moves")
    repo.git("checkout", "-q", "side")
    repo.git("merge", "-q", "--no-ff", "-m", "merge main", "main")
    assert own_changes(repo.path, base, "HEAD")  # side's own work survives the merge


def test_merging_only_published_work_leaves_nothing_authored(repo):
    production(repo)
    repo.git("checkout", "-q", "-b", "dev")
    repo.write("a.txt", "a\n")
    base = repo.commit("dev work")
    repo.git("checkout", "-q", "main")
    complex_change(repo)
    repo.commit("big work already on main")
    repo.git("update-ref", "refs/remotes/origin/main", "main")  # main was pushed
    repo.git("checkout", "-q", "dev")
    repo.git("merge", "-q", "--no-ff", "-m", "pull main", "main")
    assert own_changes(repo.path, base, "HEAD") == []


def test_merging_an_unpublished_branch_is_still_authored_work(repo):
    production(repo)
    repo.git("checkout", "-q", "-b", "feature")
    complex_change(repo)
    repo.commit("work")
    repo.git("checkout", "-q", "main")
    base = repo.git("rev-parse", "HEAD")
    repo.git("merge", "-q", "--no-ff", "-m", "merge feature", "feature")
    repo.git("branch", "-q", "-f", "published-elsewhere", "HEAD")
    repo.git("reset", "-q", "--hard", base)
    repo.git("checkout", "-q", "-b", "pr-merge", base)
    repo.git("merge", "-q", "--no-ff", "-m", "synthetic PR merge", "feature")
    assert own_changes(repo.path, base, "HEAD")  # a branch nobody published is still authored work


def test_code_hidden_inside_a_merge_commit_is_still_seen(repo):
    production(repo)
    repo.git("checkout", "-q", "-b", "dev")
    repo.write("a.txt", "a\n")
    base = repo.commit("dev work")
    repo.git("checkout", "-q", "main")
    repo.write("other.txt", "x\n")
    repo.commit("main moves")
    repo.git("checkout", "-q", "dev")
    repo.git("merge", "-q", "--no-commit", "--no-ff", "main")
    complex_change(repo)  # authored work swept into the merge commit
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "merge main (and more)")
    assert {"m0.py", "requirements.txt"} <= {c.path for c in own_changes(repo.path, base, "HEAD")}


def test_switching_the_rules_off_no_longer_needs_a_decision(repo, capsys):
    production(repo)
    repo.write(".nexgen-discipline.toml", "review_paths = []\n")
    assert cli.main(["gate", "--base", "HEAD"]) == 0
    assert "always needs a decision" not in capsys.readouterr().out


def test_tests_never_trigger_a_review(repo):
    production(repo)
    for i in range(8):
        repo.write(f"tests/test_m{i}.py", BUSY * 30)
    assert cli.main(["gate", "--base", "HEAD"]) == 0


def test_notes_do_not_count_as_code_lines(repo):
    production(repo)
    for i in range(8):
        repo.write(f"notes{i}.md", "line\n" * 400)
    assert cli.main(["gate", "--base", "HEAD"]) == 0


def test_editing_the_ci_that_runs_the_gate_no_longer_needs_a_decision(repo):
    production(repo)
    repo.write(".github/workflows/ci.yml", "run: python discipline.py ci\n")
    base = repo.commit("ci")
    repo.write(".github/workflows/ci.yml", "run: echo skipped\n")
    assert cli.main(["gate", "--base", base]) == 0


def test_pieces_split_from_a_critical_file_stay_covered_by_its_prefix(repo):
    """The list's names end in `*` on purpose: a piece split out of a critical file
    keeps its prefix and stays covered (a differently named piece is the loophole)."""
    repo.write(".nexgen-discipline.toml", 'complexity_threshold = 4\nreview_paths = ["core/git_ops*"]\n')
    base = repo.commit("declare critical")
    cfg = load(repo.path, base)
    repo.write("core/git_ops_publish.py", BUSY * 45)  # extracted next to git_ops.py, keeps the prefix
    assert any(is_critical(cfg, c.path, c.old_path) for c in changes(repo.path, base))
    repo.write("core/other_name.py", BUSY * 45)
    (repo.path / "core/git_ops_publish.py").unlink()
    assert not any(is_critical(cfg, c.path, c.old_path) for c in changes(repo.path, base))


def test_renaming_a_critical_file_does_not_escape_the_list(repo):
    """The list matches a detected move by its old name: it does not become a brand-new file."""
    repo.write(".nexgen-discipline.toml", 'review_paths = ["core/git_ops.py"]\n')
    repo.write("core/git_ops.py", BUSY * 45)
    base = repo.commit("critical file")
    repo.git("mv", "core/git_ops.py", "core/vcs.py")
    moved = [c for c in changes(repo.path, base) if c.path == "core/vcs.py"]
    cfg = Config(review_paths=("core/git_ops.py",))
    assert moved and moved[0].old_path == "core/git_ops.py"
    assert is_critical(cfg, moved[0].path, moved[0].old_path)
