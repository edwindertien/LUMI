"""Main loop: inputs -> actions -> behaviour (fixed 60 Hz) -> renderer -> output."""
from __future__ import annotations

import os
import time

import pygame

from .actions import ActionEngine, emotion_from_axis
from .audio import Audio
from .behaviour import EMOTIONS, NEUTRAL, EyeBehaviour, EyeInputs
from .config import resolve
from .display import make_output
from .inputs import build_sources, merge
from .renderer import Assets, EyeRenderer

TICK_MS = 1000 / 60


class App:
    def __init__(self, cfg, mode=None, output=None, profile=None):
        self.cfg = cfg
        self.mode = mode or cfg["display"].get("mode", "debug")
        self.output_kind = output or cfg["display"].get("output", "pygame")
        if self.output_kind == "fbdev":
            os.environ["SDL_VIDEODRIVER"] = "dummy"
        pygame.init()
        self.out = self._open_output()
        self.injector = self._open_injector()

        self.assets = Assets(resolve(cfg["images"].get("folder", "data")))
        self.renderer = EyeRenderer(cfg, self.assets, cfg["images"]["files"],
                                    int(cfg["eyes"].get("lid_antialias", 2)))
        self.behaviour = EyeBehaviour(cfg)
        self.audio = Audio(cfg, resolve(cfg["sounds"].get("folder", "data")))
        self.actions = ActionEngine(cfg, self.audio)
        headless = self.output_kind == "fbdev" and self.injector is None
        self.sources = build_sources(cfg, profile, lambda: self.out.mouse_region(), headless)
        self.order = [n for n in cfg["input"]["priority"] if n in self.sources]
        self.forced = None              # Tab in debug mode cycles a forced gaze source
        self.fps = 0.0
        self.running = True
        self.merged = None
        self.state = None
        self._acc = 0.0
        self._last = time.monotonic()
        self._sim_ms = 0.0
        print(f"[app] sources (priority): {', '.join(self.order)}")

    # -- output ---------------------------------------------------------------------------
    def _open_output(self):
        if self.output_kind == "fbdev":
            pygame.display.set_mode((1, 1))          # dummy surface for image conversion
            return make_output(self.cfg, self.mode, "fbdev")
        try:
            return make_output(self.cfg, self.mode, "pygame")
        except pygame.error as ex:
            if not self.cfg["display"].get("fallback_to_fbdev", True):
                raise
            print(f"[display] SDL video failed ({ex}) -> falling back to fbdev output")
            pygame.display.quit()
            os.environ["SDL_VIDEODRIVER"] = "dummy"
            pygame.display.init()
            pygame.display.set_mode((1, 1))
            self.output_kind = "fbdev"
            return make_output(self.cfg, self.mode, "fbdev")

    def _open_injector(self):
        """Keyboard/mouse straight from /dev/input when SDL has no window (fbdev output)."""
        ecfg = self.cfg["input"].get("evdev") or {}
        enabled = ecfg.get("enabled", "auto")
        if enabled is False or (enabled == "auto" and self.output_kind != "fbdev"):
            return None
        from .inputs import evdev_input
        if not evdev_input.available():
            print("[evdev] python3-evdev not installed -> no keyboard/mouse in fbdev mode "
                  "(sudo apt install python3-evdev)")
            return None
        try:
            return evdev_input.EvdevInjector(ecfg, lambda: self.out.mouse_region())
        except Exception as ex:
            print(f"[evdev] disabled: {ex}")
            return None

    # -- events ------------------------------------------------------------------------
    def _handle_event(self, ev):
        if ev.type == pygame.QUIT:
            self.running = False
            return
        if ev.type == pygame.KEYDOWN:
            ctrl = ev.mod & pygame.KMOD_CTRL
            if ev.key == pygame.K_q and ctrl:
                self.running = False
                return
            if ev.key == pygame.K_ESCAPE and self.out.name == "debug":
                self.running = False
                return
            if ev.key == pygame.K_F12 and self.output_kind == "pygame":
                self.mode = "debug" if self.mode == "show" else "show"
                self.out = make_output(self.cfg, self.mode, "pygame")
                return
            if ev.key == pygame.K_l and self.out.name == "debug":
                self.out.toggle_led()
                return
            if ev.key == pygame.K_TAB and self.out.name == "debug":
                opts = [None] + self.order
                self.forced = opts[(opts.index(self.forced) + 1) % len(opts)]
                print(f"[app] gaze source forced: {self.forced or 'priority'}")
                return
        for s in self.sources.values():
            s.handle_event(ev)

    # -- control -> eye inputs -------------------------------------------------------
    def _eye_inputs(self, now) -> EyeInputs:
        frames = {n: s.poll(now) for n, s in self.sources.items()}
        order = self.order
        if self.forced:
            frames[self.forced].gaze_active = True
            order = [self.forced] + [n for n in order if n != self.forced]
        m = merge(frames, order)
        self.merged = m
        self.actions.update(m.buttons, self.behaviour)

        e = self.cfg["eyes"]
        W2, H = e["eye_width"], e["eye_height"]
        emo = self.actions.current_emotion()
        if emo is None:
            emo = emotion_from_axis(m.emotion_axis, self.cfg["emotions"]["axis_order"]) \
                if self.cfg["emotions"].get("axis_enabled") else NEUTRAL
        b = m.brightness if m.brightness is not None else float(e.get("default_brightness", 1.0))
        return EyeInputs(
            pupil_x=(m.gaze[0] + 1) / 2 * W2,       # map(XPOS, -1, 1, 0, 96)
            pupil_y=(m.gaze[1] + 1) / 2 * H,        # map(YPOS, -1, 1, 0, 80)
            smoothing=m.smoothing if m.smoothing is not None else float(e["gaze_smoothing"]),
            lid_closed="EYELID" in m.buttons,
            dilate="DILATE" in m.buttons,
            brightness=b,
            emotion=emo,
            image=m.hat,
            blink_request=m.blink,
        )

    def _info(self, st):
        m = self.merged
        status = m.status if m else {}
        lines = [
            ("mode", ("awake" if st.awake else "ASLEEP") + f"   fps {self.fps:4.1f}"),
            ("gaze", f"{m.gaze_source if m else '-'}  ({m.gaze[0]:+.2f}, {m.gaze[1]:+.2f})"
             + (f"  [forced {self.forced}]" if self.forced else "")),
            ("eye", f"x {st.x} y {st.y} pupil {st.pupil_size:4.1f}{' focus' if st.focusing else ''}"),
            ("emotion", EMOTIONS[st.tint_emotion]),
            ("brightness", f"{100 - st.brightness_alpha * 100 // 255}%"),
            ("buttons", " ".join(sorted(m.buttons)) if m and m.buttons else "-"),
            ("image", st.image or "-"),
            ("sound", ", ".join(self.audio.playing()) or ("-" if self.audio.ok else "(no audio device)")),
            ("action", self.actions.last_fired or "-"),
            ("sources", ", ".join(s.describe() for s in self.sources.values())),
        ]
        for k, v in status.items():
            if k != "joystick":
                lines.append((k, v, (255, 210, 120)))
        return lines

    # -- loop --------------------------------------------------------------------------
    def frame(self):
        """One loop iteration: events, inputs, fixed-step behaviour, render, present."""
        if self.injector is not None:
            self.injector.pump()
        for ev in pygame.event.get():
            self._handle_event(ev)
        now = time.monotonic()
        self._acc += (now - self._last) * 1000
        self._last = now
        inp = self._eye_inputs(now)
        steps = 0
        while self._acc >= TICK_MS and steps < 8:
            self._sim_ms += TICK_MS
            self.state = self.behaviour.step(int(self._sim_ms), inp)
            inp.blink_request = False
            self._acc -= TICK_MS
            steps += 1
        if self._acc > TICK_MS * 8:      # far behind (e.g. after a stall): drop the backlog
            self._acc = 0.0
        if self.state is None:
            self.state = self.behaviour.step(int(self._sim_ms), inp)
        eyes = self.renderer.render(self.state)
        self.out.present(eyes, self._info(self.state), now)
        return eyes

    def run(self):
        clock = pygame.time.Clock()
        target_fps = int(self.cfg["display"].get("fps", 60))
        try:
            while self.running:
                self.frame()
                clock.tick(target_fps)
                self.fps = clock.get_fps()
        except KeyboardInterrupt:
            pass
        finally:
            self.close()

    def close(self):
        if self.injector is not None:
            self.injector.close()
        for s in self.sources.values():
            s.close()
        if hasattr(self.out, "close"):
            self.out.close()
        pygame.quit()
