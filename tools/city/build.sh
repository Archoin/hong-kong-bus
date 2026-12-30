#!/usr/bin/env bash
# Rebuild from committed local survey zips only. No downloads.
set -euo pipefail
cd "$(dirname "$0")/../.."
city_python="${CITY_PYTHON:-python3}"
godot_bin="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
blender_bin="${BLENDER_BIN:-/Applications/Blender.app/Contents/MacOS/Blender}"
"$city_python" -I tools/city/landsd_index.py --all
"$city_python" tools/city/check_projection.py
"$city_python" tools/city/fit_roads.py --fillet-shape=void
"$city_python" tools/import_map.py
"$city_python" tools/city/underpass.py
"$city_python" tools/city/ground_tiles.py
"$city_python" tools/city/street_levels.py
"$city_python" tools/city/build_ground.py --tiles all --jobs 4
"$city_python" tools/city/shoreline.py
"$city_python" tools/city/build_road_paint.py --all
"$city_python" tools/city/road_heights.py
"$city_python" tools/city/surface_map.py
"$city_python" tools/city/place_stops.py --write
"$city_python" tools/city/lane_nudge.py
"$city_python" tools/city/export_blocks.py
"$city_python" tools/city/headroom_cuts.py
"$blender_bin" --background --python-exit-code 1 --python tools/city/build_blocks.py
for site in tools/source/city/highways/*.json; do
	"$city_python" tools/city/highway/build_highway.py "$(basename "$site" .json)" --game
done
"$city_python" tools/city/highway/clear_footbridges.py
"$city_python" tools/city/configure_imports.py
"$godot_bin" --headless --log-file /tmp/city-import.log --path . --editor --import
"$godot_bin" --log-file /tmp/city-roads.log --path . --script tools/build_city.gd
"$godot_bin" --log-file /tmp/city-assemble.log --path . --script tools/city/assemble_city.gd
"$city_python" tools/city/validate_geometry.py
"$city_python" tools/city/road_overlaps.py
"$city_python" tools/city/validate_street_fit.py
"$city_python" tools/city/collision_probes.py
"$city_python" tools/city/landmark_audit.py
"$city_python" tools/city/review_flags.py
./tests/run_checks.sh
