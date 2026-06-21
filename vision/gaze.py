#!/usr/bin/env python3
"""
The GAZE brain — decides where the OAK should look. Substrate-agnostic, like
vision_core: pure Python, no depthai, no serial, so it's headless-testable.

It consumes the vision brain's render model (vision_core.DetectionView list) plus
the frame size, and returns a GazeCommand(pan_deg, tilt_deg, mode, moving). A thin
transport (rover_link.py) turns that into a servo command — this file never does I/O.

Behaviour (decided with the user): SCAN + LOCK.
  - SCAN: no priority target -> step-and-stare sweep across preset pan angles, tilt
    neutral. `moving` is True only during the brief slew between presets, False while
    dwelling — so the counting layer can count unique people only on settled frames.
  - LOCK: a priority worker is present -> proportionally pan/tilt to center them,
    with a deadband (no jitter when roughly centered) and a per-update rate limit.

Priority (reuses DetectionView flags): fallen worker > PPE breach > largest person.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from vision_core import DetectionView, KIND_PERSON

MODE_SCAN = "scan"
MODE_LOCK = "lock"


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


@dataclass
class GazeCommand:
    """What the transport should aim for. Angles in degrees (0 = centered)."""
    pan_deg: float
    tilt_deg: float
    mode: str          # MODE_SCAN | MODE_LOCK
    moving: bool       # True while slewing — counting layer should skip these frames


@dataclass
class GazeController:
    """Stateful SCAN/LOCK gaze planner. One update() per frame."""
    # --- lock (centering) tuning ---
    deadband: float = 0.08          # frame-fraction; don't slew if target within this of center
    kp_pan: float = 45.0            # deg correction per 1.0 of normalized x-error
    kp_tilt: float = 32.0           # deg correction per 1.0 of normalized y-error
    max_step_deg: float = 6.0       # max deg moved per update (smoothness / rate limit)
    pan_sign: float = 1.0           # flip to -1 if the servo is mounted mirrored
    tilt_sign: float = 1.0

    # --- mechanical limits (degrees) ---
    pan_min: float = -90.0
    pan_max: float = 90.0
    tilt_min: float = -30.0
    tilt_max: float = 30.0
    tilt_neutral: float = 0.0

    # --- scan sweep ---
    scan_pan_points: tuple = (-60.0, 0.0, 60.0)
    scan_dwell_s: float = 1.5       # hold at each preset (stationary -> safe to count)
    scan_settle_s: float = 0.6      # slew window after switching preset (moving)

    # hold a lost lock this long before falling back to SCAN (debounce dropouts)
    lost_timeout_s: float = 1.0

    # --- state ---
    pan_deg: float = 0.0
    tilt_deg: float = 0.0
    mode: str = MODE_SCAN
    _locked_id: Optional[int] = None
    _last_target_ts: float = -1e9
    _scan_idx: int = 0
    _dwell_until: float = 0.0
    _settle_until: float = 0.0

    # ------------------------------------------------------------------ public
    def update(self, views: list, frame_size, now: float) -> GazeCommand:
        w, h = frame_size
        target = self._pick_target(views)

        if target is not None:
            self._last_target_ts = now
            self._locked_id = target.det.track_id
            return self._track(target, w, h)

        # no target this frame — hold briefly if we just lost a lock (debounce)
        if self._locked_id is not None and (now - self._last_target_ts) < self.lost_timeout_s:
            self.mode = MODE_LOCK
            return GazeCommand(self.pan_deg, self.tilt_deg, MODE_LOCK, moving=False)

        self._locked_id = None
        return self._scan(now)

    # ------------------------------------------------------------- target pick
    @staticmethod
    def _area(v: DetectionView) -> int:
        d = v.det
        return max(0, d.x2 - d.x1) * max(0, d.y2 - d.y1)

    def _pick_target(self, views) -> Optional[DetectionView]:
        persons = [v for v in views if v.kind == KIND_PERSON]
        if not persons:
            return None
        fallen = [v for v in persons if v.fallen]
        if fallen:
            return max(fallen, key=self._area)
        breach = [v for v in persons if v.in_breach]
        if breach:
            return max(breach, key=self._area)
        return max(persons, key=self._area)

    # -------------------------------------------------------------- lock/track
    def _track(self, target: DetectionView, w: int, h: int) -> GazeCommand:
        d = target.det
        err_x = ((d.x1 + d.x2) / 2) / w - 0.5      # >0 => target right of center
        err_y = ((d.y1 + d.y2) / 2) / h - 0.5      # >0 => target below center
        moving = False
        if abs(err_x) > self.deadband:
            step = _clamp(self.pan_sign * self.kp_pan * err_x, -self.max_step_deg, self.max_step_deg)
            self.pan_deg = _clamp(self.pan_deg + step, self.pan_min, self.pan_max)
            moving = True
        if abs(err_y) > self.deadband:
            step = _clamp(self.tilt_sign * self.kp_tilt * err_y, -self.max_step_deg, self.max_step_deg)
            self.tilt_deg = _clamp(self.tilt_deg + step, self.tilt_min, self.tilt_max)
            moving = True
        self.mode = MODE_LOCK
        return GazeCommand(self.pan_deg, self.tilt_deg, MODE_LOCK, moving)

    # -------------------------------------------------------------------- scan
    def _scan(self, now: float) -> GazeCommand:
        self.mode = MODE_SCAN
        self.tilt_deg = self.tilt_neutral
        if now >= self._dwell_until:               # dwell elapsed -> next preset
            self._scan_idx = (self._scan_idx + 1) % len(self.scan_pan_points)
            self.pan_deg = self.scan_pan_points[self._scan_idx]
            self._settle_until = now + self.scan_settle_s
            self._dwell_until = now + self.scan_settle_s + self.scan_dwell_s
        moving = now < self._settle_until
        return GazeCommand(self.pan_deg, self.tilt_deg, MODE_SCAN, moving)
