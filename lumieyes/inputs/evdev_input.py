"""Read mouse / trackpad / keyboard straight from /dev/input (python3-evdev) and inject them as
pygame events, so the normal keyboard and mouse sources work even when SDL has no video
(the fbdev output). Joysticks are left alone: SDL handles those without a display.

The mouse moves a virtual cursor over the output's mouse_region(); a trackpad is mapped
absolutely. Hot-plug is handled by rescanning /dev/input every few seconds.
"""
from __future__ import annotations

import time

import pygame

try:
    import evdev
    from evdev import ecodes as E
except ImportError:  # pragma: no cover
    evdev = None
    E = None

# evdev key name -> pygame key name, where the simple lower-casing doesn't fit
_SPECIAL = {
    "KEY_ENTER": "return", "KEY_KPENTER": "enter", "KEY_ESC": "escape",
    "KEY_LEFTSHIFT": "left shift", "KEY_RIGHTSHIFT": "right shift",
    "KEY_LEFTCTRL": "left ctrl", "KEY_RIGHTCTRL": "right ctrl",
    "KEY_LEFTALT": "left alt", "KEY_RIGHTALT": "right alt",
    "KEY_PAGEUP": "page up", "KEY_PAGEDOWN": "page down",
    "KEY_EQUAL": "=", "KEY_MINUS": "-", "KEY_KPPLUS": "[+]", "KEY_KPMINUS": "[-]",
    "KEY_SPACE": "space", "KEY_BACKSPACE": "backspace", "KEY_TAB": "tab",
}
_MOUSE_BUTTONS = {}  # filled lazily: BTN_LEFT -> 1, BTN_MIDDLE -> 2, BTN_RIGHT -> 3


def available() -> bool:
    return evdev is not None


def _is_joystick(caps) -> bool:
    keys = set(caps.get(E.EV_KEY, []))
    return any(0x120 <= k <= 0x13F for k in keys) or any(0x2C0 <= k <= 0x2E7 for k in keys)


def classify(caps) -> str | None:
    """'mouse', 'touchpad', 'keyboard' or None, from an evdev capabilities dict."""
    keys = set(caps.get(E.EV_KEY, []))
    if _is_joystick(caps):
        return None
    if E.REL_X in caps.get(E.EV_REL, []):
        return "mouse"
    abs_codes = [a[0] if isinstance(a, tuple) else a for a in caps.get(E.EV_ABS, [])]
    if E.ABS_X in abs_codes and (E.BTN_TOUCH in keys or E.BTN_TOOL_FINGER in keys):
        return "touchpad"
    if E.KEY_A in keys and E.KEY_SPACE in keys:
        return "keyboard"
    return None


def build_keymap() -> dict:
    """evdev key code -> pygame key code, for every key pygame knows by name."""
    out = {}
    for name, code in E.ecodes.items():
        if not name.startswith("KEY_") or not isinstance(code, int):
            continue
        pg_name = _SPECIAL.get(name, name[4:].lower())
        try:
            out[code] = pygame.key.key_code(pg_name)
        except ValueError:
            pass
    return out


class EvdevInjector:
    def __init__(self, cfg: dict, region_fn):
        if evdev is None:
            raise RuntimeError("python3-evdev not installed (sudo apt install python3-evdev)")
        self.cfg = cfg or {}
        self.region_fn = region_fn
        self.grab = bool(self.cfg.get("grab", False))
        self.mouse_range = float(self.cfg.get("mouse_range", 800))
        self.devices = {}        # path -> (InputDevice, kind)
        self.keymap = build_keymap()
        _MOUSE_BUTTONS.update({E.BTN_LEFT: 1, E.BTN_MIDDLE: 2, E.BTN_RIGHT: 3})
        self.ctrl = set()
        self.cursor = None
        self.last_scan = 0.0
        self._scan()

    # -- devices ---------------------------------------------------------------------
    def _scan(self):
        self.last_scan = time.monotonic()
        for path in evdev.list_devices():
            if path in self.devices:
                continue
            try:
                dev = evdev.InputDevice(path)
                kind = classify(dev.capabilities())
            except OSError:
                continue
            if kind is None:
                dev.close()
                continue
            if self.grab:
                try:
                    dev.grab()
                except OSError:
                    pass
            self.devices[path] = (dev, kind)
            print(f"[evdev] {kind}: {dev.name} ({path})")

    def _drop(self, path):
        dev, kind = self.devices.pop(path)
        print(f"[evdev] {kind} removed: {dev.name}")
        try:
            dev.close()
        except OSError:
            pass

    # -- events ----------------------------------------------------------------------
    def _region(self):
        r = self.region_fn() if self.region_fn else None
        return r or pygame.Rect(0, 0, 1000, 1000)

    def _post(self, etype, **kw):
        pygame.event.post(pygame.event.Event(etype, **kw))

    def _move(self, x, y):
        r = self._region()
        x = max(r.left, min(r.right - 1, x))
        y = max(r.top, min(r.bottom - 1, y))
        self.cursor = (x, y)
        self._post(pygame.MOUSEMOTION, pos=(int(x), int(y)), rel=(0, 0), buttons=(0, 0, 0))

    def _handle(self, dev, kind, ev):
        if ev.type == E.EV_KEY:
            if ev.code in _MOUSE_BUTTONS and kind in ("mouse", "touchpad"):
                if ev.value in (0, 1):
                    r = self._region()
                    pos = tuple(int(v) for v in (self.cursor or r.center))
                    self._post(pygame.MOUSEBUTTONDOWN if ev.value else pygame.MOUSEBUTTONUP,
                               pos=pos, button=_MOUSE_BUTTONS[ev.code])
                return
            key = self.keymap.get(ev.code)
            if key is None or ev.value == 2:          # ignore auto-repeat
                return
            if ev.code in (E.KEY_LEFTCTRL, E.KEY_RIGHTCTRL):
                (self.ctrl.add if ev.value else self.ctrl.discard)(ev.code)
            mod = pygame.KMOD_CTRL if self.ctrl else 0
            self._post(pygame.KEYDOWN if ev.value else pygame.KEYUP, key=key, mod=mod,
                       scancode=ev.code, unicode="")
        elif ev.type == E.EV_REL:
            r = self._region()
            if ev.code in (E.REL_X, E.REL_Y):
                cx, cy = self.cursor or r.center
                k = r.w / self.mouse_range
                if ev.code == E.REL_X:
                    cx += ev.value * k
                else:
                    cy += ev.value * k
                self._move(cx, cy)
            elif ev.code == E.REL_WHEEL:
                self._post(pygame.MOUSEWHEEL, x=0, y=ev.value, flipped=False)
        elif ev.type == E.EV_ABS and kind == "touchpad" and ev.code in (E.ABS_X, E.ABS_Y):
            info = dev.absinfo(ev.code)
            span = max(1, info.max - info.min)
            f = (ev.value - info.min) / span
            r = self._region()
            cx, cy = self.cursor or r.center
            if ev.code == E.ABS_X:
                cx = r.left + f * r.w
            else:
                cy = r.top + f * r.h
            self._move(cx, cy)

    def pump(self):
        if time.monotonic() - self.last_scan > 3.0:
            self._scan()
        for path, (dev, kind) in list(self.devices.items()):
            try:
                for ev in dev.read():
                    self._handle(dev, kind, ev)
            except BlockingIOError:
                pass
            except OSError:
                self._drop(path)

    def close(self):
        for path in list(self.devices):
            self._drop(path)
