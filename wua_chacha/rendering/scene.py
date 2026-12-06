"""GPU resources and draw commands shared by all four cameras."""

from dataclasses import dataclass
from pathlib import Path

import moderngl

from ..world.grid import Coord, WorldGrid
from .billboard import Billboards
from .camera import Camera, Pilot, View
from .mesh import ChunkMeshes

_SHADERS = Path(__file__).with_name("shaders")


def _program(ctx: moderngl.Context, name: str) -> moderngl.Program:
    return ctx.program(
        vertex_shader=(_SHADERS / f"{name}.vert").read_text(encoding="utf-8"),
        fragment_shader=(_SHADERS / f"{name}.frag").read_text(encoding="utf-8"),
    )


@dataclass(slots=True)
class _GpuChunk:
    vertices: moderngl.Buffer
    indices: moderngl.Buffer
    vao: moderngl.VertexArray

    def release(self) -> None:
        self.vao.release()
        self.indices.release()
        self.vertices.release()


class Scene:
    def __init__(self, ctx: moderngl.Context, grid: WorldGrid, cutaway: int) -> None:
        self.ctx = ctx
        self.meshes = ChunkMeshes(grid, cutaway)
        self.chunks: dict[Coord, _GpuChunk] = {}
        self.voxel = _program(ctx, "voxel")
        self.sprite = _program(ctx, "billboard")
        self.billboards = Billboards(ctx, self.sprite)

    def _upload_dirty(self) -> None:
        for coord, mesh in self.meshes.rebuild_dirty().items():
            old = self.chunks.pop(coord, None)
            if old is not None:
                old.release()
            if not mesh.indices.size:
                continue
            vertices = self.ctx.buffer(mesh.vertices.tobytes())
            indices = self.ctx.buffer(mesh.indices.tobytes())
            vao = self.ctx.vertex_array(
                self.voxel, [(vertices, "3f 3f 3f 2f", "position", "normal", "color", "tile_uv")],
                index_buffer=indices,
            )
            self.chunks[coord] = _GpuChunk(vertices, indices, vao)

    def draw(self, camera: Camera, mode: View, pilot: Pilot | None, companion: Pilot | None) -> None:
        self._upload_dirty()
        self.ctx.clear(0.05, 0.08, 0.13)
        self.ctx.enable_only(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        self.ctx.front_face = "cw" if mode == View.TOP_DOWN else "ccw"
        self.voxel["transform"].write(camera.transform.T.astype("f4").tobytes())
        self.voxel["eye"].value = tuple(camera.eye)
        self.voxel["use_fog"].value = mode in (View.THIRD_PERSON, View.FIRST_PERSON)
        for chunk in self.chunks.values():
            chunk.vao.render()

        self.ctx.disable(moderngl.CULL_FACE)
        if pilot is not None and mode != View.FIRST_PERSON:
            self.billboards.draw(camera, pilot.feet, 0)
        if companion is not None:
            self.billboards.draw(camera, companion.feet, 1)

    def release(self) -> None:
        for chunk in self.chunks.values():
            chunk.release()
        self.billboards.release()
        self.sprite.release()
        self.voxel.release()
