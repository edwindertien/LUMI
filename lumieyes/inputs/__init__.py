"""Input sources and the arbiter that merges them."""
from __future__ import annotations

from .base import InputSource, SourceFrame

__all__ = ["InputSource", "SourceFrame", "build_sources", "merge"]


def build_sources(cfg: dict, profile_override=None, mouse_region_fn=None, headless=False) -> dict:
    icfg = cfg["input"]
    out = {}
    for name in icfg.get("priority", []):
        sc = icfg.get(name) or {}
        if not sc.get("enabled", False):
            continue
        try:
            if name == "joystick":
                from .joystick import JoystickSource
                out[name] = JoystickSource(sc, cfg, profile_override)
            elif name == "keyboard" and not headless:
                from .keyboard import KeyboardSource
                out[name] = KeyboardSource(sc, cfg)
            elif name == "mouse" and not headless:
                from .mouse import MouseSource
                out[name] = MouseSource(sc, cfg, mouse_region_fn)
            elif name == "auto":
                from .autogaze import AutoGazeSource
                out[name] = AutoGazeSource(sc, cfg)
            elif name == "camera":
                from .camera import CameraSource
                out[name] = CameraSource(sc, cfg)
            elif name == "udp":
                from .udp import UdpSource
                out[name] = UdpSource(sc, cfg)
        except Exception as ex:  # a broken source must never stop the eyes
            print(f"[input] could not start '{name}': {ex}")
    return out


class Merged:
    def __init__(self):
        self.gaze = (0.0, 0.0)
        self.gaze_source = "none"
        self.smoothing = None
        self.brightness = None
        self.emotion_axis = None
        self.buttons = set()
        self.hat = 0
        self.blink = False
        self.status = {}


def merge(frames: dict, order: list) -> Merged:
    """Gaze: first *active* source in priority order. Brightness / emotion dial: first source
    that provides one. Buttons: union of all. Hat: first non-zero."""
    m = Merged()
    for name in order:
        f = frames.get(name)
        if f is None:
            continue
        if m.gaze_source == "none" and f.gaze_active and f.gaze is not None:
            m.gaze, m.gaze_source, m.smoothing = f.gaze, name, f.smoothing
        if m.brightness is None and f.brightness is not None:
            m.brightness = f.brightness
        if m.emotion_axis is None and f.emotion_axis is not None:
            m.emotion_axis = f.emotion_axis
        m.buttons |= f.buttons
        if not m.hat and f.hat:
            m.hat = f.hat
        m.blink = m.blink or (f.blink and m.gaze_source == name)
        m.status.update(f.status)
    return m
