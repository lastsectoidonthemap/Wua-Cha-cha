"""Two-phase WEGO with a movement barrier and simultaneous damage resolution."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import Enum

import numpy as np

from ..world.grid import Coord, DamageResult, Occupant, WorldGrid
from . import combat
from .navigation import find_path
from .units import CARDINAL, Action, Heading, Order, Stance, Unit
from .vision import seen, vision

TICK_SECONDS = 0.18
TURN_TICKS = 18


class Phase(Enum):
    PLAN = "plan"
    EXECUTE = "execute"


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    unit: str
    target: str | None = None
    cell: Coord | None = None
    impulse: Heading = (0, 0)
    debris: DamageResult | None = None


class Battle:
    def __init__(self, grid: WorldGrid, units: list[Unit], turn_ticks: int = TURN_TICKS) -> None:
        self.grid = grid
        self.units = {unit.name: unit for unit in units}
        self.turn_ticks = turn_ticks
        self.phase = Phase.PLAN
        self.paused = False
        self.tick = 0
        self.round = 1
        self._hit: dict[str, set[str]] = defaultdict(set)
        self._swing_heading: dict[str, Heading] = {}
        for unit in self.units.values():
            grid.place(unit.name, unit.volume)

    def allies(self, team: int = 0) -> list[Unit]:
        return [unit for unit in self.units.values() if unit.team == team and unit.alive]

    def visibility(self, z: int, team: int = 0):
        mask = np.zeros_like(self.grid.layer(z))
        for unit in self.allies(team):
            if unit.cell[2] == z:
                np.maximum(mask, vision(self.grid, unit), out=mask)
        return mask

    def add(self, name: str, order: Order) -> bool:
        unit = self.units[name]
        if self.phase != Phase.PLAN or not unit.alive or len(unit.plan) >= self.turn_ticks:
            return False
        unit.plan.append(order)
        return True

    def waypoint(self, name: str, destination: Coord, facing: Heading, stance: Stance) -> bool:
        unit = self.units[name]
        if self.phase != Phase.PLAN or not unit.alive:
            return False
        path = find_path(self.grid, unit, self.planned_anchor(unit), destination)
        if not path or len(unit.plan) + len(path) > self.turn_ticks:
            return False
        unit.plan.extend(Order(Action.MOVE, cell, facing, stance) for cell in path)
        return True

    def planned_cells(self, unit: Unit) -> Iterator[Coord]:
        """Predict anchors against current occupancy, before other units act."""
        cell, facing, stamina = unit.cell, unit.facing, unit.stamina
        for order in unit.plan:
            facing = order.facing or facing
            if order.action == Action.MOVE and order.destination is not None:
                cell = order.destination
            elif order.action == Action.DODGE and stamina >= combat.DODGE_COST:
                stamina -= combat.DODGE_COST
                dx, dy = order.direction or facing
                candidate = cell[0] + dx, cell[1] + dy, cell[2]
                if self.grid.can_place(Occupant(candidate, unit.size), ignore=unit.name):
                    cell = candidate
            yield cell

    def planned_anchor(self, unit: Unit) -> Coord:
        cell = unit.cell
        for cell in self.planned_cells(unit):
            pass
        return cell

    def start(self, *, enemy_ai: bool = True) -> None:
        if self.phase != Phase.PLAN:
            return
        if enemy_ai:
            for enemy in self.allies(1):
                self._plan_enemy(enemy)
        self.phase = Phase.EXECUTE
        self.paused = False
        self.tick = 0

    def _plan_enemy(self, enemy: Unit) -> None:
        enemy.plan.clear()
        mask = vision(self.grid, enemy)
        candidates = [unit for unit in self.allies() if unit.cell[2] == enemy.cell[2] and seen(unit, mask)]
        if not candidates:
            enemy.plan.append(Order(facing=CARDINAL[(CARDINAL.index(enemy.facing) + 1) % 4]))
            return
        ex, ey = enemy.center
        target = min(candidates, key=lambda unit: abs(ex - unit.center[0]) + abs(ey - unit.center[1]))
        tx, ty = target.center
        heading = combat.direction(tx - ex, ty - ey)
        if not combat.in_arc(self.grid, enemy, target, heading):
            options = []
            x, y, z = target.cell
            width, depth, _ = target.size
            enemy_width, enemy_depth, _ = enemy.size
            for gx in range(x - enemy_width, x + width + 1):
                for gy in range(y - enemy_depth, y + depth + 1):
                    anchor = gx, gy, z
                    if not self.grid.can_place(Occupant(anchor, enemy.size), ignore=enemy.name):
                        continue
                    candidate = replace(enemy, cell=anchor)
                    cx, cy = candidate.center
                    if not combat.in_arc(self.grid, candidate, target, combat.direction(tx - cx, ty - cy)):
                        continue
                    path = find_path(self.grid, enemy, enemy.cell, anchor)
                    if path:
                        options.append(path)
            if options:
                path = min(options, key=len)
                path = path[:self.turn_ticks - 1]
                for cell in path:
                    enemy.plan.append(Order(Action.MOVE, cell, heading))
                if path:
                    gx, gy, _ = path[-1]
                    heading = combat.direction(tx - gx - enemy.size[0] / 2, ty - gy - enemy.size[1] / 2)
        for index in range(self.turn_ticks - len(enemy.plan)):
            action = Action.MELEE if index % combat.SWING_TICKS == 0 else Action.WAIT
            enemy.plan.append(Order(action, facing=heading))

    def _move_batch(self, candidates: dict[str, Coord]) -> None:
        legal = {
            name: cell for name, cell in candidates.items()
            if self.grid.can_place(Occupant(cell, self.units[name].size), ignore=name)
        }
        reservations = Counter(
            cell for name, anchor in legal.items() for cell in Occupant(anchor, self.units[name].size).cells()
        )
        for name, anchor in legal.items():
            unit = self.units[name]
            if all(reservations[cell] == 1 for cell in Occupant(anchor, unit.size).cells()):
                self.grid.move(name, anchor)
                unit.cell = anchor
                if not unit.dodge:
                    unit.pose = "step"

    def step(self) -> list[Event]:
        if self.phase != Phase.EXECUTE or self.paused:
            return []
        events: list[Event] = []
        movements: dict[str, Coord] = {}
        shots: list[Unit] = []
        living = [unit for unit in self.units.values() if unit.alive]
        for unit in living:
            busy = combat.swing_frame(unit.swing) is not None
            unit.pose = "idle"
            if self.tick >= len(unit.plan):
                continue
            order = unit.plan[self.tick]
            if not busy and order.facing is not None:
                unit.facing = order.facing
            if order.stance is not None:
                unit.stance = order.stance
            x, y, z = unit.cell
            if order.action == Action.DODGE and unit.stamina >= combat.DODGE_COST:
                unit.stamina -= combat.DODGE_COST
                unit.dodge = combat.DODGE_TICKS
                unit.swing = -1
                dx, dy = order.direction or unit.facing
                movements[unit.name] = x + dx, y + dy, z
                events.append(Event("dodge", unit.name))
            elif not busy and order.action == Action.MOVE and order.destination is not None:
                dx, dy, nz = order.destination
                if z == nz and abs(x - dx) + abs(y - dy) == 1:
                    movements[unit.name] = order.destination
            elif not busy and order.action == Action.PARRY:
                unit.guard = combat.PARRY_TICKS
            elif not busy and order.action == Action.MELEE:
                unit.swing = 0
                self._swing_heading[unit.name] = unit.facing
                self._hit[unit.name].clear()
                events.append(Event("windup", unit.name))
            elif not busy and order.action == Action.SHOOT:
                shots.append(unit)
        self._move_batch(movements)

        damage: dict[str, int] = defaultdict(int)
        voxel_damage: dict[Coord, int] = defaultdict(int)
        momentum: dict[str, Heading] = {}
        canceled: set[str] = set()
        for attacker in living:
            frame = combat.swing_frame(attacker.swing)
            if frame is not None:
                attacker.pose = frame.value
            if frame != combat.Frame.ACTIVE:
                continue
            facing = self._swing_heading[attacker.name]
            for target in living:
                if (target.team == attacker.team or target.name in self._hit[attacker.name]
                        or not combat.in_arc(self.grid, attacker, target, facing)):
                    continue
                if target.dodge:
                    events.append(Event("evade", attacker.name, target.name))
                    continue
                self._hit[attacker.name].add(target.name)
                if target.guard and combat.faces(target, attacker):
                    canceled.add(attacker.name)
                    events.append(Event("parry", target.name, attacker.name))
                else:
                    damage[target.name] += 38 if attacker.stance == Stance.READY else 30
                    px, py = momentum.get(target.name, (0, 0))
                    strength = max(attacker.size[:2])
                    momentum[target.name] = px + facing[0] * strength, py + facing[1] * strength
                    events.append(Event("hit", attacker.name, target.name, target.cell, facing))
        for shooter in shots:
            shooter.pose = "shoot"
            hit = combat.shot(self.grid, shooter)
            if hit is None:
                continue
            cell, name = hit
            events.append(Event("shot", shooter.name, name, cell))
            if name is None:
                voxel_damage[cell] += 50
            elif not self.units[name].dodge:
                damage[name] += 24
        for cell, amount in sorted(voxel_damage.items()):
            result = self.grid.damage_voxel(cell, amount)
            if result.destroyed:
                events.append(Event("debris", "", cell=cell, debris=result))
        for unit in living:
            unit.hp -= damage[unit.name]
            if not self.grid.has_footing(unit.volume):
                unit.hp = 0
            if not unit.alive:
                self.grid.remove(unit.name)
                events.append(Event("death", unit.name, cell=unit.cell, impulse=momentum.get(unit.name, (0, 0))))
        recoil = {}
        for name, (px, py) in momentum.items():
            unit = self.units[name]
            if unit.alive and (px or py):
                dx, dy = combat.direction(px, py)
                x, y, z = unit.cell
                recoil[name] = x + dx, y + dy, z
        self._move_batch(recoil)
        for unit in living:
            if unit.dodge:
                unit.pose = "dodge"
            elif unit.guard:
                unit.pose = "parry"
            unit.guard = max(0, unit.guard - 1)
            unit.dodge = max(0, unit.dodge - 1)
            if unit.name in canceled:
                unit.swing = -1
            elif unit.swing >= 0:
                unit.swing += 1
                if unit.swing >= combat.SWING_TICKS:
                    unit.swing = -1
        self.tick += 1
        if self.tick >= self.turn_ticks:
            self.phase = Phase.PLAN
            self.round += 1
            for unit in living:
                unit.plan.clear()
                unit.stamina = min(6, unit.stamina + 2)
                unit.swing = -1
                unit.guard = unit.dodge = 0
                unit.pose = "idle"
        return events
