#!/bin/sh
# Draw the signs, hang them along a street, check them and render them.
#   neon.sh             everything
#   neon.sh N07 L03     redo these signs only
#   neon.sh street      only try new streets and render the best one
set -eu
cd "$(dirname "$0")/../../.."
godot=/Applications/Godot.app/Contents/MacOS/Godot; py=.venv-city/bin/python; out=captures/neon_kit
mkdir -p $out/frames/ride
[ -f $out/project.godot ] || printf 'config_version=5\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=960\n' > $out/project.godot
# Screen sync is off because macOS holds back windows that are covered by others.
run() { "$godot" --path $out --disable-vsync --script "$PWD/tools/city/neon/neon.gd" -- "$@"; }
ride() { ffmpeg -loglevel error -y -framerate 24 -i $out/frames/ride/%03d.jpg -c:v libx264 -pix_fmt yuv420p -crf 25 -movflags +faststart $out/ride.mp4; }
if [ "${1:-}" = street ]; then $py tools/city/neon/layout.py --search 80; $py tools/city/neon/check.py; run street; ride; exit; fi
if [ $# -gt 0 ]; then $py tools/city/neon/signs.py "$@"; run signs "$@"; exit; fi
$py tools/city/neon/signs.py; $py tools/city/neon/signs.py --lights; $py tools/city/neon/signs.py --more 2
$py tools/city/neon/layout.py --search 80
$py tools/city/neon/check.py
pids=
part() { run "$@" & pids="$pids $!"; }
part signs N01 N02 N03 N04 N05 N06 N07 N08 N09 N10 N11 N12 L01 L02 L03 L04 L05
part signs N13 N14 N15 N16 N17 N18 N19 N20 N21 N22 N23 N24 L06 L07 L08 L09 L10
part signs L11 L12 L13 L14 L15 L16 L17 L18 L19 L20 L21 L22 L23 L24 L25 L26 L27
part before; part street
for p in $pids; do wait "$p"; done
ride
