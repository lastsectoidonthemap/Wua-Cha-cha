from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pygame

from wua_chacha.rendering import tactical
from wua_chacha.rendering.camera import Pilot, View, build_camera, pick_floor
from wua_chacha.tactics.units import Action, Unit
from wua_chacha.tactics.wego import Battle
from wua_chacha.world.grid import WorldGrid
from wua_chacha.world.materials import Material

WINDOW = (1200, 800)
VIEWPORT = (WINDOW[0], WINDOW[1] - tactical.HUD_HEIGHT)


def _arena():
    grid = WorldGrid(12, 8, 2)
    for y in range(8):
        for x in range(12):
            grid.set_voxel((x, y, 0), Material.FLOOR)
    return grid


def _camera(grid, unit, view):
    return build_camera(grid, view, Pilot(unit.cell), VIEWPORT[0] / VIEWPORT[1], 1, focus=(*unit.center, 8.5))


def _pixel(camera, point):
    clip = camera.transform @ np.array((*point, 1))
    x, y = clip[:2] / clip[3]
    return int((x + 1) * VIEWPORT[0] / 2), int((1 - y) * VIEWPORT[1] / 2)


def _key(key):
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def _click(pixel, button=1):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pixel)


def _input(monkeypatch, battle, *events):
    monkeypatch.setattr(tactical, "skirmish", lambda grid, z: battle)
    monkeypatch.setattr(tactical, "Scene", Mock())
    monkeypatch.setattr(tactical, "Overlay", Mock())
    monkeypatch.setattr(pygame.display, "get_window_size", lambda: WINDOW)
    monkeypatch.setattr(pygame.display, "set_caption", Mock())
    monkeypatch.setattr(pygame.event, "get", lambda: [*events, pygame.event.Event(pygame.QUIT)])
    tactical.run_tactics(battle.grid, SimpleNamespace(viewport=(0, 0, *WINDOW)))


def test_aim_after_wall_blocked_dodge_uses_reachable_anchor(monkeypatch):
    grid = _arena()
    unit = Unit("a", 0, (3, 3, 1), facing=(-1, 0))
    battle = Battle(grid, [unit])
    grid.set_voxel((3, 4, 1), Material.WALL)
    aim = _pixel(_camera(grid, unit, View.TOP_DOWN), (3.5, 4.5, 1))
    _input(monkeypatch, battle, _key(pygame.K_k), _click(aim, button=3), _key(pygame.K_r))

    assert unit.plan[-1].action == Action.SHOOT
    assert unit.plan[-1].facing == (0, 1)


def test_isometric_click_on_ally_head_selects_before_floor_picking(monkeypatch):
    grid = _arena()
    leader = Unit("a", 0, (2, 3, 1))
    ally = Unit("b", 0, (5, 3, 1))
    battle = Battle(grid, [leader, ally])
    camera = _camera(grid, leader, View.ISOMETRIC)
    head = np.array((*ally.center, 1.05)) + camera.up * 0.78
    pixel = _pixel(camera, head)
    floor = pick_floor(camera, pixel, VIEWPORT, 1)
    assert floor is not None and grid.occupant_at(floor) is None

    _input(monkeypatch, battle, _key(pygame.K_2), _click(pixel), _key(pygame.K_p))

    assert not leader.plan
    assert [order.action for order in ally.plan] == [Action.PARRY]
