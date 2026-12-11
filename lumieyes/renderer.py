"""Eye renderer: draws one 192x80 frame, layer by layer, exactly like drawEyes() in the sketch.

Layer order (back to front), per eye:
  white base, bg.png (cropped, moves with gaze), iris eye2a + eye2b, emotion tint ellipse,
  pupil eye2c (x pupilScale), eye2d (x pupilScale^2, or the rotating 'calculating' dots),
  eye2e (x pupilScale), eye2f (x pupilScale^3), beam decorations g/h/j (2 of 3, cycling),
  pink stains eye2k, black eyelids (bezier shapes per emotion), brightness overlay, POV image.
The left eye uses the *-flip.png versions of the decorations.
"""
from __future__ import annotations

import os

import pygame

from .behaviour import ANGRY, CALCULATING, EMOTIONS, HAPPY, SAD, EyeState

BEZIER_DETAIL = 20  # Processing default bezierDetail()
ROTATING = ["eye2i.png"] + [f"eye2i-r{i}.png" for i in range(1, 8)]


class Assets:
    def __init__(self, folder: str):
        self.folder = folder
        self._img = {}
        self._scaled = {}

    def img(self, name: str) -> pygame.Surface:
        s = self._img.get(name)
        if s is None:
            s = pygame.image.load(os.path.join(self.folder, name))
            s = s.convert_alpha() if pygame.display.get_surface() else s
            self._img[name] = s
        return s

    def scaled(self, name: str, w: int, h: int) -> pygame.Surface:
        key = (name, w, h)
        s = self._scaled.get(key)
        if s is None:
            src = self.img(name)
            s = src if src.get_size() == (w, h) else pygame.transform.smoothscale(src, (w, h))
            if len(self._scaled) > 400:
                self._scaled.clear()
            self._scaled[key] = s
        return s


def _bezier(p0, p1, p2, p3, n=BEZIER_DETAIL):
    pts = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
        pts.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return pts


def lid_polygons(emotion: int, x: int, y: int, uv: int, W2: int, H: int, eye_size: int):
    """The eight beginShape() blocks of the sketch, as polygons. Integer maths as in Java."""
    W = 2 * W2
    lm = H // 2
    q = eye_size // 4          # eyeSize/4 (int)
    s6 = eye_size // 6         # eyeSize/6
    s2 = eye_size // 2         # eyeSize/2
    R = W2                     # right-eye x offset
    shapes = []

    def shape(fixed, c1, c2, end):
        shapes.append(list(fixed) + _bezier(fixed[-1], c1, c2, end))

    if emotion == HAPPY:
        shape([(0, 0), (W2, 0), (W2, lm)], (x + q, y - uv * 1.5), (x - q, y - uv * 1.8), (0, lm))
        shape([(0, H), (W2, H), (W2, lm)], (x + q, y + uv * 0.5), (x - q, y + uv), (0, lm))
        shape([(W2, 0), (W, 0), (W, lm)], (x + R + q, y - uv * 1.8), (x + R - q, y - uv * 1.5), (W2, lm))
        shape([(W2, H), (W, H), (W, lm)], (x + R + q, y + uv), (x + R - q, y + uv * 0.5), (W2, lm))
    elif emotion == SAD:
        m9 = lm * 0.9
        shape([(0, 0), (W2, 0), (W2, m9)], (x, y - uv), (x - q, y + uv), (0, lm))
        shape([(0, H), (W2, H), (W2, m9)], (x + q, y + uv), (x - q, y + uv), (0, lm))
        shape([(W2, 0), (W, 0), (W, lm)], (x + R + q, y + uv), (x + R - q, y - uv), (W2, m9))
        shape([(W2, H), (W, H), (W, lm)], (x + R + q, y + uv), (x + R - q, y + uv), (W2, m9))
    elif emotion == CALCULATING:
        k = uv * 1.5
        shape([(0, 0), (W2, 0), (W2, lm)], (x + q, y - k), (x - q, y - k), (0, lm))
        shape([(0, H), (W2, H), (W2, lm)], (x + q, y + k), (x - q, y + k), (0, lm))
        shape([(W2, 0), (W, 0), (W, lm)], (x + R + q, y - k), (x + R - q, y - k), (W2, lm))
        shape([(W2, H), (W, H), (W, lm)], (x + R + q, y + k), (x + R - q, y + k), (W2, lm))
    elif emotion == ANGRY:
        shape([(0, 0), (W2, 0), (W2, lm)], (x + q, y + uv * 2), (x - s6, y - uv * 2), (0, lm))
        shape([(0, H), (W2, H), (W2, lm)], (x + q, y + uv), (x - q, y + uv), (0, lm))
        shape([(W2, 0), (W, 0), (W, lm)], (x + R + q, y - uv * 2.5), (x + R - s2, y + uv * 2), (W2, lm))
        shape([(W2, H), (W, H), (W, lm)], (x + R + q, y + uv), (x + R - q, y + uv), (W2, lm))
    else:  # neutral (and breakdown)
        shape([(0, 0), (W2, 0), (W2, lm)], (x + q, y - uv), (x - q, y - uv), (0, lm))
        shape([(0, H), (W2, H), (W2, lm)], (x + q, y + uv), (x - q, y + uv), (0, lm))
        shape([(W2, 0), (W, 0), (W, lm)], (x + R + q, y - uv), (x + R - q, y - uv), (W2, lm))
        shape([(W2, H), (W, H), (W, lm)], (x + R + q, y + uv), (x + R - q, y + uv), (W2, lm))
    return shapes


class EyeRenderer:
    def __init__(self, cfg: dict, assets: Assets, image_files: list, lid_supersample: int = 3):
        e = cfg["eyes"]
        self.W2 = int(e["eye_width"])
        self.H = int(e["eye_height"])
        self.W = 2 * self.W2
        self.eye_size = int(e["eye_size"])
        self.assets = assets
        self.images_follow_brightness = bool(e.get("images_follow_brightness", False))
        self.surface = pygame.Surface((self.W, self.H)).convert() if pygame.display.get_surface() \
            else pygame.Surface((self.W, self.H))
        self.ss = max(1, int(lid_supersample))
        self._lid_hi = pygame.Surface((self.W * self.ss, self.H * self.ss))
        self._lid_lo = pygame.Surface((self.W, self.H))
        self._dim = pygame.Surface((self.W, self.H))
        # tints
        self.tints = {}
        for i, name in enumerate(EMOTIONS):
            rgba = cfg["emotions"]["tints"].get(name, [0, 0, 0, 0])
            self.tints[i] = self._make_disc(rgba) if rgba[3] > 0 else None
        # POV images, pre-scaled to one eye
        self.images = []
        for f in image_files:
            try:
                self.images.append(assets.scaled(f, self.W2, self.H))
            except (pygame.error, FileNotFoundError) as ex:
                print(f"[render] image {f}: {ex}")
                self.images.append(None)
        for name in ["bg.png", "eye2a.png", "eye2b.png", "eye2c.png", "eye2d.png", "eye2e.png",
                     "eye2f.png", "eye2g.png", "eye2g-flip.png", "eye2h.png", "eye2h-flip.png",
                     "eye2j.png", "eye2j-flip.png", "eye2k.png", "eye2k-flip.png"] + ROTATING:
            assets.img(name)  # fail early if something is missing

    def _make_disc(self, rgba):
        d = self.eye_size
        k = 4
        hi = pygame.Surface((d * k, d * k), pygame.SRCALPHA)
        pygame.draw.circle(hi, rgba, (d * k // 2, d * k // 2), d * k // 2)
        return pygame.transform.smoothscale(hi, (d, d))

    # -- Processing helpers -----------------------------------------------------------
    def _draw_image(self, name, scale, x, y):
        """drawImage(): centred square of img.width*scale; JAVA2D casts corners to int."""
        img = self.assets.img(name)
        s = img.get_width() * scale
        x1, y1 = int(x - s / 2), int(y - s / 2)
        x2, y2 = int(x - s / 2 + s), int(y - s / 2 + s)
        w, h = x2 - x1, y2 - y1
        if w > 0 and h > 0:
            self.surface.blit(self.assets.scaled(name, w, h), (x1, y1))

    def _draw_crop(self, name, x, y, xbias, ybias, xoff):
        """drawCropImage(): 96x80 window cut out of a big layer so it moves with the gaze."""
        img = self.assets.img(name)
        cx = int(img.get_width() // 2 - x + xbias)
        cy = int(img.get_height() // 2 - y + ybias)
        self.surface.set_clip(pygame.Rect(xoff, 0, self.W2, self.H))
        self.surface.blit(img, (xoff - cx, -cy))
        self.surface.set_clip(None)

    def _crop_pair(self, name, x, y, flip_left=False, ybias_r=0.0, ybias_l=0.0):
        left = name.replace(".png", "-flip.png") if flip_left else name
        self._draw_crop(name, x, y, 0, ybias_r, self.W2)
        self._draw_crop(left, x, y, 0, ybias_l, 0)

    def _pair(self, name, scale, x, y):
        self._draw_image(name, scale, x, y)
        self._draw_image(name, scale, x + self.W2, y)

    # -- frame ------------------------------------------------------------------------
    def render(self, st: EyeState) -> pygame.Surface:
        S = self.surface
        S.fill((255, 255, 255))
        x, y, eh = st.x, st.y, st.eye_height

        self._crop_pair("bg.png", x, eh)
        self._pair("eye2a.png", 1, x, eh)
        self._pair("eye2b.png", 1, x, eh)

        disc = self.tints.get(getattr(st, "tint_emotion", st.emotion))
        if disc is not None:
            r = self.eye_size // 2
            S.blit(disc, (x - r, eh - r))
            S.blit(disc, (x + self.W2 - r, eh - r))

        ps = st.pupil_size / (self.eye_size // 2)
        self._pair("eye2c.png", ps, x, eh)
        if st.emotion == CALCULATING:
            if st.calc_flash:
                self._pair("eye2d.png", ps ** 2, x, eh)
                st.calc_flash = False
            self._crop_pair(ROTATING[st.rotation], x, eh)
        else:
            self._pair("eye2d.png", ps ** 2, x, eh)
        self._pair("eye2e.png", ps, x, eh)
        self._pair("eye2f.png", ps ** 3, x, eh)

        d = st.decoration
        if d == 0:
            self._crop_pair("eye2g.png", x, eh, True, 1.3, -1.3)
            self._crop_pair("eye2h.png", x, eh, True)
        elif d == 1:
            self._crop_pair("eye2h.png", x, eh, True)
            self._crop_pair("eye2j.png", x, eh, True)
        else:
            self._crop_pair("eye2j.png", x, eh, True)
            self._crop_pair("eye2g.png", x, eh, True, 1.3, -1.3)
        self._crop_pair("eye2k.png", x, eh, True)

        self._draw_lids(st.emotion, x, y, st.upper)

        if not self.images_follow_brightness:
            self._dim_overlay(st.brightness_alpha)
        if st.image and 0 < st.image <= len(self.images) and self.images[st.image - 1] is not None:
            img = self.images[st.image - 1]
            S.blit(img, (0, 0))
            S.blit(img, (self.W2, 0))
        if self.images_follow_brightness:
            self._dim_overlay(st.brightness_alpha)
        return S

    def _dim_overlay(self, alpha):
        if alpha > 0:
            g = 255 - alpha
            self._dim.fill((g, g, g))
            self.surface.blit(self._dim, (0, 0), special_flags=pygame.BLEND_RGB_MULT)

    def _draw_lids(self, emotion, x, y, uv):
        """Black lids, anti-aliased by drawing a supersampled mask and multiplying it in."""
        k = self.ss
        polys = lid_polygons(emotion, x, y, uv, self.W2, self.H, self.eye_size)
        hi = self._lid_hi
        hi.fill((255, 255, 255))
        for p in polys:
            pygame.draw.polygon(hi, (0, 0, 0), [(px * k, py * k) for px, py in p])
        lo = pygame.transform.smoothscale(hi, (self.W, self.H), self._lid_lo) if k > 1 else hi
        self.surface.blit(lo, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
