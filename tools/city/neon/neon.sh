#!/bin/sh
# Draw the neon signs, check them and render them. Optional: sign ids, e.g. neon.sh N07 N08
set -eu
cd "$(dirname "$0")/../../.."
godot=/Applications/Godot.app/Contents/MacOS/Godot
.venv-city/bin/python tools/city/neon/signs.py "$@"
.venv-city/bin/python tools/city/neon/check.py
printf 'config_version=5\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=880\n' > captures/neon_kit/project.godot
# Screen sync is off because macOS holds back windows that are covered by others.
run() { "$godot" --path captures/neon_kit --disable-vsync --script "$PWD/tools/city/neon/neon.gd" -- "$@"; }
if [ $# -gt 0 ]; then run signs "$@"; exit; fi
pids=
for part in "signs N01 N02 N03 N04 N05 N06 N07 N08" "signs N09 N10 N11 N12 N13 N14 N15 N16" "signs N17 N18 N19 N20 N21 N22 N23 N24" street; do
  run $part & pids="$pids $!"
done
for p in $pids; do wait "$p"; done
