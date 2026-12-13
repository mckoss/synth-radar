/** Rear camera stream. Must be called from a user gesture on iOS. */
export async function startCamera(video: HTMLVideoElement): Promise<MediaStream> {
	const stream = await navigator.mediaDevices.getUserMedia({
		audio: false,
		video: {
			facingMode: { ideal: 'environment' },
			width: { ideal: 1280 },
			height: { ideal: 720 },
			frameRate: { ideal: 30 }
		}
	});
	video.srcObject = stream;
	video.muted = true;
	video.playsInline = true;
	await video.play();
	return stream;
}

export function stopCamera(stream: MediaStream | null) {
	stream?.getTracks().forEach((t) => t.stop());
}
