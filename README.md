# Wua-Cha-cha

A tactical roguelike prototype. Steps 1–2 deliver the project scaffold, a
destructible voxel world, and seeded procedural generation. This is a runnable
world sandbox, not yet a playable tactical game.

## Run

Use Python 3.11 or later. Run these commands from the repository root:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m wua_chacha --seed 42 --storeys 2
python -m wua_chacha --collapse-demo
python -m pytest
```

The default mode prints one ASCII walking slice per storey, with no display
required. `--collapse-demo` removes the footing of a freestanding platform and
prints the resulting debris count and cleared floor. For all options, run
`python -m wua_chacha --help`.

For a windowed debug view, run `python -m wua_chacha --viewer`. Use **Up/Down**
to change voxel slices, left-click a voxel to deal 50 damage, and press **Esc**
to quit. To try a visible collapse, run
`python -m wua_chacha --viewer --collapse-demo`, go down to z=0, and click the
orange support three times. Go up to z=2 to inspect the cleared slab. This is a
pygame slice inspector; it does not implement the Step 3 multi-camera renderer.
CairoSVG requires the system Cairo runtime (for example, `libcairo2` on Ubuntu);
no OpenGL context or Cairo runtime is needed for the headless demos themselves.

## Project layout

```text
.
├── .gitignore
├── README.md
├── requirements.txt
├── tests/
│   ├── test_cli.py
│   ├── test_generation.py
│   ├── test_grid.py
│   └── test_viewer.py
└── wua_chacha/
    ├── __init__.py
    ├── __main__.py
    ├── demo.py
    ├── viewer.py
    ├── world/
    │   ├── __init__.py
    │   ├── generation.py
    │   ├── grid.py
    │   └── materials.py
    ├── rendering/
    │   └── __init__.py      # Step 3: ModernGL cameras and billboards
    ├── tactics/
    │   └── __init__.py      # Step 4: vision, pathfinding, WEGO and combat
    └── animation/
        └── __init__.py      # Step 4: JSON skeletons and Pymunk ragdolls
```

## World model

- `WorldGrid` exposes `(x, y, z)` coordinates and stores material IDs and
  per-voxel HP in NumPy arrays ordered `[z, y, x]`. `layer(z)` returns a
  detached `[y, x]` snapshot. Every material other than air can take damage
  and blocks entity occupancy.
- Walls, floors, and supports carry loads. A six-neighbor flood fill from
  structural voxels at z=0 decides which structure stays. Doors and cover
  never carry loads; above ground they need supported structure immediately
  below. Lethal voxel damage automatically clears disconnected material and
  returns `Debris` records for future physics. This is connectivity, not a
  stress or weight simulation. `set_voxel` is a construction primitive; call
  `resolve_collapse()` after manual terrain edits.
- `Occupant(origin, size)` represents a rectangular volume, including 1×1,
  2×2, and 3×3 footprints. `can_place` checks the full body plus footing and
  can ignore the moving entity; `occupant_at` resolves any occupied cell to
  its entity. `move` updates the whole footprint only if the destination is
  valid. If terrain collapses under an entity, it remains registered and
  `has_footing` reports the loss; falling, swept movement, and hit resolution
  belong to the later simulation.
- `generate_world` uses seeded tcod BSP leaves as room chunks and joins
  sibling areas with corridors. Layouts include storage and maintenance
  prefabs, cellular-automata caverns filtered to a connected region using tcod
  pathfinding, and destructible door voxels at corridor thresholds. Storeys
  use floor slabs at even z and room voxels at odd z. Door opening, stairs,
  and unit traversal between storeys are not implemented yet.