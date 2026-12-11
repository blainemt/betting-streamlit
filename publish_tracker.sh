#!/usr/bin/env bash
# Publish the live tracker data file to GitHub (blainemt/betting-streamlit main). Never force-pushes. Safe next to publish.sh.
# Usage: ./publish_tracker.sh [--with-code]   (--with-code also commits tracker app code, first publish only)
set -uo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec 9>/tmp/betting-streamlit-git.lock
flock -w 120 9 || { echo "git lock busy"; exit 4; }
python3 tracker_prepare.py; rc=$?
if [ $rc -eq 3 ]; then  # nothing new, unless an earlier run wrote the file but did not commit/push it
  [ "${1:-}" = "--with-code" ] || [ -n "$(git status --porcelain -- tracker_data)" ] || [ "$(git rev-list --count origin/main..HEAD -- tracker_data 2>/dev/null)" != 0 ] || exit 0
  rc=0
fi
[ $rc -ne 0 ] && exit $rc
files=(tracker_data/live_tracker.json tracker_data/tracker_body.json)
if [ "${1:-}" = "--with-code" ]; then
  files+=(tracker_view.py streamlit_app.py publish_tracker.sh tracker_prepare.py tracker_loop.sh ensure_tracker.sh TRACKER.md .gitignore docs/index.html docs/.nojekyll)
fi
git add -- "${files[@]}"
git commit -q -m "Live tracker refresh $(date '+%Y-%m-%d %H:%M %Z')" --only -- "${files[@]}" || { echo "nothing to commit"; exit 0; }
for i in 1 2 3; do
  git push -q origin HEAD:main && { echo "pushed $(git rev-parse --short HEAD)"; exit 0; }
  git pull -q --rebase --autostash origin main || { git rebase --abort 2>/dev/null; echo "rebase failed"; exit 5; }
done
echo "push failed"; exit 6
