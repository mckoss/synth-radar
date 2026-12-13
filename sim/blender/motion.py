"""Car motion along the road: constant acceleration from a start point.

Pure Python (no bpy) so the scorer and the unit tests can import it too.
`s` is the distance along the road from the camera's station (metres); the car's
heading is +1 when it drives away from the camera and -1 when it drives toward it.
"""

from __future__ import annotations

from dataclasses import dataclass

MPH = 0.44704  # metres per second in one mile per hour


@dataclass(frozen=True)
class Motion:
    s0: float  # start position along the road, m
    v0: float  # start speed, m/s (always >= 0)
    accel: float  # m/s^2 along the direction of travel (negative = braking)
    heading: int  # +1 receding, -1 approaching

    def speed(self, t: float) -> float:
        return max(0.0, self.v0 + self.accel * t)

    def position(self, t: float) -> float:
        if self.accel < 0:
            t = min(t, -self.v0 / self.accel)  # stays put once stopped
        return self.s0 + self.heading * (self.v0 * t + 0.5 * self.accel * t * t)

    @staticmethod
    def from_clip(clip: dict) -> "Motion":
        return Motion(
            s0=float(clip["s0"]),
            v0=float(clip["v0_mph"]) * MPH,
            accel=float(clip.get("accel", 0.0)),
            heading=int(clip["heading"]),
        )
