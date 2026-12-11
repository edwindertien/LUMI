"""Camera source — placeholder for a later 'look at people' mode.

Interface to fill in: poll() returns a SourceFrame with
    gaze=(x, y) in -1..1 (where the eyes should look), gaze_active=True while someone is tracked.

Recommendation for a Pi Zero: run the vision in a *separate process* (OpenCV / MediaPipe /
a Pi AI camera) and send {"gaze": [x, y]} datagrams to the UDP source (input.udp). The eye
loop then stays light and a crashed tracker can never freeze the eyes.
"""
from __future__ import annotations

from .base import InputSource, SourceFrame


class CameraSource(InputSource):
    name = "camera"

    def __init__(self, cfg, app_cfg):
        super().__init__(cfg, app_cfg)
        print("[camera] placeholder source — not implemented yet (see inputs/camera.py)")

    def poll(self, now):
        return SourceFrame()
