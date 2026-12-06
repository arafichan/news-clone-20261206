#!/usr/bin/env python3
"""Render a make.fun news-image front page (1024x1024 PNG) from stories.json.

A newspaper front page for Sunday 6 December 2026: masthead, stat strip,
UTC timeline, one giant hero story, two secondary stories, ten small
illustrated panels, an "also on" list, region chips, a date-check box and a
footer legend. Deterministic: the same JSON always produces the same bytes
(PIL PNG output embeds no timestamps; no randomness, no network, no clock).
Free: only the Python standard library + Pillow, fonts already on the system.

Usage:
    python3 render.py --stories stories.json --out entry.png
"""

import argparse
import json
import math
import os
import sys
from collections import Counter

from PIL import Image, ImageDraw, ImageFont

W = H = 1024
PAPER = (247, 243, 232)
INK = (20, 20, 20)
RED = (179, 38, 30)
GOLD = (212, 160, 23)
BAR = (18, 18, 18)
PANEL = (255, 255, 255)
GREY = (90, 90, 90)
BLUE = (30, 90, 160)
GREEN = (27, 122, 61)
STATUS = {
    "OFFICIAL": (27, 122, 61),
    "CONFIRMED": (11, 114, 133),
    "REPORTED": (168, 106, 0),
    "CLAIM": (179, 38, 30),
}

SERIF_B = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
SERIF_I = "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

_font_cache = {}


def font(path, size):
    key = (path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(path, size)
    return _font_cache[key]


def text_w(draw, text, fnt):
    return draw.textlength(text, font=fnt)


def wrap(draw, text, fnt, max_w):
    """Greedy word wrap; returns lines that fit max_w."""
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_w(draw, trial, fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_lines(draw, text, fnt, max_w, max_lines):
    """Wrap text, shrinking the font until it fits max_lines (min 8px)."""
    size = fnt.size
    while size > 8:
        lines = wrap(draw, text, font(fnt.path, size), max_w)
        if len(lines) <= max_lines:
            return lines, font(fnt.path, size)
        size -= 1
    return wrap(draw, text, font(fnt.path, 8), max_w)[:max_lines], font(fnt.path, 8)


def trunc(draw, text, fnt, max_w, suffix="…"):
    if text_w(draw, text, fnt) <= max_w:
        return text
    while text and text_w(draw, text + suffix, fnt) > max_w:
        text = text[:-1]
    return text + suffix


def vgrad(draw, x0, y0, x1, y1, top, bottom, step=2):
    """Vertical gradient band, top colour to bottom colour."""
    h = max(1, y1 - y0)
    for y in range(y0, y1, step):
        t = (y - y0) / h
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.rectangle([x0, y, x1, min(y + step, y1)], fill=c)


def building(draw, x, y, w, h, color, win=(255, 240, 180)):
    draw.rectangle([x, y, x + w, y + h], fill=color)
    for bx in range(x + 4, x + w - 5, 9):
        for by in range(y + 5, y + h - 5, 11):
            draw.rectangle([bx, by, bx + 4, by + 5], fill=win)


def sun(draw, cx, cy, r, color=(240, 180, 40)):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)


def mountains(draw, x0, y0, x1, y1, color=(120, 140, 110)):
    w = x1 - x0
    peaks = [(x0, y1), (x0 + w * 0.22, y0 + (y1 - y0) * 0.35),
             (x0 + w * 0.42, y1), (x0 + w * 0.62, y0 + (y1 - y0) * 0.2),
             (x0 + w * 0.82, y1), (x1, y0 + (y1 - y0) * 0.45), (x1, y1)]
    draw.polygon(peaks, fill=color)


def stars(draw, pts):
    for (px, py, r) in pts:
        draw.ellipse([px, py, px + r, py + r], fill=(255, 255, 255))

# ---------------------------------------------------------------- scenes
# Each painter draws a flat illustration inside the box (x0, y0, x1, y1).
# Coordinates are relative to the box so the same painter works for the
# large hero scene and the small mini-panel strips.

def paint_chart(d, x0, y0, x1, y1):
    """A market crash: a line that climbs, then falls off a cliff."""
    h, w = y1 - y0, x1 - x0
    d.rectangle([x0, y0, x1, y1], fill=(24, 28, 40))
    for gy in range(y0 + 10, y1 - 6, max(8, h // 6)):
        d.line([x0 + 6, gy, x1 - 6, gy], fill=(50, 56, 72), width=1)
    pts = [(0.04, 0.55), (0.16, 0.48), (0.28, 0.52), (0.40, 0.34),
           (0.52, 0.40), (0.62, 0.30), (0.72, 0.62), (0.84, 0.82), (0.96, 0.88)]
    line = [(x0 + int(w * fx), y0 + int(h * fy)) for fx, fy in pts]
    d.line(line[:7], fill=(90, 200, 120), width=3)
    d.line(line[6:], fill=(230, 60, 45), width=4)
    d.ellipse([line[-1][0] - 5, line[-1][1] - 5, line[-1][0] + 5, line[-1][1] + 5],
              fill=(230, 60, 45), outline=(255, 255, 255), width=2)
    # Top-right corner: the number badge sits top-left, so keep this clear.
    pct_f = font(SANS_B, max(10, int(h * 0.16)))
    pct = "-65%"
    d.text((x1 - text_w(d, pct, pct_f) - 8, y0 + 6), pct, fill=(230, 90, 70), font=pct_f)


def paint_dome(d, x0, y0, x1, y1):
    """A courthouse dome under a pale sky."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (200, 210, 225), (240, 238, 230))
    cx = (x0 + x1) // 2
    d.rectangle([x0 + int(w * 0.1), y1 - int(h * 0.3), x1 - int(w * 0.1), y1 - int(h * 0.08)],
                fill=(235, 235, 228), outline=INK)
    for px in range(x0 + int(w * 0.14), x1 - int(w * 0.12), max(10, int(w * 0.06))):
        d.rectangle([px, y1 - int(h * 0.27), px + 5, y1 - int(h * 0.12)], fill=(205, 205, 198))
    d.pieslice([cx - int(w * 0.14), y1 - int(h * 0.62), cx + int(w * 0.14), y1 - int(h * 0.22)],
               180, 360, fill=(120, 120, 115), outline=INK)
    d.rectangle([cx - 2, y1 - int(h * 0.72), cx + 2, y1 - int(h * 0.6)], fill=INK)
    d.ellipse([cx - 3, y1 - int(h * 0.75), cx + 3, y1 - int(h * 0.69)], fill=GOLD)


def paint_vote(d, x0, y0, x1, y1):
    """A ballot box under a bright sky, with a city behind it."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (168, 205, 232), (232, 240, 246))
    sun(d, x1 - int(w * 0.09), y0 + int(h * 0.2), max(6, int(h * 0.13)))
    building(d, x0 + int(w * 0.03), y1 - int(h * 0.5), int(w * 0.12), int(h * 0.5), (90, 100, 120))
    building(d, x0 + int(w * 0.17), y1 - int(h * 0.37), int(w * 0.1), int(h * 0.37), (120, 125, 140))
    bw, bh = int(w * 0.2), int(h * 0.43)
    bx, by = x1 - bw - int(w * 0.06), y1 - bh
    d.rectangle([bx, by, bx + bw, by + bh], fill=(245, 245, 245), outline=INK, width=2)
    d.rectangle([bx + bw // 4, by + int(bh * 0.15), bx + bw - bw // 4, by + int(bh * 0.25)], fill=INK)
    d.ellipse([bx + 2, by - int(bh * 0.35), bx + int(bw * 0.42), by + int(bh * 0.1)],
              fill=(255, 255, 255), outline=RED, width=2)
    d.line([bx + 5, by - int(bh * 0.12), bx + 9, by - int(bh * 0.02), bx + 17, by - int(bh * 0.26)],
           fill=RED, width=3)
    d.rectangle([bx + 4, by + bh - int(bh * 0.3), bx + bw - 4, by + bh - int(bh * 0.1)], fill=RED)


def paint_drone(d, x0, y0, x1, y1):
    """A night skyline under attack drones."""
    h, w = y1 - y0, x1 - x0
    d.rectangle([x0, y0, x1, y1], fill=(18, 22, 44))
    stars(d, [(x0 + int(w * p), y0 + int(h * q), 2) for p, q in
              [(0.08, 0.15), (0.25, 0.3), (0.55, 0.1), (0.75, 0.25), (0.9, 0.12), (0.4, 0.45)]])
    building(d, x0 + int(w * 0.03), y1 - int(h * 0.37), int(w * 0.09), int(h * 0.37), (50, 55, 80))
    building(d, x0 + int(w * 0.13), y1 - int(h * 0.5), int(w * 0.11), int(h * 0.5), (65, 68, 95))
    building(d, x1 - int(w * 0.14), y1 - int(h * 0.33), int(w * 0.11), int(h * 0.33), (45, 50, 75))
    cx, cy = (x0 + x1) // 2, y0 + h // 3
    d.ellipse([cx - 8, cy - 5, cx + 8, cy + 5], fill=(200, 200, 200), outline=INK)
    for dx in (-16, 16):
        d.line([cx + dx - 8, cy - 10, cx + dx + 8, cy - 10], fill=(180, 180, 180), width=2)
        d.ellipse([cx + dx - 3, cy - 2, cx + dx + 3, cy + 4], fill=(120, 120, 120))


def paint_boats(d, x0, y0, x1, y1):
    """Two sailboats and a life ring on a bright sea."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (170, 205, 230), (225, 238, 245))
    sun(d, x1 - int(w * 0.09), y0 + int(h * 0.18), max(6, int(h * 0.12)))
    sea_y = y0 + h * 3 // 5
    d.rectangle([x0, sea_y, x1, y1], fill=(60, 130, 180))
    for wy in range(sea_y + 5, y1 - 3, max(5, h // 8)):
        d.line([(x0 + 6, wy), (x0 + int(w * 0.11), wy), (x0 + int(w * 0.17), wy + 3),
                (x0 + int(w * 0.28), wy)], fill=(200, 225, 240), width=2)
    for bx, s in [(x0 + int(w * 0.12), 1.0), (x0 + int(w * 0.55), 0.8)]:
        bw = int(w * 0.2 * s)
        by = sea_y + int(h * 0.06)
        d.polygon([(bx, by), (bx + bw // 2, by - int(h * 0.28)), (bx + bw // 2, by)],
                  fill=(240, 240, 235), outline=INK)
        d.polygon([(bx, by), (bx + bw, by), (bx + bw // 2, by + int(h * 0.1))],
                  fill=(120, 60, 40), outline=INK)
    rx, ry = x1 - int(w * 0.12), sea_y + int(h * 0.18)
    d.ellipse([rx - 9, ry - 9, rx + 9, ry + 9], fill=(240, 120, 40), outline=(255, 255, 255), width=2)
    d.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=(60, 130, 180))


def paint_strait(d, x0, y0, x1, y1):
    """A tanker crossing a narrow strait between cliffs."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (170, 205, 230), (225, 238, 245))
    d.polygon([(x0, y1), (x0, y0 + int(h * 0.33)), (x0 + int(w * 0.11), y0 + int(h * 0.48)),
               (x0 + int(w * 0.16), y1)], fill=(150, 130, 100))
    d.polygon([(x1, y1), (x1, y0 + int(h * 0.39)), (x1 - int(w * 0.09), y0 + int(h * 0.52)),
               (x1 - int(w * 0.15), y1)], fill=(140, 120, 95))
    sea_y = y0 + h * 2 // 3
    d.rectangle([x0, sea_y, x1, y1], fill=(60, 130, 180))
    for wy in range(sea_y + 6, y1 - 4, max(5, h // 8)):
        d.line([(x0 + 6, wy), (x0 + int(w * 0.11), wy), (x0 + int(w * 0.17), wy + 3),
                (x0 + int(w * 0.28), wy)], fill=(200, 225, 240), width=2)
    tx0, tx1, ty = x0 + int(w * 0.13), x1 - int(w * 0.11), sea_y + 6
    d.rectangle([tx0, ty, tx1, ty + int(h * 0.13)], fill=(40, 40, 48))
    for cx in range(tx0 + 4, tx1 - 6, 12):
        d.rectangle([cx, ty - int(h * 0.09), cx + 9, ty], fill=(200, 70, 50), outline=INK)
    d.rectangle([tx1 - 12, ty - int(h * 0.17), tx1 - 2, ty], fill=(240, 240, 240), outline=INK)

def paint_tower(d, x0, y0, x1, y1):
    """A tapered tower rising over hills."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (150, 190, 220), (225, 235, 240))
    mountains(d, x0, y1 - int(h * 0.37), x1, y1, (110, 135, 105))
    cx = x0 + w // 2
    seg_w, seg_h, sy = int(w * 0.14), max(5, h // 7), y1
    for i in range(6):
        d.rectangle([cx - seg_w // 2, sy - seg_h, cx + seg_w // 2, sy],
                    fill=(70, 110, 130) if i % 2 == 0 else (90, 130, 150),
                    outline=(40, 70, 90))
        sy -= seg_h
        seg_w = max(4, seg_w - int(w * 0.02))
    d.polygon([(cx - 3, sy), (cx + 3, sy), (cx, sy - int(h * 0.15))], fill=(60, 90, 110))


def paint_flags(d, x0, y0, x1, y1):
    """A government building with two flags."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (170, 200, 225), (235, 240, 245))
    d.rectangle([x0 + int(w * 0.08), y1 - int(h * 0.37), x1 - int(w * 0.08), y1 - int(h * 0.09)],
                fill=(235, 235, 230), outline=INK)
    for cx in range(x0 + int(w * 0.11), x1 - int(w * 0.09), max(8, int(w * 0.05))):
        d.rectangle([cx, y1 - int(h * 0.33), cx + 5, y1 - int(h * 0.13)], fill=(200, 200, 195))
    d.polygon([(x0 + int(w * 0.06), y1 - int(h * 0.37)), ((x0 + x1) // 2, y1 - int(h * 0.55)),
               (x1 - int(w * 0.06), y1 - int(h * 0.37))], fill=(210, 210, 205), outline=INK)
    for fx, col in [(x0 + int(w * 0.05), RED), (x1 - int(w * 0.1), (30, 60, 140))]:
        d.line([fx, y0 + int(h * 0.09), fx, y1 - int(h * 0.33)], fill=INK, width=2)
        d.polygon([(fx, y0 + int(h * 0.09)), (fx + int(w * 0.08), y0 + int(h * 0.14)),
                   (fx, y0 + int(h * 0.2))], fill=col)


def paint_rocket(d, x0, y0, x1, y1):
    """A rocket climbing into a starry sky."""
    h, w = y1 - y0, x1 - x0
    d.rectangle([x0, y0, x1, y1], fill=(16, 24, 48))
    stars(d, [(x0 + int(w * p), y0 + int(h * q), 2) for p, q in
              [(0.1, 0.2), (0.3, 0.1), (0.5, 0.35), (0.7, 0.15), (0.85, 0.3),
               (0.2, 0.5), (0.9, 0.55)]])
    cx = x0 + w // 2
    by = y0 + int(h * 0.28)
    bw = max(8, int(w * 0.05))
    d.polygon([(cx - bw, by + int(h * 0.37)), (cx - bw, by + int(h * 0.07)), (cx, by - int(h * 0.13)),
               (cx + bw, by + int(h * 0.07)), (cx + bw, by + int(h * 0.37))],
              fill=(240, 240, 240), outline=INK)
    d.ellipse([cx - 5, by + int(h * 0.02), cx + 5, by + int(h * 0.13)],
              fill=(100, 160, 220), outline=INK)
    d.polygon([(cx - bw, by + int(h * 0.28)), (cx - bw - 10, by + int(h * 0.43)), (cx - bw, by + int(h * 0.37))], fill=RED)
    d.polygon([(cx + bw, by + int(h * 0.28)), (cx + bw + 10, by + int(h * 0.43)), (cx + bw, by + int(h * 0.37))], fill=RED)
    d.polygon([(cx - 6, by + int(h * 0.37)), (cx + 6, by + int(h * 0.37)), (cx, by + int(h * 0.56))],
              fill=(240, 160, 40))
    d.rectangle([x0, y1 - int(h * 0.11), x1, y1], fill=(90, 110, 80))


def paint_stadium(d, x0, y0, x1, y1):
    """An oval arena seen from above, floodlights on."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (140, 175, 215), (210, 225, 235))
    d.rectangle([x0, y1 - int(h * 0.28), x1, y1], fill=(46, 125, 60))
    d.line([x0, y1 - int(h * 0.28), x1, y1 - int(h * 0.28)], fill=(255, 255, 255), width=2)
    d.ellipse([x0 + int(w * 0.04), y0 + int(h * 0.07), x1 - int(w * 0.04), y1 - int(h * 0.11)],
              fill=(70, 80, 110), outline=INK, width=2)
    d.ellipse([x0 + int(w * 0.1), y0 + int(h * 0.17), x1 - int(w * 0.1), y1 - int(h * 0.21)],
              fill=(46, 125, 60), outline=(255, 255, 255), width=2)
    d.line([x0 + int(w * 0.1), (y0 + y1) // 2, x1 - int(w * 0.1), (y0 + y1) // 2],
           fill=(255, 255, 255), width=2)
    for fx in (x0 + int(w * 0.06), x1 - int(w * 0.06)):
        d.line([fx, y0 + int(h * 0.04), fx, y0 + int(h * 0.24)], fill=INK, width=2)
        d.ellipse([fx - 5, y0 + int(h * 0.02), fx + 5, y0 + int(h * 0.13)],
                  fill=(255, 240, 150), outline=INK)
    d.ellipse([(x0 + x1) // 2 - 9, y1 - int(h * 0.37), (x0 + x1) // 2 + 9, y1 - int(h * 0.17)],
              fill=(255, 255, 255), outline=INK)


def paint_football(d, x0, y0, x1, y1):
    """A green pitch with yard lines and a ball."""
    h, w = y1 - y0, x1 - x0
    d.rectangle([x0, y0, x1, y1], fill=(46, 125, 60))
    for i in range(1, 6):
        x = x0 + w * i // 6
        d.line([x, y0, x, y1], fill=(255, 255, 255), width=2)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rx, ry = int(w * 0.13), int(h * 0.28)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(120, 72, 32),
              outline=(255, 255, 255), width=2)
    d.line([cx - rx + 4, cy, cx + rx - 4, cy], fill=(255, 255, 255), width=2)
    for k in range(-2, 3):
        d.line([cx + k * max(3, rx // 4), cy - 4, cx + k * max(3, rx // 4), cy + 4],
               fill=(255, 255, 255), width=1)


def paint_generic(d, x0, y0, x1, y1):
    """Hills under a bright sky; the fallback scene."""
    h, w = y1 - y0, x1 - x0
    vgrad(d, x0, y0, x1, y1, (165, 200, 230), (235, 240, 245))
    sun(d, x1 - int(w * 0.09), y0 + int(h * 0.17), max(6, int(h * 0.13)))
    mountains(d, x0, y1 - int(h * 0.39), x1, y1, (110, 135, 105))
    mountains(d, x0, y1 - int(h * 0.24), x1, y1, (80, 105, 80))
    for bx, by in [(x0 + int(w * 0.06), y0 + int(h * 0.13)),
                   (x0 + int(w * 0.14), y0 + int(h * 0.26)),
                   (x1 - int(w * 0.12), y0 + int(h * 0.11))]:
        d.arc([bx, by, bx + 10, by + 6], 200, 340, fill=INK, width=2)


SCENES = {
    "chart": paint_chart, "dome": paint_dome, "vote": paint_vote,
    "drone": paint_drone, "boats": paint_boats, "strait": paint_strait,
    "tower": paint_tower, "flags": paint_flags, "rocket": paint_rocket,
    "stadium": paint_stadium, "football": paint_football,
    "generic": paint_generic,
}

# ---------------------------------------------------------------- panels

def badge_w(draw, status):
    """Badge width without drawing."""
    return int(text_w(draw, status, font(SANS_B, 9))) + 10


def badge(d, x, y, status):
    """Status badge; returns its width."""
    w = badge_w(d, status)
    d.rounded_rectangle([x, y, x + w, y + 14], radius=3, fill=STATUS.get(status, (90, 90, 90)))
    d.text((x + 5, y + 2), status, fill=(255, 255, 255), font=font(SANS_B, 9))
    return w


def number_badge(d, cx, cy, n, r=11):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INK, outline=(255, 255, 255), width=2)
    fnt = font(SANS_B, 13 if r >= 11 else 11)
    tw = text_w(d, str(n), fnt)
    d.text((cx - tw / 2, cy - 7 if r >= 11 else cy - 6), str(n), fill=(255, 255, 255), font=fnt)


def hero_panel(d, x, y, w, h, story):
    """Full-width lead panel: big scene on the left, text on the right."""
    d.rectangle([x, y, x + w, y + h], fill=PANEL, outline=INK, width=2)
    sw = 400
    sx0, sy0, sx1, sy1 = x + 1, y + 1, x + sw, y + h - 1
    SCENES.get(story.get("scene", "generic"), paint_generic)(d, sx0, sy0, sx1, sy1)
    number_badge(d, x + 20, y + 20, story["n"], r=13)
    tx = x + sw + 12
    tw = w - sw - 24
    ty = y + 8
    d.text((tx, ty), story["region"], fill=INK, font=font(SANS_B, 10))
    bw = badge_w(d, story["status"])
    badge(d, tx + tw - bw, ty, story["status"])
    lines, hf = fit_lines(d, story["headline"], font(SERIF_B, 30), tw, 2)
    hy = ty + 18
    for ln in lines:
        d.text((tx, hy), ln, fill=INK, font=hf)
        hy += hf.size + 2
    blines, bf = fit_lines(d, story["body"], font(SANS, 12), tw, 3)
    by = hy + 4
    for ln in blines:
        d.text((tx, by), ln, fill=(40, 40, 40), font=bf)
        by += bf.size + 3
    if story.get("why"):
        why_f = font(SANS_B, 10)
        prefix = "WHY:  "
        why_txt = trunc(d, story["why"], font(SANS, 10),
                        tw - text_w(d, prefix, why_f))
        d.text((tx, by + 1), prefix, fill=RED, font=why_f)
        d.text((tx + text_w(d, prefix, why_f), by + 1), why_txt,
               fill=(40, 40, 40), font=font(SANS, 10))
        by += 14
    for label, val, vmax in story.get("bars", [])[:3]:
        bf2 = font(SANS_B, 9)
        d.text((tx, by + 1), label, fill=INK, font=bf2)
        bx0 = tx + 76
        bw_max = 150
        d.rectangle([bx0, by + 2, bx0 + bw_max, by + 9], outline=(150, 150, 150))
        fill_w = max(3, int(bw_max * abs(val) / vmax)) if vmax else 3
        d.rectangle([bx0, by + 2, bx0 + fill_w, by + 9],
                    fill=RED if val < 0 else BLUE)
        d.text((bx0 + bw_max + 5, by + 1), str(val), fill=INK, font=bf2)
        by += 11
    sy = max(by + 2, y + h - 15)
    d.text((tx, sy), story["source"], fill=GREY, font=font(SANS, 9))


def secondary_panel(d, x, y, w, h, story):
    """Half-width panel: scene on top, headline and body below."""
    d.rectangle([x, y, x + w, y + h], fill=PANEL, outline=INK, width=2)
    sx0, sy0, sx1, sy1 = x + 1, y + 1, x + w - 1, y + 64
    SCENES.get(story.get("scene", "generic"), paint_generic)(d, sx0, sy0, sx1, sy1)
    number_badge(d, x + 16, y + 16, story["n"])
    ty = y + 68
    d.text((x + 6, ty), story["region"], fill=INK, font=font(SANS_B, 10))
    bw = badge_w(d, story["status"])
    badge(d, x + w - 6 - bw, ty, story["status"])
    lines, hf = fit_lines(d, story["headline"], font(SERIF_B, 17), w - 12, 2)
    hy = ty + 17
    for ln in lines:
        d.text((x + 6, hy), ln, fill=INK, font=hf)
        hy += hf.size + 2
    blines, bf = fit_lines(d, story["body"], font(SANS, 11), w - 12, 2)
    by = hy + 2
    for ln in blines:
        d.text((x + 6, by), ln, fill=(40, 40, 40), font=bf)
        by += bf.size + 3
    if story.get("why"):
        why_f = font(SANS_B, 10)
        prefix = "WHY:  "
        why_txt = trunc(d, story["why"], font(SANS, 10),
                        w - 12 - text_w(d, prefix, why_f))
        d.text((x + 6, by + 1), prefix, fill=RED, font=why_f)
        d.text((x + 6 + text_w(d, prefix, why_f), by + 1), why_txt,
               fill=(40, 40, 40), font=font(SANS, 10))
        by += 13
    sy = max(by + 2, y + h - 15)
    d.text((x + 6, sy), story["source"], fill=GREY, font=font(SANS, 9))


def mini_panel(d, x, y, w, h, story):
    """Small panel: thin scene strip, headline, short body, source."""
    d.rectangle([x, y, x + w, y + h], fill=PANEL, outline=INK, width=1)
    sx0, sy0, sx1, sy1 = x + 1, y + 1, x + w - 1, y + 40
    SCENES.get(story.get("scene", "generic"), paint_generic)(d, sx0, sy0, sx1, sy1)
    number_badge(d, x + 12, y + 12, story["n"], r=9)
    ty = y + 44
    d.text((x + 5, ty), story["region"], fill=INK, font=font(SANS_B, 8))
    bw = badge_w(d, story["status"])
    badge(d, x + w - 5 - bw, ty, story["status"])
    lines, hf = fit_lines(d, story["headline"], font(SERIF_B, 13), w - 10, 2)
    hy = ty + 13
    for ln in lines:
        d.text((x + 5, hy), ln, fill=INK, font=hf)
        hy += hf.size + 1
    blines, bf = fit_lines(d, story["body"], font(SANS, 9), w - 10, 3)
    by = hy + 1
    for ln in blines:
        d.text((x + 5, by), ln, fill=(40, 40, 40), font=bf)
        by += bf.size + 2
    d.text((x + 5, y + h - 12), story["source"], fill=GREY, font=font(SANS, 8))

# ---------------------------------------------------------------- assembly

def render(data):
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    stories = data["stories"]
    hero = stories[0]
    secondaries = stories[1:3]
    minis = stories[3:13]
    rest = stories[13:]

    # --- top bar ------------------------------------------------------
    d.rectangle([0, 0, W, 30], fill=BAR)
    d.text((10, 7), "THE WORLD IN ONE DAY", fill=GOLD, font=font(SANS_B, 14))
    counts = data["counts_line"]
    cf = font(SANS_B, 12)
    while text_w(d, counts, cf) > W - 240 and cf.size > 9:
        cf = font(SANS_B, cf.size - 1)
    d.text((W - 10 - text_w(d, counts, cf), 8), counts, fill=GOLD, font=cf)

    # --- date headline -------------------------------------------------
    hl = data["date_label"]
    size = 64
    hf = font(SERIF_B, size)
    while text_w(d, hl, hf) > W - 20 and size > 40:
        size -= 2
        hf = font(SERIF_B, size)
    d.text(((W - text_w(d, hl, hf)) / 2, 32), hl, fill=INK, font=hf)

    # --- subhead -------------------------------------------------------
    sub = data["subhead"]
    sf = font(SERIF_I, 20)
    while text_w(d, sub, sf) > W - 20 and sf.size > 14:
        sf = font(SERIF_I, sf.size - 1)
    d.text(((W - text_w(d, sub, sf)) / 2, 100), sub, fill=RED, font=sf)

    # --- stat strip ----------------------------------------------------
    stats = data["stats"]
    cell = W // len(stats)
    y0, y1 = 128, 180
    for i, st in enumerate(stats):
        cx = i * cell
        if i:
            d.line([cx, y0 + 4, cx, y1 - 4], fill=(180, 170, 150), width=1)
        vf = font(SANS_B, 28)
        d.text((cx + 10, y0 + 2), st["value"], fill=RED, font=vf)
        for j, ln in enumerate(wrap(d, st["label"], font(SANS, 11), cell - 20)[:2]):
            d.text((cx + 10, y0 + 30 + j * 11), ln, fill=INK, font=font(SANS, 11))
    d.line([0, y1, W, y1], fill=(180, 170, 150), width=1)

    # --- UTC timeline ---------------------------------------------------
    ty0, ty1 = 182, 204
    d.rectangle([0, ty0, W, ty1], fill=BAR)
    parts = [f"{t['time']} {t['label']}" for t in data["timeline"]]
    tf = font(SANS_B, 12)
    label = f"{data['date_short']} IN UTC   "
    gap = 12
    while True:
        total = text_w(d, label, tf) + sum(text_w(d, p, tf) for p in parts) + gap * len(parts)
        if total <= W - 16 or (tf.size <= 9 and len(parts) <= 1):
            break
        if tf.size > 9:
            tf = font(SANS_B, tf.size - 1)
        else:
            parts = parts[:-1]
    x = 10
    d.text((x, ty0 + 5), label, fill=GOLD, font=tf)
    x += text_w(d, label, tf)
    for p in parts:
        t, _, rest_lab = p.partition(" ")
        d.text((x, ty0 + 5), t, fill=GOLD, font=tf)
        x += text_w(d, t, tf)
        d.text((x, ty0 + 5), " " + rest_lab, fill=(255, 255, 255), font=tf)
        x += text_w(d, " " + rest_lab, tf) + gap

    # --- hero + secondaries ---------------------------------------------
    hero_panel(d, 10, 208, W - 20, 180, hero)
    sw, gap = 499, 6
    for i, st in enumerate(secondaries):
        secondary_panel(d, 10 + i * (sw + gap), 392, sw, 150, st)

    # --- mini grid ------------------------------------------------------
    mw, mh, mgap = 196, 128, 6
    for i, st in enumerate(minis):
        row, col = divmod(i, 5)
        x = 10 + col * (mw + mgap)
        y = 546 + row * (mh + 4)
        mini_panel(d, x, y, mw, mh, st)

    # --- also-on list ---------------------------------------------------
    # 25 rows need 9 rows x 13px; the region chips moved onto the header
    # line to free the 24px they used to take below the list.
    ly = 814
    n_rest = len(rest)
    dc_lines = wrap(d, data["date_check"], font(SANS, 11), W - 130)[:2]
    box_h = 22 + 12 * len(dc_lines)
    d.text((10, ly), f"ALSO ON {data['date_short']}  —  {n_rest} more stories, each with its source",
           fill=INK, font=font(SANS_B, 13))
    # region chips on the header line, after the heading
    regions = Counter()
    for st in stories[:13]:
        regions[st["region"].split(" · ")[0]] += 1
    hx = 10 + text_w(d, f"ALSO ON {data['date_short']}  —  {n_rest} more stories, each with its source",
                     font(SANS_B, 13)) + 16
    d.text((hx, ly + 2), "REGIONS:", fill=INK, font=font(SANS_B, 10))
    cx = hx + text_w(d, "REGIONS:  ", font(SANS_B, 10))
    palette = [(27, 122, 61), (11, 114, 133), (168, 106, 0), (179, 38, 30),
               (90, 60, 140), (180, 80, 20), (40, 90, 160), (120, 90, 40)]
    for j, (reg, cnt) in enumerate(regions.items()):
        chip = f"{reg} {cnt}"
        cf2 = font(SANS_B, 9)
        cw = int(text_w(d, chip, cf2)) + 10
        d.rounded_rectangle([cx, ly, cx + cw, ly + 17], radius=4,
                            fill=palette[j % len(palette)])
        d.text((cx + 5, ly + 3), chip, fill=(255, 255, 255), font=cf2)
        cx += cw + 5
    d.line([10, ly + 20, W - 10, ly + 20], fill=INK, width=2)
    rows = max(1, math.ceil(n_rest / 3))
    avail = 1002 - 6 - box_h - (ly + 24)
    row_h = max(13, min(26, avail // rows)) if rows else 26
    col_w = (W - 20) // 3
    for i, st in enumerate(rest):
        row, col = divmod(i, 3)
        x = 10 + col * col_w
        y = ly + 24 + row * row_h
        num = f"{st['n']}"
        d.text((x, y), num, fill=RED, font=font(SANS_B, 10))
        nx = x + text_w(d, num + " ", font(SANS_B, 10))
        head = trunc(d, st["headline"], font(SANS, 10), col_w - (nx - x) - 72)
        d.text((nx, y), head, fill=INK, font=font(SANS, 10))
        sx = x + col_w - 68
        src = trunc(d, st["source"], font(SANS, 9), 66)
        d.text((sx, y + 1), src, fill=GREY, font=font(SANS, 9))
    list_end = ly + 24 + rows * row_h
    cy = list_end + 6

    # --- date check -----------------------------------------------------
    # dc_lines / box_h computed above (needed for the list budget)
    dy = min(cy + 26, 1002 - box_h)
    d.rectangle([10, dy, W - 10, dy + box_h], outline=RED, width=2)
    d.text((16, dy + 4), "DATE CHECK", fill=RED, font=font(SANS_B, 11))
    for j, ln in enumerate(dc_lines):
        d.text((16, dy + 19 + j * 12), ln, fill=INK, font=font(SANS, 11))

    # --- footer ---------------------------------------------------------
    fy = 1004
    d.line([0, fy, W, fy], fill=INK, width=1)
    foot = ("HOW SURE:  OFFICIAL  an authority's own record   ·   CONFIRMED  2+ outlets   ·   "
            "REPORTED  one outlet or witnesses   ·   CLAIM  one side, unverified")
    d.text((10, fy + 4), foot, fill=INK, font=font(SANS, 10))
    tail = "≈ approx. time · all scenes drawn, not photos"
    d.text((W - 10 - text_w(d, tail, font(SANS, 10)), fy + 4), tail,
           fill=GREY, font=font(SANS, 10))
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stories", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.stories, encoding="utf-8") as fh:
        data = json.load(fh)
    img = render(data)
    if img.size != (1024, 1024):
        raise SystemExit(f"bad size {img.size}")
    img.save(args.out, format="PNG", optimize=True)
    size = os.path.getsize(args.out)
    print(f"wrote {args.out} ({size} bytes, {size / 1048576:.2f} MiB)")
    if size > 1048576:
        print("WARNING: over the 1 MiB gate limit", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
