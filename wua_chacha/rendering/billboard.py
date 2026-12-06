"""Procedural polygon sprites drawn on camera-aligned world-space quads."""

import moderngl
import numpy as np
import pygame

from .camera import Camera, Vector


def _sprite(accent: tuple[int, int, int]) -> pygame.Surface:
    image = pygame.Surface((96, 96), flags=pygame.SRCALPHA)
    ink = (13, 23, 34)
    pygame.draw.ellipse(image, ink, (22, 77, 52, 10))
    parts = (
        ((60, 83, 104), [(34, 53), (62, 53), (66, 79), (52, 79), (48, 67), (43, 79), (29, 79)]),
        (accent, [(34, 33), (62, 33), (75, 44), (74, 58), (62, 56), (58, 64), (37, 64), (33, 56), (21, 58), (20, 44)]),
        ((195, 223, 231), [(35, 20), (43, 13), (55, 13), (63, 20), (62, 34), (54, 41), (42, 41), (34, 34)]),
        ((29, 62, 82), [(37, 23), (59, 23), (57, 30), (39, 30)]),
        ((231, 249, 248), [(44, 47), (54, 47), (54, 53), (44, 53)]),
    )
    for color, points in parts:
        pygame.draw.polygon(image, color, points)
        pygame.draw.polygon(image, ink, points, 2)
    return image


class Billboards:
    def __init__(self, ctx: moderngl.Context, program: moderngl.Program) -> None:
        self.program = program
        vertices = np.array([(-0.44, -0.44), (0.44, -0.44), (-0.44, 0.44), (0.44, 0.44)], dtype="f4")
        self.vertices = ctx.buffer(vertices.tobytes())
        self.quad = ctx.simple_vertex_array(program, self.vertices, "corner")
        self.textures = tuple(self._texture(ctx, accent) for accent in ((51, 192, 213), (238, 143, 74)))

    @staticmethod
    def _texture(ctx: moderngl.Context, accent: tuple[int, int, int]) -> moderngl.Texture:
        surface = _sprite(accent)
        texture = ctx.texture(surface.get_size(), 4, pygame.image.tobytes(surface, "RGBA", True))
        texture.filter = moderngl.LINEAR, moderngl.LINEAR
        texture.repeat_x = texture.repeat_y = False
        return texture

    def draw(self, camera: Camera, feet: Vector, variant: int) -> None:
        self.program["transform"].write(camera.transform.T.astype("f4").tobytes())
        self.program["center"].value = tuple(feet + (0.0, 0.0, 0.42))
        self.program["camera_right"].value = tuple(camera.right)
        self.program["camera_up"].value = tuple(camera.up)
        self.textures[variant].use(location=0)
        self.quad.render(mode=moderngl.TRIANGLE_STRIP)

    def release(self) -> None:
        for texture in self.textures:
            texture.release()
        self.quad.release()
        self.vertices.release()
