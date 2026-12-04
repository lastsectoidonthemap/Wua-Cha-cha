"""Seeded BSP chunks, prefab rooms, and cellular caverns on stacked floors."""

import numpy as np
from numpy.typing import NDArray
import tcod.bsp
import tcod.path
import tcod.random

from .grid import WorldGrid
from .materials import Material

Point = tuple[int, int]
_PREFABS = (
    ((-2, -2, Material.COVER), (2, 2, Material.COVER)),
    ((2, -2, Material.SUPPORT), (-2, 2, Material.SUPPORT)),
)


def _cavern(width: int, depth: int, rng: np.random.Generator) -> NDArray[np.bool_]:
    """Smooth a random wall mask, keeping only air reachable from its center."""
    walls = rng.random((depth, width)) < 0.43
    for _ in range(4):
        padded = np.pad(walls, 1, constant_values=True)
        neighbors = sum(
            padded[dy:dy + depth, dx:dx + width].astype(np.uint8)
            for dy in range(3) for dx in range(3) if (dx, dy) != (1, 1)
        )
        walls = neighbors >= 5
    y, x = depth // 2, width // 2
    walls[y - 1:y + 2, x - 1:x + 2] = False
    graph = tcod.path.SimpleGraph(cost=(~walls).astype(np.int8), cardinal=1, diagonal=0)
    pathfinder = tcod.path.Pathfinder(graph)
    pathfinder.add_root((y, x))
    pathfinder.resolve()
    return pathfinder.distance < np.iinfo(pathfinder.distance.dtype).max


def _carve_corridor(mask: NDArray[np.bool_], start: Point, end: Point, horizontal: bool) -> None:
    x1, y1 = start
    x2, y2 = end
    row, col = (y1, x2) if horizontal else (y2, x1)
    mask[row, min(x1, x2):max(x1, x2) + 1] = True
    mask[min(y1, y2):max(y1, y2) + 1, col] = True


def _layout(
    width: int, depth: int, rng: np.random.Generator, bsp_rng: tcod.random.Random
) -> NDArray[np.uint8]:
    root = tcod.bsp.BSP(1, 1, width - 2, depth - 2)
    root.split_recursive(3, 9, 9, 1.5, 1.5, bsp_rng)
    rooms = np.zeros((depth, width), dtype=bool)
    corridors = np.zeros_like(rooms)
    anchors: dict[tcod.bsp.BSP, Point] = {}
    props: list[tuple[int, int, Material]] = []
    chunk = 0
    for node in root.post_order():
        if node.children:
            left, right = node.children
            _carve_corridor(corridors, anchors[left], anchors[right], bool(rng.integers(2)))
            anchors[node] = anchors[left]
            continue
        left = node.x + int(rng.integers(1, 3))
        right = node.x + node.width - int(rng.integers(1, 3))
        top = node.y + int(rng.integers(1, 3))
        bottom = node.y + node.height - int(rng.integers(1, 3))
        x, y = (left + right) // 2, (top + bottom) // 2
        anchors[node] = x, y
        kind = chunk % 4
        if kind == 0:
            rooms[top:bottom, left:right] = _cavern(right - left, bottom - top, rng)
        else:
            rooms[top:bottom, left:right] = True
            if kind <= len(_PREFABS):
                props.extend((x + dx, y + dy, material) for dx, dy, material in _PREFABS[kind - 1])
        chunk += 1

    open_tiles = rooms | corridors
    tiles = np.where(open_tiles, Material.AIR, Material.WALL).astype(np.uint8)
    for y, x in np.argwhere(corridors & ~rooms):
        west, east = open_tiles[y, x - 1], open_tiles[y, x + 1]
        north, south = open_tiles[y - 1, x], open_tiles[y + 1, x]
        horizontal_portal = west and east and not (north or south) and (rooms[y, x - 1] or rooms[y, x + 1])
        vertical_portal = north and south and not (west or east) and (rooms[y - 1, x] or rooms[y + 1, x])
        if horizontal_portal or vertical_portal:
            tiles[y, x] = Material.DOOR
    for x, y, material in props:
        if not corridors[y, x]:
            tiles[y, x] = material
    return tiles


def generate_world(width: int = 40, depth: int = 26, storeys: int = 2, seed: int = 7) -> WorldGrid:
    """Generate an independently partitioned layout per storey in one voxel grid."""
    if min(width, depth) < 20 or storeys < 1 or seed < 0:
        raise ValueError("Generation needs width/depth >= 20, storeys >= 1, and seed >= 0")
    rng = np.random.default_rng(seed)
    bsp_rng = tcod.random.Random(seed=seed)
    grid = WorldGrid(width, depth, storeys * 2)
    for storey in range(storeys):
        slab = 2 * storey
        tiles = _layout(width, depth, rng, bsp_rng)
        for y in range(depth):
            for x in range(width):
                grid.set_voxel((x, y, slab), Material.FLOOR)
                material = Material(tiles[y, x])
                if material != Material.AIR:
                    grid.set_voxel((x, y, slab + 1), material)
    return grid
