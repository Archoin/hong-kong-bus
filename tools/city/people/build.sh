#!/usr/bin/env bash
# Rebuilds every person: models, hair, tables, pictures, checks, the review page and the game's own files.
#   tools/city/people/build.sh          everything (about a minute)
#   tools/city/people/build.sh quick    models, a picture of every kind, and the game's files; no street pictures, film or page
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
py="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python"
godot="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
log="$(mktemp -d)"
people=tools/city/people
crowd() { # one kind of picture from crowd.gd, on the test street of tools/city/neon
  "$godot" --path captures/neon_kit --disable-vsync --script "$PWD/$people/crowd.gd" -- street portland "$1" quick >"$log/$1" 2>&1 || true
  if grep -E "SCRIPT ERROR|^ERROR" "$log/$1"; then echo "crowd.gd $1 failed"; return 1; fi
}
finish() { local bad=0; for job in "$@"; do wait "$job" || bad=1; done; return $bad; }
"$py" $people/skin_tones.py >"$log/skin" & a=$!
"$py" $people/kinds.py >"$log/kinds" & b=$!
"$py" $people/hair.py >"$log/hair" & c=$!
finish $a $b $c
"$godot" --headless --path . --script $people/export_game.gd >"$log/export" 2>&1
grep PEOPLE_EXPORTED "$log/export"
crowd count & a=$!
crowd sheet & b=$!
finish $a $b
if [[ "${1:-}" != quick ]]; then
  crowd stills & a=$!
  crowd hair & b=$!
  finish $a $b
  crowd walk
  ffmpeg -loglevel error -y -framerate 24 -i captures/neon_kit/frames/people_walk/kinds_%03d.jpg -c:v libx264 -pix_fmt yuv420p -crf 24 -movflags +faststart captures/people/kinds.mp4
  "$py" $people/report_kinds.py | tail -1
fi
"$py" $people/check.py
echo "Pictures of every kind: captures/neon_kit/frames/kinds_sheet_*.jpg"
