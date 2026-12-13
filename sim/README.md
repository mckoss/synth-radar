# sim: synthetic test video

Blender renders of a car passing a roadside phone camera, with exact per-frame ground
truth, plus the scorer that turns detector boxes into speed and compares it with that truth.
Plan and results: [`../docs/sim-plan.md`](../docs/sim-plan.md).

| Path | What |
|---|---|
| `blender/` | Scene builder (`scene.py`), procedural car (`car.py`), motion (`motion.py`), and the render + ground-truth entry point (`render_pass.py`) |
| `scenarios/` | Clip definitions: camera, lanes, speeds |
| `score/estimate.py` | Range cues and the track fit. Pure Python, unit-tested |
| `score/detect.py` | Detector runner (YOLO26n, RF-DETR Nano) with a follow-the-car window |
| `score/run.py` | Scores a rendered scenario; writes `results.md`, `results.json` and plots |
| `out/` | Renders and results (git-ignored) |

## Run

Needs Blender (`brew install --cask blender`), `uv` and `ffmpeg`.

```sh
# Render every clip in a scenario (4K EEVEE, about 1 s per frame on the Mac Studio)
blender -b --factory-startup -P sim/blender/render_pass.py -- \
    --scenario sim/scenarios/s0.json --out sim/out/s0

# Score: ground-truth boxes, then each detector (detections are cached per clip)
cd sim && uv run python -m score.run out/s0 --video

# Tests (standard library only)
python3 -m unittest discover -s sim/tests
```

Useful `render_pass.py` flags: `--clip NAME`, `--frames 0,75`, `--scale 50` for previews, and
`--no-render` to rewrite `truth.json` alone.

## Ground truth (`truth.json`, one per clip)

- `camera`: focal length and principal point in pixels, position, and camera-to-world
  rotation (x right, y down, z forward).
- `car`: length, width (mirrors included), height, and `footprint`, the plan-view outline.
- `frames[]`: time, position along the road `s`, speed, range, the exact 2D box, and
  `in_frame`.
