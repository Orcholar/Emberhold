"""All the pixel art, drawn by code: small figures posed from a few numbers, then outlined. Needs only numpy."""

from __future__ import annotations

import math

import numpy as np

OUT = (24, 18, 30)


class Pad:
    """A little RGBA drawing board. y down, like the screen."""

    def __init__(self, w, h):
        self.a = np.zeros((h, w, 4), np.uint8)
        self.w, self.h = w, h

    def rect(self, x, y, w, h, c):
        x0, y0 = max(0, round(x)), max(0, round(y))
        x1, y1 = min(self.w, round(x) + round(w)), min(self.h, round(y) + round(h))
        if x1 > x0 and y1 > y0:
            self.a[y0:y1, x0:x1] = (*c, 255)

    def dot(self, x, y, c):
        self.rect(x, y, 1, 1, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for i in range(n + 1):
            f = i / n
            self.rect(x0 + (x1 - x0) * f - (t - 1) / 2, y0 + (y1 - y0) * f - (t - 1) / 2, t, t, c)

    def blob(self, cx, cy, rx, ry, c):
        yy, xx = np.mgrid[0:self.h, 0:self.w]
        self.a[((xx + 0.5 - cx) / rx) ** 2 + ((yy + 0.5 - cy) / ry) ** 2 <= 1] = (*c, 255)

    def tri(self, cx, top, bottom, half, c):
        for y in range(int(top), int(bottom)):
            k = half * (y - top + 1) / (bottom - top)
            self.rect(cx - k, y, 2 * k, 1, c)

    def shade(self, amount=0.22):
        """Darker towards the lower left, in two steps: gives flat shapes some volume."""
        op = self.a[..., 3] > 0
        left = np.zeros_like(op); left[:, 1:] = op[:, :-1]
        below = np.zeros_like(op); below[:-1] = op[1:]
        self.a[op & (~left | ~below), :3] = (self.a[op & (~left | ~below), :3] * (1 - amount)).astype(np.uint8)
        return self

    def outline(self, c=OUT):
        op = np.pad(self.a[..., 3] > 0, 1)
        near = op[:-2, 1:-1] | op[2:, 1:-1] | op[1:-1, :-2] | op[1:-1, 2:]
        self.a[near & ~op[1:-1, 1:-1]] = (*c, 255)
        return self.a


def person(step=None, *, cloth, dark, skin, hood=None, tall=0, wide=0, air=False, arm=0.0, weapon=None, horns=False,
           beard=None, eyes=None):
    """A figure facing right, feet at the bottom centre. step: 0..1 through a stride, None = standing. arm: radians from hanging."""
    W, H = 46 + wide * 8, 40 + tall + wide * 2
    p = Pad(W, H)
    cx, foot = W // 2, H - 1
    s = 0.0 if step is None else math.sin(step * 2 * math.pi)
    lift = 0 if step is None else abs(math.cos(step * 2 * math.pi)) > 0.7
    leg = 6 + tall // 3
    hip = foot - leg - lift
    for k, col in ((-s, tuple(int(c * 0.65) for c in dark)), (s, dark)):
        if air:
            p.line(cx + k - 1, hip, cx - 2 + 3 * (col == dark), foot - 2, col, 2)
        else:
            p.line(cx, hip, cx + 3.2 * k + (0 if step is not None else (1.5 if col == dark else -1.5)), foot - 1, col, 2)
    bh = 7 + tall // 2
    top = hip - bh
    p.rect(cx - 3 - wide, top, 6 + 2 * wide, bh + 1, cloth)
    p.rect(cx - 3 - wide, hip - 2, 6 + 2 * wide, 1, dark)                  # belt
    if hood:                                                              # a cloak hanging behind
        p.line(cx - 3 - wide, top + 1, cx - 5 - wide - 1.5 * abs(s), hip + 1, hood, 2)
    hs = 5 + (wide > 1)
    p.rect(cx - 2, top - hs, hs, hs, skin)
    if hood:
        p.rect(cx - 3, top - hs - 1, hs, 2, hood)
        p.rect(cx - 3, top - hs, 2, hs, hood)
    if horns:
        p.line(cx - 2, top - hs, cx - 4, top - hs - 3, (222, 210, 180))
        p.line(cx + hs - 2, top - hs, cx + hs, top - hs - 3, (222, 210, 180))
    if beard:
        p.rect(cx, top - 2, hs - 2, 3, beard)
    p.shade()
    p.dot(cx + 1, top - hs + 2, eyes or OUT)
    p.dot(cx + 3, top - hs + 2, eyes or OUT)
    sx, sy = cx, top + 2
    hx, hy = sx + math.sin(arm) * (6 + wide), sy + math.cos(arm) * (6 + wide)
    if weapon == "club":
        p.line(hx, hy, hx + math.sin(arm + 1.2) * (9 + wide), hy + math.cos(arm + 1.2) * (9 + wide), (112, 78, 52), 2 + (wide > 1))
    elif weapon == "axe":
        tx, ty = hx + math.sin(arm + 1.2) * 11, hy + math.cos(arm + 1.2) * 11
        p.line(hx, hy, tx, ty, (112, 78, 52), 2)
        ux, uy, k = math.sin(arm + 1.2), math.cos(arm + 1.2), 3 + wide / 2     # the edge runs across the shaft's end
        side = -1 if arm < 1.6 else 1
        for d, f, c in ((0, 0.45, (120, 126, 142)), (1, 0.7, (164, 172, 186)), (2, 1.0, (214, 220, 230))):
            ox, oy = -uy * d * side * (1 + wide / 8), ux * d * side * (1 + wide / 8)
            p.line(tx + ox - ux * k * f, ty + oy - uy * k * f, tx + ox + ux * k * f, ty + oy + uy * k * f, c, 2)
    elif weapon == "knife":
        p.line(hx, hy, hx + math.sin(arm + 1.4) * 5, hy + math.cos(arm + 1.4) * 5, (190, 196, 208))
    p.line(sx, sy, hx, hy, tuple(int(c * 0.82) for c in cloth), 2 + (wide > 1))
    p.rect(hx - 0.5, hy - 0.5, 2, 2, skin)
    return p.outline()


def bow_arm():
    p = Pad(15, 15)
    p.line(2, 7, 9, 7, (150, 84, 60), 2)
    for y in range(-6, 7):
        p.dot(12 - (y * y) // 9, 7 + y, (176, 122, 70))
    p.line(8, 1, 8, 13, (214, 208, 190))
    return p.outline()


def bat(f):
    p = Pad(24, 16)
    w = (-5, -1, 4, 0)[f]
    c, d = (92, 70, 118), (62, 46, 86)
    for s in (-1, 1):
        for k in range(8):
            y = 8 + w * k / 8
            p.rect(12 + s * (2 + k) - 0.5, y - 1, 1, 4 - k // 3, d if k % 3 == 0 else c)
    p.blob(12, 8.5, 3.2, 3.6, c)
    p.dot(10, 4, c); p.dot(13, 4, c)
    p.dot(12, 8, (255, 196, 80)); p.dot(14, 8, (255, 196, 80))
    return p.outline()


def tree(v, hurt=False):
    rng = np.random.default_rng(10 + v)
    h = (62, 74, 54)[v]
    p = Pad(36, h + 2)
    p.rect(16, h - 14, 4, 15, (86, 60, 46))
    p.rect(16, h - 14, 1, 15, (62, 42, 38))
    layers = 4 + (v == 1)
    for k in range(layers):                                   # pines: stacked skirts, lit from the upper right
        top = 2 + k * (h - 22) / layers
        bot, half = top + (h - 10) / layers + 5, 6 + k * 9 / layers
        p.tri(18, top, bot, half, (34, 66, 62))
        p.tri(19, top + 1, bot - 3, half * 0.62, (48, 88, 74))
        for _ in range(5):
            x, y = rng.uniform(-half * 0.6, half * 0.8), rng.uniform(0.4, 0.95)
            if abs(x) < half * y:
                p.dot(18 + x, top + (bot - top) * y, (72, 116, 86))
    return p.outline((20, 24, 34))


def stump():
    p = Pad(12, 7)
    p.rect(3, 2, 6, 5, (86, 60, 46))
    p.rect(3, 1, 6, 2, (168, 128, 88))
    return p.outline((20, 24, 34))


def rock(v):
    p = Pad(26, 18)
    p.blob(12, 13, 10, 8 + v, (96, 100, 116))
    p.blob(14, 11, 7, 6, (128, 134, 150))
    p.blob(16, 9, 3, 2.4, (164, 170, 184))
    p.line(7 + v, 12, 11, 15, (70, 72, 88))
    return p.outline((22, 22, 32))


def rubble():
    p = Pad(18, 6)
    for x, r in ((4, 2.2), (9, 1.6), (13, 2.4)):
        p.blob(x, 4.5, r, r, (96, 100, 116))
    return p.outline((22, 22, 32))


WOOD, WOOD_D, WOOD_L = (134, 94, 62), (94, 64, 48), (172, 126, 82)
STONE, STONE_D, STONE_L = (112, 116, 132), (80, 82, 98), (148, 154, 168)
GOLD = (240, 186, 84)


def wall(level, dmg):
    h = 26 + 4 * level
    p = Pad(18, h + 1)
    if level == 1:
        for i in range(4):
            x, t = 1 + i * 4, (4, 2, 5, 3)[i]
            p.rect(x, t, 4, h - t, WOOD if i % 2 else WOOD_L)
            p.rect(x, t, 1, h - t, WOOD_D)
            p.rect(x + 1, t - 1, 2, 1, WOOD_L)
        p.rect(1, h * 0.35, 16, 2, WOOD_D)
        p.rect(1, h * 0.75, 16, 2, WOOD_D)
    else:
        p.rect(1, 5, 16, h - 5, STONE)
        for y in range(5, h, 5):
            p.rect(1, y, 16, 1, STONE_D)
            for x in range((y // 5 % 2) * 4 + 1, 17, 8):
                p.rect(x, y, 1, 5, STONE_D)
                p.rect(x + 2, y + 1, 3, 1, STONE_L)
        for x in (1, 7, 13):
            p.rect(x, 1, 4, 5, STONE_L if level == 3 else STONE)
        if level == 3:
            p.rect(1, 12, 16, 2, GOLD)
    crack(p, dmg, h)
    return p.outline()


def crack(p, dmg, h):
    """Damage: 0 whole, 1 cracked, 2 crumbling."""
    rng = np.random.default_rng(3)
    for k in range(dmg * 3):
        x, y = rng.uniform(3, p.w - 4), rng.uniform(4, h * 0.8)
        for _ in range(4 + 2 * dmg):
            if p.a[int(min(y, p.h - 1)), int(min(max(x, 0), p.w - 1)), 3]:
                p.dot(x, y, (40, 30, 40))
            x, y = x + rng.uniform(-1.4, 1.4), y + 1
    if dmg == 2:
        for _ in range(5):
            x, y = int(rng.uniform(1, p.w - 4)), int(rng.uniform(0, h * 0.35))
            p.a[y:y + 4, x:x + 3] = 0


def tower(level, dmg):
    p = Pad(26, 52)
    leg, plank = (WOOD_D, WOOD) if level < 3 else (STONE_D, STONE)
    p.line(6, 51, 8, 18, leg, 3)
    p.line(19, 51, 17, 18, leg, 3)
    for y in (46, 36, 26):
        p.line(7, y, 18, y - 8, WOOD_D, 1)
        p.rect(6, y, 14, 2, plank)
    if level > 1:
        p.rect(7, 38, 12, 13, STONE)
        p.rect(7, 42, 12, 1, STONE_D); p.rect(7, 47, 12, 1, STONE_D)
        p.rect(12, 38, 1, 4, STONE_D); p.rect(10, 43, 1, 4, STONE_D)
    p.rect(3, 17, 20, 3, WOOD_L)
    p.rect(3, 11, 2, 6, WOOD); p.rect(21, 11, 2, 6, WOOD); p.rect(3, 13, 20, 2, WOOD)
    p.rect(9, 8, 7, 6, (70, 78, 108))                            # the archer
    p.rect(10, 5, 5, 4, (214, 164, 126)); p.rect(9, 4, 6, 2, (58, 64, 92))
    if level > 1:
        p.tri(13, 1, 5, 10, (142, 62, 54) if level < 3 else GOLD)
    crack(p, dmg, 48)
    return p.outline()


def spikes(level, dmg):
    p = Pad(20, 13)
    tip = ((196, 176, 140), (190, 198, 212), GOLD)[level - 1]
    for i, x in enumerate((3, 7, 11, 15)):
        if dmg == 2 and i % 2:
            continue
        lean = (-2, 1, -1, 2)[i]
        p.line(x + 1, 12, x + lean + 1, 5, WOOD, 2)
        p.line(x + lean + 1, 5, x + lean * 1.4 + 1, 1 + dmg, tip)
    p.rect(2, 10, 16, 2, WOOD_D)
    return p.outline()


def brazier(level, dmg):
    p = Pad(18, 22)
    c, d = ((108, 100, 108), (74, 68, 78)) if level < 3 else (GOLD, (176, 120, 54))
    p.line(9, 12, 4, 21, d, 2); p.line(9, 12, 13, 21, d, 2); p.rect(8, 12, 2, 8, c)
    p.rect(3, 8, 12, 4, c); p.rect(2, 7, 14, 2, d); p.rect(5, 7, 8, 1, (255, 150, 60))
    return p.outline()


def hearth():
    p = Pad(44, 14)
    p.line(10, 11, 32, 6, WOOD_D, 3); p.line(12, 6, 34, 11, WOOD, 3)
    for x, r in ((5, 4), (12, 3.5), (20, 4), (28, 3.6), (36, 4)):
        p.blob(x + 1, 10.5, r, r - 0.4, STONE)
        p.blob(x + 2, 9.5, r - 1.8, r - 2.2, STONE_L)
    return p.outline()


def tent():
    p = Pad(50, 36)
    p.tri(25, 3, 35, 22, (126, 92, 74))
    p.tri(30, 7, 35, 14, (156, 118, 90))
    p.tri(30, 16, 35, 5, (46, 32, 40))
    p.line(25, 0, 25, 5, WOOD_D, 1)
    p.line(24, 3, 3, 34, (96, 68, 60)); p.line(26, 3, 47, 34, (96, 68, 60))
    return p.outline()


def icon(kind):
    p = Pad(11, 11)
    if kind == "wood":
        p.rect(1, 3, 9, 3, WOOD); p.rect(1, 6, 9, 3, WOOD_L); p.rect(1, 3, 2, 3, (206, 168, 120)); p.rect(1, 6, 2, 3, (222, 186, 136))
    elif kind == "stone":
        p.blob(5.5, 6, 4.4, 3.6, STONE); p.blob(6.5, 5, 2.2, 1.6, STONE_L)
    elif kind == "ember":
        p.tri(5.5, 1, 6, 3, (255, 150, 50)); p.blob(5.5, 7, 3.4, 3, (255, 120, 40)); p.blob(5.5, 7.5, 1.6, 1.8, (255, 226, 130))
    elif kind == "heart":
        p.blob(3.6, 4, 2.6, 2.6, (220, 70, 74)); p.blob(7.4, 4, 2.6, 2.6, (220, 70, 74))
        for y in range(5):
            p.rect(1 + y, 5 + y, 9 - 2 * y, 1, (220, 70, 74))
    return p.outline()


def arrow():
    p = Pad(12, 5)
    p.line(1, 2, 9, 2, (184, 146, 98)); p.rect(9, 1, 1, 3, (220, 226, 236)); p.rect(10, 2, 2, 1, (244, 248, 255))
    p.dot(0, 1, (220, 90, 80)); p.dot(0, 3, (220, 90, 80)); p.dot(1, 1, (220, 90, 80)); p.dot(1, 3, (220, 90, 80))
    return p.a


def cursor():
    p = Pad(11, 11)
    c = (255, 236, 190)
    for x, y, w, h in ((5, 0, 1, 3), (5, 8, 1, 3), (0, 5, 3, 1), (8, 5, 3, 1)):
        p.rect(x, y, w, h, c)
    return p.a


HERO = dict(cloth=(188, 82, 60), dark=(74, 56, 70), skin=(232, 184, 142), hood=(134, 46, 52))
FOES = {
    "raider": dict(cloth=(86, 96, 92), dark=(56, 58, 66), skin=(136, 164, 122), weapon="club", eyes=(255, 214, 90)),
    "runner": dict(cloth=(112, 84, 62), dark=(68, 50, 50), skin=(170, 150, 104), weapon="knife", eyes=(255, 120, 70)),
    "brute": dict(cloth=(92, 72, 96), dark=(60, 48, 66), skin=(122, 142, 130), weapon="club", tall=9, wide=3,
                  eyes=(255, 214, 90)),
    "warlord": dict(cloth=(120, 44, 48), dark=(58, 40, 52), skin=(150, 166, 148), weapon="axe", tall=20, wide=5,
                    horns=True, beard=(206, 200, 196), hood=(52, 40, 58), eyes=(255, 90, 50)),
}


def fill(sheet):
    """Everything the view draws, by name."""
    sheet.add("hero/stand", person(**HERO))
    sheet.add("hero/air", person(0.2, air=True, **HERO))
    sheet.add_anim("hero/run", [person(i / 8, arm=0.6 * math.sin(i / 4 * math.pi), **HERO) for i in range(8)])
    sheet.add_anim("hero/work", [person(arm=a, weapon="axe", **HERO) for a in (2.6, 2.0, 1.0, 0.7)])
    sheet.add("bow", bow_arm(), (3, 7.5))
    for k, look in FOES.items():
        sheet.add_anim(f"{k}/walk", [person(i / 8, arm=0.5 + 0.3 * math.sin(i / 4 * math.pi), **look) for i in range(8)])
        sheet.add_anim(f"{k}/hit", [person(arm=a, **look) for a in (1.0, 2.0, 2.7)])      # by strike: 0 = follow-through
    sheet.add_anim("bat/walk", [bat(f) for f in range(4)], (12, 12))
    for v in range(3):
        sheet.add(f"tree/{v}", tree(v))
        sheet.add(f"rock/{v}", rock(v))
    sheet.add("stump", stump()); sheet.add("rubble", rubble())
    for name, fn in (("wall", wall), ("tower", tower), ("spikes", spikes), ("brazier", brazier)):
        for lv in (1, 2, 3):
            for d in (0, 1, 2):
                sheet.add(f"{name}/{lv}/{d}", fn(lv, d))
    sheet.add("hearth", hearth()); sheet.add("tent", tent())
    for k in ("wood", "stone", "ember", "heart"):
        sheet.add(f"icon/{k}", icon(k), (0, 0))
    sheet.add("arrow", arrow(), (11, 2.5)); sheet.add("cursor", cursor(), (5, 5))
