"""Speed from a track of 2D boxes: range cues, then a fit over the whole track.

Pure Python, no third-party imports, so CI and Node-free replay can run it.

Each cue turns one frame's box into the car's position along the road, `s`
(metres, along `road_dir`). A weighted polynomial fit of s(t) across the whole
track then gives speed. A constant offset in `s` (which part of the car a cue
ranges to) does not affect speed; only scale errors do.

Coordinates: pixels are (u right, v down). The camera rotation maps camera axes
(x right, y down, z forward) to world axes (z up).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

Vec = Tuple[float, float, float]
Box = Sequence[float]  # x0, y0, x1, y1 in pixels


@dataclass(frozen=True)
class Camera:
    f: float
    cx: float
    cy: float
    position: Vec
    rotation: Tuple[Vec, Vec, Vec]  # camera-to-world, rows

    @staticmethod
    def from_truth(cam: dict) -> "Camera":
        return Camera(
            f=cam["f_px"], cx=cam["cx"], cy=cam["cy"],
            position=tuple(cam["position"]),
            rotation=tuple(tuple(row) for row in cam["rotation_cv"]),
        )

    def ray(self, u: float, v: float) -> Vec:
        """World direction through a pixel, scaled so its camera depth is 1."""
        c = ((u - self.cx) / self.f, (v - self.cy) / self.f, 1.0)
        return tuple(sum(row[k] * c[k] for k in range(3)) for row in self.rotation)

    def project(self, p: Vec) -> Tuple[float, float, float]:
        """World point -> (u, v, camera depth)."""
        d = tuple(p[k] - self.position[k] for k in range(3))
        x, y, z = (sum(self.rotation[r][k] * d[r] for r in range(3)) for k in range(3))
        return self.cx + self.f * x / z, self.cy + self.f * y / z, z


@dataclass(frozen=True)
class CarSize:
    """Outside dimensions, plus an optional plan-view outline.

    `footprint` is a convex outline of the car seen from above, as (x right,
    y forward) points in metres about the car's centre. Without it the car is
    treated as a length x width rectangle.
    """

    length: float
    width: float
    height: float
    footprint: Optional[Tuple[Tuple[float, float], ...]] = None

    def outline(self) -> Tuple[Tuple[float, float], ...]:
        if self.footprint:
            return self.footprint
        x, y = self.width / 2, self.length / 2
        return ((-x, -y), (x, -y), (x, y), (-x, y))


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _along_road(cam: Camera, ray: Vec, depth: float, road_dir: Vec) -> float:
    point = tuple(cam.position[k] + ray[k] * depth for k in range(3))
    return _dot(point, road_dir)


def cue_height(cam: Camera, box: Box, car: CarSize, road_dir: Vec, heading: int = 1) -> float:
    """Range from box height: depth = f * H / h."""
    depth = cam.f * car.height / (box[3] - box[1])
    ray = cam.ray((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    return _along_road(cam, ray, depth, road_dir)


def outline_span_px(cam: Camera, car: CarSize, centre: Vec, road_dir: Vec,
                    heading: int) -> Tuple[float, float]:
    """Left and right image edges of the car's plan-view outline centred at `centre`."""
    fwd = (heading * road_dir[0], heading * road_dir[1])
    right = (fwd[1], -fwd[0])
    us = [cam.project((centre[0] + x * right[0] + y * fwd[0],
                       centre[1] + x * right[1] + y * fwd[1], centre[2]))[0]
          for x, y in car.outline()]
    return min(us), max(us)


def cue_width(cam: Camera, box: Box, car: CarSize, road_dir: Vec, heading: int = 1,
              oblique: bool = True) -> float:
    """Range from box width.

    Seen from the side of the road the box spans the car's width plus part of
    its length. The car's outline, pointing along the road, is moved until its
    projected left and right edges match the box. With `oblique=False` the box
    is taken to be the car's width alone, face-on.
    """
    mid_u, mid_v = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    width = box[2] - box[0]
    aim_u = mid_u
    depth = cam.f * car.width / width
    if oblique:
        for _ in range(20):
            ray = cam.ray(aim_u, mid_v)
            centre = tuple(cam.position[k] + ray[k] * depth for k in range(3))
            left, right = outline_span_px(cam, car, centre, road_dir, heading)
            depth *= (right - left) / width
            aim_u += mid_u - (left + right) / 2
    return _along_road(cam, cam.ray(aim_u, mid_v), depth, road_dir)


def cue_ground(cam: Camera, box: Box, car: CarSize, road_dir: Vec, heading: int = 1) -> Optional[float]:
    """Range from where the box's bottom edge meets a flat road. Needs no car size."""
    ray = cam.ray((box[0] + box[2]) / 2, box[3])
    if ray[2] >= -1e-9:
        return None  # at or above the horizon
    return _along_road(cam, ray, -cam.position[2] / ray[2], road_dir)


CUES: Dict[str, Callable[..., Optional[float]]] = {
    "height": cue_height,
    "width": cue_width,
    "width_naive": lambda cam, box, car, road, heading=1: cue_width(cam, box, car, road, heading, oblique=False),
    "ground": cue_ground,
}


def polyfit(ts: Sequence[float], ys: Sequence[float], degree: int,
            weights: Optional[Sequence[float]] = None) -> List[float]:
    """Weighted least-squares polynomial; coefficients lowest power first."""
    n = degree + 1
    ws = weights or [1.0] * len(ts)
    a = [[0.0] * (n + 1) for _ in range(n)]
    for t, y, w in zip(ts, ys, ws):
        powers = [t ** k for k in range(2 * n - 1)]
        for r in range(n):
            for c in range(n):
                a[r][c] += w * powers[r + c]
            a[r][n] += w * powers[r] * y
    for col in range(n):  # Gauss-Jordan with partial pivoting
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        if abs(a[col][col]) < 1e-12:
            raise ValueError("not enough distinct samples for the fit")
        for r in range(n):
            if r != col:
                k = a[r][col] / a[col][col]
                a[r] = [x - k * y for x, y in zip(a[r], a[col])]
    return [a[r][n] / a[r][r] for r in range(n)]


@dataclass(frozen=True)
class TrackFit:
    """s(t) = sum(coeffs[k] * (t - t_ref) ** k)."""

    coeffs: Tuple[float, ...]
    t_ref: float
    n: int

    def position(self, t: float) -> float:
        return sum(c * (t - self.t_ref) ** k for k, c in enumerate(self.coeffs))

    def velocity(self, t: float) -> float:
        """Signed speed along the road (negative = approaching)."""
        return sum(k * c * (t - self.t_ref) ** (k - 1) for k, c in enumerate(self.coeffs) if k)


def fit_track(ts: Sequence[float], ss: Sequence[float], degree: int = 1,
              range_weighted: bool = True, reject: float = 4.0) -> TrackFit:
    """Fit position along the road against time.

    Degree 1 is constant speed, degree 2 constant acceleration. A pixel of box
    error moves the range estimate by an amount that grows with range squared,
    so far samples get weight 1 / range^4.

    Samples whose residual (scaled by range squared) is more than `reject`
    robust standard deviations out are dropped and the fit repeated, so a few
    bad boxes do not drag the speed. `reject=0` turns that off.
    """
    t_ref = sum(ts) / len(ts)
    xs = [t - t_ref for t in ts]
    scale = [max(abs(s), 1.0) ** 2 if range_weighted else 1.0 for s in ss]
    keep = list(range(len(ts)))
    coeffs: List[float] = []
    for _ in range(4):
        coeffs = polyfit([xs[k] for k in keep], [ss[k] for k in keep], degree,
                         [1.0 / scale[k] ** 2 for k in keep])
        if not reject:
            break
        resid = [abs(ss[k] - sum(c * xs[k] ** p for p, c in enumerate(coeffs))) / scale[k]
                 for k in range(len(ts))]
        sigma = 1.4826 * sorted(resid)[len(resid) // 2]
        inliers = [k for k in range(len(ts)) if resid[k] <= reject * max(sigma, 1e-12)]
        if inliers == keep or len(inliers) < max(degree + 2, len(ts) // 2):
            break
        keep = inliers
    return TrackFit(tuple(coeffs), t_ref, len(keep))


def track_positions(cam: Camera, car: CarSize, road_dir: Vec, ts: Sequence[float],
                    boxes: Sequence[Optional[Box]], cue: str,
                    heading: int = 1) -> Tuple[List[float], List[float]]:
    """Apply one cue to every frame that has a box; return (times, positions)."""
    out_t, out_s = [], []
    for t, box in zip(ts, boxes):
        if box is None:
            continue
        s = CUES[cue](cam, box, car, road_dir, heading)
        if s is not None:
            out_t.append(t)
            out_s.append(s)
    return out_t, out_s
