"""Autonomous 'realistic' gaze for when nobody is puppeteering.

Model (loosely after human free-viewing statistics):
  * fixations of 0.4-3 s (log-uniform: many short, some long)
  * targets mostly near the middle (gaussian), now and then a big glance to the side
  * small micro-saccades during long fixations
  * a big glance is often accompanied by a blink (gaze-evoked blink)
  * after a glance the eyes tend to come back toward the centre
The renderer's own random wander and blinks from the sketch stay on top of this.
"""
from __future__ import annotations

import math
import random

from .base import InputSource, SourceFrame


class AutoGazeSource(InputSource):
    name = "auto"

    def __init__(self, cfg, app_cfg, rng=None):
        super().__init__(cfg, app_cfg)
        self.rng = rng or random.Random()
        self.fix = cfg.get("fixation_s", [0.4, 3.0])
        self.sigma = float(cfg.get("center_sigma", 0.3))
        self.p_glance = float(cfg.get("glance_probability", 0.12))
        self.p_glance_blink = float(cfg.get("glance_blink_probability", 0.35))
        self.micro = float(cfg.get("micro_saccade_amplitude", 0.04))
        self.smoothing = cfg.get("smoothing")
        self.target = (0.0, 0.0)
        self.next_change = 0.0
        self.next_micro = 0.0
        self.after_glance = False
        self.blink_pending = False

    def _fixation(self):
        lo, hi = self.fix
        return math.exp(self.rng.uniform(math.log(lo), math.log(hi)))

    def _new_target(self):
        r = self.rng
        if self.after_glance:                     # come back toward the middle
            self.after_glance = False
            return (r.gauss(0, self.sigma * 0.6), r.gauss(0, self.sigma * 0.5)), False
        if r.random() < self.p_glance:
            self.after_glance = True
            return (r.choice([-1, 1]) * r.uniform(0.6, 1.0), r.uniform(-0.6, 0.7)), True
        return (r.gauss(0, self.sigma), r.gauss(0.05, self.sigma * 0.7)), False

    def poll(self, now):
        f = SourceFrame(gaze_active=True, smoothing=self.smoothing)
        if now >= self.next_change:
            (tx, ty), glance = self._new_target()
            self.target = (max(-1, min(1, tx)), max(-1, min(1, ty)))
            self.next_change = now + self._fixation()
            self.next_micro = now + self.rng.uniform(0.3, 0.8)
            if glance and self.rng.random() < self.p_glance_blink:
                f.blink = True
        elif now >= self.next_micro:
            self.next_micro = now + self.rng.uniform(0.3, 0.9)
            tx, ty = self.target
            self.target = (max(-1, min(1, tx + self.rng.gauss(0, self.micro))),
                           max(-1, min(1, ty + self.rng.gauss(0, self.micro))))
        f.gaze = self.target
        return f
