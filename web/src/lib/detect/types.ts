import type { Box } from '#lib/radar/geometry.ts';

export interface Detection {
	/** Class label, COCO vocabulary for closed-set detectors. */
	label: string;
	score: number;
	box: Box;
}

export type FrameSource = HTMLVideoElement | HTMLCanvasElement | ImageBitmap;

/**
 * One interface for every model under evaluation (RF-DETR, YOLO, Mirage, ...)
 * so they can be swapped and benchmarked on the same frames. See PLAN.md.
 */
export interface Detector {
	readonly id: string;
	readonly name: string;
	load(onProgress?: (fraction: number) => void): Promise<void>;
	detect(frame: FrameSource): Promise<Detection[]>;
	dispose(): void;
}
