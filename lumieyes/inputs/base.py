"""Common types for input sources.

Every source turns its device into the same logical controls the GameControlPlus config used:
  axes:    XPOS, YPOS (gaze, -1..1, screen orientation: +x right, +y down)
           ZPOS (brightness, -1 dark .. +1 bright), ZROTATE (emotion dial, optional)
  buttons: EYELID, DILATE, A, B, X, Y, RT, RS, START, BACK (any extra names you like)
  hat:     POV (0 = centre, 1..8 = NW, N, NE, E, SE, S, SW, W)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Set, Tuple

# pygame hat (x, y with +y = up) -> GameControlPlus position
HAT_TO_POS = {(0, 0): 0, (-1, 1): 1, (0, 1): 2, (1, 1): 3, (1, 0): 4,
              (1, -1): 5, (0, -1): 6, (-1, -1): 7, (-1, 0): 8}


@dataclass
class SourceFrame:
    gaze: Optional[Tuple[float, float]] = None   # -1..1 each
    gaze_active: bool = False                    # wants to drive the gaze right now
    brightness: Optional[float] = None           # 0..1
    emotion_axis: Optional[float] = None         # -1..1
    buttons: Set[str] = field(default_factory=set)
    hat: int = 0
    smoothing: Optional[float] = None            # override eyes.gaze_smoothing while driving
    blink: bool = False                          # momentary natural-blink request
    status: dict = field(default_factory=dict)   # extra key/values for the status panel


class InputSource:
    name = "base"

    def __init__(self, cfg: dict, app_cfg: dict):
        self.cfg = cfg or {}
        self.app_cfg = app_cfg

    def handle_event(self, ev) -> None:
        pass

    def poll(self, now: float) -> SourceFrame:
        return SourceFrame()

    def describe(self) -> str:
        return self.name

    def close(self) -> None:
        pass
