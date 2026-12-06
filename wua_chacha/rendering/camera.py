"""Camera transforms for a right-handed world with +Z up."""

from dataclasses import dataclass
from enum import IntEnum
from math import cos, radians, sin, tan

import numpy as np
from numpy.typing import NDArray

from ..world.grid import Coord, WorldGrid
from ..world.materials import Material

Matrix = NDArray[np.float64]
Vector = NDArray[np.float64]


class View(IntEnum):
    TOP_DOWN = 1
    ISOMETRIC = 2
    THIRD_PERSON = 3
    FIRST_PERSON = 4


@dataclass(slots=True)
class Pilot:
    cell: Coord
    yaw: float = 0.0

    @property
    def feet(self) -> Vector:
        x, y, z = self.cell
        return np.array((x + 0.5, y + 0.5, float(z)))

    @property
    def forward(self) -> Vector:
        return np.array((cos(self.yaw), sin(self.yaw), 0.0))


@dataclass(frozen=True, slots=True)
class Camera:
    transform: Matrix
    eye: Vector
    right: Vector
    up: Vector


def _normalize(vec: Vector) -> Vector:
    return vec / np.linalg.norm(vec)


def _look_at(eye: Vector, target: Vector, reference_up: Vector) -> tuple[Matrix, Vector, Vector]:
    forward = _normalize(target - eye)
    right = _normalize(np.cross(forward, reference_up))
    up = np.cross(right, forward)
    view = np.eye(4)
    view[:3, :3] = (right, up, -forward)
    view[:3, 3] = -view[:3, :3] @ eye
    return view, right, up


def _ortho(half_width: float, half_height: float, far: float) -> Matrix:
    near = 0.05
    projection = np.diag((1 / half_width, 1 / half_height, -2 / (far - near), 1.0))
    projection[2, 3] = -(far + near) / (far - near)
    return projection


def _perspective(aspect: float, far: float) -> Matrix:
    near = 0.06
    scale = 1 / tan(radians(70) / 2)
    return np.array([
        [scale / aspect, 0, 0, 0],
        [0, scale, 0, 0],
        [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)],
        [0, 0, -1, 0],
    ])


def _shoulder_eye(grid: WorldGrid, head: Vector, desired: Vector) -> Vector:
    eye = head
    for fraction in np.linspace(0.125, 1.0, 8):
        candidate = head + (desired - head) * fraction
        cell = tuple(map(int, np.floor(candidate)))
        if not grid.in_bounds(cell[:2] + (0,)):
            break
        if grid.in_bounds(cell) and grid.material_at(cell) != Material.AIR:
            break
        eye = candidate
    return eye


def build_camera(
    grid: WorldGrid, mode: View, pilot: Pilot, aspect: float, cutaway: int,
    *, focus: tuple[float, float, float] | None = None,
) -> Camera:
    width, depth, _ = grid.size
    extent = float(max(grid.size))
    far = extent * 8 + 10
    z_up = np.array((0.0, 0.0, 1.0))
    reference_up = z_up
    if mode in (View.TOP_DOWN, View.ISOMETRIC):
        target = np.array((width / 2, depth / 2, (cutaway + 1) / 2))
        x_range, y_range = (0, width), (0, depth)
        if focus is not None:
            x, y, radius = focus
            target = np.array((x, y, (cutaway + 1) / 2))
            x_range, y_range = (x - radius, x + radius), (y - radius, y + radius)
        if mode == View.TOP_DOWN:
            eye = target + z_up * extent * 2
            reference_up = np.array((0.0, -1.0, 0.0))
        else:
            eye = target + np.array((1.0, -1.0, 1.15)) * extent * 1.6
        view, right, up = _look_at(eye, target, reference_up)
        corners = np.array([(x, y, z) for x in x_range for y in y_range for z in (0, cutaway + 1)])
        span_x = np.max(np.abs((corners - target) @ right))
        span_y = np.max(np.abs((corners - target) @ up))
        half_height = max(span_y, span_x / aspect) * 1.10
        projection = _ortho(half_height * aspect, half_height, far)
        if mode == View.TOP_DOWN:
            # Match ASCII orientation: +X right and +Y down.
            projection[0, 0] *= -1
            right = -right
    else:
        forward = pilot.forward
        head = pilot.feet + z_up * 0.72
        if mode == View.FIRST_PERSON:
            eye = head
            target = eye + forward - z_up * 0.12
        else:
            shoulder = np.cross(forward, z_up)
            desired = head - forward * 2.1 + shoulder * 0.53 + z_up * 0.72
            eye = _shoulder_eye(grid, head, desired)
            target = head + forward * 3.2 - z_up * 0.24
        view, right, up = _look_at(eye, target, reference_up)
        projection = _perspective(aspect, far)
    return Camera(projection @ view, eye, right, up)


def pick_top_down(
    grid: WorldGrid, camera: Camera, pixel: tuple[int, int], viewport: tuple[int, int], cutaway: int
) -> Coord | None:
    """Unproject a pixel center then cast down a column up to the visible cutaway."""
    x, y = pixel
    width, height = viewport
    if not (0 <= x < width and 0 <= y < height):
        return None
    ndc = np.array((2 * (x + 0.5) / width - 1, 1 - 2 * (y + 0.5) / height, -1, 1))
    world = np.linalg.solve(camera.transform, ndc)
    col, row = map(int, np.floor(world[:2] / world[3]))
    for z in range(cutaway, -1, -1):
        cell = col, row, z
        if grid.in_bounds(cell) and grid.material_at(cell) != Material.AIR:
            return cell
    return None


def pick_floor(
    camera: Camera, pixel: tuple[int, int], viewport: tuple[int, int], z: int,
) -> Coord | None:
    """Intersect a window pixel ray with the walking plane."""
    x, y = pixel
    width, height = viewport
    if not (0 <= x < width and 0 <= y < height):
        return None
    ndc = 2 * (x + 0.5) / width - 1, 1 - 2 * (y + 0.5) / height
    near, far = [np.linalg.solve(camera.transform, (*ndc, d, 1)) for d in (-1, 1)]
    origin, target = near[:3] / near[3], far[:3] / far[3]
    ray = target - origin
    if abs(ray[2]) < 1e-8:
        return None
    travel = (z - origin[2]) / ray[2]
    if travel < 0:
        return None
    col, row = map(int, np.floor((origin + ray * travel)[:2]))
    return col, row, z
