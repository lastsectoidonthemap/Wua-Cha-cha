"""Optional pygame debug viewer for editing a single voxel slice."""

import pygame

from .world.grid import WorldGrid
from .world.materials import MATERIALS, Material


def run_viewer(grid: WorldGrid) -> None:
    pygame.init()
    try:
        width, depth, height = grid.size
        tile = max(1, min(32, 960 // width, 680 // depth))
        screen = pygame.display.set_mode((max(400, width * tile), depth * tile + 48))
        pygame.display.set_caption("Wua-Cha-cha | Voxel slice inspector")
        font = pygame.font.Font(None, 22)
        clock = pygame.time.Clock()
        z = min(1, height - 1)
        status = "Up/Down: slice   Click: 50 damage   Esc: quit"
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        return
                    if event.key in (pygame.K_UP, pygame.K_DOWN):
                        z = max(0, min(height - 1, z + (1 if event.key == pygame.K_UP else -1)))
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    x, y = (pixel // tile for pixel in event.pos)
                    coord = (x, y, z)
                    if grid.in_bounds(coord) and grid.material_at(coord) != Material.AIR:
                        result = grid.damage_voxel(coord, 50)
                        status = f"{coord}: {result.hp_remaining} HP   {len(result.collapsed)} collapsed"

            screen.fill((19, 24, 33))
            layer = grid.layer(z)
            below = grid.layer(z - 1) if z else None
            for y, row in enumerate(layer):
                for x, value in enumerate(row):
                    color = MATERIALS[Material(value)].color
                    if value == Material.AIR and below is not None and below[y, x] == Material.FLOOR:
                        color = (43, 56, 67)
                    pygame.draw.rect(screen, color, (x * tile, y * tile, max(1, tile - 1), max(1, tile - 1)))
            screen.blit(font.render(f"Z: {z} / {height - 1}", True, (240, 240, 240)), (8, depth * tile + 4))
            screen.blit(font.render(status, True, (240, 240, 240)), (8, depth * tile + 24))
            pygame.display.flip()
            clock.tick(30)
    finally:
        pygame.quit()
