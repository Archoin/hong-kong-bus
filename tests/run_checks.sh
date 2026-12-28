#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
godot_bin="${GODOT_BIN:-/Applications/Godot.app/Contents/MacOS/Godot}"
if [[ ! -x "$godot_bin" ]]; then godot_bin="$(command -v godot)"; fi
python3 "$project_dir/tests/test_city_projection.py"
python3 "$project_dir/tests/test_street_fit.py"
# Needs shapely: the city venv sits beside the shared .git folder, also when run from a worktree.
city_python="${CITY_PYTHON:-$(dirname "$(git -C "$project_dir" rev-parse --path-format=absolute --git-common-dir)")/.venv-city/bin/python}"
"$city_python" "$project_dir/tests/test_shell_collision.py"
"$city_python" "$project_dir/tests/test_stop_places.py"
for suite in test_rules test_people test_gameplay_systems test_gameplay test_city_blocks test_city_collision test_highway test_drive_route; do
  test_log="$(mktemp /tmp/hkbus-check.XXXXXX)"
  if ! "$godot_bin" --headless $([[ $suite == test_drive_route || $suite == test_highway ]] && echo "--fixed-fps 60") --log-file "$test_log.engine" --path "$project_dir" --script "tests/$suite.gd" -- --test-mode >"$test_log" 2>&1; then
    cat "$test_log"
    rm -f "$test_log"
    exit 1
  fi
  cat "$test_log"
  if grep -qE 'SCRIPT ERROR:|ERROR:|FAIL:' "$test_log"; then
    rm -f "$test_log"
    exit 1
  fi
  rm -f "$test_log"
done
