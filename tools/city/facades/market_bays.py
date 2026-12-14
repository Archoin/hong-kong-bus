"""West Harbour Market. Metres in the two surveyed principal axes, looking in.
The same opening schedule drives the PBR atlas and the Blender joinery.
"""
from typing import NamedTuple


class Bay(NamedTuple):
    x: float
    bottom: float
    spring: float
    radius: float
    rise: float
    depth: float  # glazing plane measured from survey origin
    kind: str = 'sash'


def openings(side):
    if side in ('N', 'S'):
        south = side == 'S'
        shift = 0 if south else -.09
        for u in (-10.27, -6.64, 6.61, 10.28):
            x = u + shift
            yield Bay(x, .51 if south else 2.36, 3.54, 1.21, .55,
                      (23.94 if x < 0 else 23.8) if south else 24.18, 'door' if south else 'sash')
            yield Bay(x, 6.06, 7.72, 1.21, .53, 24.26 if south else 24.18)
            yield Bay(x, 10.02, 11.27, 1.21, .95, 24.30 if south else 24.18)
        for s in (-1, 1):
            for i in range(4):
                yield Bay(s*(5.57+1.88*i)+shift, 14.22, 16, .69, .43, 23.84 if south else 24.16)
        for i in (-1, 0, 1):
            yield Bay(i*2.39+shift, 8.42, 11.47, .69, .66, 23.30 if south else 23.44, 'lancet')
        yield Bay(shift, .59, 2.94, 3.66, 2.64, 20.79 if south else 20.95, 'portal')
    else:
        east = side == 'E'
        for i in range(5):
            x = (-11.92 if east else -11.83) + i*5.95
            yield Bay(x, .62, 4.01, 1.91, 1.86, 10.94 if east else 11.22, 'shop')
            upper = [-11.84,-5.89,.40,6.69,12.53] if east else [-11.58,-6,-.04,5.91,11.87]
            yield Bay(upper[i], 8.55 if east else 8.23, 11.06, 1.92, .62,
                      11.05 if east and not i else 10.72)
        if east:
            for x in (-21.55, -17.53, 17.83, 21.74):
                yield Bay(x, .58, 3.59, 1.05, .5, 12.83, 'door')
