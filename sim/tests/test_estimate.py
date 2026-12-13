import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))

from motion import MPH, Motion  # noqa: E402
from score import estimate as est  # noqa: E402

ROAD = (0.0, 1.0, 0.0)
CAR = est.CarSize(length=4.75, width=1.92, height=1.62)


def level_camera(x=0.0, height=1.5, f=2660.0):
    """Camera looking straight along +Y: x right = world +X, y down = world -Z."""
    return est.Camera(f=f, cx=1920.0, cy=1080.0, position=(x, 0.0, height),
                      rotation=((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)))


def project(cam, p):
    """Pinhole projection for the level camera above."""
    depth = p[1] - cam.position[1]
    return (cam.cx + cam.f * (p[0] - cam.position[0]) / depth,
            cam.cy - cam.f * (p[2] - cam.position[2]) / depth)


def flat_box(cam, s, x=0.0):
    """Box of the car's rear face (a W x H rectangle) at distance s."""
    u0, v1 = project(cam, (x - CAR.width / 2, s, 0.0))
    u1, v0 = project(cam, (x + CAR.width / 2, s, CAR.height))
    return (u0, v0, u1, v1)


class MotionTest(unittest.TestCase):
    def test_constant_speed(self):
        m = Motion(s0=80, v0=30 * MPH, accel=0, heading=-1)
        self.assertAlmostEqual(m.position(2.0), 80 - 2 * 13.4112)
        self.assertAlmostEqual(m.speed(2.0), 13.4112)

    def test_braking_stops_and_stays(self):
        m = Motion(s0=0, v0=10, accel=-5, heading=1)
        self.assertAlmostEqual(m.position(2.0), 10.0)
        self.assertAlmostEqual(m.position(9.0), 10.0)
        self.assertEqual(m.speed(9.0), 0.0)

    def test_from_clip(self):
        m = Motion.from_clip({"s0": 12, "v0_mph": 15, "accel": 2.5, "heading": 1})
        self.assertAlmostEqual(m.speed(1.0), 15 * MPH + 2.5)


class PolyfitTest(unittest.TestCase):
    def test_recovers_quadratic(self):
        ts = [i / 10 for i in range(20)]
        ys = [3.0 - 2.0 * t + 0.5 * t * t for t in ts]
        c = est.polyfit(ts, ys, 2)
        for got, want in zip(c, (3.0, -2.0, 0.5)):
            self.assertAlmostEqual(got, want, places=8)

    def test_weights_favour_heavy_samples(self):
        c = est.polyfit([0, 1, 2], [0, 1, 10], 0, weights=[1, 1, 1e9])
        self.assertAlmostEqual(c[0], 10.0, places=5)

    def test_too_few_samples(self):
        with self.assertRaises(ValueError):
            est.polyfit([1.0, 1.0], [2.0, 2.0], 1)


class CueTest(unittest.TestCase):
    def test_each_cue_ranges_a_flat_target_exactly(self):
        cam = level_camera()
        for s in (15.0, 40.0, 90.0):
            box = flat_box(cam, s)
            self.assertAlmostEqual(est.cue_height(cam, box, CAR, ROAD), s, places=6)
            self.assertAlmostEqual(est.cue_ground(cam, box, CAR, ROAD), s, places=6)
            self.assertAlmostEqual(est.cue_width(cam, box, CAR, ROAD, oblique=False), s, places=6)

    def test_ground_cue_rejects_box_above_horizon(self):
        cam = level_camera()
        self.assertIsNone(est.cue_ground(cam, (100, 100, 200, 900), CAR, ROAD))

    def test_project_inverts_ray(self):
        cam = level_camera(x=5.0)
        ray = cam.ray(1500.0, 1300.0)
        p = tuple(cam.position[k] + 37.0 * ray[k] for k in range(3))
        u, v, depth = cam.project(p)
        self.assertAlmostEqual(u, 1500.0)
        self.assertAlmostEqual(v, 1300.0)
        self.assertAlmostEqual(depth, 37.0)

    def roadside_width_error(self, cue, car, shape):
        """Worst range error for a car in a lane 5 m to the side of the camera."""
        cam = level_camera(x=5.0)
        worst = 0.0
        for s in (15.0, 30.0, 60.0):
            us = [project(cam, (x, s + y, 0.8))[0] for x, y in shape.outline()]
            centre_v = project(cam, (0.0, s, 0.8))[1]
            box = (min(us), centre_v - 50, max(us), centre_v + 50)
            worst = max(worst, abs(est.CUES[cue](cam, box, car, ROAD) - s) / s)
        return worst

    def test_oblique_width_beats_naive_from_the_roadside(self):
        self.assertLess(self.roadside_width_error("width", CAR, CAR), 1e-6)
        self.assertGreater(self.roadside_width_error("width_naive", CAR, CAR), 0.15)

    def test_width_cue_needs_the_real_outline(self):
        """A car with cut corners ranged as a plain rectangle is badly off."""
        x, y = CAR.width / 2, CAR.length / 2
        cut = est.CarSize(CAR.length, CAR.width, CAR.height, footprint=(
            (-x, -y + 0.5), (-x + 0.3, -y), (x - 0.3, -y), (x, -y + 0.5),
            (x, y - 0.5), (x - 0.3, y), (-x + 0.3, y), (-x, y - 0.5)))
        self.assertLess(self.roadside_width_error("width", cut, cut), 1e-6)
        self.assertGreater(self.roadside_width_error("width", CAR, cut), 0.04)

    def test_footprint_heading_flips_the_outline(self):
        cam = level_camera(x=5.0)
        lopsided = est.CarSize(4.0, 2.0, 1.5, footprint=((-1, -2), (1, -2), (1, 0.5), (-1, 2)))
        a = est.outline_span_px(cam, lopsided, (0.0, 20.0, 0.8), ROAD, 1)
        b = est.outline_span_px(cam, lopsided, (0.0, 20.0, 0.8), ROAD, -1)
        self.assertNotAlmostEqual(a[1] - a[0], b[1] - b[0], places=1)


class FitTrackTest(unittest.TestCase):
    def track(self, motion, duration, cue):
        cam = level_camera()
        ts = [i / 30 for i in range(int(duration * 30) + 1)]
        boxes = [flat_box(cam, motion.position(t)) for t in ts]
        return est.track_positions(cam, CAR, ROAD, ts, boxes, cue)

    def test_constant_speed_approach(self):
        m = Motion(s0=80, v0=30 * MPH, accel=0, heading=-1)
        for cue in ("height", "width_naive", "ground"):
            ts, ss = self.track(m, 4.5, cue)
            fit = est.fit_track(ts, ss, degree=1)
            self.assertAlmostEqual(fit.velocity(2.0), -30 * MPH, places=6)

    def test_constant_acceleration(self):
        m = Motion(s0=12, v0=15 * MPH, accel=2.5, heading=1)
        ts, ss = self.track(m, 5.0, "height")
        fit = est.fit_track(ts, ss, degree=2)
        for t in (0.0, 2.5, 5.0):
            self.assertAlmostEqual(fit.velocity(t), m.speed(t), places=6)
            self.assertAlmostEqual(fit.position(t), m.position(t), places=6)

    def test_outliers_are_rejected(self):
        m = Motion(s0=80, v0=30 * MPH, accel=0, heading=-1)
        ts, ss = self.track(m, 4.5, "height")
        for k in range(5, len(ss), 9):
            ss[k] *= 0.8  # a box that swallowed something behind the car
        robust = est.fit_track(ts, ss, degree=1)
        plain = est.fit_track(ts, ss, degree=1, reject=0)
        self.assertAlmostEqual(robust.velocity(2.0), -30 * MPH, places=6)
        self.assertGreater(abs(plain.velocity(2.0) + 30 * MPH), 0.05)
        self.assertLess(robust.n, len(ts))

    def test_skips_missing_boxes(self):
        cam = level_camera()
        ts, ss = est.track_positions(cam, CAR, ROAD, [0.0, 0.1, 0.2],
                                     [flat_box(cam, 20), None, flat_box(cam, 21)], "height")
        self.assertEqual(ts, [0.0, 0.2])
        self.assertAlmostEqual(ss[1], 21.0)


if __name__ == "__main__":
    unittest.main()
