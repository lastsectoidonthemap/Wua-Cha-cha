"""Place a small squad and a full-footprint hostile on the generated storey."""

from ..world.grid import Occupant, WorldGrid
from .units import Unit
from .wego import Battle


def skirmish(grid: WorldGrid, z: int) -> Battle:
    width, depth, _ = grid.size
    options = sorted(
        ((x, y) for y in range(depth) for x in range(width)),
        key=lambda xy: (abs(xy[0] - width / 2) + abs(xy[1] - depth / 2), xy),
    )
    for x, y in options:
        cells = ((x, y, z), (x, y + 2, z), (x + 2, y - 1, z))
        squad = [
            Unit("Vanguard", 0, cells[0], hp=100),
            Unit("Scout", 0, cells[1], hp=76),
            Unit("Bulwark", 1, cells[2], (2, 2, 1), (-1, 0), hp=84),
        ]
        if (all(grid.can_place(unit.volume) for unit in squad)
                and all(grid.can_place(Occupant((x + 1, row, z))) for row in (y - 1, y, y + 1, y + 2))):
            return Battle(grid, squad)

    for x, y in options:
        mech = Occupant((x, y, z), (2, 2, 1))
        if grid.can_place(mech):
            for ax, ay in options:
                soldier = Occupant((ax, ay, z))
                if (ax, ay, z) not in mech.cells() and grid.can_place(soldier):
                    return Battle(grid, [
                        Unit("Vanguard", 0, soldier.origin, hp=100),
                        Unit("Bulwark", 1, mech.origin, mech.size, (-1, 0), hp=84),
                    ])
    return Battle(grid, [])
