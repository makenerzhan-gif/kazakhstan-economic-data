"""scripts/ci/commit_and_push.sh -- the bot's commit step -- on throw-away repositories: a clean push, a push after main moved, and a conflict."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci" / "commit_and_push.sh"


def git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


@pytest.fixture
def repos(tmp_path):
    remote = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(remote), str(seed))
    git(seed, "checkout", "-q", "-b", "main")
    (seed / "data").mkdir()
    (seed / "data" / "a.txt").write_text("one\n")
    (seed / "data" / "b.txt").write_text("b\n")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "seed")
    git(seed, "push", "-q", "origin", "main")
    runner, other = tmp_path / "runner", tmp_path / "other"
    git(tmp_path, "clone", "-q", str(remote), str(runner))
    git(tmp_path, "clone", "-q", str(remote), str(other))
    return remote, runner, other, tmp_path / "out.txt"


def run_step(runner, out):
    env = {**os.environ, "PUSH_DELAYS": "0", "GITHUB_OUTPUT": str(out), "ADD_PATHS": "data/"}
    return subprocess.run(["bash", str(SCRIPT)], cwd=runner, env=env, capture_output=True, text=True)


def test_nothing_changed_nothing_committed(repos):
    remote, runner, other, out = repos
    r = run_step(runner, out)
    assert r.returncode == 0 and "No changes" in r.stdout
    assert git(remote, "rev-list", "--count", "main").stdout.strip() == "1"


def test_push_after_main_moved_elsewhere(repos):
    remote, runner, other, out = repos
    (runner / "data" / "a.txt").write_text("one\ntwo\n")
    (other / "docs.txt").write_text("a human commit\n")
    git(other, "add", "-A"); git(other, "commit", "-q", "-m", "human"); git(other, "push", "-q", "origin", "main")
    r = run_step(runner, out)
    assert r.returncode == 0, r.stdout + r.stderr
    log = git(remote, "log", "--format=%s", "main").stdout.split("\n")
    assert "human" in log and any(s.startswith("Automated data update") for s in log)
    assert git(remote, "branch", "--list", "bot/*").stdout.strip() == ""


def test_conflict_keeps_the_run_on_a_side_branch_and_leaves_main_alone(repos):
    remote, runner, other, out = repos
    (runner / "data" / "a.txt").write_text("from the run\n")
    (other / "data" / "a.txt").write_text("from a human\n")
    git(other, "add", "-A"); git(other, "commit", "-q", "-m", "human"); git(other, "push", "-q", "origin", "main")
    main_before = git(remote, "rev-parse", "main").stdout.strip()
    r = run_step(runner, out)
    assert r.returncode == 2, r.stdout + r.stderr
    assert git(remote, "rev-parse", "main").stdout.strip() == main_before                   # main untouched
    branches = [b.strip() for b in git(remote, "branch", "--list", "bot/data-update-*").stdout.split("\n") if b.strip()]
    assert len(branches) == 1
    assert git(remote, "show", f"{branches[0]}:data/a.txt").stdout == "from the run\n"        # the run's output is kept
    text = out.read_text()
    assert "conflict=true" in text and f"branch={branches[0]}" in text
    assert not (runner / ".git" / "rebase-merge").exists()                                    # the rebase was aborted
