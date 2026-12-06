"""tcod graph of legal footprint anchors on one storey."""

import numpy as np
import tcod.path

from ..world.grid import Coord, Occupant, WorldGrid
from .units import Unit


def find_path(grid: WorldGrid, unit: Unit, start: Coord, goal: Coord) -> list[Coord]:
    """Return cardinal steps, excluding start; an unreachable goal returns []."""
    if start == goal or goal[2] != start[2] or not grid.in_bounds(goal):
        return []
    width, depth, _ = grid.size
    z = start[2]
    cost = np.array([
        [grid.can_place(Occupant((x, y, z), unit.size), ignore=unit.name) for x in range(width)]
        for y in range(depth)
    ], dtype=np.int8)
    gx, gy, _ = goal
    if not cost[gy, gx]:
        return []
    graph = tcod.path.SimpleGraph(cost=cost, cardinal=1, diagonal=0)
    path = tcod.path.Pathfinder(graph)
    path.add_root((start[1], start[0]))
    positions = path.path_to((gy, gx))
    if len(positions) < 2:
        return []
    return [(int(x), int(y), z) for y, x in positions[1:]]
