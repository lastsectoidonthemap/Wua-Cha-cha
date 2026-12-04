import numpy as np
import pytest
import tcod.path

from wua_chacha.world.generation import generate_world
from wua_chacha.world.materials import Material


def test_seeded_storeys_contain_connected_rooms_and_prefabs():
    grid = generate_world(seed=42)
    same_seed = generate_world(seed=42)
    other_seed = generate_world(seed=43)
    assert grid.size == (40, 26, 4)
    assert grid.resolve_collapse() == ()
    for slab in (0, 2):
        assert np.all(grid.layer(slab) == Material.FLOOR)
        storey = grid.layer(slab + 1)
        np.testing.assert_array_equal(storey, same_seed.layer(slab + 1))
        assert not np.array_equal(storey, other_seed.layer(slab + 1))
        assert set(np.unique(storey)) == set(Material) - {Material.FLOOR}
        assert np.all(storey[[0, -1], :] == Material.WALL)
        assert np.all(storey[:, [0, -1]] == Material.WALL)

        traversable = (storey == Material.AIR) | (storey == Material.DOOR)
        graph = tcod.path.SimpleGraph(cost=traversable.astype(np.int8), cardinal=1, diagonal=0)
        pathfinder = tcod.path.Pathfinder(graph)
        first = np.argwhere(traversable)[0]
        pathfinder.add_root((int(first[0]), int(first[1])))
        pathfinder.resolve()
        assert np.all(pathfinder.distance[traversable] < np.iinfo(pathfinder.distance.dtype).max)
    assert not np.array_equal(grid.layer(1), grid.layer(3))


@pytest.mark.parametrize("options", [{"width": 19}, {"depth": 0}, {"storeys": 0}, {"seed": -1}])
def test_rejects_invalid_dimensions_and_seed(options):
    with pytest.raises(ValueError):
        generate_world(**options)


def test_minimum_non_square_map():
    grid = generate_world(width=20, depth=31, storeys=1, seed=0)
    assert grid.size == (20, 31, 2)
    assert grid.layer(1).shape == (31, 20)
    assert grid.resolve_collapse() == ()
