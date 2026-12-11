"""Mouse / trackpad source: the eyes look at the pointer.

The pointer position is normalised over a region supplied by the output (in debug mode the
enlarged eye preview, in show mode the whole screen). Clicks = eyelid / dilate, wheel = brightness.
"""
from __future__ import annotations

import time

import pygame

from .base import InputSource, SourceFrame


class MouseSource(InputSource):
    name = "mouse"

    def __init__(self, cfg, app_cfg, region_fn=None):
        super().__init__(cfg, app_cfg)
        self.idle_timeout = float(cfg.get("idle_timeout_s", 3))
        self.map = {1: (cfg.get("buttons") or {}).get("left"),
                    2: (cfg.get("buttons") or {}).get("middle"),
                    3: (cfg.get("buttons") or {}).get("right")}
        self.wheel_step = float(cfg.get("wheel_brightness_step", 0.05))
        self.region_fn = region_fn
        self.pos = None
        self.pressed = set()
        self.brightness = None
        self.last_use = -1e9

    def handle_event(self, ev):
        now = time.monotonic()
        if ev.type == pygame.MOUSEMOTION:
            self.pos = ev.pos
            self.last_use = now
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button in self.map:
            if self.map[ev.button]:
                self.pressed.add(self.map[ev.button])
            self.last_use = now
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button in self.map:
            self.pressed.discard(self.map[ev.button])
        elif ev.type == pygame.MOUSEWHEEL:
            b = 1.0 if self.brightness is None else self.brightness
            self.brightness = max(0.0, min(1.0, b + ev.y * self.wheel_step))

    def poll(self, now):
        f = SourceFrame()
        if self.pos is not None and self.region_fn is not None:
            r = self.region_fn()
            if r and r.w > 0 and r.h > 0:
                gx = (self.pos[0] - r.x) / r.w * 2 - 1
                gy = (self.pos[1] - r.y) / r.h * 2 - 1
                f.gaze = (max(-1.0, min(1.0, gx)), max(-1.0, min(1.0, gy)))
                f.gaze_active = (now - self.last_use) < self.idle_timeout
        f.buttons = set(self.pressed)
        f.brightness = self.brightness
        return f
