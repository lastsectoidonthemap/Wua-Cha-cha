"""Load joint/bone poses independently of the renderer."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Limb:
    start: Point
    end: Point
    radius: float


@lru_cache(maxsize=1)
def _rig() -> dict:
    return json.loads(Path(__file__).with_name("skeleton.json").read_text(encoding="utf-8"))


def pose(name: str, blend: float = 1.0, *, crouched: bool = False) -> tuple[Limb, ...]:
    rig = _rig()
    base = {**rig["joints"], **(rig["poses"]["crouch"] if crouched else {})}
    target = rig["poses"].get(name, {})
    amount = min(1.0, max(0.0, blend))
    joints = {
        joint: tuple(p + (q - p) * amount for p, q in zip(origin, target.get(joint, origin)))
        for joint, origin in base.items()
    }
    return tuple(Limb(joints[a], joints[b], radius) for a, b, radius in rig["bones"])


def ground_pose(limbs: tuple[Limb, ...], center: Point, facing: tuple[int, int], scale: float) -> tuple[Limb, ...]:
    """Lay the upright pose onto the ground along the unit's facing."""
    fx, fy = facing

    def project(point: Point) -> Point:
        x, y = point[0] * scale, (point[1] - 0.38) * scale
        return center[0] + fx * y - fy * x, center[1] + fy * y + fx * x

    return tuple(Limb(project(limb.start), project(limb.end), limb.radius * scale) for limb in limbs)
