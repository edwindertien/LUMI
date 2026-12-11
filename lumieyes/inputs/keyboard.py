"""Keyboard source: arrows move the gaze, letters act as the gamepad buttons, 1-8 show images."""
from __future__ import annotations

import time

import pygame

from .base import InputSource, SourceFrame


def _codes(names):
    out = set()
    for n in names or []:
        try:
            out.add(pygame.key.key_code(str(n)))
        except ValueError:
            print(f"[keyboard] unknown key name '{n}'")
    return out


class KeyboardSource(InputSource):
    name = "keyboard"

    def __init__(self, cfg, app_cfg):
        super().__init__(cfg, app_cfg)
        self.idle_timeout = float(cfg.get("idle_timeout_s", 5))
        self.speed = float(cfg.get("gaze_speed", 2.5))
        self.return_center = bool(cfg.get("return_to_center", False))
        self.bstep = float(cfg.get("brightness_step", 0.1))
        self.buttons = {name: _codes(keys) for name, keys in (cfg.get("bindings") or {}).items()}
        gk = cfg.get("gaze_keys") or {}
        self.gaze_keys = {d: _codes(gk.get(d)) for d in ("left", "right", "up", "down", "center")}
        self.image_keys = [_codes([k]) for k in (cfg.get("image_keys") or [])]
        bk = cfg.get("brightness_keys") or {}
        self.bright_up, self.bright_down = _codes(bk.get("up")), _codes(bk.get("down"))
        self.held = set()
        self.gx = self.gy = 0.0
        self.brightness = None
        self.last_t = None
        self.last_use = -1e9

    def handle_event(self, ev):
        if ev.type == pygame.KEYDOWN:
            self.held.add(ev.key)
            if ev.key in self.bright_up or ev.key in self.bright_down:
                b = 1.0 if self.brightness is None else self.brightness
                b += self.bstep if ev.key in self.bright_up else -self.bstep
                self.brightness = max(0.0, min(1.0, b))
            if ev.key in self.gaze_keys["center"]:
                self.gx = self.gy = 0.0
                self.last_use = time.monotonic()
        elif ev.type == pygame.KEYUP:
            self.held.discard(ev.key)

    def _down(self, codes):
        return bool(codes & self.held)

    def poll(self, now):
        f = SourceFrame()
        dt = 0.0 if self.last_t is None else min(0.1, now - self.last_t)
        self.last_t = now
        dx = self._down(self.gaze_keys["right"]) - self._down(self.gaze_keys["left"])
        dy = self._down(self.gaze_keys["down"]) - self._down(self.gaze_keys["up"])
        if dx or dy:
            self.gx = max(-1.0, min(1.0, self.gx + dx * self.speed * dt))
            self.gy = max(-1.0, min(1.0, self.gy + dy * self.speed * dt))
            self.last_use = now
        elif self.return_center:
            k = max(0.0, 1 - 4 * dt)
            self.gx *= k
            self.gy *= k
        f.gaze = (self.gx, self.gy)
        f.gaze_active = (now - self.last_use) < self.idle_timeout
        for name, codes in self.buttons.items():
            if self._down(codes):
                f.buttons.add(name)
        for i, codes in enumerate(self.image_keys):
            if self._down(codes):
                f.hat = i + 1
        f.brightness = self.brightness
        return f

    def describe(self):
        return "keyboard"
