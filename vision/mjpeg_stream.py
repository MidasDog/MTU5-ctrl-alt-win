#!/usr/bin/env python3
"""
Tiny, dependency-free MJPEG streamer for the rover's ANNOTATED camera feed.

The vision loop already renders detection boxes / fall / PPE / gaze HUD onto each
frame; this serves those SAME annotated frames as an MJPEG stream that the dashboard
embeds in a plain <img>. So the operator sees exactly what the rover sees, with the
AI overlay — the most demo-friendly view.

Transport note: this is a DIRECT Pi->browser stream over the local network (the demo
hotspot), NOT through Firebase. Video has no business in a document DB; telemetry goes
via Firebase (works for the remote teammate too), the live feed goes over the LAN.

Stdlib http.server only (+ cv2 for JPEG encode, already imported by the backends).
Runs in a daemon thread, wrapped so it can never block or crash the vision loop.

  GET /          -> minimal HTML viewer
  GET /stream    -> multipart/x-mixed-replace MJPEG (live)
  GET /snapshot  -> a single JPEG (latest frame)
"""
from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

_PAGE = b"""<!doctype html><title>Rover Camera</title>
<body style="margin:0;background:#0f172a">
<img src="/stream" style="width:100%;height:100vh;object-fit:contain"></body>"""


class FrameStreamer:
    """Hold the latest annotated frame as JPEG and serve it as MJPEG."""

    def __init__(self, port: int, host: str = "0.0.0.0", quality: int = 70):
        self._lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._quality = int(quality)
        streamer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):       # silence per-request logging
                pass

            def _cors_jpeg_headers(self, length: int):
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(length))
                self.send_header("Access-Control-Allow-Origin", "*")

            def do_GET(self):
                if self.path.startswith("/stream"):
                    self._serve_stream()
                elif self.path.startswith("/snapshot"):
                    self._serve_snapshot()
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.end_headers()
                    self.wfile.write(_PAGE)

            def _serve_snapshot(self):
                jpeg = streamer.latest()
                if jpeg is None:
                    self.send_error(503)
                    return
                self.send_response(200)
                self._cors_jpeg_headers(len(jpeg))
                self.end_headers()
                self.wfile.write(jpeg)

            def _serve_stream(self):
                self.send_response(200)
                self.send_header("Cache-Control", "no-cache, private")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Type",
                                 "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        jpeg = streamer.latest()
                        if jpeg is not None:
                            self.wfile.write(b"--frame\r\n")
                            self.wfile.write(b"Content-Type: image/jpeg\r\n")
                            self.wfile.write(f"Content-Length: {len(jpeg)}\r\n\r\n".encode())
                            self.wfile.write(jpeg)
                            self.wfile.write(b"\r\n")
                        time.sleep(0.04)         # ~25 fps cap
                except (BrokenPipeError, ConnectionResetError):
                    pass                          # client closed the tab — fine

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def start(self) -> "FrameStreamer":
        self._thread.start()
        return self

    def latest(self) -> bytes | None:
        with self._lock:
            return self._jpeg

    def update(self, frame_bgr) -> None:
        """Encode the latest annotated frame. Never raises into the vision loop."""
        try:
            ok, buf = cv2.imencode(".jpg", frame_bgr,
                                   [int(cv2.IMWRITE_JPEG_QUALITY), self._quality])
            if ok:
                with self._lock:
                    self._jpeg = buf.tobytes()
        except Exception as e:
            print(f"[stream] encode failed (vision continues): {e}")

    def close(self) -> None:
        try:
            self._server.shutdown()
        except Exception:
            pass
