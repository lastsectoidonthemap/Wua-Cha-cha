"""Chunked voxel surface extraction and precise damage invalidation."""

from dataclasses import dataclass
from itertools import product

import numpy as np
from numpy.typing import NDArray

from ..world.grid import Coord, DamageResult, WorldGrid
from ..world.materials import MATERIALS, Material

_FACES = (
    ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))),
    ((-1, 0, 0), ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1))),
    ((0, 1, 0), ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1))),
    ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1))),
    ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))),
    ((0, 0, -1), ((0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0))),
)
_COLORS = {material: tuple(channel / 255 for channel in spec.color) for material, spec in MATERIALS.items()}


@dataclass(frozen=True, slots=True)
class Mesh:
    vertices: NDArray[np.float32]
    indices: NDArray[np.uint32]


class ChunkMeshes:
    """Track chunks affected by voxel damage; cache only the active cutaway."""

    def __init__(self, grid: WorldGrid, cutaway: int, chunk_size: int = 8) -> None:
        self._grid_size = grid.size
        self._voxels = np.stack([grid.layer(z) for z in range(grid.size[2])])
        self._chunk_size = chunk_size
        self._chunks = set(product(*(range((length + chunk_size - 1) // chunk_size) for length in grid.size)))
        self._dirty = self._chunks.copy()
        self._cutaway = cutaway

    def set_cutaway(self, cutaway: int) -> None:
        if cutaway != self._cutaway:
            self._cutaway = cutaway
            self._dirty.update(self._chunks)

    def apply_damage(self, result: DamageResult) -> None:
        if result.destroyed is None:
            return
        width, depth, height = self._grid_size
        for debris in (result.destroyed, *result.collapsed):
            x, y, z = debris.origin
            self._voxels[z, y, x] = Material.AIR
            self._mark_dirty(x, y, z)
            for (dx, dy, dz), _ in _FACES:
                nx, ny, nz = x + dx, y + dy, z + dz
                if 0 <= nx < width and 0 <= ny < depth and 0 <= nz < height:
                    self._mark_dirty(nx, ny, nz)

    def _mark_dirty(self, x: int, y: int, z: int) -> None:
        size = self._chunk_size
        self._dirty.add((x // size, y // size, z // size))

    def rebuild_dirty(self) -> dict[Coord, Mesh]:
        rebuilt = {chunk: self._mesh_chunk(chunk) for chunk in sorted(self._dirty)}
        self._dirty.clear()
        return rebuilt

    def _mesh_chunk(self, chunk: Coord) -> Mesh:
        size = self._chunk_size
        x0, y0, z0 = (component * size for component in chunk)
        width, depth, height = self._grid_size
        height = min(height, self._cutaway + 1)
        vertices = []
        indices = []
        block = self._voxels[z0:min(z0 + size, height), y0:y0 + size, x0:x0 + size]
        for dz, dy, dx in np.argwhere(block):
            x, y, z = int(x0 + dx), int(y0 + dy), int(z0 + dz)
            color = _COLORS[self._voxels[z, y, x]]
            for normal, corners in _FACES:
                nx, ny, nz = x + normal[0], y + normal[1], z + normal[2]
                if (0 <= nx < width and 0 <= ny < depth and 0 <= nz < height
                        and self._voxels[nz, ny, nx] != Material.AIR):
                    continue
                start = len(vertices)
                for (ox, oy, oz), (u, v) in zip(corners, ((0, 0), (1, 0), (1, 1), (0, 1))):
                    vertices.append((x + ox, y + oy, z + oz, *normal, *color, u, v))
                indices.extend(start + i for i in (0, 1, 2, 0, 2, 3))
        return Mesh(np.asarray(vertices, dtype=np.float32).reshape(-1, 11), np.asarray(indices, dtype=np.uint32))
