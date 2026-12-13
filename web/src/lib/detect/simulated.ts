import type { Detection, Detector } from './types';

/**
 * Fake traffic for building the radar UI on a laptop with no model and no
 * street in view: cars drive across the frame at different distances.
 * Boxes are drawn so the ground-plane and size estimates roughly agree for a
 * level camera ~1.4 m up with a ~45 deg vertical FOV.
 */
export class SimulatedDetector implements Detector {
	readonly id = 'simulated';
	readonly name = 'Simulated traffic';
	private t0 = performance.now();

	async load(onProgress?: (fraction: number) => void) {
		onProgress?.(1);
	}

	async detect(): Promise<Detection[]> {
		const t = (performance.now() - this.t0) / 1000;
		const lanes = [
			{ rangeM: 12, speed: 0.06, phase: 0 },
			{ rangeM: 25, speed: -0.04, phase: 0.4 },
			{ rangeM: 45, speed: 0.025, phase: 0.7 }
		];
		const tanHalfV = Math.tan((22.5 * Math.PI) / 180);
		return lanes.map(({ rangeM, speed, phase }) => {
			const cx = (((phase + speed * t) % 1) + 1) % 1;
			const bottom = 0.5 + 1.4 / rangeM / (2 * tanHalfV);
			const h = 1.5 / rangeM / (2 * tanHalfV);
			const w = h * 2.6;
			return {
				label: 'car',
				score: 0.9,
				box: { x: cx - w / 2, y: bottom - h, w, h }
			};
		});
	}

	dispose() {}
}
