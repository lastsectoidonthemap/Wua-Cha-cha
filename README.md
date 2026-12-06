# Wua-Cha-cha

A tactical roguelike prototype with destructible voxel terrain, four live
cameras, and a playable single-storey WEGO skirmish.

## Run

Use Python 3.11 or later. Run these commands from the repository root:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m wua_chacha --seed 42 --storeys 2
python -m wua_chacha --collapse-demo
python -m wua_chacha --render --seed 42
python -m pytest
```

The default mode prints one ASCII walking slice per storey, with no display
required. `--collapse-demo` removes the footing of a freestanding platform and
prints the resulting debris count and cleared floor. For all options, run
`python -m wua_chacha --help`.

The ModernGL renderer requires a desktop display and OpenGL 3.3 or newer.
`--render` starts in planning mode with a squad and a 2×2 hostile. Switch
between top-down, isometric, over-the-shoulder, and first-person with **1–4**.
The last two cameras follow the selected unit; switches preserve world state.

| Control | Action |
| --- | --- |
| **Tab** / click an ally | Select a unit |
| **Left-click** an empty tile in top-down or iso | Append a waypoint and its path |
| **Right-click** toward a tile / **Q, E** | Set the last waypoint or action's facing; with an empty plan, add a turn order |
| **C** | Toggle ready/crouch on the current draft order |
| **M / P / R** | Queue melee / parry / ranged shot along the planned facing |
| **I / J / K / L** | Queue a north / west / south / east dodge without changing facing |
| **.** / **X** | Queue a wait / clear this unit's timeline |
| **Space** | Commit both sides' plans; during execution, pause/resume |
| **Esc** | Quit |

The HUD shows 18 slots (180 ms each) and the next execution tick. Each move
step uses one slot; melee reserves seven (two wind-up, two active, three
recovery). Queue parries and dodges immediately before an expected hit:
their windows last two ticks, and dodge costs three stamina. Cyan floor tiles
show team visibility (bright focus, dim periphery); enemies outside it are
hidden. Gold lines show the selected route, colored markers indicate actions,
and red squares show each visible hostile's actual footprint.

For the original free-movement voxel browser, use `--render --sandbox`.
**WASD** steps, **Q/E** turns, **Page Up/Down** selects a storey, and a
top-down left-click deals 50 voxel damage. `--render --collapse-demo` also
opens sandbox mode; click the exposed support three times to see it collapse.

For a separate pygame slice inspector, run `python -m wua_chacha --viewer`. Use **Up/Down**
to change voxel slices, left-click a voxel to deal 50 damage, and press **Esc**
to quit. To try a visible collapse, run
`python -m wua_chacha --viewer --collapse-demo`, go down to z=0, and click the
orange support three times. Go up to z=2 to inspect the cleared slab.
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
│   ├── test_animation.py
│   ├── test_generation.py
│   ├── test_gl_context.py
│   ├── test_grid.py
│   ├── test_rendering.py
│   ├── test_tactics.py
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
    │   ├── __init__.py
    │   ├── app.py           # SDL window and keyboard/mouse input
    │   ├── billboard.py     # Camera-facing procedural sprites
    │   ├── camera.py        # View/projection transforms and voxel picking
    │   ├── context.py       # GLX and EGL window context attachment
    │   ├── mesh.py          # Exposed faces and dirty-chunk tracking
    │   ├── overlay.py       # Tactical world geometry and HUD
    │   ├── scene.py         # GPU buffers and drawing
    │   ├── tactical.py      # Interactive WEGO session
    │   └── shaders/
    │       ├── billboard.frag
    │       ├── billboard.vert
    │       ├── flat.frag
    │       ├── flat.vert
    │       ├── hud.frag
    │       ├── hud.vert
    │       ├── voxel.frag
    │       └── voxel.vert
    ├── tactics/
    │   ├── __init__.py
    │   ├── combat.py
    │   ├── navigation.py
    │   ├── scenario.py
    │   ├── units.py
    │   ├── vision.py
    │   └── wego.py
    └── animation/
        ├── __init__.py
        ├── ragdoll.py
        ├── skeleton.json
        └── skeleton.py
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

The skirmish uses a conservative occupancy rule: conflicting destinations
fail for all participants, and units cannot swap through occupied cells on
the same tick. Damage is committed after all attacks on that tick, so mutual
knockouts are possible. Ragdolls and voxel fragments are simulated on the
ground plane and collide with wall voxels; gravity between storeys is not
simulated. Enemy AI picks visible targets and plans a route and attacks at
commit time, without replanning mid-turn.