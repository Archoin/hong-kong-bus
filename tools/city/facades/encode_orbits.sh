#!/usr/bin/env bash
# Encode complete Godot review takes (dynamic frame count). Run from the repository root.
set -euo pipefail
if [[ $# -eq 0 ]]; then
    echo "Supply one or more block names" >&2
    exit 2
fi
for block in "$@"; do
    [[ "$block" =~ ^block_-?[0-9]+_-?[0-9]+$ ]] || exit 2
    dir="captures/render_experiment/$block"
    take="$dir/orbit_frames"
    count=$(find "$take" -maxdepth 1 -name 'frame_*.jpg' | wc -l | tr -d ' ')
    if [[ "$count" -lt 120 ]]; then
        echo "Too few frames ($count) in $take" >&2
        exit 1
    fi
    out="$dir/${block}_orbit_review.mp4"
    ffmpeg -nostdin -v error -xerror -y -framerate 30 -i "$take/frame_%04d.jpg" \
        -frames:v "$count" -vf "scale=1280:720:flags=lanczos" -c:v libx264 -threads 4 -pix_fmt yuv420p -crf 18 \
        -movflags +faststart "$out.partial.mp4"
    actual=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames \
        -of csv=p=0 "$out.partial.mp4")
    [[ "$actual" == "1280,720,$count" ]] || { echo "Unexpected take $actual (expected $count)" >&2; exit 1; }
    mv "$out.partial.mp4" "$out"
    echo "$block $actual"
done
