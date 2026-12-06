import numpy as np
import pytest

from wua_chacha.tactics.combat import Frame, in_arc, swing_frame
from wua_chacha.tactics.navigation import find_path
from wua_chacha.tactics.units import Action, Order, Stance, Unit
from wua_chacha.tactics.vision import FOCUSED, PERIPHERAL, seen, vision
from wua_chacha.tactics.wego import Battle, Phase
from wua_chacha.world.grid import WorldGrid
from wua_chacha.world.materials import Material


def arena(width=12, depth=8):
    grid = WorldGrid(width, depth, 2)
    for y in range(depth):
        for x in range(width):
            grid.set_voxel((x, y, 0), Material.FLOOR)
    return grid


def test_tcod_vision_distinguishes_focus_periphery_blind_spot_and_occlusion():
    grid = arena()
    unit = Unit("eye", 0, (3, 4, 1), facing=(1, 0))
    mask = vision(grid, unit)
    assert mask[4, 8] == FOCUSED
    assert mask[6, 4] == PERIPHERAL
    assert mask[4, 2] == mask[7, 3] == 0
    assert seen(Unit("2x2", 1, (4, 5, 1), (2, 2, 1)), mask)
    grid.set_voxel((5, 4, 1), Material.WALL)
    assert vision(grid, unit)[4, 8] == 0
    unit.facing = (-1, 0)
    assert vision(grid, unit)[4, 2] == FOCUSED


def test_tcod_path_respects_full_clearance_and_footing():
    grid = arena(8, 6)
    for y in (0, 1, 3, 4, 5):
        grid.set_voxel((4, y, 1), Material.WALL)
    human = Unit("human", 0, (1, 2, 1))
    mech = Unit("mech", 0, (1, 2, 1), (2, 2, 1))
    goal = (5, 2, 1)
    assert (4, 2, 1) in find_path(grid, human, human.cell, goal)
    assert find_path(grid, mech, mech.cell, goal) == []
    grid.set_voxel((4, 3, 1), Material.AIR)
    assert find_path(grid, mech, mech.cell, goal)[-1] == goal
    grid.set_voxel((4, 3, 0), Material.AIR)
    assert find_path(grid, mech, mech.cell, goal) == []


def test_wego_rejects_shared_footprint_and_pause_does_not_advance():
    grid = arena()
    a = Unit("a", 0, (1, 2, 1), facing=(0, -1))
    b = Unit("b", 0, (3, 2, 1))
    battle = Battle(grid, [a, b], turn_ticks=2)
    assert battle.waypoint("a", (2, 2, 1), (0, -1), Stance.CROUCH)
    assert battle.waypoint("b", (2, 2, 1), (1, 0), Stance.READY)
    assert battle.add("a", Order(Action.MOVE, (1, 1, 1)))
    battle.start(enemy_ai=False)
    battle.paused = True
    assert battle.step() == [] and battle.tick == 0
    battle.paused = False
    battle.step()
    assert (a.cell, b.cell) == ((1, 2, 1), (3, 2, 1))
    assert a.stance == Stance.CROUCH and a.facing == (0, -1)
    battle.step()
    assert a.cell == (1, 1, 1) and a.facing == (0, -1)
    assert battle.phase == Phase.PLAN and not a.plan


def test_windup_active_recovery_and_double_ko_resolve_simultaneously():
    assert [swing_frame(age) for age in range(8)] == [
        Frame.WINDUP, Frame.WINDUP, Frame.ACTIVE, Frame.ACTIVE,
        Frame.RECOVERY, Frame.RECOVERY, Frame.RECOVERY, None,
    ]
    grid = arena()
    a = Unit("a", 0, (2, 2, 1), hp=38)
    b = Unit("b", 1, (3, 2, 1), facing=(-1, 0), hp=38)
    battle = Battle(grid, [a, b])
    for unit in (a, b):
        battle.add(unit.name, Order(Action.MELEE))
    assert in_arc(grid, a, b) and not in_arc(grid, a, b, (-1, 0))
    battle.start(enemy_ai=False)
    battle.step()
    battle.step()
    assert a.hp == b.hp == 38
    assert {event.unit for event in battle.step() if event.kind == "death"} == {"a", "b"}
    assert grid.occupant_at(a.cell) is None
    assert grid.occupant_at(b.cell) is None


def test_directional_parry_cancels_swing_and_blocked_dodge_still_evades():
    for action in (Action.PARRY, Action.DODGE):
        grid = arena()
        grid.set_voxel((4, 2, 1), Material.WALL)
        a = Unit("a", 0, (2, 2, 1))
        b = Unit("b", 1, (3, 2, 1), facing=(-1, 0))
        battle = Battle(grid, [a, b])
        battle.add("a", Order(Action.MELEE))
        b.plan.extend([Order(), Order(), Order(action, direction=(1, 0))])
        battle.start(enemy_ai=False)
        battle.step()
        battle.step()
        events = battle.step()
        battle.step()
        assert b.hp == 60 and b.cell == (3, 2, 1)
        if action == Action.PARRY:
            assert a.swing == -1 and any(event.kind == "parry" for event in events)
        else:
            assert b.stamina == 3 and any(event.kind == "evade" for event in events)


def test_knockback_moves_occupancy_and_ranged_ray_destroys_wall():
    grid = arena()
    grid.set_voxel((5, 2, 1), Material.WALL)
    a = Unit("a", 0, (2, 2, 1))
    b = Unit("b", 1, (3, 2, 1))
    c = Unit("c", 0, (8, 2, 1), facing=(-1, 0))
    battle = Battle(grid, [a, b, c])
    a.plan.append(Order(Action.MELEE))
    c.plan.extend([Order(Action.SHOOT), Order(Action.SHOOT)])
    battle.start(enemy_ai=False)
    assert not any(event.debris for event in battle.step())
    assert any(event.debris for event in battle.step())
    battle.step()
    assert grid.material_at((5, 2, 1)) == Material.AIR
    assert grid.occupant_at((4, 2, 1)) == "b"
    assert b.hp == 22


def test_visibility_union_does_not_include_unseen_enemy():
    grid = arena()
    a = Unit("a", 0, (4, 4, 1))
    b = Unit("b", 1, (1, 4, 1), (2, 2, 1))
    battle = Battle(grid, [a, b])
    assert not seen(b, battle.visibility(1))
    a.facing = (-1, 0)
    np.testing.assert_array_equal(battle.visibility(1), vision(grid, a))
    assert seen(b, battle.visibility(1))


def test_waypoint_starts_from_last_affordable_dodge():
    grid = arena()
    unit = Unit("a", 0, (2, 2, 1), stamina=3)
    battle = Battle(grid, [unit])
    for _ in range(2):
        battle.add(unit.name, Order(Action.DODGE, direction=(1, 0)))
    goal = (6, 2, 1)
    assert battle.waypoint(unit.name, goal, (1, 0), Stance.READY)

    battle.start(enemy_ai=False)
    for _ in range(len(unit.plan)):
        battle.step()
    assert unit.cell == goal
    assert unit.stamina == 0


def test_bulwark_routes_to_offset_attack_position_when_aligned_anchors_are_blocked():
    grid = arena()
    for wall in ((4, 3, 1), (8, 3, 1), (7, 2, 1), (7, 4, 1)):
        grid.set_voxel(wall, Material.WALL)
    player = Unit("player", 0, (6, 3, 1), hp=100)
    bulwark = Unit("bulwark", 1, (2, 4, 1), (2, 2, 1))
    battle = Battle(grid, [player, bulwark])
    assert find_path(grid, bulwark, bulwark.cell, (4, 4, 1)) == [(3, 4, 1), (4, 4, 1)]
    assert seen(player, vision(grid, bulwark))

    battle.start()
    assert [order.destination for order in bulwark.plan if order.action == Action.MOVE] == [(3, 4, 1), (4, 4, 1)]
    for _ in range(5):
        battle.step()
    assert player.hp == 62


@pytest.mark.parametrize(("blockers", "expected_hp"), [
    ((), 22),
    (((3, 2, 1),), 60),
    (((3, 2, 1), (2, 3, 1)), 60),
])
def test_melee_cannot_pass_through_a_solid_diagonal_corner(blockers, expected_hp):
    grid = arena()
    for wall in blockers:
        grid.set_voxel(wall, Material.WALL)
    attacker = Unit("a", 0, (2, 2, 1))
    target = Unit("b", 1, (3, 3, 1))
    battle = Battle(grid, [attacker, target])
    battle.add(attacker.name, Order(Action.MELEE))
    battle.start(enemy_ai=False)
    for _ in range(4):
        battle.step()
    assert target.hp == expected_hp, blockers
