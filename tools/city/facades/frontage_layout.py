"""Shared atlas layout for the PIL painter and Blender importer."""

import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "source/city/bonham_winglok.json"
WALLS = json.loads(SOURCE.read_text())
UNITS = [u for wall in WALLS for u in wall["units"]]
BLADES = [u for u in UNITS if "blade" in u]
FAN = len(UNITS) + len(BLADES)
# Reserve tile 47 for a 4x4 palette. Constant-colour faces sample within a chip.
PALETTE = sorted(
    {
        "66594f",
        "463e37",
        "695c48",
        "595454",
        "eee6cb",
        "b4b3ac",
        "ad8054",
        "343638",
        "51443c",
    }
    | {u["shade"] for u in UNITS if "shade" in u}
)
assert len(PALETTE) <= 16 and FAN + 2 < 47
