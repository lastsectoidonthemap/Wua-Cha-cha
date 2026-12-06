"""Headless slice output and a small reproducible collapse scenario."""

from .world.grid import Coord, WorldGrid
from .world.materials import MATERIALS, Material


def ascii_slice(grid: WorldGrid, z: int) -> str:
    rows = grid.layer(z)
    below = grid.layer(z - 1) if z else None
    return "\n".join(
        "".join(
            "." if value == Material.AIR and below is not None and below[y, x] == Material.FLOOR
            else MATERIALS[Material(value)].glyph
            for x, value in enumerate(row)
        )
        for y, row in enumerate(rows)
    )


def collapse_scenario() -> tuple[WorldGrid, Coord]:
    grid = WorldGrid(6, 5, 4)
    anchor = (2, 2, 0)
    grid.set_voxel(anchor, Material.SUPPORT)
    grid.set_voxel((2, 2, 1), Material.SUPPORT)
    for y in range(1, 4):
        for x in range(1, 5):
            grid.set_voxel((x, y, 2), Material.FLOOR)
    grid.set_voxel((3, 2, 3), Material.COVER)
    return grid, anchor


def print_collapse_demo() -> None:
    grid, anchor = collapse_scenario()
    for z in (0, 2, 3):
        print(f"Before damage: z={z}\n{ascii_slice(grid, z)}")
    result = grid.damage_voxel(anchor, grid.hp_at(anchor))
    print(f"Destroyed support at {anchor}: {len(result.collapsed)} unsupported voxels became debris.")
    print(f"After damage: z=2\n{ascii_slice(grid, 2)}")
