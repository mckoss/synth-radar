<script lang="ts">
	import { onMount } from 'svelte';

	export interface Blip {
		/** Radar-plane metres: x right, y ahead. */
		x: number;
		y: number;
		label: string;
		/** performance.now() when seen. */
		t: number;
	}

	interface Props {
		blips: Blip[];
		maxRangeM: number;
		/** Field of view wedge to shade, degrees; 0 for none. */
		fovDeg: number;
		/** How long a blip glows, ms (phosphor persistence). */
		persistMs?: number;
	}

	let { blips, maxRangeM, fovDeg, persistMs = 2500 }: Props = $props();

	let canvas: HTMLCanvasElement;
	const GREEN = '57, 255, 136';

	onMount(() => {
		let raf = 0;
		const draw = () => {
			raf = requestAnimationFrame(draw);
			const dpr = devicePixelRatio || 1;
			const { clientWidth: cw, clientHeight: ch } = canvas;
			if (canvas.width !== cw * dpr || canvas.height !== ch * dpr) {
				canvas.width = cw * dpr;
				canvas.height = ch * dpr;
			}
			const ctx = canvas.getContext('2d')!;
			ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
			const r = Math.min(cw, ch) / 2 - 8;
			const cx = cw / 2;
			const cy = ch / 2;
			const now = performance.now();
			const scale = r / maxRangeM;

			ctx.fillStyle = '#04140a';
			ctx.fillRect(0, 0, cw, ch);

			// FOV wedge: what the camera can actually see.
			if (fovDeg > 0) {
				const half = ((fovDeg / 2) * Math.PI) / 180;
				ctx.beginPath();
				ctx.moveTo(cx, cy);
				ctx.arc(cx, cy, r, -Math.PI / 2 - half, -Math.PI / 2 + half);
				ctx.closePath();
				ctx.fillStyle = `rgba(${GREEN}, 0.06)`;
				ctx.fill();
			}

			// Range rings, labelled.
			ctx.strokeStyle = `rgba(${GREEN}, 0.35)`;
			ctx.fillStyle = `rgba(${GREEN}, 0.6)`;
			ctx.font = '11px ui-monospace, monospace';
			ctx.lineWidth = 1;
			for (let i = 1; i <= 4; i++) {
				const rr = (r * i) / 4;
				ctx.beginPath();
				ctx.arc(cx, cy, rr, 0, Math.PI * 2);
				ctx.stroke();
				ctx.fillText(`${Math.round((maxRangeM * i) / 4)}m`, cx + 4, cy - rr + 12);
			}
			ctx.beginPath();
			ctx.moveTo(cx - r, cy);
			ctx.lineTo(cx + r, cy);
			ctx.moveTo(cx, cy - r);
			ctx.lineTo(cx, cy + r);
			ctx.stroke();

			// Sweep: cosmetic, but it is what makes it read as radar.
			const a = ((now / 2000) % 1) * Math.PI * 2 - Math.PI / 2;
			const grad = ctx.createConicGradient(a - 0.6, cx, cy);
			grad.addColorStop(0, `rgba(${GREEN}, 0)`);
			grad.addColorStop(0.6 / (Math.PI * 2), `rgba(${GREEN}, 0.25)`);
			grad.addColorStop(0.6 / (Math.PI * 2) + 0.001, `rgba(${GREEN}, 0)`);
			ctx.fillStyle = grad;
			ctx.beginPath();
			ctx.arc(cx, cy, r, 0, Math.PI * 2);
			ctx.fill();

			for (const b of blips) {
				const age = now - b.t;
				if (age > persistMs) continue;
				const px = cx + b.x * scale;
				const py = cy - b.y * scale;
				if (Math.hypot(px - cx, py - cy) > r) continue;
				const alpha = 1 - age / persistMs;
				ctx.fillStyle = `rgba(${GREEN}, ${alpha})`;
				ctx.beginPath();
				ctx.arc(px, py, 4, 0, Math.PI * 2);
				ctx.fill();
				if (age < 200) ctx.fillText(b.label, px + 6, py - 6);
			}
		};
		draw();
		return () => cancelAnimationFrame(raf);
	});
</script>

<canvas bind:this={canvas} aria-label="Radar display"></canvas>

<style>
	canvas {
		display: block;
		width: 100%;
		height: 100%;
	}
</style>
