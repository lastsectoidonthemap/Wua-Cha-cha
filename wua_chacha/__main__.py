"""Run the world prototype with no window by default."""

import argparse

from .demo import ascii_slice, collapse_scenario, print_collapse_demo
from .world.generation import generate_world


def main() -> None:
    parser = argparse.ArgumentParser(description="Explore the Wua-Cha-cha voxel world.")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--width", type=int, default=40, help="map width (at least 20)")
    parser.add_argument("--depth", type=int, default=26, help="map depth (at least 20)")
    parser.add_argument("--storeys", type=int, default=2, help="number of generated storeys")
    parser.add_argument("--collapse-demo", action="store_true", help="use a single-support test structure")
    window = parser.add_mutually_exclusive_group()
    window.add_argument("--viewer", action="store_true", help="open the pygame slice inspector")
    window.add_argument("--render", action="store_true", help="open the four-camera ModernGL renderer")
    parser.add_argument("--sandbox", action="store_true", help="with --render, use the original free-camera sandbox")
    args = parser.parse_args()
    if args.sandbox and not args.render:
        parser.error("--sandbox requires --render")

    if args.collapse_demo:
        if not (args.viewer or args.render):
            print_collapse_demo()
            return
        grid, _ = collapse_scenario()
    else:
        try:
            grid = generate_world(args.width, args.depth, args.storeys, args.seed)
        except ValueError as exc:
            parser.error(str(exc))

    if args.render:
        from .rendering.app import run_renderer

        run_renderer(grid, tactical=not (args.sandbox or args.collapse_demo))
    elif args.viewer:
        from .viewer import run_viewer

        run_viewer(grid)
    else:
        print(f"Seed {args.seed}; . floor  # wall  H support  o cover  + door")
        for z in range(1, grid.size[2], 2):
            print(f"\nStorey {z // 2 + 1} (z={z})\n{ascii_slice(grid, z)}")


if __name__ == "__main__":
    main()
