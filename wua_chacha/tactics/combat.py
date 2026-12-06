"""Frame windows, directional melee, and grid projectiles."""

from enum import Enum
from math import hypot

from tcod import los

from ..world.grid import Coord, WorldGrid
from ..world.materials import Material
from .units import Heading, Unit

WINDUP = 2
ACTIVE = 2
RECOVERY = 3
SWING_TICKS = WINDUP + ACTIVE + RECOVERY
DODGE_COST = 3
DODGE_TICKS = 2
PARRY_TICKS = 2


class Frame(Enum):
    WINDUP = "windup"
    ACTIVE = "active"
    RECOVERY = "recovery"


def swing_frame(age: int) -> Frame | None:
    if 0 <= age < WINDUP:
        return Frame.WINDUP
    if WINDUP <= age < WINDUP + ACTIVE:
        return Frame.ACTIVE
    if WINDUP + ACTIVE <= age < SWING_TICKS:
        return Frame.RECOVERY
    return None


def direction(dx: float, dy: float) -> Heading:
    if abs(dx) >= abs(dy):
        return (1 if dx >= 0 else -1), 0
    return 0, (1 if dy >= 0 else -1)


def faces(unit: Unit, other: Unit) -> bool:
    ax, ay = unit.center
    bx, by = other.center
    return (bx - ax) * unit.facing[0] + (by - ay) * unit.facing[1] > 0


def in_arc(grid: WorldGrid, attacker: Unit, target: Unit, facing: Heading | None = None) -> bool:
    """Check the forward arc for a clear melee contact between any two body tiles."""
    fx, fy = facing or attacker.facing
    for ax, ay, az in attacker.volume.cells():
        for bx, by, bz in target.volume.cells():
            dx, dy = bx - ax, by - ay
            distance = hypot(dx, dy)
            if az != bz or not 0 < distance <= 1.5 or dx * fx + dy * fy < 0.64 * distance:
                continue
            if dx and dy and (
                grid.material_at((bx, ay, az)) != Material.AIR
                or grid.material_at((ax, by, az)) != Material.AIR
            ):
                continue
            return True
    return False


def shot(grid: WorldGrid, unit: Unit, max_range: int = 9) -> tuple[Coord, str | None] | None:
    """First solid voxel or other occupant on the current facing ray."""
    fx, fy = unit.facing
    x, y = map(int, unit.center)
    z = unit.cell[2]
    for cx, cy in los.bresenham((x, y), (x + fx * max_range, y + fy * max_range))[1:]:
        cell = int(cx), int(cy), z
        if not grid.in_bounds(cell):
            break
        if grid.material_at(cell) != Material.AIR:
            return cell, None
        owner = grid.occupant_at(cell)
        if owner is not None and owner != unit.name:
            return cell, owner
    return None
