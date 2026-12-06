"""ModernGL tactical session: plan editing, fixed ticks, overlays and cameras."""

from dataclasses import replace
from math import atan2, cos, pi, sin

import numpy as np
import pygame

from ..animation.ragdoll import Physics
from ..animation.skeleton import pose
from ..tactics.combat import SWING_TICKS, direction
from ..tactics.scenario import skirmish
from ..tactics.units import CARDINAL, Action, Order, Stance, Unit
from ..tactics.vision import FOCUSED, seen
from ..tactics.wego import Battle, Event, Phase, TICK_SECONDS
from ..world.grid import WorldGrid
from ..world.materials import Material
from .camera import Camera, Pilot, View, build_camera, pick_floor
from .overlay import Geometry, HUD_HEIGHT, Overlay
from .scene import Scene

CYAN = (0.22, 0.9, 0.96, 1)
AMBER = (1, 0.73, 0.28, 1)
RED = (1, 0.31, 0.24, 1)
_VIEWS = dict(zip((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4), View))
_ORDERS = {pygame.K_m: Action.MELEE, pygame.K_p: Action.PARRY, pygame.K_r: Action.SHOOT, pygame.K_PERIOD: Action.WAIT}
_DODGES = dict(zip((pygame.K_l, pygame.K_k, pygame.K_j, pygame.K_i), CARDINAL))
_LABELS = {Action.MOVE: "W", Action.DODGE: "D", Action.MELEE: "M", Action.PARRY: "P", Action.SHOOT: "R", Action.WAIT: "·"}


def _draft(unit: Unit):
    facing = next((order.facing for order in reversed(unit.plan) if order.facing is not None), unit.facing)
    stance = next((order.stance for order in reversed(unit.plan) if order.stance is not None), unit.stance)
    return facing, stance


def _edit_last(battle: Battle, unit: Unit, **changes) -> None:
    if unit.plan:
        index = max((i for i, order in enumerate(unit.plan) if order != Order()), default=0)
        unit.plan[index] = replace(unit.plan[index], **changes)
    else:
        battle.add(unit.name, Order(**changes))


def _action(battle: Battle, unit: Unit, action: Action, dodge=None) -> bool:
    duration = SWING_TICKS if action == Action.MELEE else 1
    if len(unit.plan) + duration > battle.turn_ticks:
        return False
    facing, stance = _draft(unit)
    battle.add(unit.name, Order(action, facing=facing, stance=stance, direction=dodge))
    for _ in range(duration - 1):
        battle.add(unit.name, Order())
    return True


def _draw_plan(geo: Geometry, battle: Battle, unit: Unit, active: bool) -> None:
    current = unit.center
    z = unit.cell[2] + 0.045
    color = AMBER if active else CYAN
    for order, (px, py, _) in zip(unit.plan, battle.planned_cells(unit)):
        dest = px + unit.size[0] / 2, py + unit.size[1] / 2
        if order.action == Action.MOVE and order.destination is not None:
            geo.line(current, dest, z, 0.055, color)
            current = dest
            geo.disc((*current, z), 0.10, color)
        elif order.action == Action.DODGE:
            dodge = (0.73, 0.60, 1, 1)
            if dest == current:
                geo.disc((*current, z + 0.004), 0.16, dodge, segments=6)
            else:
                geo.line(current, dest, z, 0.09, dodge)
            current = dest
        elif order.action not in (Action.WAIT, Action.MOVE):
            ink = {Action.MELEE: RED, Action.PARRY: CYAN, Action.SHOOT: AMBER}[order.action]
            geo.disc((*current, z + 0.002), 0.23, ink, segments=6)
        if order.facing is not None and (order.action == Action.WAIT or current != unit.center):
            dx, dy = order.facing
            geo.line(current, (current[0] + dx * 0.3, current[1] + dy * 0.3), z + 0.001, 0.027, color)


def _figure(geo: Geometry, camera: Camera, unit: Unit, selected: bool, blend: float) -> None:
    x, y = unit.center
    z = unit.cell[2]
    ink = CYAN if unit.team == 0 else RED
    scale = 1.6 if unit.size[0] > 1 else 1.0
    right = camera.right if np.dot(camera.right[:2], unit.facing) >= 0 else -camera.right
    feet = np.array((x, y, z + 0.05))
    # Tactical views need the same sprite turned toward the overhead camera.
    camera_flat = abs(camera.up[2]) < 0.25
    if camera_flat:
        feet -= camera.up * (0.40 * scale)
    rig = pose(unit.pose, blend, crouched=unit.stance == Stance.CROUCH)
    for index, limb in enumerate(rig):
        a = feet + scale * (right * limb.start[0] + camera.up * limb.start[1])
        b = feet + scale * (right * limb.end[0] + camera.up * limb.end[1])
        delta = b - a
        side = -right * np.dot(delta, camera.up) + camera.up * np.dot(delta, right)
        side = side / np.linalg.norm(side) if np.linalg.norm(side) else right
        shade = ink if index != 1 else (0.91, 0.98, 1, 1)
        geo.capsule(a, b, side, limb.radius * scale, shade)
        geo.disc(b, limb.radius * scale, shade, right, camera.up, segments=8)
    if selected:
        geo.disc(tuple(feet + camera.up * 0.93), 0.09, AMBER, right, camera.up, segments=4)


def _pick_ally(camera: Camera, allies: list[Unit], pixel: tuple[int, int], viewport: tuple[int, int]) -> Unit | None:
    x, y = pixel
    width, height = viewport
    if not (0 <= x < width and 0 <= y < height):
        return None
    point = np.array((2 * (x + 0.5) / width - 1, 1 - 2 * (y + 0.5) / height))
    picked, nearest = None, np.inf
    for ally in allies:
        geo = Geometry()
        _figure(geo, camera, ally, False, 1.0)
        vertices = np.asarray(geo.vertices)[:, :3]
        clip = np.column_stack((vertices, np.ones(len(vertices)))) @ camera.transform.T
        a, b, c = (clip[:, :3] / clip[:, 3:]).reshape(-1, 3, 3).transpose(1, 0, 2)
        ab, ac = (b - a)[:, :2], (c - a)[:, :2]
        ap = point - a[:, :2]
        det = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        valid = np.abs(det) > 1e-12
        denominator = np.where(valid, det, 1)
        u = (ap[:, 0] * ac[:, 1] - ap[:, 1] * ac[:, 0]) / denominator
        v = (ab[:, 0] * ap[:, 1] - ab[:, 1] * ap[:, 0]) / denominator
        hits = valid & (u >= 0) & (v >= 0) & (u + v <= 1)
        depths = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        depth = np.min(depths[hits], initial=np.inf)
        if depth < nearest:
            picked, nearest = ally, depth
    return picked


def _geometry(
    battle: Battle, physics: Physics, camera: Camera, mode: View, active: Unit | None,
    events: list[Event], alpha: float,
) -> Geometry:
    geo = Geometry()
    z = physics.z
    mask = battle.visibility(z)
    tactical = mode in (View.TOP_DOWN, View.ISOMETRIC)
    if tactical:
        layer = battle.grid.layer(z)
        footing = battle.grid.layer(z - 1)
        for y, x in np.argwhere((mask > 0) & (layer == Material.AIR) & (footing != Material.AIR)):
            color = (0.07, 0.72, 0.62, 0.46) if mask[y, x] == FOCUSED else (0.18, 0.54, 0.63, 0.27)
            geo.tile(x, y, z + 0.014, color)
        if battle.phase == Phase.PLAN:
            for unit in battle.allies():
                _draw_plan(geo, battle, unit, unit == active)

    for unit in battle.units.values():
        if unit.cell[2] != z or (unit.team != 0 and not seen(unit, mask)):
            continue
        x, y = unit.center
        if not unit.alive:
            for limb in physics.limbs(unit.name):
                color = (0.66, 0.27, 0.30, 1) if unit.team else (0.22, 0.63, 0.77, 1)
                geo.line(limb.start, limb.end, z + 0.10, limb.radius, color)
                geo.disc((*limb.end, z + 0.10), limb.radius, color)
            continue
        if tactical:
            marker = (1, 0.25, 0.11, 0.5) if unit.team else (0.2, 0.75, 1, 0.50)
            for cx, cy, _ in unit.volume.cells():
                geo.tile(cx, cy, z + 0.027, marker, inset=0.10)
            dx, dy = unit.facing
            geo.line((x, y), (x + dx * 0.66, y + dy * 0.66), z + 0.036, 0.05, marker[:3] + (1,))
        if unit.pose in ("windup", "active"):
            dx, dy = unit.facing
            yaw = atan2(dy, dx)
            radius = (1.85 if unit.size[0] > 1 else 1.25)
            color = (1, 0.37, 0.13, 0.92) if unit.pose == "active" else (1, 0.73, 0.28, 0.72)
            points = [(x + radius * cos(yaw + a), y + radius * sin(yaw + a)) for a in np.linspace(-0.87, 0.87, 13)]
            for a, b in zip(points, points[1:]):
                geo.line(a, b, z + 0.066, 0.043, color)
        if not (unit == active and mode == View.FIRST_PERSON):
            _figure(geo, camera, unit, unit == active, alpha)
    for fragment in physics.fragments:
        x, y = fragment.body.position
        geo.disc((x, y, z + 0.09), 0.11, (0.70, 0.60, 0.48, 1), segments=5)
    for event in events:
        shooter = battle.units.get(event.unit)
        if event.kind == "shot" and event.cell and shooter and (shooter.team == 0 or seen(shooter, mask)):
            x, y, _ = event.cell
            geo.line(shooter.center, (x + 0.5, y + 0.5), z + 0.32, 0.027, AMBER)
    return geo


def run_tactics(grid: WorldGrid, ctx) -> None:
    z = min(1, grid.size[2] - 1)
    battle = skirmish(grid, z)
    physics = Physics(grid, z)
    scene = Scene(ctx, grid, z)
    _, _, width, height = ctx.viewport
    overlay = Overlay(ctx, width)
    window_w, window_h = pygame.display.get_window_size()
    play_height = max(1, height - HUD_HEIGHT)
    viewport = window_w, max(1, int(window_h * play_height / height))
    aspect = width / play_height
    ctx.viewport = (0, HUD_HEIGHT, width, play_height)
    clock = pygame.time.Clock()
    mode = View.TOP_DOWN
    selected = 0
    events: list[Event] = []
    elapsed = 0.0
    notice = "Cyan: focused / peripheral sight   Gold: selected path   Red tiles: visible hostile footprint"
    pygame.display.set_caption("Wua-Cha-cha | WEGO tactical sandbox")
    try:
        while True:
            dt = min(clock.tick(60) / 1000, 0.25)
            allies = battle.allies()
            active = allies[selected % len(allies)] if allies else None

            def camera_for_mode() -> Camera:
                x, y, _ = active.cell if active else (grid.size[0] // 2, grid.size[1] // 2, z)
                yaw = atan2(active.facing[1], active.facing[0]) if active else 0.0
                pilot = Pilot((x, y, z), yaw)
                return build_camera(grid, mode, pilot, aspect, z, focus=(x + 0.5, y + 0.5, 8.5))

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN:
                    key = event.key
                    if key == pygame.K_ESCAPE:
                        return
                    if key in _VIEWS:
                        mode = _VIEWS[key]
                    elif key == pygame.K_TAB and allies:
                        selected = (selected + 1) % len(allies)
                        active = allies[selected]
                    elif key == pygame.K_SPACE:
                        if battle.phase == Phase.PLAN:
                            if allies and battle.allies(1):
                                battle.start()
                                elapsed = 0
                                notice = "Executing both sides. Space toggles active pause."
                        else:
                            battle.paused = not battle.paused
                    elif active and battle.phase == Phase.PLAN:
                        facing, stance = _draft(active)
                        if key in (pygame.K_q, pygame.K_e):
                            _edit_last(battle, active, facing=CARDINAL[(CARDINAL.index(facing) + (1 if key == pygame.K_e else -1)) % 4])
                        elif key == pygame.K_c:
                            _edit_last(battle, active, stance=Stance.CROUCH if stance == Stance.READY else Stance.READY)
                        elif key == pygame.K_x:
                            active.plan.clear()
                        elif key in _ORDERS or key in _DODGES:
                            action = _ORDERS[key] if key in _ORDERS else Action.DODGE
                            accepted = _action(battle, active, action, _DODGES.get(key))
                            notice = f"{action.value.title()} queued." if accepted else "Not enough timeline slots."
                elif (event.type == pygame.MOUSEBUTTONDOWN and mode in (View.TOP_DOWN, View.ISOMETRIC)
                      and active and battle.phase == Phase.PLAN):
                    camera = camera_for_mode()
                    if event.button == 1:
                        ally = _pick_ally(camera, allies, event.pos, viewport)
                        if ally is not None:
                            selected = allies.index(ally)
                            active = ally
                            continue
                    point = pick_floor(camera, event.pos, viewport, z)
                    if point is None or not grid.in_bounds(point):
                        continue
                    if event.button == 3:
                        x, y, _ = battle.planned_anchor(active)
                        if point[:2] != (x, y):
                            _edit_last(battle, active, facing=direction(point[0] - x, point[1] - y))
                            notice = "Facing set for last waypoint / action."
                    elif event.button == 1:
                        owner = grid.occupant_at(point)
                        if owner and battle.units[owner] in allies:
                            selected = allies.index(battle.units[owner])
                            active = allies[selected]
                        else:
                            accepted = battle.waypoint(active.name, point, *_draft(active))
                            notice = "Waypoint added." if accepted else "Waypoint blocked or outside remaining timeline."

            if battle.phase == Phase.EXECUTE and not battle.paused:
                elapsed += dt
                while elapsed >= TICK_SECONDS and battle.phase == Phase.EXECUTE:
                    elapsed -= TICK_SECONDS
                    events = battle.step()
                    for outcome in events:
                        if outcome.debris is not None:
                            physics.damage(outcome.debris)
                            scene.meshes.apply_damage(outcome.debris)
                        if outcome.kind == "death" and outcome.target is None:
                            physics.death(battle.units[outcome.unit], outcome.impulse)
                        if outcome.kind in ("hit", "parry", "evade", "death", "debris"):
                            notice = f"{outcome.kind.upper()}  {outcome.unit} {outcome.target or ''}".strip()
                physics.advance(dt)
            if active is not None and not active.alive:
                active = next(iter(battle.allies()), None)
            camera = camera_for_mode()
            scene.draw(camera, mode, None, None)
            alpha = min(1.0, 0.54 + (elapsed / TICK_SECONDS) * 0.46)
            overlay.draw(camera, _geometry(battle, physics, camera, mode, active, events, alpha))
            status = "ACTIVE PAUSE" if battle.paused else battle.phase.value.upper()
            if not battle.allies():
                status = "SQUAD LOST"
            elif not battle.allies(1):
                status = "AREA SECURE"
            label = "No active unit"
            timeline = "Timeline empty"
            if active:
                facing, stance = _draft(active) if battle.phase == Phase.PLAN else (active.facing, active.stance)
                label = f"{active.name}  HP {active.hp}  STA {active.stamina}  {stance.value.upper()}  {'ESWN'[CARDINAL.index(facing)]}"
                sequence = [_LABELS[order.action] for order in active.plan]
                sequence.extend("·" for _ in range(battle.turn_ticks - len(sequence)))
                if battle.phase == Phase.EXECUTE and battle.tick < len(sequence):
                    sequence[battle.tick] = f"[{sequence[battle.tick]}]"
                timeline = f"R{battle.round:02d}  T{battle.tick if battle.phase == Phase.EXECUTE else 0:02d}/{battle.turn_ticks}  " + " ".join(sequence)
            overlay.controls(f"{status}  /  {mode.name.replace('_', ' ')}  /  {label}", timeline, notice, (246, 190, 89) if battle.phase == Phase.PLAN else (91, 228, 220))
            pygame.display.flip()
    finally:
        overlay.release()
        scene.release()
