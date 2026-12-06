"""Depth-tested vector geometry and a pygame-rasterized controls HUD."""

from math import cos, pi, sin

import moderngl
import numpy as np
import pygame

from .camera import Camera
from .scene import _program

HUD_HEIGHT = 142


class Geometry:
    def __init__(self) -> None:
        self.vertices = []

    def quad(self, a, b, c, d, color) -> None:
        self.vertices.extend((*p, *color) for p in (a, b, c, a, c, d))

    def tile(self, x, y, z, color, inset=0.04) -> None:
        self.quad((x + inset, y + inset, z), (x + 1 - inset, y + inset, z),
                  (x + 1 - inset, y + 1 - inset, z), (x + inset, y + 1 - inset, z), color)

    def capsule(self, a, b, side, radius, color) -> None:
        normal = np.asarray(side) * radius
        a, b = np.asarray(a), np.asarray(b)
        self.quad(a - normal, a + normal, b + normal, b - normal, color)

    def line(self, a, b, z, radius, color) -> None:
        delta = np.subtract(b, a)
        length = np.linalg.norm(delta)
        if length > 1e-8:
            side = np.array((-delta[1], delta[0], 0)) / length
            self.capsule((*a, z), (*b, z), side, radius, color)

    def disc(self, center, radius, color, right=(1, 0, 0), up=(0, 1, 0), *, segments=12) -> None:
        center, right, up = map(np.asarray, (center, right, up))
        ring = [
            center + radius * (right * cos(i * 2 * pi / segments) + up * sin(i * 2 * pi / segments))
            for i in range(segments)
        ]
        self.vertices.extend((*p, *color) for i in range(segments) for p in (center, ring[i - 1], ring[i]))


class Overlay:
    def __init__(self, ctx: moderngl.Context, width: int) -> None:
        self.ctx = ctx
        self.flat = _program(ctx, "flat")
        self.hud = _program(ctx, "hud")
        self.quad = ctx.vertex_array(self.hud, [])
        self.image = pygame.Surface((width, HUD_HEIGHT))
        self.texture = ctx.texture(self.image.get_size(), 3)
        self.texture.filter = moderngl.NEAREST, moderngl.NEAREST
        self.large = pygame.font.Font(None, 31)
        self.regular = pygame.font.Font(None, 21)
        self.mono = pygame.font.SysFont("monospace", 16)

    def draw(self, camera: Camera, geo: Geometry) -> None:
        if not geo.vertices:
            return
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self.flat["transform"].write(camera.transform.T.astype("f4").tobytes())
        buffer = self.ctx.buffer(np.asarray(geo.vertices, dtype="f4").tobytes())
        array = self.ctx.vertex_array(self.flat, [(buffer, "3f 4f", "position", "color")])
        array.render()
        array.release()
        buffer.release()
        self.ctx.disable(moderngl.BLEND)

    def controls(self, header: str, timeline: str, notice: str, color) -> None:
        self.image.fill((13, 21, 32))
        w, _ = self.image.get_size()
        pygame.draw.rect(self.image, color, (0, 0, w, 3))
        lines = (
            (self.large, header, color, 9),
            (self.mono, timeline, (244, 229, 182), 39),
            (self.regular, "1–4 Camera   Tab Select   Click Waypoint   Right-click Aim   Q/E Turn   C Stance", (226, 237, 244), 64),
            (self.regular, "M Melee   P Parry   I/J/K/L Dodge   R Shoot   . Wait   X Clear   Space Commit / Pause   Esc Quit", (226, 237, 244), 84),
            (self.regular, notice, (140, 175, 195), 108),
        )
        for face, text, ink, y in lines:
            self.image.blit(face.render(text, True, ink), (16, y))
        self.texture.write(pygame.image.tobytes(self.image, "RGB", True))
        previous = self.ctx.viewport
        self.ctx.viewport = (0, 0, w, HUD_HEIGHT)
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.texture.use()
        self.quad.render(mode=moderngl.TRIANGLE_STRIP, vertices=4)
        self.ctx.viewport = previous

    def release(self) -> None:
        for resource in (self.texture, self.quad, self.hud, self.flat):
            resource.release()
