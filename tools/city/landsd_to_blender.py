"""Lossless LandsD accessor reader; positions are Blender x east/y north/z up."""
import json, struct
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def read_mesh(row):
    path = ROOT / row['file']
    g = json.loads(path.read_text())
    buffers = [(path.parent / b['uri']).read_bytes() for b in g['buffers']]
    def accessor(i, size):
        a = g['accessors'][i]; v = g['bufferViews'][a['bufferView']]
        fmt = {5121:'B',5126:'f',5123:'H',5125:'I'}[a['componentType']]
        stride = v.get('byteStride', struct.calcsize(fmt)*size)
        offset = v.get('byteOffset',0)+a.get('byteOffset',0)
        return [struct.unpack_from('<'+fmt*size,buffers[v['buffer']],offset+j*stride) for j in range(a['count'])]
    p = g['meshes'][0]['primitives'][0]
    return accessor(p['attributes']['POSITION'],3), [x[0] for x in accessor(p['indices'],1)]
