"""Blender adapter for the reviewed street schedule. World X,Z in metres."""

import json
from pathlib import Path
import bpy
from mathutils import Vector
from frontage_layout import WALLS, UNITS, BLADES, FAN, PALETTE

ROOT = Path(__file__).resolve().parents[3]
UP = Vector((0, 0, 1))


def build(out, make_material):
    block = json.loads((ROOT / "tools/source/city/blocks/block_-1_-1.json").read_text())
    cx, cy, cz = block["center"]
    ground = {b["id"]: b["ground"] - cy for b in block["buildings"]}
    verts, faces, uvs = [], [], []

    def face(tile, origin, x, y, rect=(0, 0, 1, 1), color=None):
        i = len(verts)
        verts.extend([origin, origin + x, origin + x + y, origin + y])
        faces.append((i, i + 1, i + 2, i + 3))
        l, b, r, t = rect
        if color:
            chip = PALETTE.index(color)
            l = (chip % 4 + 0.4) / 4
            b = 1 - (chip // 4 + 0.6) / 4
            r, t = l + 0.05, b + 0.05
        uvs.extend(
            [
                (
                    (tile % 8 * 512 + 8 + 496 * a) / 4096,
                    1 - (tile // 8 * 512 + 504 - 496 * h) / 3072,
                )
                for a, h in ((l, b), (r, b), (r, t), (l, t))
            ]
        )

    def box(p, x, y, z, color, back=False):
        # Tinted trim shares the display batch in Blender and Godot.
        face(47, p, x, z, color=color)
        if back:
            face(47, p + y + x, -x, z, color=color)
        face(47, p + y, -y, z, color=color)
        face(47, p + x, y, z, color=color)
        face(47, p + z, x, y, color=color)
        face(47, p + y, x, -y, color=color)

    for wall in WALLS:

        def local(pt):
            return Vector((pt[0] - cx, cz - pt[1], ground[wall["building"]]))

        p = local(wall["start"])
        delta = local(wall["end"]) - p
        u = delta.normalized()
        n = u.cross(UP)
        total = sum(a["share"] for a in wall["units"])
        for a in wall["units"]:
            width = delta.length * a["share"] / total
            tile = UNITS.index(a)
            k = a["style"]
            start = len(faces)
            q = p + n * 0.054
            p += u * width
            high = 10 if k == "silver" else 4
            face(tile, q - UP * 0.28, u * width, UP * (high + 0.28))
            if a.get("clad"):
                # The lobby recess closes up on the next floor.
                left = local(a["clad"][0])
                right = local(a["clad"][1])
                face(FAN + 1, left + n * 0.12 + UP * 5.45, right - left, UP * 5.3)
            if k not in ("silver", "vent", "poster"):
                for x in [0, width - 0.078]:
                    box(
                        q + u * x + n * 0.09 - UP * 0.2,
                        u * 0.078,
                        -n * 0.13,
                        UP * 4.2,
                        "66594f",
                    )
                box(q + n * 0.13 + UP * 3.99, u * width, -n * 0.18, UP * 0.09, "595454")
            if "rail" in a:
                # Bronze pedestrian rail stops before the gated stair at 127.
                left, right, offset = a["rail"]
                foot = q + n * offset
                for j in range(5):
                    post = foot + u * (left + (right - left) * j / 4)
                    box(
                        post - UP * 0.14,
                        u * 0.065,
                        -n * 0.065,
                        UP * 1.27,
                        "66594f",
                        True,
                    )
                for height in (0.53, 1.08):
                    box(
                        foot + u * left + UP * height,
                        u * (right - left),
                        -n * 0.05,
                        UP * 0.045,
                        "66594f",
                        True,
                    )
            if "recess" in a:
                # Photo 66 and two measured changes of plane inside the hotel portal.
                opening, upper = a["recess"]
                silver = next(
                    i for i, unit in enumerate(UNITS) if unit["style"] == "silver"
                )
                for bottom, top, inset in ((-0.28, 4.0, 0.0), (4.0, 10.0, upper)):
                    side = q + UP * bottom + n * inset
                    run = n * (opening - inset)
                    face(silver, side + u * 0.015, run, UP * (top - bottom))
                    face(
                        silver,
                        side + run + u * (width - 0.015),
                        -run,
                        UP * (top - bottom),
                    )
                face(silver, side, u * width, UP * 6)
                face(silver, q + n * 0.39 + UP * 4, u * width, n * (upper - 0.39))
            if (a["en"] or "recess" in a) and k != "poster":
                # Lift the painted fascia independently of the window.
                depth = a.get("fascia_depth", 0.17)
                r = q + n * depth + UP * 2.92
                box(r, u * width, -n * (depth + 0.03), UP * 1.05, "463e37")
                face(tile, r + n * 0.008, u * width, UP * 1.05, (0, 0.75, 1, 1))
            if k in ("cafe", "mart", "lobby", "books", "nest", "tonic"):
                for x in [0.34, 0.67]:
                    box(
                        q + u * (width * x - 0.024) + n * 0.07,
                        u * 0.048,
                        -n * 0.08,
                        UP * 2.92,
                        "695c48",
                    )
            if "shade" in a:
                depth = 0.45 if a.get("stripe") else 0.86
                edge = q + n * depth + UP * 2.55
                face(47, edge, u * width, -n * depth + UP * 0.39, color=a["shade"])
                face(47, edge, -n * depth + UP * 0.39, u * width, color="595454")
                box(
                    edge - UP * 0.16, u * width, -n * 0.045, UP * 0.16, a["shade"], True
                )
                if a.get("stripe"):
                    for j in range(8):
                        face(
                            47,
                            edge + u * (width * j / 8) + UP * 0.009,
                            u * (width / 16),
                            -n * depth + UP * 0.39,
                            color="eee6cb",
                        )
            for j in range(a.get("ac", 0)):
                r = (
                    q
                    + UP * 4.19
                    + u * (width * 0.5 + (j - a["ac"] / 2) * 1.14)
                    + n * 0.48
                )
                box(r, u * 1.02, -n * 0.58, UP * 0.73, "b4b3ac")
                face(FAN, r + n * 0.009, u * 1.02, UP * 0.73)
            if a.get("boxes"):
                for j in range(2):
                    r = q + n * 0.42 + u * (0.13 + 0.59 * j)
                    box(r, u * 0.57, -n * 0.38, UP * 0.38, "ad8054")
                    face(FAN + 2, r + n * 0.007, u * 0.57, UP * 0.38)
            if a.get("blade"):
                w, h, _ = a["blade"]
                z = 6.15 if w > 1 else 4.97
                root = q + u * (width * 0.79) + UP * z
                for height in (0.1, h - 0.14):
                    box(
                        root - u * 0.05 + n * (w + 0.34) + UP * height,
                        u * 0.1,
                        -n * (w + 0.53),
                        UP * 0.07,
                        "343638",
                        True,
                    )
                r = root - u * 0.099 + n * (w + 0.34)
                box(r, u * 0.198, -n * w, UP * h, "51443c", True)
                idx = len(UNITS) + BLADES.index(a)
                # Independent front and back UVs keep both reading directions.
                face(idx, r - u * 0.01, -n * w, UP * h)
                face(idx, r + u * 0.208 - n * w, n * w, UP * h)
            print("BAY", a["id"], round(width, 2), 2 * (len(faces) - start))
    mat, shader = make_material(
        "HK_HorizSigns_BonhamWingLok",
        out / "bonham_winglok_albedo.png",
        out / "bonham_winglok_emit.png",
        rough=0.46,
        metal=0.04,
    )
    mesh = bpy.data.meshes.new("BonhamWingLok")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(mat)
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, coord in zip(uv.data, uvs):
        loop.uv = coord
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj, shader
