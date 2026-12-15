#!/bin/sh
set -eu
cd "$(dirname "$0")/../../../.."
src=tools/city/street_review
.venv-city/bin/python "$src/check.py"
.venv-city/bin/python "$src/atlas_kit.py"
.venv-city/bin/python "$src/shopfronts/gen_study.py"
"${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}" --path captures/shopfront_study --script "$PWD/$src/shopfronts/render_study.gd"
.venv-city/bin/python "$src/shopfronts/build_html.py"
