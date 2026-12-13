// Pure camera -> radar geometry. DOM-free so it can be unit tested; keep it
// that way.
//
// Image coordinates are normalized: x and y run 0..1 from the top-left corner,
// y downward. Angles are degrees at the API boundary, radians inside.

export interface CameraModel {
	/** Horizontal field of view of the frame the detector sees, degrees. */
	hfovDeg: number;
	/** Vertical field of view of that frame, degrees. */
	vfovDeg: number;
	/** Lens height above the ground plane, metres. */
	heightM: number;
	/** Optical-axis tilt below the horizon, degrees (positive = looking down). */
	pitchDeg: number;
}

/** Axis-aligned box in normalized image coordinates. */
export interface Box {
	x: number;
	y: number;
	w: number;
	h: number;
}

const rad = (d: number) => (d * Math.PI) / 180;
const deg = (r: number) => (r * 180) / Math.PI;

/** Below this depression angle a ground-contact point is too close to the horizon to trust. */
export const MIN_DEPRESSION_DEG = 0.5;

/** Bearing of a normalized image column relative to boresight (positive = right). Pinhole model. */
export function bearingDeg(x: number, cam: CameraModel): number {
	return deg(Math.atan((x - 0.5) * 2 * Math.tan(rad(cam.hfovDeg) / 2)));
}

/** Angle below the horizon of a normalized image row, given the camera pitch. */
export function depressionDeg(y: number, cam: CameraModel): number {
	return cam.pitchDeg + deg(Math.atan((y - 0.5) * 2 * Math.tan(rad(cam.vfovDeg) / 2)));
}

/**
 * Ground range from where an object touches the ground (bottom edge of its box),
 * assuming flat ground. Returns null at or above the horizon, where the ray
 * never meets the ground. Accuracy falls off fast with distance: a one-pixel
 * error near the horizon is many metres.
 */
export function groundRangeM(box: Box, cam: CameraModel): number | null {
	const dep = depressionDeg(box.y + box.h, cam);
	if (dep < MIN_DEPRESSION_DEG) return null;
	const forward = cam.heightM / Math.tan(rad(dep));
	const bearing = rad(bearingDeg(box.x + box.w / 2, cam));
	return forward / Math.cos(bearing);
}

/**
 * Range from apparent size and a known real-world height (pinhole, small-angle).
 * Works above the horizon and on non-flat ground; fails when the box is clipped
 * or the object is not the typical size.
 */
export function sizeRangeM(box: Box, realHeightM: number, cam: CameraModel): number | null {
	if (box.h <= 0) return null;
	return realHeightM / (box.h * 2 * Math.tan(rad(cam.vfovDeg) / 2));
}

/** Typical heights, metres, keyed by COCO label. Rough priors, not truth. */
export const HEIGHT_PRIORS_M: Record<string, number> = {
	person: 1.7,
	bicycle: 1.1,
	motorcycle: 1.2,
	car: 1.5,
	truck: 3.0,
	bus: 3.2,
	boat: 2.0,
	dog: 0.6,
	horse: 1.6,
	cow: 1.4
};

/**
 * Best range estimate for a box. Inverse-variance style blend: ground-plane
 * range is trusted when the contact point is well below the horizon, size
 * range otherwise. A box touching the frame bottom is clipped, so its ground
 * contact is unknown.
 */
export function estimateRangeM(box: Box, label: string, cam: CameraModel): number | null {
	const clippedBottom = box.y + box.h >= 0.995;
	const g = clippedBottom ? null : groundRangeM(box, cam);
	const prior = HEIGHT_PRIORS_M[label];
	const s = prior === undefined ? null : sizeRangeM(box, prior, cam);
	if (g === null) return s;
	if (s === null) return g;
	// Ground-plane error grows roughly with range squared; size error roughly linearly.
	const wg = 1 / (g * g);
	const ws = 0.5 / (s * 10);
	return (g * wg + s * ws) / (wg + ws);
}

/** Vertical FOV from horizontal FOV and the frame aspect ratio (width / height). */
export function vfovFromHfov(hfovDeg: number, aspect: number): number {
	return deg(2 * Math.atan(Math.tan(rad(hfovDeg) / 2) / aspect));
}

/**
 * Radar-plane position, metres. Heading is the compass direction of
 * boresight (0 = north) when known; with heading 0 the display is
 * "heading-up", the camera's direction at the top.
 */
export function toRadarXY(
	rangeM: number,
	bearingDegRel: number,
	headingDeg = 0
): { x: number; y: number } {
	const a = rad(bearingDegRel + headingDeg);
	return { x: rangeM * Math.sin(a), y: rangeM * Math.cos(a) };
}

/**
 * Real-world extent implied by a box's angular size at a known range: the
 * inverse of sizeRangeM. With a ground-plane range this "sizes" a vehicle
 * (car vs SUV vs truck) without trusting any prior.
 */
export function realExtentM(boxExtent: number, rangeM: number, fovDeg: number): number {
	return boxExtent * 2 * Math.tan(rad(fovDeg) / 2) * rangeM;
}
