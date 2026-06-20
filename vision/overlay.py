#!/usr/bin/env python3
"""
Shared rendering for the MTU Sentinel vision pipeline — presentation ONLY.

This file computes nothing about the scene. It receives the brain's per-detection
view models (vision_core.DetectionView) plus the §6 JSON block, and paints them.
Person status is encoded as a traffic light so the demo reads at a glance:

    GREEN  = person, all required PPE on       (compliant)
    AMBER  = person, missing required PPE       (breach)
    RED    = person, fallen (debounced SOS)     (emergency — overrides breach)
    CYAN   = a tracked PPE item (helmet/vest…)

Both the webcam backend and the future OAK backend call render() so the demo
looks identical regardless of the eyes.
"""
from __future__ import annotations

import cv2

from vision_core import (DetectionView, KIND_PERSON, KIND_GEAR,
                         KIND_VIOLATION, KIND_NEGATION, KIND_OTHER)

FONT = cv2.FONT_HERSHEY_SIMPLEX

# Traffic-light palette (BGR).
RED = (60, 60, 235)       # fallen / emergency
AMBER = (40, 190, 255)    # PPE breach
GREEN = (90, 215, 120)    # compliant
CYAN = (210, 200, 90)     # tracked gear item
GREY = (150, 150, 150)    # other / muted
WHITE = (245, 245, 245)
INK = (25, 25, 25)        # chip background


def _panel(frame, x1, y1, x2, y2, alpha=0.55, color=(20, 20, 20)) -> None:
    """Translucent filled rectangle so text/boxes stay readable over any scene."""
    x1, y1 = max(0, x1), max(0, y1)
    sub = frame[y1:y2, x1:x2]
    if sub.size == 0:
        return
    overlay = sub.copy()
    overlay[:] = color
    cv2.addWeighted(overlay, alpha, sub, 1 - alpha, 0, sub)


def _chip(frame, x, y, text, fg=WHITE, bg=INK, scale=0.5) -> None:
    """A filled label chip with text, anchored bottom-left at (x, y)."""
    (tw, th), _ = cv2.getTextSize(text, FONT, scale, 1)
    top = max(0, y - th - 8)
    _panel(frame, x, top, x + tw + 10, top + th + 8, alpha=0.7, color=bg)
    cv2.putText(frame, text, (x + 5, top + th + 2), FONT, scale, fg, 1, cv2.LINE_AA)


def _person_style(v: DetectionView):
    """Return (color, thickness, status_text) for a person view — RED/AMBER/GREEN."""
    if v.fallen:
        return RED, 3, "FALLEN — SOS"
    if v.in_breach:
        return AMBER, 2, "MISSING: " + ", ".join(v.missing_gear)
    return GREEN, 2, "PPE OK"


def draw_views(frame, views: list, show_all: bool = False) -> None:
    """Draw gear behind, people in front. `show_all` reveals muted negation/other
    boxes (off by default to keep the frame clean)."""
    persons = [v for v in views if v.kind == KIND_PERSON]
    gear = [v for v in views if v.kind == KIND_GEAR]
    violations = [v for v in views if v.kind == KIND_VIOLATION]
    muted = [v for v in views if v.kind in (KIND_NEGATION, KIND_OTHER)]

    if show_all:
        for v in muted:
            d = v.det
            cv2.rectangle(frame, (d.x1, d.y1), (d.x2, d.y2), GREY, 1)
            cv2.putText(frame, d.label, (d.x1 + 2, max(10, d.y1 - 4)),
                        FONT, 0.4, GREY, 1, cv2.LINE_AA)

    for v in gear:
        d = v.det
        cv2.rectangle(frame, (d.x1, d.y1), (d.x2, d.y2), CYAN, 1)
        cv2.putText(frame, f"{d.label} {d.confidence:.2f}",
                    (d.x1 + 2, max(10, d.y1 - 4)), FONT, 0.42, CYAN, 1, cv2.LINE_AA)

    # direct NO-<gear> violations: amber, e.g. "NO HARDHAT"
    for v in violations:
        d = v.det
        cv2.rectangle(frame, (d.x1, d.y1), (d.x2, d.y2), AMBER, 2)
        label = "NO " + " / ".join(g.upper() for g in v.missing_gear)
        _chip(frame, d.x1, d.y1, label, fg=WHITE, bg=AMBER, scale=0.5)

    for v in persons:
        d = v.det
        color, thick, status = _person_style(v)
        cv2.rectangle(frame, (d.x1, d.y1), (d.x2, d.y2), color, thick)
        tag = f"#{d.track_id} " if d.track_id is not None else ""
        _chip(frame, d.x1, d.y1, f"{tag}{status}", fg=WHITE, bg=color, scale=0.5)


def draw_hud(frame, block: dict, fps: float) -> None:
    n_breach = len(block.get("ppe_breaches", []))
    sos = block["fallen_worker_sos"]
    lines = [
        ("unique people", str(block["total_unique_people"]), WHITE),
        ("in frame",      str(block["current_people_in_frame"]), WHITE),
        ("PPE breaches",  str(n_breach), AMBER if n_breach else GREEN),
        ("fallen SOS",    "ACTIVE" if sos else "clear", RED if sos else GREEN),
        ("fps",           f"{fps:4.1f}", CYAN),
    ]
    _panel(frame, 8, 8, 250, 16 + 26 * len(lines))
    for i, (k, val, c) in enumerate(lines):
        y = 34 + i * 26
        cv2.putText(frame, f"{k}:", (16, y), FONT, 0.55, WHITE, 1, cv2.LINE_AA)
        cv2.putText(frame, val, (170, y), FONT, 0.6, c, 2, cv2.LINE_AA)


def draw_sos_banner(frame) -> None:
    h, w = frame.shape[:2]
    _panel(frame, 0, h - 46, w, h, alpha=0.7, color=(0, 0, 120))
    text = "!!  FALLEN WORKER - SOS  !!"
    (tw, _), _ = cv2.getTextSize(text, FONT, 0.9, 2)
    cv2.putText(frame, text, ((w - tw) // 2, h - 16), FONT, 0.9, WHITE, 2, cv2.LINE_AA)


def render(frame, views: list, block: dict, fps: float, show_all: bool = False) -> None:
    """One call to paint the whole frame for either backend. `views` is the brain's
    render model (VisionAnalytics.views())."""
    draw_views(frame, views, show_all=show_all)
    draw_hud(frame, block, fps)
    if block["fallen_worker_sos"]:
        draw_sos_banner(frame)
