"""Kinematic voxel colliders with jointed dynamic bodies and falling fragments."""

import pymunk

from ..tactics.units import Stance, Unit
from ..world.grid import DamageResult, WorldGrid
from ..world.materials import Material
from .skeleton import Limb, ground_pose, pose


class Physics:
    def __init__(self, grid: WorldGrid, z: int) -> None:
        self.z = z
        self.space = pymunk.Space()
        self.space.damping = 0.18
        self.space.iterations = 18
        self.walls = {}
        self.ragdolls: dict[str, tuple[pymunk.Segment, ...]] = {}
        self.fragments: list[pymunk.Circle] = []
        self._accumulator = 0.0
        width, depth, _ = grid.size
        for y in range(depth):
            for x in range(width):
                cell = x, y, z
                if grid.material_at(cell) != Material.AIR:
                    wall = pymunk.Poly(self.space.static_body, [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)])
                    wall.friction = 0.9
                    self.space.add(wall)
                    self.walls[cell] = wall

    def death(self, unit: Unit, impulse: tuple[int, int]) -> None:
        limbs = ground_pose(
            pose(unit.pose, crouched=unit.stance == Stance.CROUCH),
            unit.center, unit.facing, 1.55 if unit.size[0] > 1 else 1.0,
        )
        segments = []
        anchors: dict[tuple[float, float], pymunk.Body] = {}
        group = len(self.ragdolls) + 1
        for limb in limbs:
            a, b = pymunk.Vec2d(*limb.start), pymunk.Vec2d(*limb.end)
            midpoint = (a + b) * 0.5
            mass = 0.25
            body = pymunk.Body(mass, pymunk.moment_for_segment(mass, a - midpoint, b - midpoint, limb.radius))
            body.position = midpoint
            segment = pymunk.Segment(body, a - midpoint, b - midpoint, limb.radius)
            segment.filter = pymunk.ShapeFilter(group=group)
            segment.friction = 0.75
            self.space.add(body, segment)
            for point in (a, b):
                connected = anchors.get(tuple(point))
                if connected is not None:
                    self.space.add(pymunk.PivotJoint(connected, body, point))
                else:
                    anchors[tuple(point)] = body
            body.velocity = (impulse[0] * 1.8, impulse[1] * 1.8)
            body.angular_velocity = (len(segments) % 3 - 1) * 2.2
            segments.append(segment)
        self.ragdolls[unit.name] = tuple(segments)

    def limbs(self, name: str) -> tuple[Limb, ...]:
        return tuple(
            Limb(tuple(shape.body.local_to_world(shape.a)), tuple(shape.body.local_to_world(shape.b)), shape.radius)
            for shape in self.ragdolls.get(name, ())
        )

    def damage(self, result: DamageResult) -> None:
        if result.destroyed is None:
            return
        for index, item in enumerate((result.destroyed, *result.collapsed)):
            wall = self.walls.pop(item.origin, None)
            if wall is not None:
                self.space.remove(wall)
            x, y, z = item.origin
            if self.z - 1 <= z <= self.z + 1:
                mass, radius = 0.08, 0.11
                body = pymunk.Body(mass, pymunk.moment_for_circle(mass, 0, radius))
                body.position = x + 0.5, y + 0.5
                body.velocity = ((index % 3 - 1) * 2, ((index + 1) % 3 - 1) * 1.3)
                shape = pymunk.Circle(body, radius)
                shape.friction = 0.9
                self.space.add(body, shape)
                self.fragments.append(shape)

    def advance(self, seconds: float) -> None:
        self._accumulator += seconds
        dt = 1 / 120
        while self._accumulator >= dt:
            self.space.step(dt)
            self._accumulator -= dt
