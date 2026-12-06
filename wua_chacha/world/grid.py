"""Authoritative 3D terrain and grid-based entity occupancy."""

from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product

import numpy as np
from numpy.typing import NDArray

from .materials import MATERIALS, Material

Coord = tuple[int, int, int]
Size = tuple[int, int, int]
_FACES: tuple[Coord, ...] = (
    (-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)
)
_STRUCTURAL = np.array([MATERIALS[material].structural for material in Material])


@dataclass(frozen=True, slots=True)
class Debris:
    origin: Coord
    material: Material


@dataclass(frozen=True, slots=True)
class DamageResult:
    hp_remaining: int
    destroyed: Debris | None = None
    collapsed: tuple[Debris, ...] = ()


@dataclass(frozen=True, slots=True)
class Occupant:
    origin: Coord
    size: Size = (1, 1, 1)

    def cells(self) -> Iterator[Coord]:
        """Yield the full axis-aligned volume, not just the anchor tile."""
        x, y, z = self.origin
        width, depth, height = self.size
        return product(range(x, x + width), range(y, y + depth), range(z, z + height))


class WorldGrid:
    """Public coordinates are (x, y, z); storage and slices are [z, y, x] and [y, x]."""

    def __init__(self, width: int, depth: int, height: int) -> None:
        if min(width, depth, height) <= 0:
            raise ValueError("Grid dimensions must be positive")
        self._size = width, depth, height
        self._voxels = np.zeros((height, depth, width), dtype=np.uint8)
        self._hp = np.zeros_like(self._voxels, dtype=np.uint16)
        self._occupants: dict[str, Occupant] = {}
        self._occupied: dict[Coord, str] = {}

    @property
    def size(self) -> Size:
        return self._size

    def in_bounds(self, coord: Coord) -> bool:
        x, y, z = coord
        width, depth, height = self.size
        return 0 <= x < width and 0 <= y < depth and 0 <= z < height

    def _index(self, coord: Coord) -> Coord:
        if not self.in_bounds(coord):
            raise IndexError(f"Voxel outside grid: {coord}")
        x, y, z = coord
        return z, y, x

    def material_at(self, coord: Coord) -> Material:
        return Material(self._voxels[self._index(coord)])

    def hp_at(self, coord: Coord) -> int:
        return int(self._hp[self._index(coord)])

    def layer(self, z: int) -> NDArray[np.uint8]:
        """Return a detached snapshot of a material layer."""
        self._index((0, 0, z))
        return self._voxels[z].copy()

    def set_voxel(self, coord: Coord, material: Material) -> None:
        """Build or replace a voxel at full health; resolve support after bulk edits."""
        index = self._index(coord)
        material = Material(material)
        if material != Material.AIR and coord in self._occupied:
            raise ValueError(f"Voxel overlaps an occupant: {coord}")
        self._voxels[index] = material
        self._hp[index] = MATERIALS[material].hp

    def damage_voxel(self, coord: Coord, amount: int) -> DamageResult:
        """Damage one voxel, resolving structural collapse immediately if destroyed."""
        if amount <= 0:
            raise ValueError("Damage must be positive")
        material = self.material_at(coord)
        if material == Material.AIR:
            return DamageResult(0)
        hp = max(0, self.hp_at(coord) - amount)
        if hp:
            self._hp[self._index(coord)] = hp
            return DamageResult(hp)
        self.set_voxel(coord, Material.AIR)
        return DamageResult(0, Debris(coord, material), self.resolve_collapse())

    def resolve_collapse(self) -> tuple[Debris, ...]:
        """Flood-fill six face neighbors from structural voxels at ground level.

        Nonstructural voxels need ground contact or a supported structural voxel
        immediately below them. Unsupported voxels leave the grid as debris records.
        """
        structural = _STRUCTURAL[self._voxels]
        supported = np.zeros_like(structural)
        queue: deque[Coord] = deque()
        for y, x in np.argwhere(structural[0]):
            supported[0, y, x] = True
            queue.append((int(x), int(y), 0))
        while queue:
            x, y, z = queue.popleft()
            for dx, dy, dz in _FACES:
                nx, ny, nz = x + dx, y + dy, z + dz
                if (self.in_bounds((nx, ny, nz)) and structural[nz, ny, nx]
                        and not supported[nz, ny, nx]):
                    supported[nz, ny, nx] = True
                    queue.append((nx, ny, nz))

        resting = np.zeros_like(structural)
        resting[0] = True
        resting[1:] = supported[:-1]
        unsupported = (self._voxels != Material.AIR) & ~(supported | (~structural & resting))
        debris = tuple(
            Debris((int(x), int(y), int(z)), Material(self._voxels[z, y, x]))
            for z, y, x in np.argwhere(unsupported)
        )
        self._voxels[unsupported] = Material.AIR
        self._hp[unsupported] = 0
        return debris

    def occupant_at(self, coord: Coord) -> str | None:
        self._index(coord)
        return self._occupied.get(coord)

    def occupant(self, entity_id: str) -> Occupant:
        return self._occupants[entity_id]

    def has_footing(self, occupant: Occupant) -> bool:
        """Check that each tile beneath the footprint is a structural material."""
        x, y, z = occupant.origin
        width, depth, height = occupant.size
        return min(width, depth, height) > 0 and all(
            self.in_bounds(below) and MATERIALS[self.material_at(below)].structural
            for below in product(range(x, x + width), range(y, y + depth), (z - 1,))
        )

    def can_place(self, occupant: Occupant, *, ignore: str | None = None) -> bool:
        """Check footing, solid terrain, and other entities for a candidate pose."""
        if not self.has_footing(occupant):
            return False
        for coord in occupant.cells():
            if not self.in_bounds(coord) or self.material_at(coord) != Material.AIR:
                return False
            owner = self._occupied.get(coord)
            if owner is not None and owner != ignore:
                return False
        return True

    def place(self, entity_id: str, occupant: Occupant) -> None:
        if entity_id in self._occupants:
            raise ValueError(f"Occupant already exists: {entity_id}")
        if not self.can_place(occupant):
            raise ValueError(f"Invalid placement: {occupant}")
        self._register(entity_id, occupant)

    def move(self, entity_id: str, destination: Coord) -> None:
        """Validate destination before changing occupancy; does not sweep a path."""
        candidate = Occupant(destination, self.occupant(entity_id).size)
        if not self.can_place(candidate, ignore=entity_id):
            raise ValueError(f"Invalid destination: {destination}")
        self.remove(entity_id)
        self._register(entity_id, candidate)

    def remove(self, entity_id: str) -> None:
        for coord in self._occupants.pop(entity_id).cells():
            del self._occupied[coord]

    def _register(self, entity_id: str, occupant: Occupant) -> None:
        self._occupants[entity_id] = occupant
        self._occupied.update((coord, entity_id) for coord in occupant.cells())
