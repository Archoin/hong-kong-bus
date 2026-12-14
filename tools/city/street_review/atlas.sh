#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
src=tools/city/street_review
.venv-city/bin/python "$src/atlas_kit.py"
cp "$src/render.gd" captures/atlas_kit/base.gd
/Applications/Godot.app/Contents/MacOS/Godot --path captures/atlas_kit --script "$PWD/$src/atlas.gd"
.venv-city/bin/python "$src/proof.py"
.venv-city/bin/python "$src/gallery.py"
