import pygame

from wua_chacha.demo import collapse_scenario
from wua_chacha.viewer import run_viewer
from wua_chacha.world.materials import Material


def test_viewer_click_can_collapse_a_support(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    grid, anchor = collapse_scenario()
    click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(65, 65))
    batches = iter([
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN), click, click, click],
        [pygame.event.Event(pygame.QUIT)],
    ])
    monkeypatch.setattr(pygame.event, "get", lambda: next(batches))
    run_viewer(grid)
    assert grid.material_at(anchor) == Material.AIR
    assert not grid.layer(2).any()
