"""Outputs: show (fullscreen, eyes 1:1 top-left), debug (window, LED preview + panel), fbdev."""
from __future__ import annotations

import fcntl
import mmap
import os
import sys

import pygame

EYES_W, EYES_H = 192, 80
KDSETMODE, KD_TEXT, KD_GRAPHICS = 0x4B3A, 0x00, 0x01


def _font(size):
    try:
        return pygame.font.Font(None, size)
    except Exception:
        return None


def draw_panel(surf, rect, lines, font, title="LUMI eyes"):
    surf.fill((20, 20, 24), rect)
    if font is None:
        return
    y = rect.y + 6
    surf.blit(font.render(title, True, (120, 220, 255)), (rect.x + 8, y))
    y += font.get_linesize() + 2
    col_w = max(240, rect.w // 2)
    col = 0
    y0 = y
    for label, value, *colour in lines:
        c = colour[0] if colour else (220, 220, 220)
        txt = f"{label}: {value}" if label else str(value)
        surf.blit(font.render(txt, True, c), (rect.x + 8 + col * col_w, y))
        y += font.get_linesize()
        if y + font.get_linesize() > rect.bottom and col == 0:
            col, y = 1, y0


class ShowOutput:
    """Fullscreen. The LED box grabs the first 192x80 pixels, so the eyes go 1:1 at `origin`.
    Everything else in the frame is free for a status panel (only visible on a monitor)."""
    name = "show"

    def __init__(self, cfg):
        d = cfg["display"]
        size = d.get("fullscreen_size", "auto")
        size = (0, 0) if size in (None, "auto") else tuple(size)
        self.screen = pygame.display.set_mode(size, pygame.FULLSCREEN)
        pygame.display.set_caption("LUMI eyes")
        pygame.mouse.set_visible(not d.get("hide_cursor", True))
        self.bg = tuple(d.get("background", [0, 0, 0]))
        self.origin = tuple(d.get("origin", [0, 0]))
        self.eye_rect = pygame.Rect(self.origin, (EYES_W, EYES_H))
        sw, sh = self.screen.get_size()
        self.panel_rect = None
        if d.get("status_panel", True):
            px, py = d.get("status_panel_pos", [0, 120])
            r = pygame.Rect(px, py, min(640, sw - px), min(220, sh - py))
            if r.w > 200 and r.h > 60 and not r.colliderect(self.eye_rect.inflate(8, 8)):
                self.panel_rect = r
        self.font = _font(20)
        self.screen.fill(self.bg)
        pygame.display.flip()
        self.last_panel = -1.0
        print(f"[display] show mode {sw}x{sh}, eyes at {self.origin}")

    def mouse_region(self):
        return self.screen.get_rect()

    def present(self, eyes, info, now):
        self.screen.blit(eyes, self.origin)
        rects = [self.eye_rect]
        if self.panel_rect and now - self.last_panel > 0.25:
            self.last_panel = now
            draw_panel(self.screen, self.panel_rect, info, self.font)
            rects.append(self.panel_rect)
        pygame.display.update(rects)


class DebugOutput:
    """Window with an enlarged preview (optionally as round LEDs) and a live status panel."""
    name = "debug"

    def __init__(self, cfg):
        d = cfg["display"]
        self.s = int(d.get("debug_scale", 5))
        self.led = bool(d.get("led_preview", True))
        pad = 12
        self.view = pygame.Rect(pad, pad, EYES_W * self.s, EYES_H * self.s)
        self.panel = pygame.Rect(pad, self.view.bottom + pad, self.view.w, 190)
        self.screen = pygame.display.set_mode((self.view.w + 2 * pad, self.panel.bottom + pad))
        pygame.display.set_caption("LUMI eyes — debug  (F12 show mode, L leds, Tab source, Esc quit)")
        pygame.mouse.set_visible(True)
        self.font = _font(22)
        self._big = pygame.Surface(self.view.size)
        self._mask = self._make_mask()

    def _make_mask(self):
        s = self.s
        tile = pygame.Surface((s, s))
        tile.fill((18, 18, 18))
        pygame.draw.circle(tile, (255, 255, 255), (s / 2, s / 2), s * 0.46)
        m = pygame.Surface(self.view.size)
        for yy in range(0, self.view.h, s):
            for xx in range(0, self.view.w, s):
                m.blit(tile, (xx, yy))
        return m

    def toggle_led(self):
        self.led = not self.led

    def mouse_region(self):
        return self.view

    def present(self, eyes, info, now):
        self.screen.fill((40, 40, 46))
        pygame.transform.scale(eyes, self.view.size, self._big)
        if self.led:
            self._big.blit(self._mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        self.screen.blit(self._big, self.view)
        pygame.draw.line(self.screen, (80, 80, 90), (self.view.centerx, self.view.y),
                         (self.view.centerx, self.view.bottom))
        draw_panel(self.screen, self.panel, info, self.font)
        # the real-size frame, as the LED box would grab it
        self.screen.blit(eyes, (self.panel.right - EYES_W - 8, self.panel.bottom - EYES_H - 8))
        pygame.display.flip()


class FbdevOutput:
    """Write the 192x80 eyes straight into the Linux framebuffer: no SDL video, no EGL/GPU,
    no desktop. Keyboard and mouse come from the evdev injector (inputs/evdev_input.py)."""
    name = "fbdev"

    def __init__(self, cfg):
        d = cfg["display"]
        dev = d.get("fbdev_device", "/dev/fb0")
        sysdir = d.get("fbdev_sysfs") or f"/sys/class/graphics/{os.path.basename(dev)}"
        self.bpp = int(open(f"{sysdir}/bits_per_pixel").read().strip())
        self.stride = int(open(f"{sysdir}/stride").read().strip())
        vw, vh = (int(v) for v in open(f"{sysdir}/virtual_size").read().strip().split(","))
        self.size = (vw, vh)
        self.origin = tuple(d.get("origin", [0, 0]))
        self.fd = os.open(dev, os.O_RDWR)
        self.mm = mmap.mmap(self.fd, self.stride * vh, mmap.MAP_SHARED,
                            mmap.PROT_WRITE | mmap.PROT_READ)
        if self.bpp == 16:
            masks = (0xF800, 0x07E0, 0x001F, 0)
        elif self.bpp == 32:
            masks = (0xFF0000, 0x00FF00, 0x0000FF, 0)
        else:
            raise RuntimeError(f"unsupported framebuffer depth {self.bpp}")
        self.tmp = pygame.Surface((EYES_W, EYES_H), 0, self.bpp, masks)
        self.row_bytes = EYES_W * self.bpp // 8
        self.tty_fd = None
        if d.get("fbdev_console_graphics", True):
            self._console_graphics()
        self._clear(tuple(d.get("background", [0, 0, 0])), masks)
        print(f"[display] fbdev {dev} {vw}x{vh} {self.bpp}bpp stride {self.stride}")

    def _console_graphics(self):
        """Stop the text console (cursor, login prompt, kernel messages) drawing over the eyes.
        Works when stdin is the VT, as in the systemd service (TTYPath=/dev/tty1)."""
        try:
            fd = sys.stdin.fileno()
            fcntl.ioctl(fd, KDSETMODE, KD_GRAPHICS)
            self.tty_fd = fd
        except (OSError, ValueError, AttributeError):
            print("[display] note: not on a console VT, the text console may draw over the eyes "
                  "(fine over SSH for testing; the service runs on tty1)")

    def _clear(self, rgb, masks):
        row = pygame.Surface((self.size[0], 1), 0, self.bpp, masks)
        row.fill(rgb)
        line = bytes(row.get_buffer().raw)[: self.size[0] * self.bpp // 8]
        line = line + bytes(self.stride - len(line))
        self.mm[: self.stride * self.size[1]] = line * self.size[1]

    def mouse_region(self):
        return pygame.Rect(0, 0, *self.size)

    def present(self, eyes, info, now):
        self.tmp.blit(eyes, (0, 0))
        buf = self.tmp.get_buffer().raw
        pitch = self.tmp.get_pitch()
        ox, oy = self.origin
        base = oy * self.stride + ox * self.bpp // 8
        for row in range(EYES_H):
            o = base + row * self.stride
            self.mm[o:o + self.row_bytes] = buf[row * pitch: row * pitch + self.row_bytes]

    def close(self):
        if self.tty_fd is not None:
            try:
                fcntl.ioctl(self.tty_fd, KDSETMODE, KD_TEXT)
            except OSError:
                pass
        self.mm.close()
        os.close(self.fd)


def make_output(cfg, mode=None, output=None):
    output = output or cfg["display"].get("output", "pygame")
    if output == "fbdev":
        return FbdevOutput(cfg)
    mode = mode or cfg["display"].get("mode", "debug")
    return ShowOutput(cfg) if mode == "show" else DebugOutput(cfg)
