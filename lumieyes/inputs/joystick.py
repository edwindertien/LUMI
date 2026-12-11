"""HID joystick / gamepad source with stored mapping profiles (GameControlPlus replacement).

Hot-plug aware: if the picoControl receiver is unplugged the eyes fall back to the next
source (usually auto gaze) and pick the joystick up again when it reappears.
"""
from __future__ import annotations

import pygame

from ..config import load_profile
from .base import HAT_TO_POS, InputSource, SourceFrame

GAZE_EPS = 0.03


class JoystickSource(InputSource):
    name = "joystick"

    def __init__(self, cfg, app_cfg, profile_name=None):
        super().__init__(cfg, app_cfg)
        self.profile_name = profile_name or cfg.get("profile", "picocontrol")
        self.profile = load_profile(self.profile_name)
        self.idle_timeout = float(cfg.get("idle_timeout_s", 0) or 0)
        self.js = None
        self.last_gaze = None
        self.last_move = 0.0
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        self._connect()

    # -- device management -----------------------------------------------------------
    def _connect(self):
        self.js = None
        want = (self.profile.get("match") or "").lower()
        for i in range(pygame.joystick.get_count()):
            j = pygame.joystick.Joystick(i)
            if not want or want in j.get_name().lower():
                j.init()
                self.js = j
                print(f"[joystick] using '{j.get_name()}' ({j.get_numaxes()} axes, "
                      f"{j.get_numbuttons()} buttons, {j.get_numhats()} hats) "
                      f"profile '{self.profile_name}'")
                return
        print(f"[joystick] no device matching '{want or '*'}' — waiting for hot-plug")

    def handle_event(self, ev):
        if ev.type == pygame.JOYDEVICEADDED and self.js is None:
            self._connect()
        elif ev.type == pygame.JOYDEVICEREMOVED:
            if self.js is not None and getattr(ev, "instance_id", None) == self.js.get_instance_id():
                print("[joystick] disconnected")
                self.js = None

    # -- reading -----------------------------------------------------------------------
    def _axis(self, spec):
        if spec is None or self.js is None:
            return None
        if isinstance(spec, int):
            spec = {"axis": spec}
        i = int(spec["axis"])
        if i >= self.js.get_numaxes():
            return None
        v = self.js.get_axis(i)
        if spec.get("invert"):
            v = -v
        if abs(v) < float(spec.get("deadzone", 0.0)):   # GCP 'tolerance'
            v = 0.0
        v *= float(spec.get("multiplier", 1.0))
        return max(-1.0, min(1.0, v))

    def _button(self, spec) -> bool:
        if spec is None or self.js is None:
            return False
        if isinstance(spec, int):
            return spec < self.js.get_numbuttons() and bool(self.js.get_button(spec))
        if isinstance(spec, dict) and "axis" in spec:      # RC switch on an axis
            i = int(spec["axis"])
            if i >= self.js.get_numaxes():
                return False
            v = self.js.get_axis(i)
            if "above" in spec:
                return v > float(spec["above"])
            if "below" in spec:
                return v < float(spec["below"])
        if isinstance(spec, dict) and "button" in spec:
            return self._button(int(spec["button"]))
        return False

    def poll(self, now):
        f = SourceFrame()
        if self.js is None:
            return f
        axes = self.profile.get("axes") or {}
        x = self._axis(axes.get("XPOS"))
        y = self._axis(axes.get("YPOS"))
        if x is not None or y is not None:
            g = (x or 0.0, y or 0.0)
            if self.last_gaze is None or abs(g[0] - self.last_gaze[0]) > GAZE_EPS \
                    or abs(g[1] - self.last_gaze[1]) > GAZE_EPS:
                self.last_gaze = g
                self.last_move = now
            f.gaze = g
            f.gaze_active = self.idle_timeout <= 0 or (now - self.last_move) < self.idle_timeout
        z = self._axis(axes.get("ZPOS"))
        if z is not None:
            f.brightness = (z + 1) / 2          # sketch: map(ZPOS,-1,1,255,0) as overlay alpha
        f.emotion_axis = self._axis(axes.get("ZROTATE"))
        for name, spec in (self.profile.get("buttons") or {}).items():
            if self._button(spec):
                f.buttons.add(name)
        hats = self.profile.get("hats") or {}
        hi = hats.get("POV")
        if hi is not None and int(hi) < self.js.get_numhats():
            f.hat = HAT_TO_POS.get(tuple(self.js.get_hat(int(hi))), 0)
        f.status["joystick"] = self.js.get_name()
        return f

    def describe(self):
        return f"joystick ({self.js.get_name() if self.js else 'not connected'})"
