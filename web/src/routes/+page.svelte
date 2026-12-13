<script lang="ts">
	import { onMount } from 'svelte';
	import Radar, { type Blip } from '#lib/components/Radar.svelte';
	import { startCamera, stopCamera } from '#lib/camera/camera.ts';
	import { requestOrientationPermission, watchAttitude } from '#lib/camera/sensors.ts';
	import { SimulatedDetector } from '#lib/detect/simulated.ts';
	import type { Detection, Detector } from '#lib/detect/types.ts';
	import {
		bearingDeg,
		estimateRangeM,
		toRadarXY,
		vfovFromHfov,
		type CameraModel
	} from '#lib/radar/geometry.ts';

	let video: HTMLVideoElement;
	let overlay: HTMLCanvasElement;
	let stream: MediaStream | null = null;

	let running = $state(false);
	let status = $state('Idle');
	let fps = $state(0);
	let blips = $state<Blip[]>([]);

	// Settings. Defaults: phone held at chest height, typical main-camera
	// horizontal FOV in landscape. Calibration replaces the guess (PLAN.md).
	let heightM = $state(1.4);
	let hfovDeg = $state(63);
	let pitchDeg = $state(0);
	let maxRangeM = $state(60);

	let detector: Detector = new SimulatedDetector();
	let stopAttitude: (() => void) | null = null;
	let raf = 0;

	function cameraModel(): CameraModel {
		const aspect = video?.videoWidth ? video.videoWidth / video.videoHeight : 16 / 9;
		return { hfovDeg, vfovDeg: vfovFromHfov(hfovDeg, aspect), heightM, pitchDeg };
	}

	async function start() {
		try {
			status = 'Requesting camera…';
			if (await requestOrientationPermission()) {
				stopAttitude = watchAttitude((a) => (pitchDeg = a.pitchDeg));
			}
			try {
				stream = await startCamera(video);
			} catch (e) {
				// No camera (desktop dev): the simulated detector still drives the radar.
				status = `No camera (${(e as Error).name}); simulating`;
			}
			await detector.load();
			running = true;
			if (stream) status = `Running · ${detector.name}`;
			loop();
		} catch (e) {
			status = `Error: ${(e as Error).message}`;
		}
	}

	function stop() {
		running = false;
		cancelAnimationFrame(raf);
		stopCamera(stream);
		stream = null;
		stopAttitude?.();
		status = 'Stopped';
	}

	let last = performance.now();
	async function loop() {
		if (!running) return;
		const detections = await detector.detect(video);
		const cam = cameraModel();
		const now = performance.now();
		fps = Math.round(1000 / Math.max(1, now - last));
		last = now;
		const fresh: Blip[] = [];
		for (const d of detections) {
			const range = estimateRangeM(d.box, d.label, cam);
			if (range === null) continue;
			const { x, y } = toRadarXY(range, bearingDeg(d.box.x + d.box.w / 2, cam));
			fresh.push({ x, y, label: `${d.label} ${range.toFixed(0)}m`, t: now });
		}
		blips = [...blips.filter((b) => now - b.t < 3000), ...fresh];
		drawBoxes(detections);
		raf = requestAnimationFrame(loop);
	}

	function drawBoxes(detections: Detection[]) {
		const { clientWidth: w, clientHeight: h } = overlay;
		overlay.width = w;
		overlay.height = h;
		const ctx = overlay.getContext('2d')!;
		ctx.strokeStyle = '#39ff88';
		ctx.lineWidth = 2;
		for (const { box } of detections) ctx.strokeRect(box.x * w, box.y * h, box.w * w, box.h * h);
	}

	// Cleanup only in the browser; prerendering runs this component on the server.
	onMount(() => stop);
</script>

<svelte:head><title>Synth Radar</title></svelte:head>

<main>
	<header>
		<h1>Synth Radar</h1>
		<span class="version">v{__APP_VERSION__}</span>
	</header>

	<section class="radar">
		<Radar {blips} {maxRangeM} fovDeg={hfovDeg} />
	</section>

	<section class="camera">
		<!-- svelte-ignore a11y_media_has_caption -->
		<video bind:this={video} playsinline muted></video>
		<canvas bind:this={overlay}></canvas>
	</section>

	<footer>
		<div class="status">
			{status}{running ? ` · ${fps} fps · pitch ${pitchDeg.toFixed(0)}°` : ''}
		</div>
		<div class="controls">
			{#if running}
				<button onclick={stop}>Stop</button>
			{:else}
				<button onclick={start}>Start</button>
			{/if}
			<label>Height <input type="number" step="0.1" bind:value={heightM} />m</label>
			<label>HFOV <input type="number" step="1" bind:value={hfovDeg} />°</label>
			<label>Range <input type="number" step="10" bind:value={maxRangeM} />m</label>
		</div>
	</footer>
</main>

<style>
	:global(html, body) {
		margin: 0;
		height: 100%;
		background: #04140a;
		color: #39ff88;
		font-family: ui-monospace, 'SF Mono', Menlo, monospace;
	}
	main {
		display: grid;
		grid-template-rows: auto 1fr auto auto;
		height: 100dvh;
		padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom)
			env(safe-area-inset-left);
		box-sizing: border-box;
	}
	header {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		padding: 0.5rem 0.75rem;
	}
	h1 {
		margin: 0;
		font-size: 1rem;
		letter-spacing: 0.15em;
		text-transform: uppercase;
	}
	.version {
		font-size: 0.7rem;
		opacity: 0.6;
	}
	.radar {
		min-height: 0;
	}
	.camera {
		position: relative;
		height: 22dvh;
		background: #000;
	}
	.camera video,
	.camera canvas {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: fill;
	}
	footer {
		padding: 0.5rem 0.75rem;
		font-size: 0.8rem;
	}
	.controls {
		display: flex;
		flex-wrap: wrap;
		gap: 0.75rem;
		align-items: center;
		margin-top: 0.4rem;
	}
	button {
		background: #39ff88;
		color: #04140a;
		border: 0;
		padding: 0.4rem 1rem;
		font: inherit;
		font-weight: bold;
	}
	input {
		width: 3.5rem;
		background: transparent;
		color: inherit;
		border: 1px solid #39ff8866;
		font: inherit;
	}
</style>
