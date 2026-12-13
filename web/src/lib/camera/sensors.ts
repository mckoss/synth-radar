// Phone attitude from DeviceOrientationEvent. Pitch matters for ground-plane
// ranging; heading lets the display go north-up.

export interface Attitude {
	/** Camera tilt below the horizon, degrees (rear camera, portrait). */
	pitchDeg: number;
	/** Compass heading of the camera, degrees from north, if available. */
	headingDeg: number | null;
}

type IOSOrientationEvent = typeof DeviceOrientationEvent & {
	requestPermission?: () => Promise<'granted' | 'denied'>;
};

/** iOS gates motion sensors behind a permission prompt from a user gesture. */
export async function requestOrientationPermission(): Promise<boolean> {
	const DOE = globalThis.DeviceOrientationEvent as IOSOrientationEvent | undefined;
	if (!DOE) return false;
	if (typeof DOE.requestPermission !== 'function') return true;
	return (await DOE.requestPermission()) === 'granted';
}

/**
 * With the phone upright in portrait, beta = 90 means the rear camera looks at
 * the horizon. Landscape and screen-orientation handling is a TODO (PLAN.md).
 */
export function watchAttitude(onChange: (a: Attitude) => void): () => void {
	const handler = (e: DeviceOrientationEvent) => {
		if (e.beta === null) return;
		const compass = (e as DeviceOrientationEvent & { webkitCompassHeading?: number })
			.webkitCompassHeading;
		const heading = compass ?? (e.absolute && e.alpha !== null ? (360 - e.alpha) % 360 : null);
		onChange({ pitchDeg: 90 - e.beta, headingDeg: heading });
	};
	window.addEventListener('deviceorientation', handler);
	return () => window.removeEventListener('deviceorientation', handler);
}
