"""pygame window and controls for the ModernGL world browser."""

from ctypes.util import find_library
from math import atan2, pi
import sys

import moderngl
import pygame

from ..world.grid import Coord, Occupant, WorldGrid
from .camera import Pilot, View, build_camera, pick_top_down
from .scene import Scene

_CARDINAL = ((1, 0), (0, 1), (-1, 0), (0, -1))
_VIEW_KEYS = dict(zip((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4), View))
_STEP_KEYS = {
    pygame.K_w: (1, 0), pygame.K_s: (-1, 0), pygame.K_a: (0, -1), pygame.K_d: (0, 1),
}


def _spawn(grid: WorldGrid, z: int) -> tuple[Pilot, Pilot | None]:
    width, depth, _ = grid.size
    walkable = {
        (x, y, z) for y in range(depth) for x in range(width) if grid.can_place(Occupant((x, y, z)))
    }
    if not walkable:
        return Pilot((width // 2, depth // 2, z)), None

    def rank(cell: Coord, dx: int, dy: int) -> tuple:
        x, y, _ = cell
        front = sum((x + i * dx, y + i * dy, z) in walkable for i in range(1, 5))
        behind = sum((x - i * dx, y - i * dy, z) in walkable for i in (1, 2))
        adjacent = sum((x + sx, y + sy, z) in walkable for sx, sy in _CARDINAL)
        center_distance = abs(x + 0.5 - width / 2) + abs(y + 0.5 - depth / 2)
        return front + behind, adjacent, -center_distance, -y, -x

    choices = ((cell, dx, dy) for cell in sorted(walkable) for dx, dy in _CARDINAL)
    cell, dx, dy = max(choices, key=lambda item: rank(*item))
    yaw = atan2(dy, dx)
    x, y, _ = cell
    companion = None
    for length in (1, 2, 3):
        other = x + length * dx, y + length * dy, z
        if other not in walkable:
            break
        companion = Pilot(other, yaw + pi)
    return Pilot(cell, yaw), companion


def _move(grid: WorldGrid, pilot: Pilot, companion: Pilot | None, key: int) -> None:
    forward, strafe = _STEP_KEYS[key]
    dx, dy = map(round, pilot.forward[:2])
    x, y, z = pilot.cell
    destination = x + dx * forward + dy * strafe, y + dy * forward - dx * strafe, z
    if (companion is None or destination != companion.cell) and grid.can_place(Occupant(destination)):
        pilot.cell = destination


def _caption(mode: View, cutaway: int, detail: str = "") -> None:
    label = mode.name.replace("_", " ").title()
    pygame.display.set_caption(f"Wua-Cha-cha | {mode.value}: {label} | z={cutaway}{detail}")


def _loop(grid: WorldGrid, ctx: moderngl.Context) -> None:
    cutaway = min(1, grid.size[2] - 1)
    mode = View.TOP_DOWN
    pilot, companion = _spawn(grid, cutaway)
    scene = Scene(ctx, grid, cutaway)
    clock = pygame.time.Clock()
    _caption(mode, cutaway)
    try:
        while True:
            window_size = pygame.display.get_window_size()
            _, _, drawable_width, drawable_height = ctx.viewport
            aspect = drawable_width / drawable_height
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return
                    if event.key in _VIEW_KEYS:
                        mode = _VIEW_KEYS[event.key]
                        _caption(mode, cutaway)
                    elif event.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
                        last = grid.size[2] - 1
                        cutaway = max(min(1, last), min(last, cutaway + (2 if event.key == pygame.K_PAGEUP else -2)))
                        scene.meshes.set_cutaway(cutaway)
                        pilot, companion = _spawn(grid, cutaway)
                        _caption(mode, cutaway)
                    elif event.key in (pygame.K_q, pygame.K_e):
                        pilot.yaw += (1 if event.key == pygame.K_q else -1) * pi / 2
                    elif event.key in _STEP_KEYS:
                        _move(grid, pilot, companion, event.key)
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and mode == View.TOP_DOWN:
                    camera = build_camera(grid, mode, pilot, aspect, cutaway)
                    cell = pick_top_down(grid, camera, event.pos, window_size, cutaway)
                    if cell is not None:
                        result = grid.damage_voxel(cell, 50)
                        scene.meshes.apply_damage(result)
                        _caption(mode, cutaway, f" | {cell}: {result.hp_remaining} HP, {len(result.collapsed)} collapsed")
            camera = build_camera(grid, mode, pilot, aspect, cutaway)
            visible_pilot = pilot if grid.can_place(Occupant(pilot.cell)) else None
            visible_companion = companion if companion and grid.can_place(Occupant(companion.cell)) else None
            scene.draw(camera, mode, visible_pilot, visible_companion)
            pygame.display.flip()
            clock.tick(60)
    finally:
        scene.release()


def run_renderer(grid: WorldGrid) -> None:
    pygame.init()
    try:
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE, 24)
        desktop_width, desktop_height = pygame.display.get_desktop_sizes()[0]
        size = min(1200, desktop_width - 64), min(800, desktop_height - 96)
        pygame.display.set_mode(size, pygame.OPENGL | pygame.DOUBLEBUF)
        # glcontext detects the existing SDL context using the runtime GL soname on Linux.
        settings = {"libgl": find_library("GL")} if sys.platform.startswith("linux") else {}
        ctx = moderngl.create_context(require=330, **settings)
        try:
            pygame.key.set_repeat(220, 100)
            _loop(grid, ctx)
        finally:
            ctx.release()
    finally:
        pygame.quit()
