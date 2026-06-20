#!/usr/bin/env python3
"""
The vision BRAIN — substrate-agnostic and the single source of truth.

This module knows nothing about webcams, ultralytics, or the OAK-1. It consumes
a flat list of Detection objects (whoever produced them) and decides EVERYTHING:
who is a person, who has fallen, and who is missing required PPE. It emits two
representations from that one decision pass:

  * to_block()  -> the `vision_analytics` JSON block (MTU master doc §6), and
  * views()     -> a per-detection render model the overlay draws verbatim.

Design standard (read before touching anything):
  - The brain computes; the overlay only renders; the backend only supplies
    boxes. No presentation file re-derives "is this a person / fallen / in
    breach" — those answers come from here so the HUD, the boxes, and the JSON
    can never disagree.

Fall detection (important): the trained model emits a dedicated `Fall-Detected`
class and tends to label a fallen person AS `Fall-Detected` INSTEAD of `Person`.
So a fall is detected primarily from that class (robust, learned), with the
older box-aspect-ratio geometry kept only as a fallback for person-only models.

The same VisionAnalytics instance drives both backends (webcam today, OAK later);
swapping eyes never touches this file.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional


# --- canonical class-name handling -------------------------------------------
# Always classify via these helpers — never a raw `== "person"` — so every file
# agrees regardless of dataset casing (COCO 'person' vs Roboflow 'Person').
PERSON_CLASS = "person"


def is_person_label(label: str) -> bool:
    """True if a class name denotes an upright/standing person."""
    return label.lower() == PERSON_CLASS


def is_fall_label(label: str) -> bool:
    """True for the trained fallen-person class ('Fall-Detected')."""
    return label.lower().startswith("fall")


def is_human_label(label: str) -> bool:
    """A human is a person OR a fallen person — both count toward people totals."""
    return is_person_label(label) or is_fall_label(label)


def is_negation_label(label: str) -> bool:
    """True for the dataset's 'absence' classes (NO-Hardhat, NO-Safety Vest, …).
    These are the model's DIRECT violation detectors."""
    up = label.upper()
    return up.startswith("NO-") or up.startswith("NO ")


def negation_gear(label: str) -> Optional[str]:
    """The gear a negation class reports missing: 'NO-Hardhat' -> 'Hardhat'.
    Returns None for non-negation labels. Used to fold the model's direct
    violation classes into the same breach logic as person/gear association."""
    if not is_negation_label(label):
        return None
    return label[3:].strip()        # drop the 'NO-' / 'NO ' prefix


# Required PPE when none specified (fallback only; the backend passes real names).
DEFAULT_PPE_CLASSES = ("helmet", "vest", "gloves", "boots")

# DetectionView.kind values — the overlay switches its style on these.
KIND_PERSON = "person"
KIND_GEAR = "gear"
KIND_VIOLATION = "violation"    # a NO-<required gear> detection (direct breach)
KIND_NEGATION = "negation"      # a NO-<non-required> detection (hidden by default)
KIND_OTHER = "other"


def _containment(inner: "Detection", outer: "Detection") -> float:
    """Fraction of `inner`'s area that falls inside `outer`'s box (0..1).
    Used to decide which person a PPE-item detection belongs to."""
    ix1 = max(inner.x1, outer.x1)
    iy1 = max(inner.y1, outer.y1)
    ix2 = min(inner.x2, outer.x2)
    iy2 = min(inner.y2, outer.y2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    area = inner.width * inner.height
    return inter / area if area > 0 else 0.0


@dataclass
class Detection:
    """One detected object, in pixel coordinates, from any backend."""
    label: str                      # class name, e.g. "Person" / "Fall-Detected"
    confidence: float               # 0..1
    x1: int
    y1: int
    x2: int
    y2: int
    track_id: Optional[int] = None  # stable ID across frames (None if untracked)

    @property
    def width(self) -> int:
        return self.x2 - self.x1

    @property
    def height(self) -> int:
        return self.y2 - self.y1

    def is_lying(self, aspect_ratio: float) -> bool:
        """Geometry-only 'looks fallen' test: box markedly wider than tall.
        Instantaneous — temporal confirmation happens in VisionAnalytics."""
        return self.height > 0 and (self.width / self.height) >= aspect_ratio


@dataclass
class DetectionView:
    """What the overlay needs to draw one box. Produced by VisionAnalytics so the
    renderer never re-computes person-ness, fallen-ness, or breaches."""
    det: Detection
    kind: str                       # KIND_PERSON / KIND_GEAR / KIND_NEGATION / KIND_OTHER
    fallen: bool = False            # only meaningful for a person
    missing_gear: tuple = ()        # required gear this person lacks (persons only)

    @property
    def in_breach(self) -> bool:
        return bool(self.missing_gear)


@dataclass
class VisionAnalytics:
    """
    Stateful aggregator and single source of truth. Feed one frame's detections
    via update(); then read to_block() (JSON) or views() (overlay). Both come
    from the same pass, so they can never disagree.
    """
    # --- fall detection ---
    # Primary signal is the trained `Fall-Detected` class. Geometry below is a
    # fallback for person-only models (a fallen box is wider than tall).
    enable_fall_geometry: bool = True
    fallen_aspect_ratio: float = 1.25
    # A fall must persist this long before SOS latches (rejects 1-frame blips)...
    fallen_raise_seconds: float = 0.5
    # ...and the all-clear waits this long after the last fall frame so a dropped
    # detection mid-incident doesn't drop the alarm.
    fallen_clear_seconds: float = 2.0

    # --- PPE ---
    enable_ppe: bool = False
    required_ppe: tuple = DEFAULT_PPE_CLASSES
    ppe_contain_thresh: float = 0.45    # min fraction of a gear box inside a person box

    # --- unique-count robustness ---
    # A track must be seen this many frames before it counts as unique — absorbs
    # sub-N-frame ghost IDs from flicker. (Re-entry of the same person still gets
    # a new ID; that needs tracker-buffer tuning in the backend, not here.)
    min_frames_for_unique: int = 3

    # --- internal state ---
    _seen_ids: set = field(default_factory=set)
    _id_frames: dict = field(default_factory=dict)   # track_id -> frames observed
    _current_people: int = 0
    _fallen: bool = False
    _fall_start: Optional[float] = None              # ts the current fall streak began
    _last_fall_ts: Optional[float] = None            # ts of the most recent fall frame
    _last_now: Optional[float] = None                # ts of the most recent update()
    _last_fall_location: Optional[dict] = None       # pixel box of the fallen worker (P1 drives to it)
    _frame_size: Optional[tuple] = None              # (w, h) of the source frame, for self-describing px
    _ppe_breaches: list = field(default_factory=list)
    _views: list = field(default_factory=list)

    # ------------------------------------------------------------------ update
    def update(self, detections: list[Detection], now: Optional[float] = None,
               count_enabled: bool = True, frame_size: Optional[tuple] = None) -> None:
        """Process one frame's detections. `now` is injectable for testing.
        count_enabled=False (e.g. while the camera is slewing on its pan/tilt) keeps
        current/breach/fall live but suspends unique-ID accumulation, so panning past
        the same person at new angles doesn't inflate the unique tally.
        frame_size=(w, h) lets the brain stamp pixel coordinates with their frame
        dimensions so a consumer (P1's nav) can interpret cx/cy without guessing the
        resolution."""
        now = time.time() if now is None else now
        self._last_now = now
        if frame_size is not None:
            self._frame_size = frame_size

        persons = [d for d in detections if is_person_label(d.label)]
        falls = [d for d in detections if is_fall_label(d.label)]
        humans = persons + falls                       # a fallen worker still counts
        self._current_people = len(humans)

        # --- unique counting with a min-frames filter to absorb flicker ---
        if count_enabled:
            for d in humans:
                if d.track_id is None:
                    continue
                self._id_frames[d.track_id] = self._id_frames.get(d.track_id, 0) + 1
                if self._id_frames[d.track_id] >= self.min_frames_for_unique:
                    self._seen_ids.add(d.track_id)

        # --- fall evidence: trained class (primary) OR geometry (fallback) ---
        # Pass the actual fallen detections (not just a bool) so the debounce can
        # capture WHERE the worker is — P1 drives the rover to that pixel box.
        geom_falls = [d for d in persons
                      if self.enable_fall_geometry and d.is_lying(self.fallen_aspect_ratio)]
        all_fall_evidence = falls + geom_falls
        self._step_fall_debounce(all_fall_evidence, now)

        # --- PPE: two sources, one result ---------------------------------
        # (a) association: a person whose required gear has no overlapping box.
        # (b) direct:      a NO-<gear> detection for gear we enforce.
        # Both are filtered by required_ppe and merged into one breach list so
        # the JSON, the overlay, and the operator never see them differently.
        missing_by_person: dict = {}
        direct: list = []        # (negation_detection, gear_name) for required gear
        if self.enable_ppe:
            items = [d for d in detections if d.label in self.required_ppe]
            missing_by_person = self._associate_ppe(persons, items)
            for d in detections:
                gear = negation_gear(d.label)
                if gear is not None and gear in self.required_ppe:
                    direct.append((d, gear))

        self._ppe_breaches = self._build_breaches(persons, missing_by_person, direct)
        self._views = self._build_views(detections, persons, falls,
                                        missing_by_person, direct)

    # ----------------------------------------------------------- fall debounce
    def _step_fall_debounce(self, fall_detections: "list[Detection]", now: float) -> None:
        """Debounce the fall signal AND remember where the worker is. While there is
        live evidence we record the largest fallen box's pixel center + size (the
        location P1 steers toward); the box is held through brief dropouts and cleared
        only when the SOS latch clears."""
        if fall_detections:
            self._last_fall_ts = now
            if self._fall_start is None:
                self._fall_start = now
            # largest fallen person = the primary victim to approach
            d = max(fall_detections, key=lambda det: det.width * det.height)
            cx = (d.x1 + d.x2) // 2
            cy = (d.y1 + d.y2) // 2
            loc = {"cx": cx, "cy": cy, "width": d.width, "height": d.height}
            if self._frame_size is not None:
                loc["frame_w"], loc["frame_h"] = int(self._frame_size[0]), int(self._frame_size[1])
            self._last_fall_location = loc
        elif self._last_fall_ts is not None and \
                (now - self._last_fall_ts) >= self.fallen_clear_seconds:
            self._fall_start = None
            self._last_fall_location = None      # clear location when the SOS clears

        if self._fall_start is None:
            self._fallen = False
        elif (now - self._fall_start) >= self.fallen_raise_seconds:
            self._fallen = True
        # else: ramping up within the raise window — hold previous state

    # ------------------------------------------------------------- PPE helper
    def _associate_ppe(self, people: list[Detection], items: list[Detection]) -> dict:
        """Return {id(person_det): tuple(missing gear)} — empty tuple = compliant.
        Each item is assigned to the single person it most overlaps."""
        worn: dict = {id(p): set() for p in people}
        for it in items:
            best, best_score = None, self.ppe_contain_thresh
            for p in people:
                score = _containment(it, p)
                if score >= best_score:
                    best, best_score = p, score
            if best is not None:
                worn[id(best)].add(it.label)
        return {id(p): tuple(g for g in self.required_ppe if g not in worn[id(p)])
                for p in people}

    def _build_breaches(self, persons, missing_by_person, direct) -> list:
        """Merge association breaches (person-tied) with standalone direct
        violations (a NO-<gear> box not overlapping any detected person — e.g.
        a close-up where the Person class didn't fire). Deduped by gear."""
        breaches = []
        for p in persons:
            miss = missing_by_person.get(id(p), ())
            if miss:
                breaches.append({
                    "temp_id": str(p.track_id) if p.track_id is not None else "?",
                    "missing_gear": list(miss),
                })
        standalone: dict = {}
        for det, gear in direct:
            if any(_containment(det, p) >= 0.3 for p in persons):
                continue   # this person's association line already reports it
            key = str(det.track_id) if det.track_id is not None else "?"
            standalone.setdefault(key, set()).add(gear)
        for key, gears in standalone.items():
            breaches.append({"temp_id": key, "missing_gear": sorted(gears)})
        return breaches

    def _build_views(self, detections, persons, falls, missing_by_person, direct) -> list:
        pid = {id(d) for d in persons}
        fid = {id(d) for d in falls}
        vio = {id(det): gear for det, gear in direct}    # required-gear violations
        views = []
        for d in detections:
            if id(d) in fid:                              # a detected fall — always red
                views.append(DetectionView(d, KIND_PERSON, fallen=True))
            elif id(d) in pid:
                lying = self.enable_fall_geometry and d.is_lying(self.fallen_aspect_ratio)
                views.append(DetectionView(d, KIND_PERSON, fallen=lying,
                                           missing_gear=missing_by_person.get(id(d), ())))
            elif id(d) in vio:                            # NO-<required gear> — amber violation
                views.append(DetectionView(d, KIND_VIOLATION, missing_gear=(vio[id(d)],)))
            elif is_negation_label(d.label):              # NO-<not enforced> — hidden
                views.append(DetectionView(d, KIND_NEGATION))
            elif d.label in self.required_ppe:
                views.append(DetectionView(d, KIND_GEAR))
            else:
                views.append(DetectionView(d, KIND_OTHER))
        return views

    # --------------------------------------------------------------- readouts
    def views(self) -> list:
        return self._views

    @property
    def total_unique_people(self) -> int:
        # If a backend gives no track IDs, fall back to the live count so the
        # dashboard never shows 0 while people are clearly on screen.
        return len(self._seen_ids) if self._seen_ids else self._current_people

    @property
    def current_people_in_frame(self) -> int:
        return self._current_people

    @property
    def fallen_worker_sos(self) -> bool:
        return self._fallen

    @property
    def fall_duration_s(self) -> float:
        """How long the current fall has persisted (0.0 when not fallen). Lets the
        mission layer escalate 'down for N seconds' -> unresponsive."""
        if not self._fallen or self._fall_start is None or self._last_now is None:
            return 0.0
        return max(0.0, self._last_now - self._fall_start)

    @property
    def ppe_breaches(self) -> list:
        return self._ppe_breaches

    def to_block(self) -> dict:
        """Return the `vision_analytics` JSON block exactly per master doc §6.

        `fallen_location` is the pixel box of the fallen worker (or None) — P1's nav
        steers the chassis so cx -> frame_w/2 and halts on box size (no depth sensor;
        the OAK is monocular, so box area is the only range cue)."""
        return {
            "total_unique_people": self.total_unique_people,
            "current_people_in_frame": self._current_people,
            "fallen_worker_sos": self._fallen,
            "fall_duration_s": round(self.fall_duration_s, 1),
            "fallen_location": self._last_fall_location if self._fallen else None,
            "fod_hazard_detected": False,   # stub — FOD webcam not wired yet
            "ppe_breaches": self._ppe_breaches,
        }
