"""scripts/ci/rebuild_on_main.sh -- what the update workflow does after commit_and_push.sh met a conflict -- on throw-away
repositories: a conflict in built files is rebuilt and pushed; a conflict in downloaded files is left for a fresh run."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PUSH = ROOT / "scripts" / "ci" / "commit_and_push.sh"
REBUILD = ROOT / "scripts" / "ci" / "rebuild_on_main.sh"
# the "build": the unified file is the processed files one after another, as the pipeline's is a function of its inputs
BUILD = "mkdir -p data/unified && cat data/processed/*.csv > data/unified/all.csv"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


def sh(cwd, command):
    subprocess.run(["bash", "-c", command], cwd=cwd, check=True)


@pytest.fixture
def repos(tmp_path):
    remote, seed = tmp_path / "origin.git", tmp_path / "seed"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(seed))
    git(seed, "checkout", "-q", "-b", "main")
    (seed / "data" / "processed").mkdir(parents=True)
    (seed / "data" / "processed" / "a.csv").write_text("a1\n")
    (seed / "data" / "processed" / "b.csv").write_text("b1\n")
    (seed / "data" / "processed" / "gone.csv").write_text("g1\n")
    (seed / "code.txt").write_text("v1\n")
    sh(seed, BUILD)
    git(seed, "add", "-A"); git(seed, "commit", "-q", "-m", "seed"); git(seed, "push", "-q", "origin", "main")
    runner, other = tmp_path / "runner", tmp_path / "other"
    git(tmp_path, "clone", "-q", str(remote), str(runner))
    git(tmp_path, "clone", "-q", str(remote), str(other))
    return remote, runner, other


def the_run(runner):
    """The run downloads a new a.csv, drops gone.csv, builds, and its commit meets a conflict."""
    (runner / "data" / "processed" / "a.csv").write_text("a1\na2\n")
    (runner / "data" / "processed" / "gone.csv").unlink()
    sh(runner, BUILD)
    env = {**os.environ, "PUSH_DELAYS": "0", "ADD_PATHS": "data/"}
    return subprocess.run(["bash", str(PUSH)], cwd=runner, env=env, capture_output=True, text=True)


def rebuild(runner, command=BUILD):
    script = runner.parent / "rebuild_cmd.sh"                      # REBUILD_CMD is split on spaces, as the default one is
    script.write_text(command + "\n")
    env = {**os.environ, "PUSH_DELAYS": "0", "ADD_PATHS": "data/", "REBUILD_CMD": f"bash {script}",
           "INPUT_PATHS": "data/processed", "BUILT_PATHS": "data/unified/"}
    return subprocess.run(["bash", str(REBUILD)], cwd=runner, env=env, capture_output=True, text=True)


def human(other, **files):
    for name, text in files.items():
        path = other / name.replace("__", "/")
        path.write_text(text)
    sh(other, BUILD)
    git(other, "add", "-A"); git(other, "commit", "-q", "-m", "human"); git(other, "push", "-q", "origin", "main")


def test_a_conflict_in_built_files_only_is_rebuilt_on_the_new_main(repos):
    remote, runner, other = repos
    human(other, **{"data__processed__b.csv": "b1\nb2 from a pull request\n", "code.txt": "v2\n"})
    assert the_run(runner).returncode == 2                                       # data/unified/all.csv conflicts
    r = rebuild(runner)
    assert r.returncode == 0, r.stdout + r.stderr
    show = lambda path: git(remote, "show", f"main:{path}").stdout               # noqa: E731
    assert show("data/processed/a.csv") == "a1\na2\n"                            # the run's download
    assert show("data/processed/b.csv") == "b1\nb2 from a pull request\n"        # the pull request's change
    assert show("code.txt") == "v2\n"                                            # and its code
    assert show("data/unified/all.csv") == "a1\na2\nb1\nb2 from a pull request\n"  # built from both; gone.csv is gone
    assert "gone.csv" not in git(remote, "ls-tree", "-r", "--name-only", "main").stdout
    assert git(remote, "log", "-1", "--format=%s", "main").stdout.strip().endswith("(rebuilt on main after a conflict)")


def test_a_conflict_in_a_downloaded_file_is_left_for_a_fresh_run(repos):
    remote, runner, other = repos
    human(other, **{"data__processed__a.csv": "a1\na2 restored by hand\n"})
    assert the_run(runner).returncode == 2
    before = git(remote, "rev-parse", "main").stdout
    r = rebuild(runner)
    assert r.returncode == 3 and "data/processed/a.csv" in r.stdout, r.stdout + r.stderr
    assert git(remote, "rev-parse", "main").stdout == before


def test_a_failed_rebuild_leaves_main_alone(repos):
    remote, runner, other = repos
    human(other, **{"data__processed__b.csv": "b1\nb2\n"})
    assert the_run(runner).returncode == 2
    before = git(remote, "rev-parse", "main").stdout
    assert rebuild(runner, command="exit 1").returncode == 4                     # the tests of the rebuild failed
    assert git(remote, "rev-parse", "main").stdout == before


def test_update_all_has_a_rebuild_mode_that_downloads_nothing(monkeypatch):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import update_all
    called = []
    monkeypatch.setattr(update_all.preflight, "run", lambda: called.append("preflight"))
    monkeypatch.setattr(update_all, "run_parallel", lambda *a: called.append("download"))
    monkeypatch.setattr(update_all, "_build_and_test", lambda ts, logger, rebuild=False: called.append(("build", rebuild)) or 0)
    assert update_all.main(rebuild=True) == 0 and called == [("build", True)]
    workflow = (ROOT / ".github" / "workflows" / "update.yml").read_text(encoding="utf-8")
    assert "bash scripts/ci/rebuild_on_main.sh" in workflow and "steps.rebuild.outcome != 'success'" in workflow


def test_the_runs_own_report_is_kept_even_when_main_wrote_one_too(repos):
    remote, runner, other = repos
    (other / "reports").mkdir(); (other / "reports" / "r.md").write_text("a report on main\n")
    human(other, **{"data__processed__b.csv": "b1\nb2\n"})
    (runner / "reports").mkdir(); (runner / "reports" / "r.md").write_text("the run's report\n")
    (runner / "data" / "processed" / "a.csv").write_text("a1\na2\n")
    sh(runner, BUILD)
    env = {**os.environ, "PUSH_DELAYS": "0", "ADD_PATHS": "data/ reports/"}
    assert subprocess.run(["bash", str(PUSH)], cwd=runner, env=env, capture_output=True, text=True).returncode == 2
    script = runner.parent / "rebuild_cmd.sh"
    script.write_text(BUILD + "\n")
    env.update({"REBUILD_CMD": f"bash {script}", "INPUT_PATHS": "data/processed reports", "BUILT_PATHS": "data/unified/", "STATE_PATHS": "reports/"})
    r = subprocess.run(["bash", str(REBUILD)], cwd=runner, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert git(remote, "show", "main:reports/r.md").stdout == "the run's report\n"
    assert git(remote, "show", "main:data/unified/all.csv").stdout == "a1\na2\nb1\nb2\ng1\n"
