# Synth Radar: PWA option, platform choice and model selection

A phone-camera **radar gun**: a pedestrian on the shoulder points a phone along the road at a
car approaching or driving away, and the app estimates the car's speed with an honest error
band. It also draws a radar scope (PPI) of the tracked vehicles. Everything runs on the device,
in the browser, as an installable PWA.

**Status: the platform is not decided.** The repo holds both options: the Flutter/Android
recorder (`app/`, `packages/`, Phase 0 from October 2026) and this PWA (`web/`).
[`../plan.md`](../plan.md) is the native design and stays the reference for the measurement
physics: geometry (§3.1), scale cues (§3.2), handheld motion compensation (§3.3), human review
(§3.6), ground truth and test fleet (§4.6), and CARLA (§4.7). This document covers the platform
choice (§0), **what changes for a PWA** (§1–2), and model selection (§3), which applies to
either platform. The original Flutter commits are kept under tag `flutter-phase0`. Decisions
carried over unchanged:

- US only. Accuracy goal: ±3 mph at 95 % for 20–45 mph, tracking from ~80 m to 15 m; refuse
  to show a number when the band is wider than ±15 %.
- Licenses: the native plan said permissive only (Apache-2.0 / MIT / BSD). **Reopened:**
  Ultralytics YOLO (AGPL-3.0) is back on the table; see §3.3 for what that commits us to.
- Speed is the slope of a fit over the whole track, never a frame-to-frame difference.
  Systematic error (size priors, keypoint bias) dominates, not random noise.
- Test fleet: Tesla Model S, Tesla Model Y, Mercedes Sprinter, Chevy Spark.
- Training on the Mac Studio (PyTorch MPS).

---

## 0. Platform: PWA or Flutter/native

| | PWA (`web/`) | Flutter + Kotlin (`app/`, `packages/`) |
|---|---|---|
| Install and update | A link; updates on next launch; no store | APK from GitHub Releases now; Play Store / TestFlight later |
| iOS | Same code in Safari (iOS 26 for WebGPU) | Needs a Swift/AVFoundation camera plugin: real work |
| Lens intrinsics | Calibrate in the app per phone | Factory calibration from Camera2, per frame |
| Stabilization (EIS) | Can't turn it off; the browser decides | Off, so the geometry stays exact |
| IMU | ~60 Hz, separate clock; good for pitch only | ≥200 Hz on the frame clock; per-row rolling shutter correction |
| Telephoto, 4K/60 | Depends on browser and phone | Full control |
| ML acceleration | WebGPU / WASM; no NPU | LiteRT GPU / NPU delegates |
| Models (§3) | RF-DETR, YOLO, D-FINE via ONNX Runtime Web or LiteRT.js; **Mirage has no web build** | Same models via LiteRT; Mirage via the Cactus SDK |
| Already built | Shell, scope, geometry and tests (this PR) | Measurement recorder, calibration tools, CI and releases |
| Dev loop | Seconds, and you can debug on a laptop | Gradle/Flutter builds, debugging on a device |

**What decides it:** whether the browser can measure **well enough**. The physics in
`plan.md` says systematic error dominates, and the PWA gives up exactly the controls (factory
intrinsics, EIS off, synchronized gyro) that keep systematic error down. The scale cues that
matter most for approaching cars (track width, plate width) are nearly immune to rotation, so
the PWA may still get there.

**Suggested way to decide, cheaply:** run the PWA Phase 0 spike (§5) next to the native recorder
on the same passes of the test fleet. If the PWA's speed error is within about 1.5× of the
native pipeline's, take the PWA's reach and dev speed. If not, go native and keep `web/` as a
companion viewer for recorded clips and for review (§3.6 of `plan.md`). The estimator is written
as DOM-free TypeScript either way. If we go native it can be ported to C++, or run in the app
through a JS engine.

## 1. What a PWA gives up, and the counter for each

The native plan leaned on Camera2. In the browser that access is gone or partial, so the PWA
is a **bet that needs the Phase 0 spike to pay off**.

| Native capability (`plan.md`) | In the browser | Counter |
|---|---|---|
| Factory lens intrinsics (`LENS_INTRINSIC_CALIBRATION`) | Not exposed | One-time **in-app calibration** per phone and lens: checkerboard on screen or a known distance on the ground. Store a lens profile per `deviceId`. Ship a small table of known phones |
| Turn off electronic stabilization (EIS) | No control. Chrome/Android may or may not stabilize the `getUserMedia` stream; iOS decides itself | Measure in Phase 0. Lean on the cues that barely move under rotation: track width, plate width and box width (`plan.md` §3.3) |
| Gyro at ~400 Hz on the frame clock, per-row rolling shutter | `DeviceMotionEvent` at ~60 Hz, on a different clock. `requestVideoFrameCallback` gives frame times (`captureTime` in Chrome) | Use orientation only for pitch/horizon (slow-changing). Don't attempt per-row rolling-shutter correction. Weight the ground-plane cue lower in the error budget |
| Lock the 5× telephoto | Android Chrome: back cameras are often listed separately in `enumerateDevices`, with a `zoom` constraint. iOS Safari lists "Back Telephoto Camera" by label | Phase 0: confirm which lenses each target phone exposes and at what resolution |
| 4K30 / 1080p60 capture | Usually 1080p30 is offered and reliable; 4K and 60 fps depend on the phone | Accept 1080p30 for v1 and check whether that's enough pixels on target (`plan.md` §3.1 table, scaled by 0.5) |
| LiteRT on the GPU/NPU | WebGPU (Chrome Android, Safari 26 on iOS 26), WASM SIMD fallback. No NPU | Small models, 384–512 px input, inference in a Web Worker |
| Background recording | The camera stops when the PWA is backgrounded, especially on iOS | Not needed: the app is used in the foreground |

**Exit criterion for the PWA bet (end of Phase 0):** on the Pixel 10 Pro, and on an iPhone
running iOS 26, we get ≥15 fps detection at 512 px, a stable focal length after calibration,
and usable pitch from orientation. If not, fall back to native (Flutter, or Capacitor around
this code). The estimator stays portable either way (§3).

## 2. Tooling

| Concern | Choice | Why |
|---|---|---|
| App framework | **SvelteKit 3 + Svelte 5, static adapter**, TypeScript | Same stack as `letter-tracer`, already a proven installable PWA |
| Hosting | **GitHub Pages, built by GitHub Actions** (not from a branch) | Free HTTPS, which `getUserMedia` requires. The deploy job runs only after check, tests and build pass |
| Offline | Hand-written service worker (`web/src/service-worker/`): precache the shell, network-first for pages | Model weights are cached separately by the inference runtime (Cache Storage), not precached |
| Estimator and tracker | **DOM-free TypeScript** in `web/src/lib/radar/`, unit-tested with Vitest | Replaces `plan.md`'s C++ `core/`. The same code runs in the browser, in Node replay tests, and could run in a native shell later |
| Inference thread | Web Worker; transfer `VideoFrame` / `ImageBitmap` from `requestVideoFrameCallback` | Keeps the UI at 60 fps while the model runs at 15–30 |
| Evaluation harness | Node + Vitest replay of recorded clips and CARLA scenes against ground truth | Old plan §4.6–4.7, unchanged in spirit |
| Training/export | Mac Studio, PyTorch MPS → ONNX (and LiteRT if chosen) | Old plan §4.8 |

### 2.1 Inference runtime

| Runtime | Strengths | Weaknesses |
|---|---|---|
| **Transformers.js v4** (ONNX Runtime Web inside) | Fastest start: an RF-DETR WebGPU demo already exists; WebGPU + WASM fallback; handles weight download and caching | v4 was still tagged `next` on npm when last checked; pre/post-processing is generic |
| **ONNX Runtime Web** directly (`onnxruntime-web/webgpu`) | Full control of pre/post-processing, IO binding, fp16; any ONNX model | We write the tensor plumbing |
| **LiteRT.js** (Google, July 2026) | Same `.tflite` files the native plan targeted; WebGPU path; official Ultralytics YOLO export (AGPL, §3.3) | Newer; fewer non-Google models ready to go |
| MediaPipe Tasks Vision | Mature on mobile; EfficientDet-Lite0 in a day | Weak detector, closed model set |

**Recommendation:** start with **Transformers.js** to get RF-DETR Nano live on day one. In
Phase 0, benchmark the same model under raw ONNX Runtime Web and LiteRT.js on the target
phones, and keep the one that wins on measured fps. The `Detector` interface
(`web/src/lib/detect/types.ts`) means switching runtimes doesn't touch the rest of the app.

## 3. Model selection: detecting and sizing cars in real time

The job is not "what is in the picture" but **"where exactly is this car's footprint, every
frame"**. Precise box edges, wheel–ground contacts and plate corners turn into range and speed;
a 1 px bias on a 27 px plate is a 4 % speed error. Rank models on edge precision and fps first,
breadth of vocabulary last.

### 3.1 Candidates

| Role | Model | License | Browser path | Verdict |
|---|---|---|---|---|
| Live vehicle detector | **RF-DETR Nano** (Roboflow) | Apache-2.0 | ONNX via Transformers.js (community WebGPU demo); LiteRT build exists | **First choice**, as in `plan.md`. ~27 ms on a Pixel 8a natively; the browser figure is a Phase 0 measurement |
| Live detector, alternative | **DEIM-D-FINE-N** | Apache-2.0 | ONNX → ORT Web | Benchmark alongside RF-DETR; ~4 M params |
| Day-one smoke test | MediaPipe EfficientDet-Lite0 | Apache-2.0 | MediaPipe Tasks | Only if RF-DETR stalls |
| Live detector, candidate | **YOLO26 / YOLO11 n/s** (Ultralytics) | **AGPL-3.0** (or paid Enterprise license) | Official export to ONNX and LiteRT; LiteRT.js launch demos ran YOLO26 in the browser | Strong on speed and tooling (training, export, tracking built in). License terms in §3.3 |
| Live detector, permissive YOLO | **YOLOX-Nano/Tiny** (Megvii) | Apache-2.0 | ONNX → ORT Web | Older and less accurate than YOLO26, but a YOLO-style head with no license strings |
| Vehicle class and mask, slow path | **Mirage** (Cactus Compute) | Apache-2.0 | **None published** | Evaluate offline; see §3.4 |
| Monocular depth | Depth Anything 3 Small (relative); Metric3D ViT-S (metric, ~76 MB fp16); DA3 Metric Large (0.35 B params) | Apache / CC0 (check each) | ONNX exports exist | Not on the critical path. Size and ground-plane cues beat learned depth for cars at 15–80 m. Maybe later for non-flat roads |
| Keypoints, plates, OCR | Keypoint head on vehicle crops; plate class fine-tuned into the detector; **fast-plate-ocr** (MIT) | Permissive | ONNX → ORT Web | Phase 2, as in `plan.md` |
| Tracker | ByteTrack / OC-SORT, reimplemented in TS | MIT | n/a | Phase 1 |

### 3.2 Benchmark protocol (same for every candidate)

Same recorded test-fleet passes, same phones, same input size (384 / 512 / 640). Measure:
(1) live fps and latency in the actual runtime (browser and/or LiteRT); (2) vehicle recall at
15–80 m; (3) **box-edge bias** at the bottom edge and side edges against hand-labeled frames,
because edge bias turns straight into range and speed error; (4) per-frame box jitter on a
steady car; (5) download size. Pick the live detector on (1), (3) and (4).

### 3.3 YOLO and the AGPL

Ultralytics YOLO (YOLO11, YOLO26) is the most practical detector family: fast nano/small
sizes, mature training on the Mac (MPS), one-command export to ONNX, LiteRT and CoreML, and
built-in ByteTrack/BoT-SORT. The cost is the license. AGPL-3.0 covers the code **and** the
released weights, so an app that ships them (an APK, or a PWA served to users) must be released
as a whole under AGPL with its source available. Three ways through:

1. **License the project AGPL-3.0.** The repo is public and MIT today. Switching to AGPL costs
   little if this stays an open hobby or community project. It rules out closed-source or
   app-store distribution that conflicts with AGPL.
2. **Buy an Ultralytics Enterprise license** if a commercial or closed version is ever wanted.
3. **Use YOLO for development only** (labeling help, a speed baseline) and ship RF-DETR or
   YOLOX.

Recommendation: benchmark YOLO26n and RF-DETR Nano head to head (§3.2). If YOLO wins clearly
on fps or edge bias, choose option 1 deliberately and record it here. Otherwise ship RF-DETR
and keep YOLO as a reference.

### 3.4 Mirage (Cactus Compute) for car sizing

**What it is.** Released 6 Nov 2026, Apache-2.0. A 51 M-parameter multi-task vision model
shipped as a 21.6 MB 2-bit file (`mirage.cact`) for the Cactus native engine, plus a 216 MB
`mirage.safetensors`. One pass returns scene description, object detection with
**open-vocabulary labels**, **segmentation masks**, attributes ("red · octagonal"), OCR, and
spatial relations. Boxes are on a 0–1000 scale. Input appears to be ~512 px (16×16 feature
grid). Cactus reports 74 ms end to end on a Galaxy S26 NPU and 107 ms on its CPU.

**What it would add to sizing:**

- **Finer vehicle class from the label** ("pickup truck", "minivan", "cargo van", "hatchback").
  Class drives the size prior, and a tighter prior is a direct cut in speed error (`plan.md`
  §3.2: ±5–6 % by class, ~±1 % with make/model).
- **A mask instead of a box.** The mask's lower edge gives wheel–ground contacts and the true
  silhouette, which is what `plan.md` wanted EdgeTAM for in offline refinement (§4.4).
- OCR in the same model, which might read plates on close frames.

**Why it is not the live detector:**

- **No browser runtime.** Only the `.cact` file (Cactus engine: C++, with a Python package and
  mobile SDKs) and full-precision safetensors are published: no ONNX, LiteRT or WASM build.
  Cactus's blog shows an in-browser demo, but how it runs isn't documented. Running it here means
  either a Cactus web build or converting the safetensors to ONNX ourselves (custom
  architecture, unknown effort, and the 2-bit size advantage is lost unless we re-quantize).
- **Speed.** About 10 fps at best natively on a flagship NPU; in a browser without an NPU, expect
  well under that. The live loop needs 15–30 fps.
- **No detection accuracy published.** No COCO mAP and no vehicle numbers. The only quantitative
  result is a VQA score obtained through a separate LLM. Early reviews report confident errors.
  2-bit quantization is a risk for exactly what sizing needs: pixel-precise edges.
- Open-vocabulary labels need normalizing to our classes, and they can drift between frames.

**Plan for Mirage:**

1. **Phase 0, cheap offline evaluation on the Mac:** `pip install cactus-compute`, then run
   Mirage on frames from our recorded passes and the test fleet. Measure (a) class accuracy on
   car / SUV / pickup / van, (b) mask lower-edge error at the tire contacts against hand labels,
   (c) box-edge error compared with RF-DETR Nano. This is useful whatever the runtime turns out
   to be.
2. If it wins on class or mask quality, look for a web path: ask Cactus about a WASM/WebGPU
   build, or try exporting the safetensors to ONNX.
3. If a path exists, use it as a **slow path at 1–2 Hz on the tracked car's crop**: refine the
   class and size prior and pre-place the review-screen markers. RF-DETR stays the live
   detector.
4. If the PWA bet fails (§1) and we go native, Mirage's native SDK becomes much easier to adopt.

## 4. Architecture

```
main thread (Svelte)                         worker
────────────────────                         ──────
getUserMedia (rear lens, 1080p30)
requestVideoFrameCallback ── VideoFrame ──▶  Detector (RF-DETR Nano, WebGPU)
DeviceOrientation (pitch, heading)                │ boxes
                                                  ▼
                                           Tracker (ByteTrack, TS)
                                                  │ tracks
                                                  ▼
                                           Estimator (TS): per-frame range from
                                           ground plane + size priors, constant-
                                           velocity fit, error budget
◀──────────── tracks, speed ± band ───────────────┘
Radar scope (PPI) + speed readout + camera overlay
```

Code already in `web/`: `src/lib/radar/geometry.ts` (bearing, ground-plane range,
size-prior range, fused range, real size from range; unit-tested), the `Detector` interface,
a simulated detector, camera and orientation helpers, and the radar scope.

## 5. Phases

### Phase 0: PWA feasibility (1–2 weeks)

- [x] Repo, SvelteKit PWA shell (`web/`), service worker, Pages deploy gated on CI, radar scope fed by
      simulated traffic, geometry module with tests.
- [ ] Camera survey on the Pixel 10 Pro (Chrome) and an iPhone (Safari, iOS 26): lenses listed,
      max resolution and fps, whether the stream is stabilized, `captureTime` availability.
- [ ] In-app lens calibration (checkerboard / known distance) → lens profile per device.
- [ ] Orientation: pitch accuracy and noise vs. a level; event rate.
- [ ] RF-DETR Nano live via Transformers.js WebGPU; fps at 384 / 512 / 640 on both phones.
      Same model under ORT Web and LiteRT.js; record numbers here.
- [ ] YOLO26n live under the same runtimes, head to head with RF-DETR (§3.2–3.3).
- [ ] Mirage offline evaluation on recorded frames (§3.4, step 1).
- [ ] Record the same passes with the native recorder for the platform comparison (§0).
- [ ] Go / no-go on the PWA (§1 exit criterion).

### Phase 1: live tracking and first speed (3–4 weeks)

- [ ] Worker pipeline, ByteTrack in TS, track IDs on the overlay and scope.
- [ ] Estimator v1: ground plane + class width prior, constant-velocity fit, error band,
      `32 mph ± 2` readout; the ground-plane/size joint fit (`plan.md` §3.1).
- [ ] Clip recording (`MediaRecorder`) with a JSON sidecar of detections and sensor samples.
- [ ] Node replay harness; first GPS-logged drive-bys with the test fleet.

### Phase 2 and later

Keypoints, plates and OCR (fine-tuned detector + fast-plate-ocr in ONNX), the review screen, the
evidence package and reporting, all as in `plan.md` §6, ported to the browser.

## 6. Decisions needed

1. **Platform** (§0): PWA, native, or both after the Phase 0 comparison.
2. **License** (§3.3): stay MIT and skip shipping YOLO, or go AGPL to allow it.
3. **Target phones:** Pixel 10 Pro confirmed as the primary device (and the model for the CGI sim, [`sim-plan.md`](sim-plan.md)). Which iPhone?
4. **Speed readout vs. scope.** Is the radar scope a nice extra, or should the UI be built
   around a single big speed number like a real radar gun?

## References

- RF-DETR: https://github.com/roboflow/rf-detr · WebGPU demo:
  https://huggingface.co/spaces/webml-community/RF-DETR-WebGPU
- Transformers.js v4: https://huggingface.co/blog/transformersjs-v4
- ONNX Runtime Web WebGPU: https://onnxruntime.ai/docs/execution-providers/WebGPU-ExecutionProvider.html
- LiteRT.js: https://developers.googleblog.com/en/litertjs-googles-high-performance-web-ai-inference/
- WebGPU in all major browsers: https://web.dev/blog/webgpu-supported-major-browsers
- Mirage: https://huggingface.co/Cactus-Compute/mirage · https://cactuscompute.com/blog/mirage
- Depth Anything 3 small ONNX: https://huggingface.co/en970/depth-anything-v3-small-onnx ·
  Metric3D small: https://huggingface.co/onnx-community/metric3d-vit-small
- D-FINE / DEIM: https://github.com/Peterande/D-FINE, https://github.com/ShihuaHuang95/DEIM
- fast-plate-ocr: https://github.com/ankandrew/fast-plate-ocr
