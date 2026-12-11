"""Joystick tools: 'probe' shows live values, 'learn' builds a profile by moving the controls
(the equivalent of GameControlPlus's configuration window, but in a terminal — works over SSH)."""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")   # no window needed
import pygame  # noqa: E402

from .config import list_profiles, load_profile, profile_path, save_profile  # noqa: E402

LEARN_AXES = [
    ("XPOS", "pupil horizontal — push it to the RIGHT", +1),
    ("YPOS", "pupil vertical — push it DOWN (eyes look down)", +1),
    ("ZPOS", "brightness — move it to BRIGHT", +1),
    ("ZROTATE", "emotion dial (optional) — move it to one end", +1),
]
LEARN_BUTTONS = [
    ("EYELID", "close the eyelids"), ("DILATE", "dilate pupils"),
    ("A", "sound 'yes' / happy"), ("B", "sound 'angry'"), ("X", "sound 'no' / sad"),
    ("Y", "sound 'calculate'"), ("RT", "shift modifier (alarm/startup/shutdown/breakdown)"),
    ("RS", "sound 'moving'"), ("START", "wake up"), ("BACK", "go to sleep"),
]


def _init():
    pygame.init()
    pygame.display.set_mode((1, 1))
    pygame.joystick.init()


def _pick(index=None):
    n = pygame.joystick.get_count()
    if n == 0:
        print("No joystick found. Plug in the picoControl receiver (or a gamepad) and retry.")
        sys.exit(1)
    for i in range(n):
        j = pygame.joystick.Joystick(i)
        print(f"  [{i}] {j.get_name()}  axes {j.get_numaxes()}  buttons {j.get_numbuttons()}  "
              f"hats {j.get_numhats()}")
    j = pygame.joystick.Joystick(index or 0)
    j.init()
    return j


def probe(index=None):
    _init()
    print("Joysticks:")
    j = _pick(index)
    print(f"\nLive values of [{index or 0}] — Ctrl+C to stop\n")
    try:
        while True:
            pygame.event.pump()
            ax = " ".join(f"a{i}:{j.get_axis(i):+.2f}" for i in range(j.get_numaxes()))
            bt = " ".join(str(i) for i in range(j.get_numbuttons()) if j.get_button(i)) or "-"
            ht = " ".join(f"h{i}:{j.get_hat(i)}" for i in range(j.get_numhats()))
            sys.stdout.write(f"\r{ax} | buttons: {bt:<12} | {ht}      ")
            sys.stdout.flush()
            time.sleep(0.05)
    except KeyboardInterrupt:
        print()


def _snapshot(j):
    pygame.event.pump()
    return [j.get_axis(i) for i in range(j.get_numaxes())], \
           [j.get_button(i) for i in range(j.get_numbuttons())], \
           [j.get_hat(i) for i in range(j.get_numhats())]


def _wait_rest(j, rest_axes, timeout=5.0):
    t = time.time()
    while time.time() - t < timeout:
        a, b, _ = _snapshot(j)
        if not any(b) and all(abs(x - r) < 0.3 for x, r in zip(a, rest_axes)):
            return
        time.sleep(0.02)


def learn(name, index=None, timeout=8.0):
    _init()
    print("Joysticks:")
    j = _pick(index)
    print(f"\nLearning profile '{name}' for '{j.get_name()}'.")
    print("Leave all sticks centred and switches in their rest position...")
    time.sleep(1.5)
    rest, _, _ = _snapshot(j)
    print("Rest position recorded. For each control: move it within "
          f"{timeout:.0f} s, or wait to skip.\n")

    prof = {"name": name, "match": j.get_name(), "axes": {}, "buttons": {}, "hats": {}}
    used_axes = set()

    for logical, prompt, want_sign in LEARN_AXES:
        print(f"  {logical:8s} {prompt} ... ", end="", flush=True)
        t = time.time()
        best = None
        while time.time() - t < timeout:
            a, _, _ = _snapshot(j)
            dev = [(abs(v - r), i, v - r) for i, (v, r) in enumerate(zip(a, rest)) if i not in used_axes]
            if dev:
                d, i, signed = max(dev)
                if d > 0.6:
                    best = (i, signed)
                    break
            time.sleep(0.02)
        if best is None:
            print("skipped")
            continue
        i, signed = best
        invert = (signed > 0) != (want_sign > 0)
        prof["axes"][logical] = {"axis": i, "invert": invert, "multiplier": 1.0, "deadzone": 0.15}
        used_axes.add(i)
        print(f"axis {i}{' (inverted)' if invert else ''}")
        _wait_rest(j, rest)

    for logical, prompt in LEARN_BUTTONS:
        print(f"  {logical:8s} press the control for: {prompt} ... ", end="", flush=True)
        t = time.time()
        found = None
        while time.time() - t < timeout and found is None:
            a, b, _ = _snapshot(j)
            for i, v in enumerate(b):
                if v:
                    found = i
                    break
            if found is None:     # an RC switch on an axis
                for i, (v, r) in enumerate(zip(a, rest)):
                    if i not in used_axes and abs(v - r) > 0.6:
                        thr = round((v + r) / 2, 2)
                        found = {"axis": i, "above": thr} if v > r else {"axis": i, "below": thr}
                        break
            time.sleep(0.02)
        if found is None:
            print("skipped")
            continue
        prof["buttons"][logical] = found
        print(f"{'button ' + str(found) if isinstance(found, int) else found}")
        _wait_rest(j, rest)

    if j.get_numhats() > 0:
        prof["hats"]["POV"] = 0
        print("  POV      hat 0 (images on hat positions NW, N, NE, E, SE, S, SW, W)")

    path = save_profile(name, prof, header=f"# learned for '{j.get_name()}' on "
                                           f"{time.strftime('%Y-%m-%d %H:%M')}")
    print(f"\nSaved {path}")
    print(f"Use it with:  python3 lumi_eyes.py --profile {name}   "
          f"(or set input.joystick.profile in config/local.yaml)")


def show_profiles():
    for p in list_profiles():
        try:
            d = load_profile(p)
            print(f"  {p:16s} match='{d.get('match', '')}'  {profile_path(p)}")
        except Exception as ex:
            print(f"  {p:16s} (broken: {ex})")
