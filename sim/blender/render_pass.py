"""Render one scenario file's clips and write exact per-frame ground truth.

    blender -b --factory-startup -P sim/blender/render_pass.py -- \
        --scenario sim/scenarios/s0.json --out sim/out/s0 [--clip NAME] [--frames 0,75] [--scale 50]

Each clip gets `frames/NNNN.png` and `truth.json` under `<out>/<clip>/`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import car as car_mod  # noqa: E402
import scene as scene_mod  # noqa: E402
from motion import Motion  # noqa: E402


def car_points(parts, depsgraph):
    """World-space vertices of every car part, modifiers applied."""
    points = []
    for obj in parts:
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        mw = ev.matrix_world
        points += [mw @ v.co for v in mesh.vertices]
        ev.to_mesh_clear()
    return points


def to_pixel(scene, cam, point):
    u, v, depth = world_to_camera_view(scene, cam, point)
    r = scene.render
    return u * r.resolution_x, (1.0 - v) * r.resolution_y, depth


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--clip", help="render only this clip")
    ap.add_argument("--frames", help="comma-separated frame indices (default: all)")
    ap.add_argument("--scale", type=int, default=100, help="resolution percentage (previews)")
    ap.add_argument("--samples", type=int, default=16)
    ap.add_argument("--no-render", action="store_true", help="write truth.json only")
    args = ap.parse_args(argv)

    cfg = json.loads(Path(args.scenario).read_text())
    cam_cfg = cfg["camera"]
    only = {int(x) for x in args.frames.split(",")} if args.frames else None

    for clip in cfg["clips"]:
        if args.clip and clip["name"] != args.clip:
            continue
        scene_mod.reset()
        scene = bpy.context.scene
        scene_mod.build_road(cfg["road"]["lane_width"], cfg["road"]["shoulder"])
        scene_mod.build_clutter(lane_width=cfg["road"]["lane_width"], shoulder=cfg["road"]["shoulder"])
        scene_mod.build_sky()
        cam = scene_mod.build_camera(cam_cfg)
        scene_mod.setup_render(args.samples)
        scene.render.resolution_percentage = args.scale
        root, parts = car_mod.build_car(tuple(cfg["car"].get("color", (0.55, 0.06, 0.05))))
        # Heading +1 drives along +Y (the car's own forward axis); -1 turns it round.
        root.rotation_euler = (0.0, 0.0, 0.0 if clip["heading"] > 0 else 3.141592653589793)

        motion = Motion.from_clip(clip)
        fps = cam_cfg["fps"]
        n_frames = int(round(clip["duration"] * fps)) + 1
        out_dir = Path(args.out) / clip["name"]
        (out_dir / "frames").mkdir(parents=True, exist_ok=True)

        bpy.context.view_layer.update()
        # Car size as built, mirrors included: the "known dimensions" for scoring.
        local = [root.matrix_world.inverted() @ p
                 for p in car_points(parts, bpy.context.evaluated_depsgraph_get())]
        from mathutils.geometry import convex_hull_2d

        flat = [(p.x, p.y) for p in local]
        mid_y = (max(p.y for p in local) + min(p.y for p in local)) / 2
        dims = {
            # Plan-view outline (x right, y forward) about the car's centre.
            "footprint": [[flat[k][0], flat[k][1] - mid_y] for k in convex_hull_2d(flat)],
            "length": max(p.y for p in local) - min(p.y for p in local),
            "width": max(p.x for p in local) - min(p.x for p in local),
            "height": max(p.z for p in local),
            "body_width": car_mod.BODY_WIDTH,
        }
        # Camera-to-world rotation in the OpenCV convention (x right, y down, z forward).
        r_cv = cam.matrix_world.to_3x3() @ Matrix(((1, 0, 0), (0, -1, 0), (0, 0, -1)))
        scale = args.scale / 100.0
        truth = {
            "clip": clip,
            "camera": {
                "f_px": cam_cfg["f_px"] * scale,
                "cx": cam_cfg["width"] * scale / 2,
                "cy": cam_cfg["height"] * scale / 2,
                "width": int(cam_cfg["width"] * scale),
                "height": int(cam_cfg["height"] * scale),
                "fps": fps,
                "position": list(cam.matrix_world.translation),
                "rotation_cv": [list(row) for row in r_cv],
            },
            "road_dir": [0.0, 1.0, 0.0],
            "car": dims,
            "frames": [],
        }

        for i in range(n_frames):
            t = i / fps
            s = motion.position(t)
            root.location = (clip["lane_x"], s, 0.0)
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            px = [to_pixel(scene, cam, p) for p in car_points(parts, deps)]
            xs, ys = [p[0] for p in px], [p[1] for p in px]
            box = [min(xs), min(ys), max(xs), max(ys)]
            w, h = truth["camera"]["width"], truth["camera"]["height"]
            centre = Vector((clip["lane_x"], s, 0.0))
            truth["frames"].append({
                "i": i,
                "t": t,
                "s": s,
                "speed": motion.speed(t),
                "range": (centre - cam.matrix_world.translation).length,
                "box": box,
                "in_frame": box[0] >= 0 and box[1] >= 0 and box[2] <= w and box[3] <= h
                and min(p[2] for p in px) > 0,
            })
            if not args.no_render and (only is None or i in only):
                scene.render.filepath = str(out_dir / "frames" / f"{i:04d}.png")
                bpy.ops.render.render(write_still=True)

        (out_dir / "truth.json").write_text(json.dumps(truth, indent=1))
        print(f"[sim] {clip['name']}: {n_frames} frames, car {dims}")


main()
