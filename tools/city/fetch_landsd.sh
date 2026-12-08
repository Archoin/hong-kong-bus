#!/usr/bin/env bash
# Fetch Lands Department 3D Visualisation Map (non-textured glTF) sheets, politely.
# One request at a time, resumable, skips sheets already present. Provenance: tools/map_source/landsd/SOURCE.md
# Usage: tools/city/fetch_landsd.sh 11-SW-7B 11-SW-7D ...
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
raw="$project_dir/tools/map_source/landsd/raw"
key="ad5940a63bd344c48b0351ef1c7a905e"   # public key from LandsD's own sheet index
ua="hong-kong-bus-game/0.1 (hobby game project; sequential single-sheet downloads)"
mkdir -p "$raw"
for sheet in "$@"; do
  out="$raw/${sheet}_GLTF0.zip"
  if [[ -f "$out" ]] && unzip -tq "$out" >/dev/null 2>&1; then echo "have $sheet"; continue; fi
  echo "fetching $sheet"
  tries=0
  until curl -sS -f -C - -A "$ua" -o "$out" "https://download.map.gov.hk/api/3d-zip/GLTF0/${sheet}.zip?key=${key}"; do
    tries=$((tries+1))
    if (( tries >= 5 )); then echo "giving up on $sheet"; continue 2; fi
    echo "retry $sheet in 60s"; sleep 60
  done
  unzip -tq "$out" >/dev/null && shasum -a 256 "$out"
  sleep 20   # be gentle between sheets
done
