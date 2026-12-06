"""Directional tcod visibility; array axes follow WorldGrid.layer()."""

import numpy as np
from numpy.typing import NDArray
from tcod import libtcodpy, map

from ..world.grid import WorldGrid
from ..world.materials import Material
from .units import Stance, Unit

PERIPHERAL = 1
FOCUSED = 2


def vision(grid: WorldGrid, unit: Unit) -> NDArray[np.uint8]:
    z = unit.cell[2]
    tiles = grid.layer(z)
    clear = tiles == Material.AIR
    ox, oy = unit.center
    radius = 9 if unit.stance == Stance.CROUCH else 11
    visible = np.zeros(tiles.shape, dtype=bool)
    eyes = {(y, x) for x, y, _ in unit.volume.cells()}
    for eye in sorted(eyes):
        visible |= map.compute_fov(clear, eye, radius=radius, light_walls=True, algorithm=libtcodpy.FOV_SYMMETRIC_SHADOWCAST)
    y, x = np.indices(tiles.shape)
    dx, dy = x + 0.5 - ox, y + 0.5 - oy
    distance = np.hypot(dx, dy)
    dot = dx * unit.facing[0] + dy * unit.facing[1]
    output = np.zeros(tiles.shape, dtype=np.uint8)
    output[visible & (distance <= 6) & (dot >= distance * np.cos(np.deg2rad(78)))] = PERIPHERAL
    output[visible & (distance <= radius) & (dot >= distance * np.cos(np.deg2rad(29)))] = FOCUSED
    for y, x in eyes:
        output[y, x] = FOCUSED
    return output


def seen(unit: Unit, mask: NDArray[np.uint8]) -> bool:
    return any(mask[y, x] for x, y, _ in unit.volume.cells())
