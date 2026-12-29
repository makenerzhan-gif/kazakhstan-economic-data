#!/usr/bin/env bash
# What .github/workflows/update.yml does when commit_and_push.sh met a conflict (exit 2), before it falls back to a whole fresh run
# (tested in tests/test_ci_rebuild_on_main.py).
#
# A run's commit holds two kinds of files: what it DOWNLOADED (processed series, raw manifests, revision logs) and
# what it BUILT from them (the unified datasets, project_knowledge, model_data, the dashboard). Built files are large, change in every
# run and in most pull requests, and are where a rebase conflicts; nothing is lost by building them again. So:
#
#   1. if main changed, since the run started, any DOWNLOADED file the run changed too -> exit 3: the two changes have to be
#      reconciled by the code, i.e. by a fresh run on the new main (as before 2026-12-29);
#      (the run's own report and its two state files in metadata/ are the run's whatever main did to them);
#   2. otherwise: check out the new main, lay the run's downloaded files over it, build everything again with the new main's
#      code (REBUILD_CMD, tests included) and push. Three hours of downloads are kept; the rebuild takes minutes.
#
# Exit codes: 0 pushed; 3 the downloaded files clash; 4 the rebuild or its tests failed; 5 the push failed (main moved again or GitHub).
# In every case but 0 main is left alone and the run's commit stays on the side branch commit_and_push.sh made.
set -u
INPUT_PATHS="${INPUT_PATHS:-data/processed data/raw metadata dictionaries reports}"
BUILT_PATHS="${BUILT_PATHS:-data/unified/ project_knowledge/ model_data/ docs/dashboard.html metadata/dims_content_dates.json}"
# what the run wrote about itself: always the run's, whatever main did to it
STATE_PATHS="${STATE_PATHS:-reports/ metadata/known_warnings.txt metadata/failing_since.json}"
ADD_PATHS="${ADD_PATHS:-data/ metadata/ dictionaries/ project_knowledge/ reports/ model_data/ docs/dashboard.html}"
REBUILD_CMD="${REBUILD_CMD:-python scripts/update_all.py --rebuild}"

run=$(git rev-parse HEAD) || exit 5
base=$(git rev-parse HEAD~1) || exit 5          # the commit the run started from
git fetch -q origin main || exit 5
main=$(git rev-parse origin/main)

under() {          # under <file> <paths…>: the file is one of the paths, or lies in one that ends with /
  local f="$1"; shift
  for p in "$@"; do
    case "$p" in
      */) case "$f" in "$p"*) return 0 ;; esac ;;
      *) [ "$f" = "$p" ] && return 0 ;;
    esac
  done
  return 1
}

inputs=()
clash=()
# shellcheck disable=SC2086
while IFS= read -r -d '' f; do
  under "$f" $BUILT_PATHS && continue
  inputs+=("$f")
  under "$f" $STATE_PATHS && continue
  git diff --quiet "$base" "$main" -- "$f" || clash+=("$f")
done < <(git diff --name-only -z "$base" "$run" -- $INPUT_PATHS)

if [ "${#clash[@]}" -gt 0 ]; then
  echo "::warning::main changed ${#clash[@]} downloaded file(s) the run changed too (e.g. ${clash[0]}); a fresh run is needed."
  exit 3
fi

git checkout -q --detach "$main" || exit 5
for f in "${inputs[@]}"; do
  if git cat-file -e "$run:$f" 2>/dev/null; then
    git checkout -q "$run" -- "$f"
  else
    git rm -q --ignore-unmatch -- "$f"
  fi
done
echo "Laid ${#inputs[@]} downloaded file(s) of the run over main $(git rev-parse --short "$main"); rebuilding."

if ! $REBUILD_CMD; then
  echo "::error::The rebuild on the new main failed; main is left alone."
  exit 4
fi

# shellcheck disable=SC2086
git add $ADD_PATHS
if git diff --cached --quiet; then
  echo "Nothing differs from main after the rebuild."
  exit 0
fi
git commit -q -m "Automated data update $(date -u +'%Y-%m-%d') (rebuilt on main after a conflict)"
for delay in ${PUSH_DELAYS:-0 60 180}; do
  sleep "$delay"
  if git push origin HEAD:main; then
    exit 0
  fi
  git fetch -q origin main
  if [ "$(git rev-parse origin/main)" != "$main" ]; then
    echo "::warning::main moved again during the rebuild; a fresh run is needed."
    exit 5
  fi
done
echo "::error::Push still failing after the rebuild."
exit 5
