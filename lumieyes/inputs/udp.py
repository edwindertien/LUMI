"""UDP/JSON source: lets other processes (vehicle controller, show control, a camera tracker)
drive the eyes and fill the status panel. One JSON object per datagram, any combination of:

  {"gaze": [x, y]}                  -1..1, active for gaze_timeout_s
  {"press": "A"}  {"press": ["A", "RT"]}   momentary logical buttons (button_hold_s)
  {"hold": {"EYELID": true}}        latch a button until set false
  {"image": 3}                      POV image 1..8, 0 = off
  {"brightness": 0.5}               0..1, null to release
  {"status": {"battery": "48.1 V", "speed": "3 km/h"}}   shown in the status panel

Test:  echo '{"press":"A"}' | nc -u -w0 127.0.0.1 9001
"""
from __future__ import annotations

import json
import socket

from .base import InputSource, SourceFrame


class UdpSource(InputSource):
    name = "udp"

    def __init__(self, cfg, app_cfg):
        super().__init__(cfg, app_cfg)
        self.port = int(cfg.get("port", 9001))
        self.gaze_timeout = float(cfg.get("gaze_timeout_s", 1.0))
        self.hold_s = float(cfg.get("button_hold_s", 0.3))
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((cfg.get("bind", "0.0.0.0"), self.port))
        self.sock.setblocking(False)
        self.gaze = None
        self.gaze_t = -1e9
        self.pressed = {}      # name -> until
        self.latched = set()
        self.image = 0
        self.brightness = None
        self.status = {}
        print(f"[udp] listening on port {self.port}")

    def _handle(self, msg: dict, now: float):
        if "gaze" in msg and msg["gaze"] is not None:
            gx, gy = msg["gaze"]
            self.gaze = (max(-1.0, min(1.0, float(gx))), max(-1.0, min(1.0, float(gy))))
            self.gaze_t = now
        if "press" in msg:
            names = msg["press"] if isinstance(msg["press"], list) else [msg["press"]]
            for n in names:
                self.pressed[str(n)] = now + self.hold_s
        for n, v in (msg.get("hold") or {}).items():
            (self.latched.add if v else self.latched.discard)(str(n))
        if "image" in msg:
            self.image = int(msg["image"] or 0)
        if "brightness" in msg:
            b = msg["brightness"]
            self.brightness = None if b is None else max(0.0, min(1.0, float(b)))
        if isinstance(msg.get("status"), dict):
            self.status.update({str(k): v for k, v in msg["status"].items()})

    def poll(self, now):
        while True:
            try:
                data, _ = self.sock.recvfrom(4096)
            except (BlockingIOError, OSError):
                break
            try:
                msg = json.loads(data.decode("utf-8"))
                if isinstance(msg, dict):
                    self._handle(msg, now)
            except (ValueError, TypeError) as ex:
                print(f"[udp] bad message: {ex}")
        f = SourceFrame()
        if self.gaze is not None:
            f.gaze = self.gaze
            f.gaze_active = (now - self.gaze_t) < self.gaze_timeout
        self.pressed = {n: t for n, t in self.pressed.items() if t > now}
        f.buttons = set(self.pressed) | self.latched
        f.hat = self.image
        f.brightness = self.brightness
        f.status = dict(self.status)
        return f

    def close(self):
        self.sock.close()
