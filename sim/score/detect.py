"""Run an object detector over a rendered clip and keep one vehicle track.

A 4K frame holds a distant car in a few dozen pixels, far below what a detector
sees after resizing the frame to its input size. So detection works on crops at
native resolution: tiles to find the car, then a window that follows it (three
times the box size), as a live tracker would.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import cv2
import numpy as np

Det = Tuple[float, float, float, float, float]  # x0, y0, x1, y1, confidence
VEHICLES = ("car", "truck", "bus")


def load_detector(name: str) -> Callable[[np.ndarray], List[Det]]:
    """Return fn(BGR image) -> vehicle detections in that image's pixels."""
    if name.startswith("yolo"):
        from ultralytics import YOLO

        model = YOLO(f"{name}.pt")
        ids = [i for i, label in model.names.items() if label in VEHICLES]

        def run(img: np.ndarray) -> List[Det]:
            res = model.predict(img, imgsz=640, conf=0.2, classes=ids, verbose=False)[0]
            return [(*box, float(conf)) for box, conf in
                    zip(res.boxes.xyxy.cpu().numpy().tolist(), res.boxes.conf.cpu().numpy())]

        return run
    if name.startswith("rfdetr"):
        import rfdetr
        from PIL import Image
        from rfdetr.assets.coco_classes import COCO_CLASSES

        model = getattr(rfdetr, {"rfdetr-nano": "RFDETRNano", "rfdetr-small": "RFDETRSmall"}[name])()
        ids = {i for i, label in COCO_CLASSES.items() if label in VEHICLES}

        def run(img: np.ndarray) -> List[Det]:
            det = model.predict(Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)), threshold=0.2)
            return [(*map(float, box), float(conf)) for box, cid, conf in
                    zip(det.xyxy, det.class_id, det.confidence) if int(cid) in ids]

        return run
    raise ValueError(f"unknown detector {name!r}")


def _iou(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def _in_window(detect, img, x0, y0, size) -> List[Det]:
    h, w = img.shape[:2]
    size = int(min(size, w, h))
    x0 = int(max(0, min(x0, w - size)))
    y0 = int(max(0, min(y0, h - size)))
    dets = detect(img[y0:y0 + size, x0:x0 + size])
    out = []
    for d in dets:
        # Boxes cut by a window edge inside the frame are partial views: drop them.
        cut = ((d[0] < 2 and x0 > 0) or (d[1] < 2 and y0 > 0)
               or (d[2] > size - 2 and x0 + size < w) or (d[3] > size - 2 and y0 + size < h))
        if not cut:
            out.append((d[0] + x0, d[1] + y0, d[2] + x0, d[3] + y0, d[4]))
    return out


def search(detect, img, tile=960, stride=720) -> Optional[Det]:
    """Find the most confident vehicle anywhere in the frame."""
    h, w = img.shape[:2]
    found: List[Det] = []
    for size in (tile, min(w, h)):
        step = stride if size == tile else size // 2
        for y0 in range(0, max(1, h - size + step), step):
            for x0 in range(0, max(1, w - size + step), step):
                found += _in_window(detect, img, x0, y0, size)
    return max(found, key=lambda d: d[4]) if found else None


def follow(detect, img, prev: Det, zoom=3.0, min_size=320) -> Optional[Det]:
    """Detect in a window around the previous box."""
    side = max(min_size, zoom * max(prev[2] - prev[0], prev[3] - prev[1]))
    cx, cy = (prev[0] + prev[2]) / 2, (prev[1] + prev[3]) / 2
    dets = [d for d in _in_window(detect, img, cx - side / 2, cy - side / 2, side)
            if _iou(d, prev) > 0.3]
    return max(dets, key=lambda d: _iou(d, prev)) if dets else None


def detect_clip(clip_dir: Path, name: str, force=False) -> List[Optional[Det]]:
    """One box (or None) per frame; cached in `<clip>/det_<name>.json`."""
    cache = clip_dir / f"det_{name}.json"
    if cache.exists() and not force:
        return [tuple(d) if d else None for d in json.loads(cache.read_text())]
    detect = load_detector(name)
    track: List[Optional[Det]] = []
    prev: Optional[Det] = None
    for path in sorted((clip_dir / "frames").glob("*.png")):
        img = cv2.imread(str(path))
        cur = follow(detect, img, prev) if prev else None
        if cur is None:
            cur = search(detect, img)
        track.append(cur)
        prev = cur or prev
    cache.write_text(json.dumps(track))
    return track
