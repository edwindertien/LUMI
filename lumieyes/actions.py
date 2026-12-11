"""Button combinations -> sounds, emotions, sleep/wake (the if-blocks in getUserInput())."""
from __future__ import annotations

import time

from .behaviour import NEUTRAL, emotion_id


def _name(v):
    """YAML 1.1 turns bare yes/no into booleans; map them back to the sound names."""
    if v is True:
        return "yes"
    if v is False:
        return "no"
    return None if v is None else str(v)


class Action:
    def __init__(self, d: dict):
        self.all = list(d.get("all") or [])
        self.none = list(d.get("none") or [])
        self.sound = _name(d.get("sound"))
        self.emotion = emotion_id(d["emotion"]) if d.get("emotion") is not None else None
        self.emotion_s = d.get("emotion_duration_s")   # optional fixed duration
        self.set_mode = d.get("set_mode")
        self.image = d.get("image")
        self.retrigger = d.get("retrigger", "hold")
        self.prev = False

    def condition(self, buttons: set) -> bool:
        return bool(self.all) and all(b in buttons for b in self.all) \
            and not any(b in buttons for b in self.none)

    def describe(self):
        parts = ["+".join(self.all)] + [f"!{n}" for n in self.none]
        return " ".join(parts)


class ActionEngine:
    def __init__(self, cfg: dict, audio):
        self.audio = audio
        self.actions = [Action(a) for a in (cfg.get("actions") or [])]
        self.active_emotions = []   # [(emotion, sound, until_or_None)]
        self.last_fired = ""
        self.last_fired_t = 0.0

    def update(self, buttons: set, behaviour) -> None:
        now = time.monotonic()
        for a in self.actions:
            cond = a.condition(buttons)
            rising = cond and not a.prev
            a.prev = cond
            if not cond:
                continue
            if a.set_mode:
                behaviour.set_awake(a.set_mode == "awake")
                if rising:
                    self._log(f"{a.describe()} -> {a.set_mode}")
            if a.sound:
                fire = rising if a.retrigger == "edge" else not self.audio.is_playing(a.sound)
                if fire:
                    self.audio.play(a.sound)
                    self._log(f"{a.describe()} -> sound {a.sound}")
                    if a.emotion is not None:
                        until = now + a.emotion_s if a.emotion_s else None
                        self.active_emotions.append((a.emotion, a.sound, until))
            elif a.emotion is not None and rising:
                self.active_emotions.append((a.emotion, None, now + (a.emotion_s or 2.0)))

    def _log(self, msg):
        self.last_fired, self.last_fired_t = msg, time.monotonic()
        print("[action]", msg)

    def current_emotion(self) -> int | None:
        """Most recently started emotion whose sound (or duration) is still running."""
        now = time.monotonic()
        alive = []
        for emo, snd, until in self.active_emotions:
            if until is not None:
                ok = now < until
            else:
                ok = self.audio.is_playing(snd)
            if ok:
                alive.append((emo, snd, until))
        self.active_emotions = alive
        return alive[-1][0] if alive else None


def emotion_from_axis(value: float | None, order: list) -> int:
    """Sketch intent: emotionState = (int)abs(map(ZROTATE, -1, 1, -5, 5))."""
    if value is None:
        return NEUTRAL
    idx = min(len(order) - 1, int(abs(value * 5)))
    return emotion_id(order[idx])
