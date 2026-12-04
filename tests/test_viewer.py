import pygame

from wua_chacha.demo import collapse_scenario
from wua_chacha.viewer import run_viewer
from wua_chacha.world.grid import WorldGrid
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


def test_viewer_fits_small_desktop_and_maps_clicks_to_scaled_tiles(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setattr(pygame.display, "get_desktop_sizes", lambda: [(800, 600)])
    grid = WorldGrid(40, 26, 2)
    edge = (39, 25, 1)
    grid.set_voxel(edge, Material.SUPPORT)
    hp_before = grid.hp_at(edge)

    def click_map_edge():
        width, height = pygame.display.get_surface().get_size()
        assert width < 800 and height < 600
        return [
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(width - 2, height - 50)),
            pygame.event.Event(pygame.QUIT),
        ]

    monkeypatch.setattr(pygame.event, "get", click_map_edge)
    run_viewer(grid)
    assert grid.hp_at(edge) == hp_before - 50
