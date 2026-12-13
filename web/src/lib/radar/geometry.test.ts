import { describe, expect, it } from 'vitest';
import {
	bearingDeg,
	estimateRangeM,
	groundRangeM,
	realExtentM,
	sizeRangeM,
	toRadarXY,
	vfovFromHfov,
	type CameraModel
} from './geometry';

const cam: CameraModel = { hfovDeg: 60, vfovDeg: 45, heightM: 1.5, pitchDeg: 0 };

describe('bearingDeg', () => {
	it('is zero at center and half the FOV at the edges', () => {
		expect(bearingDeg(0.5, cam)).toBeCloseTo(0);
		expect(bearingDeg(1, cam)).toBeCloseTo(30);
		expect(bearingDeg(0, cam)).toBeCloseTo(-30);
	});
});

describe('groundRangeM', () => {
	it('is null at or above the horizon', () => {
		expect(groundRangeM({ x: 0.45, y: 0.3, w: 0.1, h: 0.2 }, cam)).toBeNull();
	});

	it('matches height / tan(depression) on boresight', () => {
		// Bottom edge at the frame bottom: depression = vfov/2 = 22.5 deg.
		const r = groundRangeM({ x: 0.45, y: 0.8, w: 0.1, h: 0.2 }, cam)!;
		expect(r).toBeCloseTo(1.5 / Math.tan((22.5 * Math.PI) / 180), 6);
	});

	it('gets closer as the camera pitches down onto the same row', () => {
		const box = { x: 0.45, y: 0.5, w: 0.1, h: 0.1 };
		const near = groundRangeM(box, { ...cam, pitchDeg: 20 })!;
		const far = groundRangeM(box, { ...cam, pitchDeg: 5 })!;
		expect(near).toBeLessThan(far);
	});
});

describe('sizeRangeM', () => {
	it('halves the range when the box doubles', () => {
		const a = sizeRangeM({ x: 0, y: 0, w: 0.1, h: 0.1 }, 1.7, cam)!;
		const b = sizeRangeM({ x: 0, y: 0, w: 0.1, h: 0.2 }, 1.7, cam)!;
		expect(a / b).toBeCloseTo(2);
	});
});

describe('estimateRangeM', () => {
	it('falls back to size when the box is clipped at the frame bottom', () => {
		const box = { x: 0.4, y: 0.6, w: 0.2, h: 0.4 };
		expect(estimateRangeM(box, 'person', cam)).toBeCloseTo(sizeRangeM(box, 1.7, cam)!);
	});

	it('returns null for an unknown label above the horizon', () => {
		expect(estimateRangeM({ x: 0.4, y: 0.1, w: 0.1, h: 0.1 }, 'kite', cam)).toBeNull();
	});

	it('lands between the two estimates when both exist', () => {
		const box = { x: 0.45, y: 0.55, w: 0.05, h: 0.15 };
		const g = groundRangeM(box, cam)!;
		const s = sizeRangeM(box, 1.7, cam)!;
		const r = estimateRangeM(box, 'person', cam)!;
		expect(r).toBeGreaterThanOrEqual(Math.min(g, s));
		expect(r).toBeLessThanOrEqual(Math.max(g, s));
	});
});

describe('vfovFromHfov', () => {
	it('equals hfov for a square frame and shrinks for landscape', () => {
		expect(vfovFromHfov(60, 1)).toBeCloseTo(60);
		expect(vfovFromHfov(60, 16 / 9)).toBeLessThan(60);
	});
});

describe('toRadarXY', () => {
	it('puts boresight straight up and right-bearing to the right', () => {
		expect(toRadarXY(10, 0).y).toBeCloseTo(10);
		expect(toRadarXY(10, 90).x).toBeCloseTo(10);
	});
});

describe('realExtentM', () => {
	it('inverts sizeRangeM', () => {
		const box = { x: 0.4, y: 0.4, w: 0.1, h: 0.12 };
		const r = sizeRangeM(box, 1.5, cam)!;
		expect(realExtentM(box.h, r, cam.vfovDeg)).toBeCloseTo(1.5);
	});
});
