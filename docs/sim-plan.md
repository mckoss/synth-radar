# Synthetic video plan (CGI)

Render CGI video of the primary scenario, measure speed and plates on it against exact ground
truth, then move to real-world tests. The scenario: a viewer standing at the edge of the road
points a **Pixel 10 Pro** at a car **approaching or receding**. The app shows and saves the
car's **speed profile** v(t) with an error band, and its **plate text** when the plate is big
enough to read.

Related: [`../plan.md`](../plan.md) (measurement physics, §3; CARLA, §4.7) and
[`pwa-plan.md`](pwa-plan.md) (platform choice, model selection). Work happens on the **Mac
Studio**.

## 1. What synthetic video can and cannot prove

| Synthetic is exact for | Synthetic is only approximate for |
|---|---|
| Ground-truth speed profile, range, pose, box, mask, plate text and corners on every frame | How a detector trained on real photos places box edges on CGI cars |
| Estimator and tracker math, the v(t) fit under acceleration and braking | Plate OCR on real dirt, glare and reflective plates |
| Hand-shake compensation, rolling shutter, 1× vs 5×, pixels on target | Real sensor processing, haze, unusual lighting |
| Sweeps no field day could cover | Real-world failures nobody thought to model |

Box-edge bias limits accuracy (`plan.md` §3.1), and it is in the right-hand column. The sim
therefore has to be **checked against real footage** (§4), not just look convincing.

## 2. Tool: Blender

- **Blender**, scripted in Python (`bpy`), runs natively on the Mac Studio. Cycles gives
  physically based light, motion blur, a **rolling shutter** setting, and exact focal
  length and sensor size. EEVEE renders in seconds per frame for quick passes.
- Assets: Poly Haven environments and sky lighting (CC0); car models with true dimensions
  from BlenderKit or Sketchfab (check each license, keep a credits file). Scale every
  car to its spec sheet.
- **Not CARLA** for now: it needs an NVIDIA GPU on Linux or Windows (a rented cloud machine).
  Revisit for dense traffic.
- **Not AI video generators** (Veo, Sora and similar): no true speed or geometry, so nothing to
  measure against.

## 3. Matching the Pixel 10 Pro and a handheld phone

| Layer | What to model | Source of values |
|---|---|---|
| Lenses | 1× main (≈2,660 px focal length at 4K) and 5× telephoto (≈12,000 px at 4K) | `plan.md` §3.1. Replace with the recorder's Camera2 calibration once it runs on the phone |
| Lens defects | Distortion, vignetting, slight color fringing (post-process) | Camera2 `LENS_DISTORTION`, checkerboard (`tools/calibrate_checkerboard.py`) |
| Capture modes | 4K30 and 1080p60 (native); 1080p30 (browser) | Recorder `camera_characteristics.json` |
| Exposure | Motion blur from shutter time; auto-exposure drift | Recorder `frames.jsonl` |
| Rolling shutter | Per-row readout skew | Camera2 `SENSOR_ROLLING_SHUTTER_SKEW` |
| Sensor and processing | Noise that grows in low light, sharpening, denoising | Fitted against real Pixel clips |
| Compression | H.264/HEVC at the phone's bitrate. Detectors are sensitive to it | Recorder `session.json` |
| Hand shake | **Replay real gyro logs** onto the virtual camera. Before any exist, use a model of 1–3°/s shake plus 10–30°/s re-aiming (`plan.md` §3.3) | Recorder `imu.csv` |
| Scene | Time of day, sun angle, overcast, wet road, car colors, clutter, a second car | Randomized per clip |
| Plates | Generic US 12 × 6 in plates, random text, reflectivity, dirt, tilt. Rear plate always, front plate sometimes | Generated; the text is ground truth |

Ground truth written per frame: camera pose, car pose and speed, 2D box, mask, wheel–ground
contacts, plate corners and text.

## 4. Proving the sim carries over: digital twin

1. Film a real test-fleet pass at a measured spot. Example: the Model Y at a GPS-logged 30 mph,
   with camera height and distance to the lane measured with a tape.
2. Rebuild that scene in Blender: same car dimensions, positions, speed and lens, and that
   pass's gyro log.
3. Run the same detector on both and compare: box jitter by range, detection confidence, the
   shape of the `1/w` curve, final speed error, and the range at which the plate becomes
   readable.
4. Agree on tolerances, for example jitter within 30 % and speed error within 1–2 points. If it
   matches, trust the sim for sweeps. If not, the gap shows which realism layer (§3) is missing.

Do this for the Spark and the Sprinter, approaching and receding, before relying on sweeps.

## 5. Measurement under test

Range comes from box size, `Z = f·W / w`, so **`1/w` is linear in time at constant speed**. Fit
over the whole track (1–3 s), never frame to frame: at 50 m on 1080p, a car's box grows only
~0.4 px per frame at 30 mph, well under detector jitter. Fit `1/w`, `1/h` and ground-plane range
(box bottom edge) separately and compare them. For v(t) under acceleration, use a smoother
(constant-acceleration model or a Kalman/RTS smoother) instead of one straight line. Score
each clip with known car dimensions, then again with class priors.

Plate readability, from `plan.md` §3.1: a plate is ~27 px wide at 30 m on 1× (likely too small)
and ~122 px on 5× (likely readable). The sim measures the real cut-off for each lens.

## 6. Phases

| Phase | Work | Exit |
|---|---|---|
| **S0: math check** (done, §8) | EEVEE renders of one car approaching and receding, at constant speed and with acceleration. RF-DETR Nano and YOLO26n → tracks → `1/w` fit and v(t) | Speed within ±2 % of ground truth with known dimensions on clean renders; pipeline end to end |
| **S1: realism** (1–2 weeks) | Cycles, the full camera layers of §3, hand shake, plates, scene randomization | Clips a detector treats like real video |
| **S2: digital twin** | One field afternoon with the test fleet; side-by-side comparison (§4) | Sim-vs-real within tolerance, or a list of the missing layers |
| **S3: sweeps and regression** | Speeds 15–60 mph, ranges 15–100 m, offsets 2–6 m, camera heights 1.3–1.7 m, cars, lenses, lighting, shake levels. A fixed small clip set plus cached detections run in CI | Accuracy map: where each lens and cue breaks down |
| **Real world** | Field tests guided by the S3 map | Accuracy target of `plan.md` §2 |

Render cost: EEVEE takes seconds per frame. Cycles at 4K takes tens of seconds to minutes per
frame, so roughly 1–2 h per 3 s clip. Realistic sweeps are overnight batches.

## 7. Repository layout

```
sim/
├── blender/      # scene builder, camera model, car and plate placement, ground-truth export
├── assets/       # git-ignored downloads; assets.json manifest + CREDITS.md checked in
├── post/         # camera emulation: distortion, noise, processing, compression
├── score/        # detect → track → fit → compare with ground truth; plots
└── out/          # git-ignored renders
```

Built so far: `sim/blender/` and `sim/score/`. See [`../sim/README.md`](../sim/README.md).

## 8. S0 result (2026-12-13)

Four 4K30 EEVEE clips at 1×, camera 1.5 m high on the right shoulder: a car approaching in the
far lane (6.8 m to the side) and receding in the near lane (3.2 m), each at a constant 30 mph
and under acceleration (braking from 45 mph at 3 m/s²; accelerating from 15 mph at 2.5 m/s²).
Ranges run from 80 m to 12 m. The car is procedural, with Tesla Model Y outside dimensions.
No blur, shake, noise or compression. The camera pose is known exactly.

Three cues each give range per frame; a weighted fit of position against time over the whole
track gives speed (a line at constant speed, a parabola under acceleration). Numbers are the
error in mean speed, and in brackets the worst error at any instant.

| Clip | Boxes | Height `f·H/h` | Ground (box bottom) | Width, true outline |
|---|---|---|---|---|
| approach 30 mph | exact | +0.02 % | −0.04 % | 0.00 % |
| | YOLO26n | −1.2 % | −0.03 % | −2.0 % |
| | RF-DETR Nano | −2.0 % | +0.03 % | −1.6 % |
| approach, braking | exact | −0.03 % (−0.07) | −0.04 % (−0.11) | 0.00 % (−0.02) |
| | YOLO26n | −3.3 % (−5.0) | −1.0 % (+4.8) | −0.9 % (−3.9) |
| | RF-DETR Nano | −2.9 % (−4.4) | −0.8 % (−1.1) | −2.1 % (−3.3) |
| recede 30 mph | exact | +0.07 % | +0.06 % | 0.00 % |
| | YOLO26n | −32 % | +1.5 % | −2.1 % |
| | RF-DETR Nano | −1.5 % | −0.9 % | +0.7 % |
| recede, accelerating | exact | +0.01 % (+0.23) | +0.01 % (+0.21) | −0.02 % (+0.05) |
| | YOLO26n | −55 % | +2.1 % (+2.8) | −4.0 % (−5.9) |
| | RF-DETR Nano | −1.5 % (−2.1) | −0.4 % (−3.3) | +0.8 % (+0.9) |

What it shows:

- **The math is right.** With exact boxes every cue is within 0.1 % at constant speed and
  0.25 % at any instant under acceleration.
- **Exit criterion (±2 % with known dimensions): met by the ground cue with RF-DETR Nano on
  all four clips** (mean error ≤ 0.9 %). The height and width cues land between −3 % and +1 %,
  so they miss it on some clips. Under acceleration, instantaneous errors reach 3–5 %.
- **Detector boxes run about 2 px large** on this car (both detectors, width and height). A
  fixed pixel excess is a bigger fraction of a distant car, which makes far ranges read short
  and biases the size cues by 1–3 %. The bottom edge is off by less than 1 px, which is why
  the ground cue does better. Whether real cars show the same excess is a question for the
  digital twin (S2); do not calibrate it away on CGI.
- **The width cue needs the car's outline, not its length and width.** From the roadside the
  box spans the width plus part of the length. Modelling the car as an L × W rectangle
  overshoots by 6–16 % even with exact boxes, because real corners are rounded. Treating the
  box as the width alone is off by up to 5 %. With the true plan-view outline it is exact.
  With class priors instead of a known model, expect the height and ground cues to carry the
  estimate.
- **YOLO26n is unreliable on this car from behind**: confidence 0.2–0.5, a third of the
  frames missed, and boxes that swallow background. RF-DETR Nano held the track on every
  frame. This is likely the procedural car, not YOLO; S1 should use a real car model before
  comparing detectors.
- **Detection needs crops.** A car at 80 m is 60 px wide in a 4K frame. Both detectors run on
  a window that follows the car at native resolution (`sim/score/detect.py`).

The ground cue used the exact camera height and pitch. Handheld, those are the weak inputs
(`plan.md` §3.3), so S1's shake and an unknown-height fit will test it properly.
