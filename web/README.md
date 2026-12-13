# Synth Radar: PWA

SvelteKit 3 static app, installable as a PWA. It opens the rear camera, runs a vehicle detector
on the device, turns each box into a range and bearing, and draws a radar scope. The detector
is simulated for now. See [../docs/pwa-plan.md](../docs/pwa-plan.md).

```sh
cd web
npm install
npm run dev        # http://localhost:5173 (desktop: no camera → simulated traffic)
npm run dev:lan    # phones need HTTPS for the camera; use the Pages deploy or a tunnel
npm run check      # svelte-check, 0 errors and 0 warnings
npm test           # vitest: geometry
npm run build      # static site in build/
```

| Path                              | What                                                                               |
| --------------------------------- | ---------------------------------------------------------------------------------- |
| `src/lib/radar/geometry.ts`       | Bearing, ground-plane range, size-prior range, real size. DOM-free and unit-tested |
| `src/lib/detect/`                 | `Detector` interface (one per model under evaluation) and the simulated detector   |
| `src/lib/camera/`                 | `getUserMedia` and device-orientation helpers                                      |
| `src/lib/components/Radar.svelte` | The radar scope (PPI)                                                              |
| `src/service-worker/`             | Offline shell. Model weights are cached by the runtime, not here                   |
| `scripts/make-icons.mjs`          | Generates the PNG icons (`npm run icons`)                                          |

The version in `package.json` shows in the header (`v0.1.0`). Bump it with every user-visible
change.
