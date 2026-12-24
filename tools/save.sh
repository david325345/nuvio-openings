#!/usr/bin/env bash
# Commits what a workflow changed in the database, and pushes it after whatever came in the meantime.
set -e
git add data; [ -d votes ] && git add votes
git diff --cached --quiet && exit 0
me() { git -c user.name='github-actions[bot]' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' "$@"; }
me commit -qm "$1"
for try in 1 2 3; do
  me pull -q --rebase origin main && git push -q origin HEAD:main && exit 0
  git rebase --abort 2>/dev/null || true
  sleep $((try * 5))
done
exit 1
