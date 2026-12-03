#!/usr/bin/env bash
# The "Commit and push" step of .github/workflows/update.yml, as a script so that it can be tested (tests/test_ci_commit_and_push.py).
#
#   commit_and_push.sh    commits what the run changed and pushes it to main, rebasing onto the current origin/main first
#
# Exit codes: 0 pushed, or nothing to commit; 1 the push kept failing (GitHub); 2 the rebase conflicts.
# On a conflict the run's commit is NOT lost and NOT forced onto main: it is pushed to a side branch (BOT_BRANCH_PREFIX + a timestamp)
# and `conflict=true` / `branch=<name>` are written to $GITHUB_OUTPUT, so the workflow can start one fresh run on the new main.
#
# Why a conflict is not resolved here: the run's files are a function of the code the run started from. If someone changed the code or the
# same data files while the run was going (a three-hour window), picking one side of a file can undo the other change and leave main with
# failing tests; a fresh run on the new main is correct by construction.
set -u
DELAYS="${PUSH_DELAYS:-0 60 180 600 1200}"
PREFIX="${BOT_BRANCH_PREFIX:-bot/data-update-}"
ADD_PATHS="${ADD_PATHS:-data/ metadata/ dictionaries/ project_knowledge/ reports/ model_data/ docs/dashboard.html}"
OUT="${GITHUB_OUTPUT:-/dev/null}"

git config user.name "kz-data-bot"
git config user.email "actions@users.noreply.github.com"
# git-lfs verifies locks before every push that carries LFS objects; on 2026-10-07 that request fell into GitHub's outage and the whole
# run's output was lost. This repository never uses lock files.
git config lfs.locksverify false
# logs/ is not committed (2026-11-13): 1.5 MB a run and the same files are in the diagnostics artifact.
# shellcheck disable=SC2086
git add $ADD_PATHS
if git diff --cached --quiet; then
  echo "No changes to commit."
  exit 0
fi
git commit -q -m "Automated data update $(date -u +'%Y-%m-%d')"

for delay in $DELAYS; do
  sleep "$delay"
  if ! git pull --rebase origin main; then
    if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
      git rebase --abort
      branch="${PREFIX}$(date -u +'%Y%m%dT%H%M%S')"
      if git push origin "HEAD:refs/heads/${branch}"; then
        echo "::error::Rebase onto origin/main conflicts; the run's commit is kept on branch ${branch}, not on main."
        echo "branch=${branch}" >> "$OUT"
      else
        echo "::error::Rebase onto origin/main conflicts and the side branch could not be pushed; the run's output is lost."
      fi
      echo "conflict=true" >> "$OUT"
      exit 2
    fi
    echo "Pull failed; retrying."
    continue
  fi
  if git push; then
    exit 0
  fi
  echo "Push failed; retrying."
done
echo "::error::Push still failing after 5 attempts."
exit 1
