"""Sound playback (pygame.mixer). Degrades to silent timers when no audio device is present,
so emotions tied to sounds still last a sensible time."""
from __future__ import annotations

import os
import time

import pygame


class Audio:
    def __init__(self, cfg: dict, folder: str):
        s = cfg["sounds"]
        self.fallback = float(s.get("fallback_duration_s", 2.0))
        self.sounds = {}
        self.ends = {}       # name -> end time (silent mode, or as a guard)
        self.ok = False
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.set_num_channels(16)
            self.ok = True
        except pygame.error as ex:
            print(f"[audio] no audio device ({ex}); running silent")
        for name, fn in (s.get("files") or {}).items():
            name = {True: "yes", False: "no"}.get(name, str(name)) if isinstance(name, bool) else str(name)
            path = os.path.join(folder, fn)
            if not os.path.exists(path):
                print(f"[audio] missing {path}")
                continue
            if self.ok:
                try:
                    snd = pygame.mixer.Sound(path)
                    snd.set_volume(float(s.get("volume", 1.0)))
                    self.sounds[name] = snd
                except pygame.error as ex:
                    print(f"[audio] cannot load {fn}: {ex}")

    def known(self, name) -> bool:
        return name in self.sounds or (not self.ok and name is not None)

    def play(self, name: str):
        snd = self.sounds.get(name)
        if snd is not None:
            snd.play()
            self.ends[name] = time.monotonic() + snd.get_length()
        else:
            self.ends[name] = time.monotonic() + self.fallback

    def is_playing(self, name: str) -> bool:
        snd = self.sounds.get(name)
        if snd is not None:
            return snd.get_num_channels() > 0
        return time.monotonic() < self.ends.get(name, 0)

    def playing(self) -> list:
        return [n for n in set(self.sounds) | set(self.ends) if self.is_playing(n)]
