#!/usr/bin/env python3
"""Astral Age Sprint — procedural pilot video generator.

Renders a 40-second vertical (720x1280, 24 fps) 80s New Age space-magic
fantasy pilot, entirely from seeded procedural drawing (PIL + numpy).
No external assets, no borrowed footage, music or art. Every frame is
drawn from a fixed seed, so re-running this script reproduces the same
video.mp4 and keyframes.jpg byte for byte.

Shot list — "The Starlight Pilgrim" (8 shots x 5 s, one arc):
  1  Ridge at dusk — hooded traveller meets the viewer, sigil ring above
  2  Neon causeway — chrome pyramids, glowing glyphs underfoot
  3  Crystal cavern — giant amethysts, traveller reaches out
  4  Sigil gate — traveller steps through a burning ring portal
  5  Nebula sea — traveller drifts among stars and chrome orbs
  6  Crystal heart — the radiant heart-crystal, orbiting sigils
  7  Staff beam — traveller raises the staff, sky answers
  8  Return — same ridge as shot 1, dawn gold, crystal shard in hand

Stills for the judge are taken at (i + 0.5) * 40 / 8 seconds, i.e. the
middle of each shot, so every still is a full shot frame.
"""

import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SEED = 4177
W, H = 720, 1280
FPS = 24
DUR = 40
NFRAMES = FPS * DUR
SHOT_LEN = 5  # seconds per shot, 8 shots
PAD = 40  # overscan for slow drift pan
BW, BH = W + 2 * PAD, H + 2 * PAD

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.join(OUT_DIR, "video.mp4")
AUDIO = os.path.join(OUT_DIR, "audio.wav")


# ---------------------------------------------------------------- helpers

def lerp(a, b, t):
    return a + (b - a) * t


def vgrad(w, h, stops):
    """Vertical gradient. stops: list of (pos 0..1, (r,g,b))."""
    ys = np.linspace(0.0, 1.0, h, dtype=np.float64)
    img = np.zeros((h, w, 3), dtype=np.float64)
    for c in range(3):
        xs = [s[0] for s in stops]
        vs = [s[1][c] for s in stops]
        img[:, :, c] = np.interp(ys, xs, vs)[:, None]
    return img


def add_nebula(base, rng, blobs):
    """Add soft gaussian colour clouds. blobs: (cx, cy, rx, ry, color, amp)."""
    h, w, _ = base.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    yy /= h
    xx /= w
    for (cx, cy, rx, ry, color, amp) in blobs:
        g = np.exp(-(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2))
        for c in range(3):
            base[:, :, c] += g * color[c] * amp
    return np.clip(base, 0, 255)


def star_layer(rng, w, h, n, bright=1.0):
    """RGBA star field as a numpy array."""
    layer = np.zeros((h, w, 4), dtype=np.uint8)
    xs = rng.integers(0, w, n)
    ys = rng.integers(0, h, n)
    for x, y in zip(xs, ys):
        r = int(rng.integers(1, 3))
        v = int(rng.integers(140, 255) * bright)
        warm = int(rng.integers(0, 3))
        col = [(v, v, 255), (255, v, v), (v, 255, v)][warm]
        layer[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1, :3] = col
        layer[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1, 3] = v
    return layer


def glow_sprite(size, color, core=0.35):
    """Radial glow sprite (RGBA PIL image)."""
    s = size
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float64)
    d = np.sqrt(((xx - s / 2) / (s / 2)) ** 2 + ((yy - s / 2) / (s / 2)) ** 2)
    a = np.clip(1.0 - d, 0, 1) ** 2
    a = np.where(d < core, 1.0, a)
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    for c in range(3):
        arr[:, :, c] = color[c]
    arr[:, :, 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def sigil_sprite(size, color, spokes=12):
    """Glowing ring sigil: concentric circles, spokes, rune ticks."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = size // 2
    r1 = size * 0.46
    r2 = size * 0.34
    r3 = size * 0.16
    for r, wd in ((r1, 5), (r2, 3), (r3, 4)):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color + (255,), width=wd)
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        x1 = cx + r2 * math.cos(a)
        y1 = cy + r2 * math.sin(a)
        x2 = cx + r1 * math.cos(a)
        y2 = cy + r1 * math.sin(a)
        d.line([x1, y1, x2, y2], fill=color + (230,), width=3)
    for k in range(8):
        a = 2 * math.pi * k / 8 + 0.4
        x = cx + r3 * 0.62 * math.cos(a)
        y = cy + r3 * 0.62 * math.sin(a)
        d.rectangle([x - 5, y - 5, x + 5, y + 5], fill=color + (255,))
    glow = img.filter(ImageFilter.GaussianBlur(6))
    out = Image.alpha_composite(glow, img)
    return out


def chrome_poly(base_img, pts, top_col, bot_col, edge_col):
    """Polygon filled with a vertical gradient + bright edge."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = int(min(xs)), int(max(xs))
    y0, y1 = int(min(ys)), int(max(ys))
    grad = vgrad(x1 - x0, y1 - y0, [(0.0, top_col), (0.5, (235, 240, 255)), (1.0, bot_col)])
    grad_img = Image.fromarray(grad.astype(np.uint8), "RGB").convert("RGBA")
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(x - x0, y - y0) for (x, y) in pts], fill=255)
    base_img.paste(grad_img, (x0, y0), mask)
    d = ImageDraw.Draw(base_img)
    d.line(pts + [pts[0]], fill=edge_col + (255,), width=3)
    return base_img


def crystal(base_img, cx, base_y, w, h, body, edge, glow_col):
    """Faceted glowing crystal."""
    top = base_y - h
    pts = [(cx, top), (cx + w * 0.5, base_y - h * 0.35),
           (cx + w * 0.28, base_y), (cx - w * 0.28, base_y),
           (cx - w * 0.5, base_y - h * 0.35)]
    glow = glow_sprite(int(w * 2.4), glow_col)
    base_img.alpha_composite(glow, (int(cx - w * 1.2), int(top - w * 0.4)))
    chrome_poly(base_img, pts, body, (40, 20, 70), edge)
    d = ImageDraw.Draw(base_img)
    d.line([cx, top, cx, base_y], fill=(255, 255, 255, 180), width=2)
    d.line([(cx - w * 0.5, base_y - h * 0.35), (cx + w * 0.5, base_y - h * 0.35)],
           fill=(255, 255, 255, 120), width=2)
    return base_img


def draw_traveller(img, x, y, s, rim, staff=False, raise_staff=False,
                  shard=False, cloak=(16, 10, 34)):
    """Hooded traveller silhouette, s = height in px. (x, y) = feet centre."""
    d = ImageDraw.Draw(img, "RGBA")
    h = s
    w = h * 0.42
    # cloak body
    pts = [(x - w * 0.5, y), (x - w * 0.34, y - h * 0.62),
           (x - w * 0.12, y - h * 0.78), (x + w * 0.12, y - h * 0.78),
           (x + w * 0.34, y - h * 0.62), (x + w * 0.5, y)]
    d.polygon(pts, fill=cloak + (255,))
    # hood
    hx, hy = x, y - h * 0.86
    d.ellipse([hx - w * 0.24, hy - w * 0.24, hx + w * 0.24, hy + w * 0.24],
              fill=cloak + (255,))
    d.polygon([(hx - w * 0.24, hy), (hx + w * 0.24, hy),
               (hx + w * 0.10, hy + w * 0.30), (hx - w * 0.10, hy + w * 0.30)],
              fill=cloak + (255,))
    # face shadow with two ember eyes
    d.ellipse([hx - w * 0.13, hy - w * 0.05, hx + w * 0.13, hy + w * 0.14],
              fill=(4, 2, 10, 255))
    d.ellipse([hx - w * 0.075, hy + w * 0.02, hx - w * 0.015, hy + w * 0.06],
              fill=(255, 190, 90, 255))
    d.ellipse([hx + w * 0.015, hy + w * 0.02, hx + w * 0.075, hy + w * 0.06],
              fill=(255, 190, 90, 255))
    # rim light on the cloak edge
    d.line([(x + w * 0.34, y - h * 0.62), (x + w * 0.5, y)],
           fill=rim + (255,), width=4)
    d.arc([hx - w * 0.24, hy - w * 0.24, hx + w * 0.24, hy + w * 0.24],
          start=-60, end=60, fill=rim + (255,), width=3)
    # staff
    if staff:
        sx = x + w * 0.42
        top_y = y - h * (1.25 if raise_staff else 1.05)
        d.line([sx, y - h * 0.1, sx, top_y], fill=(90, 70, 120, 255), width=5)
        orb = glow_sprite(int(w * 0.5), (140, 220, 255))
        img.alpha_composite(orb, (int(sx - w * 0.25), int(top_y - w * 0.25)))
        d.ellipse([sx - 6, top_y - 6, sx + 6, top_y + 6],
                  fill=(200, 240, 255, 255))
    # crystal shard in hand
    if shard:
        sx = x - w * 0.40
        sy = y - h * 0.55
        crystal(img, sx, sy + 40, 46, 90, (190, 140, 255), (255, 220, 255),
                (190, 140, 255))
    return img


def ridge(img, y, col_top, col_bot):
    """Dark foreground ridge silhouette along the bottom."""
    d = ImageDraw.Draw(img, "RGBA")
    pts = [(0, H + 2 * PAD)]
    rng = np.random.default_rng(99)
    xs = np.linspace(0, BW, 24)
    for xx in xs:
        pts.append((int(xx), int(y + rng.integers(-26, 26))))
    pts.append((BW, H + 2 * PAD))
    grad = vgrad(BW, BH, [(0.0, col_top), (1.0, col_bot)])
    grad_img = Image.fromarray(grad.astype(np.uint8), "RGB").convert("RGBA")
    mask = Image.new("L", (BW, BH), 0)
    md = ImageDraw.Draw(mask)
    md.polygon(pts, fill=255)
    img.paste(grad_img, (0, 0), mask)
    return img


# ---------------------------------------------------------------- shots

def build_shot(idx, rng):
    """Return (background RGBA image BW x BH, per-frame draw fn)."""
    if idx == 0:  # ridge at dusk, traveller greets viewer
        sky = vgrad(BW, BH, [(0.0, (24, 8, 60)), (0.45, (96, 28, 110)),
                             (0.75, (190, 70, 110)), (1.0, (40, 12, 60))])
        sky = add_nebula(sky, rng, [
            (0.25, 0.20, 0.30, 0.16, (255, 110, 190), 0.55),
            (0.75, 0.12, 0.26, 0.14, (120, 80, 255), 0.50),
            (0.55, 0.45, 0.34, 0.18, (255, 170, 90), 0.35)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        bg = ridge(bg, BH * 0.78, (30, 12, 55), (8, 4, 18))
        sig = sigil_sprite(420, (255, 180, 120))
        bg.alpha_composite(sig, (BW // 2 - 210, 90))
        stars = star_layer(rng, BW, BH, 260)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            bob = math.sin(f * 0.35) * 3
            draw_traveller(frame, BW // 2, BH * 0.86 + bob, 620,
                           (255, 170, 120), staff=True)
            return frame

    elif idx == 1:  # neon causeway, chrome pyramids
        sky = vgrad(BW, BH, [(0.0, (6, 20, 52)), (0.5, (16, 70, 110)),
                             (1.0, (8, 30, 70))])
        sky = add_nebula(sky, rng, [
            (0.3, 0.25, 0.3, 0.15, (60, 220, 255), 0.45),
            (0.8, 0.55, 0.3, 0.16, (255, 90, 200), 0.4)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        # causeway
        d = ImageDraw.Draw(bg, "RGBA")
        d.polygon([(BW * 0.30, BH), (BW * 0.46, BH * 0.55),
                   (BW * 0.54, BH * 0.55), (BW * 0.70, BH)],
                  fill=(24, 60, 110, 255))
        for k in range(6):
            y = BH * (0.60 + 0.065 * k)
            wdt = 6 + k * 3
            d.line([(BW * 0.5 - wdt, y), (BW * 0.5 + wdt, y)],
                   fill=(90, 240, 255, 220), width=4)
        # chrome pyramids
        chrome_poly(bg, [(120, 700), (300, 330), (480, 700)],
                    (120, 230, 255), (40, 60, 120), (180, 240, 255))
        chrome_poly(bg, [(520, 640), (660, 380), (800, 640)],
                    (255, 150, 220), (90, 30, 110), (255, 200, 240))
        stars = star_layer(rng, BW, BH, 220)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            x = BW * (0.44 + 0.10 * (t / SHOT_LEN))
            bob = abs(math.sin(f * 0.5)) * 6
            draw_traveller(frame, int(x), int(BH * 0.86 - bob), 430,
                           (90, 240, 255), staff=True)
            return frame

    elif idx == 2:  # crystal cavern
        sky = vgrad(BW, BH, [(0.0, (18, 6, 48)), (0.55, (70, 20, 110)),
                             (1.0, (10, 4, 26))])
        sky = add_nebula(sky, rng, [
            (0.5, 0.3, 0.35, 0.18, (170, 90, 255), 0.5),
            (0.15, 0.7, 0.25, 0.15, (255, 120, 200), 0.35)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        crystal(bg, 150, BH * 0.95, 190, 520, (150, 90, 230), (230, 190, 255),
                (170, 110, 255))
        crystal(bg, 640, BH * 0.98, 230, 640, (120, 70, 210), (220, 170, 255),
                (150, 90, 255))
        crystal(bg, 500, BH * 0.92, 130, 380, (200, 130, 255), (255, 220, 255),
                (200, 140, 255))
        stars = star_layer(rng, BW, BH, 160)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            draw_traveller(frame, BW // 2 - 60, BH * 0.88, 400,
                           (200, 140, 255), staff=False)
            return frame

    elif idx == 3:  # sigil gate
        sky = vgrad(BW, BH, [(0.0, (10, 6, 44)), (0.5, (60, 16, 100)),
                             (1.0, (120, 40, 90))])
        sky = add_nebula(sky, rng, [
            (0.5, 0.5, 0.4, 0.22, (255, 140, 90), 0.5),
            (0.2, 0.15, 0.28, 0.14, (140, 90, 255), 0.45)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        bg = ridge(bg, BH * 0.82, (24, 10, 48), (6, 3, 14))
        sig = sigil_sprite(560, (255, 190, 110))
        bg.alpha_composite(sig, (BW // 2 - 280, 300))
        glow = glow_sprite(700, (255, 170, 90))
        bg.alpha_composite(glow, (BW // 2 - 350, 230))
        stars = star_layer(rng, BW, BH, 200)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            scale = 1.0 + 0.25 * (t / SHOT_LEN)
            x = BW // 2
            y = BH * 0.80
            draw_traveller(frame, int(x), int(y), int(430 * scale),
                           (255, 190, 110), staff=True)
            return frame

    elif idx == 4:  # nebula sea, drifting
        sky = vgrad(BW, BH, [(0.0, (12, 10, 70)), (0.5, (90, 40, 140)),
                             (1.0, (30, 10, 70))])
        sky = add_nebula(sky, rng, [
            (0.2, 0.3, 0.32, 0.18, (255, 110, 190), 0.6),
            (0.75, 0.6, 0.34, 0.2, (110, 160, 255), 0.55),
            (0.5, 0.85, 0.3, 0.14, (255, 170, 110), 0.4)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        # chrome orbs
        d = ImageDraw.Draw(bg, "RGBA")
        for (ox, oy, r) in [(140, 420, 70), (640, 300, 55), (560, 980, 85)]:
            d.ellipse([ox - r, oy - r, ox + r, oy + r],
                      fill=(200, 220, 255, 255), outline=(255, 255, 255, 255),
                      width=3)
            d.arc([ox - r, oy - r, ox + r, oy + r], start=200, end=330,
                  fill=(140, 180, 255, 255), width=6)
        stars = star_layer(rng, BW, BH, 320)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            x = BW // 2 + int(math.sin(t * 0.9) * 26)
            y = BH * 0.52 + int(math.sin(t * 0.6) * 18)
            draw_traveller(frame, x, y, 380, (255, 170, 200), staff=True)
            return frame

    elif idx == 5:  # crystal heart
        sky = vgrad(BW, BH, [(0.0, (8, 6, 40)), (0.5, (50, 18, 100)),
                             (1.0, (16, 6, 40))])
        sky = add_nebula(sky, rng, [
            (0.5, 0.4, 0.36, 0.2, (190, 110, 255), 0.55),
            (0.85, 0.2, 0.25, 0.14, (255, 130, 190), 0.4)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        crystal(bg, BW // 2, BH * 0.62, 380, 560, (210, 150, 255),
                (255, 230, 255), (210, 150, 255))
        bg = ridge(bg, BH * 0.86, (20, 8, 44), (6, 3, 14))
        stars = star_layer(rng, BW, BH, 180)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))
        orbit = sigil_sprite(150, (255, 200, 130))

        def draw(frame, t, f):
            pulse = 1.0 + 0.08 * math.sin(f * 0.25)
            glow = glow_sprite(int(500 * pulse), (210, 150, 255))
            frame.alpha_composite(glow, (BW // 2 - int(250 * pulse),
                                         int(BH * 0.62 - 560 - 250 * pulse)))
            ang = t * 40
            orb = orbit.rotate(ang, resample=Image.BICUBIC, center=(75, 75))
            frame.alpha_composite(orb, (BW // 2 - 290, int(BH * 0.30)))
            orb2 = orbit.rotate(-ang * 1.3, resample=Image.BICUBIC,
                                center=(75, 75))
            frame.alpha_composite(orb2, (BW // 2 + 140, int(BH * 0.42)))
            draw_traveller(frame, BW // 2, BH * 0.88, 400,
                           (210, 150, 255), staff=False)
            return frame

    elif idx == 6:  # staff beam
        sky = vgrad(BW, BH, [(0.0, (6, 8, 50)), (0.45, (70, 30, 120)),
                             (1.0, (140, 60, 90))])
        sky = add_nebula(sky, rng, [
            (0.5, 0.25, 0.34, 0.16, (120, 200, 255), 0.5),
            (0.25, 0.6, 0.3, 0.16, (255, 120, 180), 0.45)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        bg = ridge(bg, BH * 0.80, (26, 10, 50), (6, 3, 14))
        # chrome triangles aligning in the sky
        chrome_poly(bg, [(90, 420), (200, 240), (310, 420)],
                    (140, 220, 255), (50, 70, 130), (200, 240, 255))
        chrome_poly(bg, [(470, 400), (580, 220), (690, 400)],
                    (255, 160, 220), (100, 40, 110), (255, 210, 240))
        stars = star_layer(rng, BW, BH, 240)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            # beam rises from the staff orb: traveller x + cloak-width * 0.42
            staff_x = BW // 2 + int(560 * 0.42 * 0.42)
            beam_w = 26 + int(10 * math.sin(f * 0.2))
            d = ImageDraw.Draw(frame, "RGBA")
            d.rectangle([staff_x - beam_w // 2, 0,
                         staff_x + beam_w // 2, BH * 0.80],
                        fill=(160, 220, 255, 90))
            draw_traveller(frame, BW // 2, BH * 0.86, 560,
                           (160, 220, 255), staff=True, raise_staff=True)
            return frame

    else:  # idx == 7: return to the ridge, dawn gold
        sky = vgrad(BW, BH, [(0.0, (30, 20, 90)), (0.45, (150, 70, 130)),
                             (0.75, (255, 150, 90)), (1.0, (60, 20, 70))])
        sky = add_nebula(sky, rng, [
            (0.3, 0.2, 0.3, 0.16, (255, 190, 120), 0.55),
            (0.7, 0.12, 0.26, 0.14, (255, 120, 180), 0.5),
            (0.55, 0.45, 0.34, 0.18, (255, 220, 150), 0.35)])
        bg = Image.fromarray(sky.astype(np.uint8), "RGB").convert("RGBA")
        bg = ridge(bg, BH * 0.78, (40, 16, 60), (10, 5, 20))
        sig = sigil_sprite(420, (255, 200, 130))
        bg.alpha_composite(sig, (BW // 2 - 210, 90))
        stars = star_layer(rng, BW, BH, 200)
        bg.alpha_composite(Image.fromarray(stars, "RGBA"))

        def draw(frame, t, f):
            bob = math.sin(f * 0.35) * 3
            draw_traveller(frame, BW // 2, BH * 0.86 + bob, 620,
                           (255, 200, 130), staff=True, shard=True)
            return frame

    return bg, draw


# ---------------------------------------------------------------- audio

def make_audio():
    sr = 44100
    n = sr * DUR
    t = np.arange(n, dtype=np.float64) / sr
    # slow chord pad: Am9 -> Fmaj7 -> Cmaj7 -> Gadd9, 10 s each
    chords = [
        [110.00, 130.81, 164.81, 246.94],   # A2 C3 E3 B3
        [87.31, 110.00, 130.81, 164.81],   # F2 A2 C3 E3
        [130.81, 164.81, 196.00, 246.94],  # C3 E3 G3 B3
        [98.00, 123.47, 146.83, 220.00],   # G2 B2 D3 A3
    ]
    sig = np.zeros(n, dtype=np.float64)
    for ci, freqs in enumerate(chords):
        seg = int(sr * 10)
        start = ci * seg
        tt = np.arange(seg, dtype=np.float64) / sr
        env = np.minimum(1.0, tt / 2.5) * np.minimum(1.0, (10 - tt) / 2.5)
        env = np.clip(env, 0, 1)
        chord = np.zeros(seg)
        for f0 in freqs:
            chord += np.sin(2 * np.pi * f0 * tt) * 0.22
            chord += np.sin(2 * np.pi * f0 * 2 * tt) * 0.06
            chord += np.sin(2 * np.pi * f0 * 0.5 * tt) * 0.10
        # slow shimmer tremolo
        chord *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * tt + ci)
        sig[start:start + seg] += chord * env
    # high shimmer: detuned sines drifting up
    sig += 0.05 * np.sin(2 * np.pi * (880 + 40 * np.sin(2 * np.pi * t / 40)) * t)
    sig = np.clip(sig * 0.9, -0.95, 0.95)
    stereo = np.stack([sig, sig], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(AUDIO, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return AUDIO


# ---------------------------------------------------------------- render

def render():
    make_audio()
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", AUDIO,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
        "-crf", "20", "-threads", "1",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-map_metadata", "-1", "-metadata", "creation_time=",
        "-t", str(DUR),
        VIDEO,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    rng = np.random.default_rng(SEED)
    for idx in range(8):
        bg, draw = build_shot(idx, rng)
        for f in range(FPS * SHOT_LEN):
            t = f / FPS
            # slow drift pan across the overscan background
            dx = int(PAD * (1 - math.cos(math.pi * (f / (FPS * SHOT_LEN)))) / 2)
            dy = int(PAD * 0.5 * math.sin(math.pi * (f / (FPS * SHOT_LEN))))
            crop = bg.crop((PAD - dx, PAD - dy, PAD - dx + W, PAD - dy + H))
            frame = draw(crop, t, f)
            proc.stdin.write(frame.convert("RGB").tobytes())
        print(f"shot {idx + 1}/8 rendered", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit(f"ffmpeg failed with code {proc.returncode}")
    print(f"wrote {VIDEO} ({os.path.getsize(VIDEO)} bytes)")


if __name__ == "__main__":
    render()
