#!/usr/bin/env bash
# Run from anywhere; dependencies are installed in your chosen virtualenv.
set -euo pipefail
cd "$(dirname "$0")/../.."
city_python="${CITY_PYTHON:-python3}"
godot_bin="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
blender_bin="${BLENDER_BIN:-/Applications/Blender.app/Contents/MacOS/Blender}"
"$city_python" -I tools/city/landsd_index.py 11-SW-8A
"$godot_bin" --headless --path . --script tools/city/export_height_grid.gd
"$city_python" tools/city/export_blocks.py
"$city_python" tools/city/compare_heights.py
"$city_python" tools/city/build_atlas.py
"$blender_bin" --background --python-exit-code 1 --python tools/city/build_blocks.py
"$godot_bin" --headless --path . --editor --import
"$godot_bin" --path . --script tools/city/assemble_city.gd
./tests/run_checks.sh
