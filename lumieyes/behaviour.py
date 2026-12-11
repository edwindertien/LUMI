"""Eye behaviour: a frame-exact port of the timing logic in eyecontrol.pde.

Everything that was "per draw() frame" in Processing runs here in step(), which the app
calls at a fixed 60 Hz regardless of how fast the Pi can actually render. Things that
were millis()-based stay millis()-based.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

EMOTIONS = ["neutral", "happy", "sad", "calculating", "angry", "breakdown"]
NEUTRAL, HAPPY, SAD, CALCULATING, ANGRY, BREAKDOWN = range(6)


def emotion_id(name) -> int:
    if isinstance(name, int):
        return name
    return EMOTIONS.index(name) if name in EMOTIONS else NEUTRAL


@dataclass
class EyeInputs:
    """What the behaviour needs from the control side, in sketch units."""
    pupil_x: float = 48.0        # 0..96   (sketch: map(XPOS, -1, 1, 0, 96))
    pupil_y: float = 40.0        # 0..80
    smoothing: float = 0.10
    lid_closed: bool = False     # EYELID button
    dilate: bool = False
    brightness: float = 1.0      # 0..1 (sketch: overlay alpha = 255*(1-b))
    emotion: int = NEUTRAL
    image: int = 0               # 0 = none, 1..8 = POV image
    blink_request: bool = False  # momentary: start a natural blink now


@dataclass
class EyeState:
    """Everything the renderer needs for one frame."""
    x: int = 48
    y: int = 40
    eye_height: int = 40
    upper: int = 25              # lid opening ("upperValue")
    pupil_size: float = 29.0
    emotion: int = NEUTRAL       # drives lids / eye height / calc animation
    tint_emotion: int = NEUTRAL  # drives the iris colour tint
    decoration: int = 0
    rotation: int = 0
    calc_flash: bool = False     # eye2d drawn on the frame the rotation advanced to a multiple of 4
    brightness_alpha: int = 0
    image: int = 0
    awake: bool = True
    focusing: bool = False
    extras: dict = field(default_factory=dict)


class EyeBehaviour:
    def __init__(self, cfg: dict, rng: random.Random | None = None):
        e = cfg["eyes"]
        self.cfg = e
        self.rng = rng or random.Random()
        self.W2 = int(e["eye_width"])
        self.H = int(e["eye_height"])
        self.eye_size = int(e["eye_size"])
        p = e["pupil"]
        self.min_pupil = self.eye_size * p["min"]
        self.max_pupil = self.eye_size * p["max"]
        self.base_pupil = self.eye_size * p["base"]
        self.expressive = bool(e.get("expressive_lids", True))

        self.awake = bool(e.get("start_awake", True))
        self.eye_x = self.prev_x = self.W2 / 2
        self.eye_y = self.prev_y = self.H / 2
        self.blink_timer = 0
        self.next_blink = 0
        self.blink_duration = 0
        self.eye_timer = 0
        self.next_eye = 0
        self.off_x = 0
        self.off_y = 0
        self.last_move = 0
        self.focusing = False
        self.pupil_size = self.base_pupil  # sketch starts at 0 (pupils invisible for a moment)
        self.last_pupil_update = 0
        self.upper = self.eye_size // 2
        self.rotation = 0
        self.last_rotation = 0
        self.decoration = 0
        self.last_decoration = 0
        self.state = EyeState()

    # -- helpers -----------------------------------------------------------------------
    def _rint(self, lo, hi):
        """Processing's (int)random(lo, hi): lo <= n < hi."""
        return int(self.rng.uniform(lo, hi))

    def set_awake(self, awake: bool):
        self.awake = awake

    # -- one 60 Hz frame ---------------------------------------------------------------
    def step(self, now_ms: int, inp: EyeInputs) -> EyeState:
        e = self.cfg
        a = inp.smoothing
        self.eye_x = (inp.pupil_x + self.off_x) * a + self.prev_x * (1 - a)
        self.eye_y = (inp.pupil_y + self.off_y) * a + self.prev_y * (1 - a)

        # focus detection
        if abs(self.eye_x - self.prev_x) > 0.5 or abs(self.eye_y - self.prev_y) > 0.5:
            self.last_move = now_ms
            self.focusing = False
        elif now_ms - self.last_move > e["pupil"]["focus_threshold_ms"]:
            self.focusing = self.rng.random() < e["pupil"]["focus_probability"]

        # natural blinks
        if inp.blink_request and self.blink_duration <= 0:
            self.blink_duration = self._rint(*e["blink_frames"])
            self.blink_timer = now_ms
        if now_ms > self.blink_timer + self.next_blink:
            self.blink_timer = now_ms
            self.next_blink = self._rint(*e["blink_interval_ms"])
            self.blink_duration = self._rint(*e["blink_frames"])
        if self.blink_duration > 0:
            self.blink_duration -= 1

        # random wander offset (makes even a centred stick look alive)
        if now_ms > self.eye_timer + self.next_eye:
            self.eye_timer = now_ms
            self.next_eye = self._rint(*e["wander_interval_ms"])
            self.off_x = self._rint(*e["wander_x"])
            self.off_y = self._rint(*e["wander_y"])

        self.prev_x, self.prev_y = self.eye_x, self.eye_y

        blink = True if self.blink_duration > 0 else inp.lid_closed

        # ---- drawEyes() state part ----
        x, y = int(self.eye_x), int(self.eye_y)
        y = max(0, min(self.H, y))
        half = self.eye_size // 2
        x = max(half, min(self.W2 - half, x))

        emotion = inp.emotion if self.expressive else NEUTRAL
        if not self.awake:
            blink = True
        if emotion == HAPPY:
            eye_h = y - 10
        elif emotion == SAD:
            eye_h = y + 5
        else:
            eye_h = y

        calc_flash = False
        if emotion == CALCULATING:
            blink = False
            if now_ms - self.last_rotation >= e["rotation_interval_ms"]:
                self.last_rotation = now_ms
                self.rotation = (self.rotation + 1) % 8
                calc_flash = self.rotation % 4 == 0

        if now_ms - self.last_decoration >= e["decoration_interval_ms"]:
            self.last_decoration = now_ms
            self.decoration = (self.decoration + 1) % 3

        d_lid = -(self.eye_size // 10) if blink else self.eye_size // 10
        self.upper = max(0, min(half, self.upper + d_lid))

        # pupil size (after drawing in the sketch -> affects next frame; same here)
        st = self.state
        st.x, st.y, st.eye_height = x, y, eye_h
        st.upper = self.upper
        st.pupil_size = self.pupil_size
        st.emotion = emotion
        st.tint_emotion = inp.emotion  # tints always follow the emotion, even if lids don't
        st.decoration = self.decoration
        st.rotation = self.rotation
        st.calc_flash = st.calc_flash or calc_flash  # renderer clears it once drawn
        st.brightness_alpha = int(round(255 * (1 - max(0.0, min(1.0, inp.brightness)))))
        st.image = inp.image
        st.awake = self.awake
        st.focusing = self.focusing

        p = e["pupil"]
        if inp.dilate:
            self.pupil_size += (self.max_pupil - self.pupil_size) * p["dilation_speed"]
        elif now_ms - self.last_pupil_update > self._rint(*p["update_ms"]):
            self.last_pupil_update = now_ms
            target = self.min_pupil if self.focusing else self.base_pupil
            self.pupil_size += (target - self.pupil_size) * p["contraction_speed"]
            self.pupil_size = max(self.min_pupil, min(self.max_pupil, self.pupil_size))
        return st
