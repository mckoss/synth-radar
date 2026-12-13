// Draw the app icons (radar scope: rings, sweep wedge, one blip) straight to
// PNG with no image dependencies. Re-run with `npm run icons` after changes.
import { deflateSync } from 'node:zlib';
import { writeFileSync } from 'node:fs';

const BG = [4, 20, 10];
const FG = [57, 255, 136];

function crc32(buf) {
	let c,
		crc = 0xffffffff;
	for (const b of buf) {
		c = (crc ^ b) & 0xff;
		for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
		crc = (crc >>> 8) ^ c;
	}
	return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type, data) {
	const len = Buffer.alloc(4);
	len.writeUInt32BE(data.length);
	const td = Buffer.concat([Buffer.from(type), data]);
	const crc = Buffer.alloc(4);
	crc.writeUInt32BE(crc32(td));
	return Buffer.concat([len, td, crc]);
}

function png(size, pixel) {
	const raw = Buffer.alloc(size * (size * 3 + 1));
	for (let y = 0; y < size; y++) {
		raw[y * (size * 3 + 1)] = 0;
		for (let x = 0; x < size; x++) {
			const [r, g, b] = pixel(x + 0.5, y + 0.5);
			const o = y * (size * 3 + 1) + 1 + x * 3;
			raw[o] = r;
			raw[o + 1] = g;
			raw[o + 2] = b;
		}
	}
	const ihdr = Buffer.alloc(13);
	ihdr.writeUInt32BE(size, 0);
	ihdr.writeUInt32BE(size, 4);
	ihdr[8] = 8; // bit depth
	ihdr[9] = 2; // RGB
	return Buffer.concat([
		Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
		chunk('IHDR', ihdr),
		chunk('IDAT', deflateSync(raw)),
		chunk('IEND', Buffer.alloc(0))
	]);
}

const mix = (a, t) => a.map((v, i) => Math.round(v + (FG[i] - v) * Math.min(1, Math.max(0, t))));

/** scale < 1 shrinks the scope to stay inside the maskable safe zone. */
function scope(size, scale) {
	const c = size / 2;
	const R = (size / 2) * scale;
	const line = size / 96;
	return (x, y) => {
		const dx = x - c;
		const dy = y - c;
		const d = Math.hypot(dx, dy);
		if (d > R) return BG;
		let t = 0;
		for (const f of [1, 2 / 3, 1 / 3]) t = Math.max(t, 1 - Math.abs(d - R * f + line) / line);
		t = Math.max(t, (1 - Math.abs(dx) / line) * 0.5, (1 - Math.abs(dy) / line) * 0.5);
		// Sweep wedge trailing the 45-degree line.
		const a = Math.atan2(dy, dx) + Math.PI / 4;
		const lag = ((-a % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
		if (lag < 1) t = Math.max(t, 0.55 * (1 - lag));
		// Blip.
		const bx = c + R * 0.42;
		const by = c - R * 0.3;
		t = Math.max(t, 1.4 - Math.hypot(x - bx, y - by) / (R * 0.07));
		return mix(BG, t);
	};
}

for (const [file, size, scale] of [
	['icon-192.png', 192, 0.94],
	['icon-512.png', 512, 0.94],
	['icon-maskable-512.png', 512, 0.72]
]) {
	writeFileSync(`static/icons/${file}`, png(size, scope(size, scale)));
	console.log(`static/icons/${file}`);
}
