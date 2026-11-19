#!/usr/bin/env python3
"""Keep automatic LOD simplification disabled for surveyed geometry."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
for glb in (ROOT/'assets/city/blocks').glob('block_*.glb'):
    path=Path(str(glb)+'.import')
    text=path.read_text() if path.exists() else '[remap]\nimporter="scene"\n\n[params]\nmeshes/generate_lods=false\n'
    text=text.replace('meshes/generate_lods=true','meshes/generate_lods=false')
    if 'meshes/generate_lods=' not in text:text=text.replace('[params]','[params]\nmeshes/generate_lods=false')
    if not path.exists() or path.read_text()!=text:path.write_text(text)
