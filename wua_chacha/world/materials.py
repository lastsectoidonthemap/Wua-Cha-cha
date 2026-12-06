"""Material rules shared by generation, simulation, and the slice demos."""

from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType


class Material(IntEnum):
    AIR = 0
    FLOOR = 1
    WALL = 2
    SUPPORT = 3
    COVER = 4
    DOOR = 5


@dataclass(frozen=True, slots=True)
class MaterialSpec:
    hp: int
    structural: bool
    glyph: str
    color: tuple[int, int, int]


MATERIALS = MappingProxyType({
    Material.AIR: MaterialSpec(0, False, " ", (19, 24, 33)),
    Material.FLOOR: MaterialSpec(60, True, ".", (66, 81, 94)),
    Material.WALL: MaterialSpec(100, True, "#", (128, 144, 154)),
    Material.SUPPORT: MaterialSpec(140, True, "H", (213, 154, 76)),
    Material.COVER: MaterialSpec(35, False, "o", (79, 147, 132)),
    Material.DOOR: MaterialSpec(45, False, "+", (183, 114, 76)),
})
