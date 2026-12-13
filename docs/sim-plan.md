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
| **S0: math check** (days) | EEVEE renders of one car approaching and receding, at constant speed and with acceleration. RF-DETR Nano and YOLO26n → tracks → `1/w` fit and v(t) | Speed within ±2 % of ground truth with known dimensions on clean renders; pipeline end to end |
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
