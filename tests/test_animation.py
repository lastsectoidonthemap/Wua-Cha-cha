from wua_chacha.animation.ragdoll import Physics
from wua_chacha.animation.skeleton import pose
from wua_chacha.tactics.units import Action, Order, Unit
from wua_chacha.tactics.wego import Battle
from wua_chacha.world.grid import WorldGrid
from wua_chacha.world.materials import Material


def test_defeated_skeleton_becomes_jointed_physical_limbs_with_debris():
    grid = WorldGrid(8, 4, 2)
    for x in range(8):
        for y in range(4):
            grid.set_voxel((x, y, 0), Material.FLOOR)
    wall = (5, 1, 1)
    grid.set_voxel(wall, Material.WALL)
    physics = Physics(grid, 1)
    a = Unit("a", 0, (2, 1, 1))
    b = Unit("b", 1, (3, 1, 1), hp=35)
    battle = Battle(grid, [a, b])
    a.plan.append(Order(Action.MELEE))
    assert pose("active", 0) == pose("idle")
    assert pose("active") != pose("idle")
    assert physics.limbs("b") == ()
    battle.start(enemy_ai=False)
    battle.step()
    battle.step()
    death, = [event for event in battle.step() if event.kind == "death"]
    physics.death(b, death.impulse)
    starting = physics.limbs("b")
    assert len(starting) == len(pose("idle")) == 6
    assert len(physics.space.constraints) == len(starting) - 1
    assert grid.occupant_at(b.cell) is None
    physics.advance(1 / 4)
    assert starting != physics.limbs("b")
    assert max(limb.end[0] for limb in physics.limbs("b")) < 5
    physics.damage(grid.damage_voxel(wall, 100))
    assert wall not in physics.walls and len(physics.fragments) == 1
