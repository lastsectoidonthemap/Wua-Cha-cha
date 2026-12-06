import pytest

from wua_chacha.world.grid import Debris, Occupant, WorldGrid
from wua_chacha.world.materials import Material


def test_damage_and_collapse_keep_grounded_structure():
    grid = WorldGrid(5, 3, 4)
    anchor = (0, 1, 0)
    beam = (0, 1, 1)
    slab = (1, 1, 1)
    crate = (1, 1, 2)
    other = (4, 1, 0)
    for coord, material in (
        (anchor, Material.SUPPORT), (beam, Material.SUPPORT),
        (slab, Material.FLOOR), (crate, Material.COVER), (other, Material.WALL),
    ):
        grid.set_voxel(coord, material)

    assert grid.resolve_collapse() == ()
    result = grid.damage_voxel(beam, 40)
    assert result.hp_remaining == 100
    assert result.destroyed is None
    assert result.collapsed == ()

    result = grid.damage_voxel(anchor, 200)
    assert result.hp_remaining == 0
    assert result.destroyed == Debris(anchor, Material.SUPPORT)
    assert result.collapsed == (
        Debris(beam, Material.SUPPORT), Debris(slab, Material.FLOOR),
        Debris(crate, Material.COVER),
    )
    for coord in (anchor, beam, slab, crate):
        assert grid.material_at(coord) == Material.AIR
        assert grid.hp_at(coord) == 0
    assert grid.material_at(other) == Material.WALL
    assert grid.damage_voxel(anchor, 1).hp_remaining == 0
    assert grid.resolve_collapse() == ()


def test_collapse_uses_faces_and_preserves_an_alternate_load_path():
    grid = WorldGrid(5, 1, 2)
    for x in (0, 2):
        grid.set_voxel((x, 0, 0), Material.SUPPORT)
    for x in (0, 1, 2, 3):
        grid.set_voxel((x, 0, 1), Material.FLOOR)
    assert grid.damage_voxel((0, 0, 0), 140).collapsed == ()
    result = grid.damage_voxel((3, 0, 1), 60)
    assert result.collapsed == ()
    grid.set_voxel((4, 0, 0), Material.COVER)
    grid.set_voxel((4, 0, 1), Material.WALL)
    assert grid.resolve_collapse() == (Debris((4, 0, 1), Material.WALL),)
    grid.set_voxel((3, 0, 0), Material.SUPPORT)
    grid.set_voxel((4, 0, 1), Material.WALL)
    assert grid.resolve_collapse() == (Debris((4, 0, 1), Material.WALL),)


def test_multi_tile_occupancy_is_volume_based_and_moves_atomically():
    grid = WorldGrid(5, 4, 3)
    for y in range(4):
        for x in range(5):
            grid.set_voxel((x, y, 0), Material.FLOOR)
    mech = Occupant((0, 1, 1), (3, 3, 2))
    grid.place("mech", mech)
    grid.place("scout", Occupant((4, 1, 1)))
    assert grid.occupant_at((2, 3, 2)) == "mech"
    assert not grid.can_place(Occupant((2, 3, 1)))
    assert not grid.can_place(Occupant((4, 0, 1), (2, 2, 1)))

    with pytest.raises(ValueError):
        grid.move("mech", (2, 1, 1))
    assert grid.occupant("mech") == mech
    assert grid.occupant_at((0, 1, 1)) == "mech"
    assert grid.occupant_at((4, 1, 1)) == "scout"

    with pytest.raises(ValueError):
        grid.set_voxel((2, 3, 2), Material.WALL)
    grid.set_voxel((3, 3, 2), Material.WALL)
    assert not grid.can_place(Occupant((1, 1, 1), mech.size), ignore="mech")
    grid.set_voxel((3, 3, 2), Material.AIR)
    grid.move("mech", (1, 1, 1))
    assert grid.occupant_at((0, 1, 1)) is None
    assert grid.occupant_at((3, 3, 2)) == "mech"
    grid.remove("mech")
    assert grid.occupant_at((3, 3, 2)) is None


def test_missing_footing_and_negative_coordinates():
    grid = WorldGrid(2, 2, 2)
    for x, y in ((0, 0), (1, 0), (0, 1), (1, 1)):
        grid.set_voxel((x, y, 0), Material.FLOOR)
    unit = Occupant((0, 0, 1), (2, 2, 1))
    grid.place("unit", unit)
    grid.damage_voxel((1, 1, 0), 60)
    assert not grid.has_footing(unit)
    assert grid.occupant_at((1, 1, 1)) == "unit"
    assert not grid.can_place(Occupant((-1, 0, 1)))
    with pytest.raises(IndexError):
        grid.material_at((-1, 0, 0))
    layer = grid.layer(0)
    layer[0, 0] = Material.AIR
    assert grid.material_at((0, 0, 0)) == Material.FLOOR
