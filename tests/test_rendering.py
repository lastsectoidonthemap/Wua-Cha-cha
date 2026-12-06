import moderngl
import numpy as np
import pygame
import pytest

from wua_chacha.demo import collapse_scenario
from wua_chacha.rendering.camera import Pilot, View, build_camera, pick_top_down
from wua_chacha.rendering.mesh import ChunkMeshes
from wua_chacha.rendering.overlay import Geometry, HUD_HEIGHT, Overlay
from wua_chacha.rendering.scene import Scene
from wua_chacha.world.grid import WorldGrid
from wua_chacha.world.materials import Material


def _pixel(camera, point, size):
    clip = camera.transform @ np.array((*point, 1))
    x, y = clip[:2] / clip[3]
    return int((x + 1) * size[0] / 2), int((1 - y) * size[1] / 2)


def test_cameras_have_distinct_matrices_and_tactical_picking_respects_cutaway():
    grid = WorldGrid(8, 6, 4)
    grid.set_voxel((1, 2, 0), Material.FLOOR)
    grid.set_voxel((1, 2, 1), Material.WALL)
    grid.set_voxel((1, 2, 2), Material.FLOOR)
    pilot = Pilot((4, 3, 1))
    size = (800, 600)
    cameras = {mode: build_camera(grid, mode, pilot, size[0] / size[1], 1) for mode in View}
    assert len({camera.transform.tobytes() for camera in cameras.values()}) == 4
    for camera in cameras.values():
        assert np.isfinite(camera.transform).all()
        np.testing.assert_allclose(np.dot(camera.right, camera.up), 0, atol=1e-7)

    first = cameras[View.FIRST_PERSON]
    third = cameras[View.THIRD_PERSON]
    np.testing.assert_allclose(first.eye, (4.5, 3.5, 1.72))
    assert np.dot(third.eye - first.eye, pilot.forward) < 0
    assert third.eye[2] > first.eye[2]

    tactical = cameras[View.TOP_DOWN]
    pixel = _pixel(tactical, (1.5, 2.5, 2), size)
    east = _pixel(tactical, (2.5, 2.5, 2), size)
    south = _pixel(tactical, (1.5, 3.5, 2), size)
    assert east[0] > pixel[0] and south[1] > pixel[1]
    assert pick_top_down(grid, tactical, pixel, size, 1) == (1, 2, 1)
    assert pick_top_down(grid, tactical, pixel, size, 0) == (1, 2, 0)
    assert pick_top_down(grid, tactical, (0, 0), size, 1) is None


def test_cross_chunk_shared_faces_and_damage_are_rebuilt_only_where_needed():
    grid = WorldGrid(6, 1, 2)
    left, right = (1, 0, 0), (2, 0, 0)
    grid.set_voxel(left, Material.FLOOR)
    grid.set_voxel(right, Material.FLOOR)
    chunks = ChunkMeshes(grid, cutaway=1, chunk_size=2)
    initial = chunks.rebuild_dirty()
    assert [mesh.indices.size for mesh in initial.values()] == [30, 30, 0]
    mesh = initial[(0, 0, 0)]
    triangles = mesh.vertices[mesh.indices.reshape(-1, 3), :3]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    np.testing.assert_array_equal(normals, mesh.vertices[mesh.indices[::3], 3:6])

    chunks.apply_damage(grid.damage_voxel(right, 10))
    assert chunks.rebuild_dirty() == {}
    chunks.apply_damage(grid.damage_voxel(right, 50))
    rebuilt = chunks.rebuild_dirty()
    assert {key: mesh.indices.size for key, mesh in rebuilt.items()} == {
        (0, 0, 0): 36, (1, 0, 0): 0,
    }


def test_cutaway_exposes_top_faces_and_collapse_invalidates_upper_chunks():
    grid, anchor = collapse_scenario()
    chunks = ChunkMeshes(grid, cutaway=0, chunk_size=2)
    low = chunks.rebuild_dirty()
    assert sum(mesh.indices.size for mesh in low.values()) == 36
    chunks.set_cutaway(3)
    high = chunks.rebuild_dirty()
    assert high[(1, 1, 1)].indices.size > 0
    chunks.apply_damage(grid.damage_voxel(anchor, grid.hp_at(anchor)))
    rebuilt = chunks.rebuild_dirty()
    assert (1, 1, 1) in rebuilt
    assert all(not mesh.indices.size for mesh in rebuilt.values())


def test_egl_scene_draws_all_views_and_removes_destroyed_mesh():
    try:
        ctx = moderngl.create_standalone_context(require=330, backend="egl")
    except (OSError, ValueError, ImportError) as exc:
        pytest.skip(f"EGL unavailable: {exc}")
    fbo = ctx.simple_framebuffer((128, 96))
    fbo.use()
    grid, anchor = collapse_scenario()
    scene = Scene(ctx, grid, cutaway=3)
    pilot = Pilot((2, 2, 3))
    try:
        frames = set()
        for mode in View:
            camera = build_camera(grid, mode, pilot, 128 / 96, 3)
            scene.draw(camera, mode, pilot, Pilot((2, 1, 3)))
            frame = fbo.read()
            assert np.unique(np.frombuffer(frame, dtype=np.uint8).reshape(-1, 3), axis=0).shape[0] > 2
            frames.add(frame)
        assert len(frames) == 4
        scene.meshes.apply_damage(grid.damage_voxel(anchor, grid.hp_at(anchor)))
        scene.draw(build_camera(grid, View.TOP_DOWN, pilot, 128 / 96, 3), View.TOP_DOWN, None, None)
        assert not scene.chunks
        assert len(set(np.frombuffer(fbo.read(), dtype=np.uint8).reshape(-1, 3).tobytes()[::3])) == 1
    finally:
        scene.release()
        fbo.release()
        ctx.release()


def test_egl_overlay_draws_geometry_and_controls_to_framebuffer():
    try:
        ctx = moderngl.create_standalone_context(require=330, backend="egl")
    except (OSError, ValueError, ImportError) as exc:
        pytest.skip(f"EGL unavailable: {exc}")
    pygame.font.init()
    fbo = ctx.simple_framebuffer((384, 384))
    fbo.use()
    fbo.clear()
    overlay = Overlay(ctx, 384)
    try:
        camera = build_camera(WorldGrid(4, 4, 2), View.TOP_DOWN, Pilot((1, 1, 1)), 384 / (384 - HUD_HEIGHT), 1)
        geo = Geometry()
        geo.tile(1, 1, 1, (1, 0, 0, 1))
        ctx.viewport = (0, HUD_HEIGHT, 384, 384 - HUD_HEIGHT)
        overlay.draw(camera, geo)
        overlay.controls("PLAN", "Timeline", "Notice", (245, 192, 90))
        pixels = np.frombuffer(fbo.read(), dtype=np.uint8).reshape(384, 384, 3)
        assert np.any(pixels[HUD_HEIGHT:, :, 0] == 255)
        assert np.any(pixels[:HUD_HEIGHT, :, 0] == 245)
    finally:
        overlay.release()
        fbo.release()
        ctx.release()
        pygame.font.quit()
