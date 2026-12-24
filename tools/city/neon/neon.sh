#!/bin/sh
# Draw the signs, hang them along a street, check them and render them.
#   neon.sh             everything
#   neon.sh N07 L03     redo these signs only
#   neon.sh street      only try new streets and render the best ones
#   neon.sh measure     time five ways to light them (run it alone)
set -eu
cd "$(dirname "$0")/../../.."
godot=/Applications/Godot.app/Contents/MacOS/Godot; py=.venv-city/bin/python; out=captures/neon_kit
mkdir -p $out/frames/ride_portland $out/frames/ride_nathan $out/frames/way
[ -f $out/project.godot ] || printf 'config_version=5\n[display]\nwindow/size/viewport_width=1280\nwindow/size/viewport_height=960\n' > $out/project.godot
# Screen sync is off because macOS holds back windows that are covered by others.
run() { "$godot" --path $out --disable-vsync --script "$PWD/tools/city/neon/neon.gd" -- "$@"; }
ride() { for s in portland nathan; do ffmpeg -loglevel error -y -framerate 24 -i $out/frames/ride_$s/%03d.jpg -c:v libx264 -pix_fmt yuv420p -crf 26 -movflags +faststart $out/ride_$s.mp4; done; }
hang() { for s in portland nathan; do $py tools/city/neon/layout.py $s --search 80; done; $py tools/city/neon/check.py; }
pids=
part() { run "$@" & pids="$pids $!"; }
join() { for p in $pids; do wait "$p"; done; }
if [ "${1:-}" = measure ]; then run measure portland; run measure nathan; exit; fi
if [ "${1:-}" = street ]; then hang; part street portland; part street nathan; part compare portland; part compare nathan; join; ride; exit; fi
if [ $# -gt 0 ]; then $py tools/city/neon/signs.py "$@"; run signs "$@"; exit; fi
for f in "" --lights "--more 2"; do $py tools/city/neon/signs.py $f & pids="$pids $!"; done; join; pids=
hang
part signs N01 N02 N03 N04 N05 N06 N07 N08 N09 N10 N11 N12 L01 L02 L03 L04 L05
part signs N13 N14 N15 N16 N17 N18 N19 N20 N21 N22 N23 N24 L06 L07 L08 L09 L10
part signs L11 L12 L13 L14 L15 L16 L17 L18 L19 L20 L21 L22 L23 L24 L25 L26 L27 R01 R02 R03 R04 R05 R06 R07 R08 R09
$py tools/city/neon/bars.py & pids="$pids $!"
part before; part street portland; part street nathan; part compare portland; part compare nathan
join
ride
