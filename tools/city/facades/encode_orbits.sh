#!/usr/bin/env bash
# Encode complete Godot review takes. Run from the repository root.
set -euo pipefail
if [[ $# -eq 0 ]]; then
    echo "Supply one or more block names" >&2
    exit 2
fi
for block in "$@"; do
    [[ "$block" =~ ^block_-?[0-9]+_-?[0-9]+$ ]] || exit 2
    dir="captures/render_experiment/$block"
    take="$dir/orbit_frames"
    for ((i=0; i<750; i++)); do
        printf -v frame '%s/frame_%04d.jpg' "$take" "$i"
        [[ -s "$frame" ]] || { echo "Missing $frame" >&2; exit 1; }
    done
    out="$dir/${block}_orbit_review.mp4"
    ffmpeg -nostdin -v error -xerror -y -framerate 30 -i "$take/frame_%04d.jpg" \
        -frames:v 750 -c:v libx264 -threads 4 -pix_fmt yuv420p -crf 18 \
        -movflags +faststart "$out.partial.mp4"
    actual=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames \
        -of csv=p=0 "$out.partial.mp4")
    [[ "$actual" == "1280,720,750" ]] || { echo "Unexpected take $actual" >&2; exit 1; }
    mv "$out.partial.mp4" "$out"
    echo "$block $actual"
done
