"""Unit state and commands for a single WEGO timeline."""

from dataclasses import dataclass, field
from enum import Enum

from ..world.grid import Coord, Occupant, Size

Heading = tuple[int, int]
CARDINAL: tuple[Heading, ...] = ((1, 0), (0, 1), (-1, 0), (0, -1))


class Stance(Enum):
    READY = "ready"
    CROUCH = "crouch"


class Action(Enum):
    WAIT = "wait"
    MOVE = "move"
    MELEE = "melee"
    PARRY = "parry"
    DODGE = "dodge"
    SHOOT = "shoot"


@dataclass(frozen=True, slots=True)
class Order:
    action: Action = Action.WAIT
    destination: Coord | None = None
    facing: Heading | None = None
    stance: Stance | None = None
    direction: Heading | None = None


@dataclass(slots=True)
class Unit:
    name: str
    team: int
    cell: Coord
    size: Size = (1, 1, 1)
    facing: Heading = (1, 0)
    hp: int = 60
    stamina: int = 6
    stance: Stance = Stance.READY
    plan: list[Order] = field(default_factory=list)
    swing: int = -1
    guard: int = 0
    dodge: int = 0
    pose: str = "idle"

    @property
    def alive(self) -> bool:
        return self.hp > 0

    @property
    def center(self) -> tuple[float, float]:
        return self.cell[0] + self.size[0] / 2, self.cell[1] + self.size[1] / 2

    @property
    def volume(self) -> Occupant:
        return Occupant(self.cell, self.size)
