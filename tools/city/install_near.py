#!/usr/bin/env python3
"""Puts the detailed meshes of blocks (build_near.py) in the game's city scene, or takes them out, without assembling the whole city again:
assemble_city.gd draws new ids for every node of scenes/city/district_blocks.tscn, this changes only the lines of the blocks named.

usage: python3 tools/city/install_near.py <block> [more]            add what assets/city/near has; then import and write the collision:
         godot --headless --path . --import && godot --headless --path . --script tools/city/write_collision.gd -- <block> [more]
       python3 tools/city/install_near.py --remove <block> [more]
"""
import re
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENE = ROOT / "scenes/city/district_blocks.tscn"


def without(t, block):
    name = re.escape(block)
    t = re.sub(rf'\[ext_resource [^\n]*city/near/{name}\.glb"[^\n]*\n', "", t)
    return re.sub(rf'\[node name="Detail" [^\n]*parent="{name}"[^\n]*\nscript = ExtResource\("city_lod"\)\n\n', "", t)


def with_near(t, block):
    t, short = without(t, block), "near_" + block.removeprefix("block_")
    if 'id="city_lod"' not in t:
        t = t.replace("[ext_resource", '[ext_resource type="Script" path="res://scripts/city_lod.gd" id="city_lod"]\n[ext_resource', 1)
    t = t.replace("[ext_resource", f'[ext_resource type="PackedScene" path="res://assets/city/near/{block}.glb" id="{short}"]\n[ext_resource', 1)
    node = re.search(rf'\[node name="{re.escape(block)}" type="Node3D" parent="\."[^\n]*\n(?:transform[^\n]*\n)?\n', t)
    if not node:
        raise SystemExit(f"{block} is not in {SCENE.name}")
    uid = zlib.crc32(short.encode()) & 0x7FFFFFFF
    assert f"unique_id={uid} " not in t, "that id is taken"
    return t[:node.end()] + f'[node name="Detail" type="Node3D" parent="{block}" unique_id={uid} instance=ExtResource("{short}")]\nscript = ExtResource("city_lod")\n\n' + t[node.end():]


if __name__ == "__main__":
    out = "--remove" in sys.argv
    blocks = [a for a in sys.argv[1:] if a != "--remove"]
    if not blocks:
        raise SystemExit(__doc__)
    text = SCENE.read_text()
    for b in blocks:
        if not out and not (ROOT / f"assets/city/near/{b}.glb").exists():
            raise SystemExit(f"assets/city/near/{b}.glb is missing: run build_near.py first")
        text = without(text, b) if out else with_near(text, b)
    SCENE.write_text(text)
    print("removed" if out else "installed", *blocks)
