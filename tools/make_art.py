"""Writes the stand-in art as Aseprite files, to be painted over: `uv run python tools/make_art.py [name …] [--sheet out.png]`

The game only knows the files in emberhold/art; this tool is how the first ones were made. It never writes over a file that is
there (one of them may be a drawing by hand by now): delete a file first to get its stand-in back.
Most shapes are river_art.py's (from kor's river scene); what only this game has is drawn here, with the same tools."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import river_art as a
from kor import aseprite
from kor.gbuffer import to_linear, to_srgb
from river_art import BARK, CANVAS, EARTH, EMBER, LAMP, MOSS, NIGHT, RED, STONE, WOOD, Pic, beam, board, folk, ramp, shade, stamp

ART = Path(__file__).parents[1] / "emberhold" / "art"
SOLID = 0.1                                                   # what defaults.json says; a file only notes another value
GOLDEN = ramp("6b4a1e", "9a6f2b", "c8963c", "e8bd62", "f6dc97")
IRON = ramp("26262b", "383a40", "50545b", "6f757d", "979da3")


# ── the people ──
def bow_arm():
    """Held out from (0, 0); the arrow leaves to the right."""
    pic = Pic(4, 9, 14, 9)
    pic.limb([(0, 0), (8, 0)], 1.1, RED, 0.6)
    y = np.arange(-8, 9)
    pic.put(11 - (y * y) // 13, y, WOOD[4])
    pic.put(np.full(13, 6), np.arange(-6, 7), CANVAS[3])
    pic.put([9, 10], [0, 0], a.SKIN[1])
    return pic.done()


def hero():
    look, out = a.WANDERER, {}
    folks = {}
    a.wanderer(folks)
    out["stand"] = [folks[f"wanderer/idle/{i}"] for i in range(6)]
    run, S, duty = [], 8.2, 0.36                              # 2 S / duty = 46 px from step to step: see STRIDE in the game
    for i in range(8):
        p = i / 8
        up = 1 + round(1.4 * math.cos(4 * math.pi * (p - 0.18)))      # highest when neither foot is down
        near, far = a.tread(p, S, 5.5, duty), a.tread(p + 0.5, S, 5.5, duty)
        swing = math.cos(2 * math.pi * p)
        hand = (5.6 - 1.6 * swing, -11.2 + up)
        run.append(folk(look, (-0.6, -9.6 + up), (2.6, -16.2 + up), (near, far), hand, flow=4.6 + 0.8 * swing, beat=4 * math.pi * p,
                        tail=3.0 + math.sin(4 * math.pi * p), long=0.85, size=(26, 34, 24, 2),
                        tools=((3, a.hanging(hand[0] - 0.8 * swing, hand[1] + 0.6)),)))
    out["run"] = run
    out["air"] = [folk(look, (0, -11), (1.6, -18), ((4.5, -5), (-4, -2.5)), (6, -14), flow=3.8, beat=1.0, tail=2.6, long=0.85,
                       tools=((3, a.hanging(6, -13)),))]
    work = []
    for hands, angle, neck, hip in (((-0.6, -20.5), 150, (-1.0, -17), (-0.4, -9.8)), ((4.6, -17), 50, (1.2, -16.6), (0, -9.2)),
                                    ((6.8, -9), -12, (2.9, -14.8), (-0.4, -8.6)), ((5.2, -9.5), 12, (1.8, -16.2), (-0.2, -9))):
        work.append(folk(look, hip, neck, ((3.4, 0), (-3.2, 0)), hands, np.add(hands, (0.5, 0.8)), flow=0.8, beat=angle / 60,
                         tools=((1 if angle > 100 else 3, a.axe(hands, angle, 0.62)),)))
    out["work"] = work
    return out


EYES = np.array([2.4, 1.1, 0.25], np.float32)


def club(hand, angle, long=10.0, big=1.0):
    c, s = math.cos(math.radians(angle)), -math.sin(math.radians(angle))
    end = np.add(hand, (c * long, s * long))

    def draw(pic):
        pic.limb([np.add(hand, (-2 * c, -2 * s)), hand, end], [0.7 * big, 0.8 * big, 1.9 * big], WOOD, 0.35, solid=0.1)
        for q in (0.72, 0.9):                                 # nails
            x, y = np.add(hand, (c * long * q - s * 2 * big, s * long * q + c * 2 * big))
            pic.put([x], [y], IRON[4], solid=0.1, gloss=0.8)
    return draw


def raider():
    folks, hit = {}, []
    a.raider(folks)
    for i, (hand, angle, neck) in enumerate((((-2.5, -19), 130, (0.6, -16)), ((6.5, -17), 40, (2.6, -15.6)), ((7.5, -8), -25, (4.0, -14.4)))):
        hit.append(folk(a.RAIDER, (0, -9.2), neck, ((4, 0), (-3.6, 0)), hand, (4.2, -15 + i), flow=0.8, beat=i,
                        tools=((0, a.torch((4.2, -15 + i), i + 30)), (1 if i == 0 else 3, club(hand, angle)))))
    return {"walk": [folks[f"raider/walk/{i}"] for i in range(8)], "hit": hit}


def runner():
    """Small and bent, faster than the others, and without a light: only its eyes are seen."""
    look = dict(a.RAIDER, cloth=EARTH, legs=EARTH, fur=EARTH, sleeves=EARTH, skirt=2.2, head=(a.MASK, (-2.5, -5)))

    def eyes(x, y):
        return lambda pic: pic.put([x, x + 2], [y, y], ramp("ffc36a")[0], solid=0.0, glow=EYES)

    def knife(hand, angle):
        c, s = math.cos(math.radians(angle)), -math.sin(math.radians(angle))
        return lambda pic: pic.limb([hand, np.add(hand, (6 * c, 6 * s))], 0.55, IRON[4], solid=0.05, gloss=0.9)

    walk, S, duty = [], 6.4, 0.4                              # 32 px a round
    for i in range(8):
        p = i / 8
        up = max(round(1.2 * math.cos(4 * math.pi * (p - 0.2))), 0)
        swing, neck = math.cos(2 * math.pi * p), (5.2, -9.6 + up)
        walk.append(folk(look, (-1, -7 + up), neck, (a.tread(p, S, 4, duty), a.tread(p + 0.5, S, 4, duty)), (3 + 4 * swing, -5 + up),
                         (3 - 4 * swing, -5 + up), flow=2, beat=6 * p, tools=((2, eyes(neck[0] + 1, neck[1] - 1)),)))
    hit = [folk(look, (-1, -7), n, ((3, 0), (-4, 0)), h, (2, -6), tools=((2, eyes(n[0] + 1, n[1] - 1)), (3, knife(h, ang))))
           for h, ang, n in (((0, -13), 60, (3.6, -11)), ((8, -10), 10, (5.6, -10)), ((9, -5), -25, (6.4, -9)))]
    return {"walk": walk, "hit": hit}


def bat():
    frames, dark, thin = [], ramp("241c28", "3a2d3c", "574458"), ramp("4a3344", "6b475a")
    for lift in (-7, -2, 4, 1):
        pic = Pic(16, 12, 16, 12)
        for s in (-1, 1):
            tip, elbow = (s * 12.5, lift), (s * 6, lift * 0.3 - 3)
            pic.mask(pic.poly([(s, -2), elbow, tip, (s * 9, lift * 0.6 + 3), (s * 5.5, 2 + lift * 0.2), (s * 1.5, 3)]),
                     thin[0 if s < 0 else 1], n=(s * 0.3, -0.2), solid=0.03)
            pic.limb([(s, -1), elbow, tip], 0.6, dark[0], solid=0.05)
        pic.limb([(0, 2.4), (0.6, -1)], [2.0, 2.4], dark, 0.6, solid=0.1)
        pic.put([-1, 3, -1, 3], [-4, -4, -5, -5], dark[1])
        pic.put([1, 3], [-2, -2], ramp("ff9d5a")[0], solid=0.0, glow=EYES)
        frames.append(pic.done())
    return {"fly": frames}


def hulk(k, feet, near, far, neck, hip=(0, -11.5), tools=(), horns=False, cape=None, skin="6c7460", cloth=NIGHT, beat=0.0):
    """A giant, k times a brute's size (28 px): broad shoulders, small head, arms to the knees."""
    pic = Pic(int(26 * k), int(46 * k), int(34 * k), 3)
    P = lambda *p: np.multiply(p, k)
    hip, neck, hide = np.asarray(hip, float), np.asarray(neck, float), ramp(*(tuple_hex(skin, f) for f in (0.55, 0.8, 1.0, 1.2)))
    sh = neck + (-0.6, 2.6)

    def arm(hand, tone):
        el = a.knee(sh, hand, 7.4, 7.0, -1)
        pic.limb(P(sh, el, hand), P(2.9, 2.3, 1.9), hide, tone, solid=0.25)
        pic.limb(P(sh + (0, -0.6), (sh + el) / 2), P(3.2, 2.6), cloth, tone + 0.05, solid=0.25)
        m, d = pic.ball(*P(*hand), 2.1 * k)
        pic.mask(m, hide[1 if tone < 0.4 else 2], n=d * 0.6, solid=0.25)

    def draw(layer):
        for where, tool in tools:
            if where == layer:
                tool(pic)

    draw(0)
    arm(far, 0.25)
    for f, tone in ((feet[1], 0.2), (feet[0], 0.5)):
        f = np.asarray(f, float)
        kn = a.knee(hip, f + (0, -2), 5.8, 5.4, 1)
        pic.limb(P(hip, kn, f + (0, -1.6)), P(3.0, 2.4, 1.9), cloth, tone, solid=0.25)
        pic.limb(P(f + (-1.4, -1.1), f + (2.6, -0.9)), P(1.2, 1.0), a.EARTH[1], solid=0.25)
    if cape is not None:
        t = np.linspace(0, 1, 8)
        back = a.bend(neck + (-3, 1), neck + (-8.5, 8), hip + (-7.5, 7.5), 8)
        back[:, 0] += 1.2 * np.sin(beat - 4 * t) * t
        pic.mask(pic.poly(P(*np.concatenate([back, [hip + (1, 7)], [neck + (2, 1)]]))),
                 shade(cape, 0.45 + 0.2 * np.sin(pic.grid()[0] * 0.9 / k + beat) * np.ones_like(pic.grid()[1])), n=(-0.3, -0.1), solid=0.3)
    pic.limb(P(hip + (0, 0.5), (hip + neck) / 2 + (-0.8, 0), sh), P(4.4, 5.4, 5.6), cloth, 0.45, solid=0.35)
    pic.limb(P(hip + (-3.4, -1), hip + (3.4, -1)), P(1.0, 1.0), a.EARTH[3], solid=0.3)          # the belt
    for i, (dx, dy) in enumerate(((-6.4, 4.0), (-4.2, 6.2), (-1.2, 6.8), (1.8, 6.4), (4.4, 4.6), (5.6, 2.6))):
        pic.limb(P(neck + (dx * 0.4, 0.4), neck + (dx, dy)), P(2.9, 0.7), a.EARTH, (0.3, 0.55, 0.35, 0.6, 0.4, 0.55)[i], solid=0.3)
    head = neck + (2.4, -2.6)
    if horns:
        for s, tone in ((-1, 0.4), (1, 0.8)):
            q = head + (s * 1.8, -1.6)
            pic.limb(P(q, q + (s * 3.0, -1.6), q + (s * 3.4, -5.4)), P(1.2, 0.95, 0.4), CANVAS, tone, solid=0.2)
    m, d = pic.ball(*P(*head), 3.3 * k, 3.6 * k)
    pic.mask(m, shade(CANVAS, 0.55 - 0.3 * d[..., 1]), n=d * 0.7, solid=0.3)                      # a skull for a mask
    m, _ = pic.ball(*P(*(head + (1.4, 2.9))), 1.9 * k, 1.1 * k)
    pic.mask(m, CANVAS[1], n=(0.2, 0.3), solid=0.3)
    for x in (0.4, 2.6):
        x, y = np.round(P(*(head + (x, -0.2))))
        w = 1 if k < 1.2 else 2
        pic.put(x + np.arange(w), np.full(w, y - 1), a.EARTH[0], solid=0.2)
        pic.put(x + np.arange(w), np.full(w, y), ramp("ff8a4a")[0], solid=0.0, glow=EYES)
    draw(2)
    arm(near, 0.6)
    draw(3)
    return pic.done()


def tuple_hex(h, f):
    return "".join(f"{min(255, int(int(h[i:i + 2], 16) * f)):02x}" for i in (0, 2, 4))


def giant(k, weapon, **look):
    walk, S = [], 7.0
    P = lambda *p: np.multiply(p, k)
    for i in range(8):                                        # 2 S / 0.6 = 23 px a round, times k
        p = i / 8
        up, swing = max(round(1.2 * math.cos(4 * math.pi * (p - 0.02))), 0) / k, math.cos(2 * math.pi * p)
        near = np.array((6.0 - 1.2 * swing, -15.0 + up))          # the weapon rests on the shoulder, behind the head
        walk.append(hulk(k, (a.tread(p, S, 3), a.tread(p + 0.5, S, 3)), near, (3 + 3 * swing, -9 + up), (2.4, -21.4 + up),
                         (0, -11.5 + up), tools=((0, weapon(P(*near), 128)),), beat=4 * math.pi * p, **look))
    hit = []
    for near, far, neck, angle in (((-3, -27), (1, -26), (0.4, -21.8), 125), ((9, -25), (8, -23), (3.4, -21), 40),
                                   ((12, -10), (10, -10), (6, -18.8), -22)):
        near = np.array(near, float)
        hit.append(hulk(k, ((5.5, 0), (-5, 0)), near, far, neck, tools=((0 if angle > 100 else 3, weapon(P(*near), angle)),), **look))
    return {"walk": walk, "hit": hit}


def great_axe(hand, angle, k=1.45):
    c, s = math.cos(math.radians(angle)), -math.sin(math.radians(angle))
    b = np.add(hand, (c * 17 * k, s * 17 * k))

    def draw(pic):
        pic.limb([np.add(hand, (-7 * c * k, -7 * s * k)), b], 0.8 * k, WOOD, 0.4, solid=0.2)
        for side in (-1, 1):
            u = np.array([-s, c]) * side
            for q, r, tone in ((1.4, 1.4, 0.3), (2.8, 2.4, 0.55), (4.2, 3.4, 0.75), (5.0, 3.8, 0.98)):
                m = b + u * q * k - np.array([c, s]) * 2 * k
                pic.limb([m - np.array([c, s]) * r * k, m + np.array([c, s]) * r * k], 0.75 * k, IRON, tone, solid=0.25, gloss=0.8)
    return draw


# ── what the player builds: level 1 … 3, and whole, damaged, nearly gone ──
def bricks(pic, rng, x0, y0, x1, y1, colours=STONE, h=5, w=8, solid=0.6, moss=0.3):
    """Dressed stone, row by row."""
    for j, y in enumerate(np.arange(y1, y0, -h)):
        for x in np.arange(x0 - (j % 2) * w / 2, x1, w):
            l, r, t = max(x, x0), min(x + w - 1, x1), max(y - h + 1, y0)
            if r - l < 1:
                continue
            X, Y = pic.grid()
            m = (X > l) & (X < r) & (Y > t) & (Y < y)
            tone = 0.45 + rng.normal(0, 0.10) + 0.10 * (Y < t + 1) - 0.12 * (Y > y - 1)
            pic.mask(m, shade(colours, tone * np.ones_like(X)), n=(rng.normal(0, 0.15), -0.2), solid=solid)
            if rng.random() < moss:
                pic.put(rng.uniform(l, r, 4), rng.uniform(t, y, 4), MOSS[rng.integers(1, 4)], n=(0, -0.3), solid=solid)
    X, Y = pic.grid()
    gaps = (X > x0) & (X < x1) & (Y > y0) & (Y < y1) & ~pic.a
    pic.mask(gaps, colours[0], solid=solid)


def bite(pic, rng, n, top, low, r=(2, 4)):
    """Pieces broken off, more towards the top."""
    for _ in range(n):
        m, _ = pic.ball(rng.uniform(-10, 10), top + (low - top) * rng.random() ** 1.6, rng.uniform(*r), rng.uniform(*r))
        pic.a[m] = False
        pic.glow[m] = 0


def cracks(pic, rng, n, top, low):
    for _ in range(n):
        x, y = rng.uniform(-6, 6), rng.uniform(top, low)
        for _ in range(int(rng.integers(5, 11))):
            i, j = int(y) + pic.oy, int(x) + pic.ox
            if 0 <= i < pic.a.shape[0] and 0 <= j < pic.a.shape[1] and pic.a[i, j]:
                pic.put([x], [y], ramp("1d181a")[0], solid=0.3)
            x, y = x + rng.uniform(-1.3, 1.3), y + 1


def wall(level, dmg):
    rng = np.random.default_rng((level, 7))
    pic, hurt = Pic(14, 50, 14, 2), np.random.default_rng((level, dmg, 8))
    h = 30 + 3 * level
    if level < 3:
        xs = np.linspace(-6.6, 6.6, 4)
        for x in xs[:-1] + 2.2:
            beam(pic, rng, (x, 1), (x, -h + 5), 1.5, BARK, 0.2, 0.7)
        for i, x in enumerate(xs):
            up = h + rng.uniform(-2, 2) - (dmg == 2) * hurt.uniform(0, 14) - (dmg == 1) * hurt.uniform(0, 4)
            lean = rng.normal(0, 0.4) + (dmg == 2) * hurt.uniform(-2.5, 2.5)
            beam(pic, rng, (x, 1), (x + lean, -up), 2.2, BARK, 0.48 + rng.normal(0, 0.06), 0.7)
            if dmg < 2 or i % 2:
                pic.mask(pic.poly([(x + lean - 2.3, -up), (x + lean + 0.3, -up - 5), (x + lean + 2.3, -up)]), WOOD[4 - i % 2],
                         n=(0.1 if i % 2 else -0.2, -0.3), solid=0.7)
        for y in (-9, -23):
            if dmg < 2 or y == -9:
                beam(pic, rng, (-9, y), (9, y - 0.01), 1.3, WOOD, 0.4, 0.7)
                for x in xs:
                    pic.put([x - 1, x, x + 1, x], [y - 1, y, y + 1, y - 2], CANVAS[1], n=(0, -0.2), solid=0.7)
        if level == 2:                                        # a footing of stone, and iron on the beams
            bricks(pic, rng, -10, -14, 10, 2)
            pic.limb([(-9, -23), (9, -23)], 0.6, IRON[3], solid=0.7, gloss=0.7) if dmg < 2 else None
    else:
        bricks(pic, rng, -9, -h + 4, 9, 2)
        for x in (-9, -2.5, 4):
            bricks(pic, rng, x, -h - 2, x + 5, -h + 5, w=6)
        if dmg < 2:
            cloth = pic.poly([(-3.5, -h + 6), (3.5, -h + 6), (3.5, -13), (0, -9), (-3.5, -13)])
            pic.mask(cloth, shade(RED, 0.5 + 0.2 * np.sin(pic.grid()[0] * 1.4) * np.ones_like(pic.grid()[1])), n=(0.1, -0.1), solid=0.6)
            m, d = pic.ball(0.2, -19, 2.1)
            pic.mask(m, GOLDEN[3], n=d * 0.5, solid=0.6, gloss=0.6)
        pic.limb([(-9, -h + 5), (9, -h + 5)], 0.6, GOLDEN[2], solid=0.6, gloss=0.6)
    cracks(pic, hurt, 4 * dmg, -h + 4, -6)
    bite(pic, hurt, (0, 2, 7)[dmg], -h - 6, -h * 0.45)
    return pic.done()


def tower(level, dmg):
    """The deck is 30 px up: the arrows leave at 36 (Sim.step_buildings)."""
    rng, hurt = np.random.default_rng((level, 17)), np.random.default_rng((level, dmg, 18))
    pic, deck, eaves = Pic(20, 74, 20, 2), -29, -47
    if level == 3:
        bricks(pic, rng, -9, -20, 9, 2)
    for s in (-1, 1):
        beam(pic, rng, (s * 6, -1), (s * 5.4, deck), 1.0, BARK, 0.22, 0.1)
    for p, q in (((-9, -3), (8, -26)), ((9, -3), (-8, -26))):
        if level < 3 and not (dmg == 2 and p[0] > 0):
            beam(pic, rng, p, q, 0.8, WOOD, 0.3, 0.1)
    for s in (-1, 1):
        beam(pic, rng, (s * 10.5, 1), (s * 8.6, eaves if level > 1 else deck - 8), 1.5, BARK, 0.5, 0.25)
    beam(pic, rng, (-10, -15), (10, -15.2), 1.1, WOOD, 0.4, 0.2)
    if level > 1:
        bricks(pic, rng, -10, -8, 10, 2) if level == 2 else None
        pic.mask(pic.poly([(-8, deck), (-8, eaves), (8, eaves), (8, deck)]), ramp("2a2222")[0], solid=0.0)
        a.lantern(pic, -5, eaves + 1, 0)
    # the watch
    x, y = 1.5, deck - 6
    pic.limb([(x, deck), (x, y - 1)], [2.6, 2.4], a.SLATE, 0.5, solid=0.1)
    stamp(pic, x - 3, y - 8, a.BARE, a.CAMPER["ink"])
    pic.limb([(x, y), (x + 5, y - 0.5)], 1.0, a.SLATE, 0.7, solid=0.1)
    k = np.arange(-5, 6)
    pic.put(x + 7 - (k * k) // 9, y - 0.5 + k, WOOD[4], solid=0.05)
    board(pic, rng, -13, deck - 1, 13, deck + 2, tone=0.5)
    for i, bx in enumerate((-12.5, -7.5, -2.5, 2.5, 7.5)):
        if not (dmg == 2 and i in (1, 4) or dmg == 1 and i == 3):
            board(pic, rng, bx, deck - 6 + rng.uniform(-1, 0.5), bx + 5.2, deck - 1, tone=0.45 + rng.normal(0, 0.08), upright=True)
    if level > 1 and not dmg == 2:
        X, Y = pic.grid()
        for j in range(4):
            yy, w = eaves + 2 - j * 3.0, 14.5 * (1 - j / 4.7)
            drop = rng.uniform(0, 1.8, 12)[np.clip((X + 18) / 3.2, 0, 11).astype(int)]
            m = (np.abs(X) < w + (Y - yy) * 0.5) & (Y < yy + drop - 0.4) & (Y > yy - 4.4)
            t = rng.random(30)[np.clip((X + 18 + j * 1.6) / 3.2, 0, 29).astype(int)][None]
            pic.mask(m, shade(BARK if level == 2 else RED, 0.35 + 0.35 * t - 0.25 * (Y > yy - 0.8)), n=np.stack(
                np.broadcast_arrays(X / 26, np.full_like(Y, -0.5)), -1), solid=0.3)
        beam(pic, rng, (0, eaves - 9), (0, eaves - 17), 0.6, WOOD, 0.4, 0.1)
        if level == 3:
            pic.mask(pic.poly([(0, eaves - 17), (8, eaves - 15), (0, eaves - 12)]), GOLDEN[2], solid=0.05)
    elif level > 1:                                           # only the rafters are left
        for s in (-1, 1):
            beam(pic, rng, (s * 10, eaves), (s * 2, eaves - 8), 0.9, BARK, 0.35, 0.1)
    cracks(pic, hurt, 3 * dmg, deck, -4)
    bite(pic, hurt, (0, 1, 3)[dmg], deck - 4, -8, (1.2, 2.4))
    return pic.done()


def spikes(level, dmg):
    rng, hurt = np.random.default_rng((level, 27)), np.random.default_rng((level, dmg, 28))
    pic, tip = Pic(12, 18, 14, 2), (WOOD[5], IRON[4], GOLDEN[3])[level - 1]
    for i, (x, lean, up) in enumerate(((-7, -4, 10), (-3.5, 2, 12), (0, -2, 11), (3.5, 3, 13), (6.5, 6, 10))):
        up -= hurt.uniform(3, 7) * (dmg == 2) + hurt.uniform(0, 3) * (dmg == 1)
        if dmg == 2 and i % 2:
            continue
        pic.limb([(x, 1), (x + lean, -up)], [1.5, 1.0], WOOD, 0.4 + 0.1 * (i % 2), solid=0.3)
        if dmg < 2:
            pic.limb([(x + lean, -up), (x + lean * 1.35, -up - 3.5)], [0.9, 0.5], tip, solid=0.3, gloss=0.0 if level == 1 else 0.8)
    beam(pic, rng, (-9, -1), (9, -1.4), 1.3, BARK, 0.45, 0.4)
    if level > 1:
        for x in (-6, 0, 6):
            pic.put([x, x], [-2, -1], IRON[3], solid=0.4, gloss=0.7)
    return pic.done()


def brazier(level, dmg):
    rng, hurt = np.random.default_rng((level, 37)), np.random.default_rng((level, dmg, 38))
    pic, metal = Pic(12, 22, 12, 2), (IRON, IRON, GOLDEN)[level - 1]
    if level > 1:
        bricks(pic, rng, -5, -4, 5, 2, w=5, h=3)
    lean = (0, 0, 2)[dmg]
    for p in ((-6, 1), (6, 1), (1, 1)):
        pic.limb([p, (lean + p[0] * 0.2, -9)], 0.8, metal, 0.4, solid=0.1, gloss=0.5)
    pic.mask(pic.poly([(lean - 7, -13), (lean + 7, -13), (lean + 4.4, -8), (lean - 4.4, -8)]),
             shade(metal, 0.5 + 0.03 * pic.grid()[0] * np.ones_like(pic.grid()[1])), n=(0, 0.3), solid=0.3, gloss=0.5)
    pic.limb([(lean - 7.5, -13), (lean + 7.5, -13)], 0.7, metal, 0.85, solid=0.3, gloss=0.7)
    x = np.arange(-6, 7)
    pic.put(lean + x, -14 - (np.abs(x) < 4) * rng.integers(0, 2, 13), ramp("d8602a", "f0964a")[rng.integers(0, 2, 13)], solid=0.0,
            glow=EMBER * rng.uniform(0.5, 1.4, 13)[:, None].astype(np.float32))
    cracks(pic, hurt, 2 * dmg, -13, -3)
    return pic.done()


# ── small things ──
def arrow():
    pic = Pic(14, 3, 3, 3)
    pic.put(np.arange(-12, 0), np.zeros(12), WOOD[4])
    pic.put([0, 1, -1, -1], [0, 0, -1, 1], IRON[4], gloss=0.9)
    pic.put([-12, -11, -13, -12, -11, -13], [-1, -1, -1, 1, 1, 1], RED[3])
    return pic.done()


def ember():
    pic = Pic(3, 3, 3, 3)
    m, d = pic.ball(0.5, 0.5, 2.0)
    pic.mask(m, ramp("ff9a3c")[0], solid=0.0, glow=np.where((np.abs(d).sum(-1) < 0.7)[..., None], LAMP * 2.0, EMBER * 1.6))
    return pic.done()


ICONS = {
    "wood": (["...........", ".ddddddde..", "dcccccceae.", "dcccccceae.", ".ddddddde..", ".bbbbbbbf..", "bcccccfaf..", "bcccccfaf..",
              ".bbbbbbf..."], dict(a="caa57a", b="4a352a", c="795a44", d="614636", e="e0c090", f="d2ae80")),
    "stone": (["...ccc.....", "..cddeec...", ".cddeeeed..", ".bcdddeedc.", "bbccdddddcb", "abbcccddccb", ".aabbbbbba."],
              dict(a="35383f", b="464a50", c="5a5e62", d="707374", e="9c9d95")),
    "ember": (["....a......", "...ab......", "...bba.a...", "..abcbab...", ".abccbba...", ".abcddcba..", ".abcddcba..", "..abccba...",
               "...aaaa...."], dict(a="d8502a", b="f3883f", c="ffc060", d="fff0b8")),
    "heart": ([".bb...bb.", "bccb.bccb", "bcdcbcccb", "bccccccca", ".bccccca.", "..bccca..", "...bca...", "....a...."],
              dict(a="6d1c26", b="92262c", c="c23a3a", d="f08a78"))}


def icons():
    out = {}
    for name, (rows, ink) in ICONS.items():
        pic = Pic(0, 0, max(map(len, rows)), len(rows))
        stamp(pic, 0, 0, rows, {k: ramp(v)[0] for k, v in ink.items()})
        out[name] = [pic.done()]
    return out


def cursor():
    pic = Pic(6, 6, 6, 6)
    for d in (3, 4, 5):
        pic.put([d, -d, 0, 0], [0, 0, d, -d], ramp("ffecbe")[0])
    return pic.done()


def rubble(rng):
    pic = Pic(14, 10, 14, 2)
    for x, r in ((-7, 2.6), (6, 3.2), (-1, 2.2), (2, 1.6)):
        a.facets(rng, pic, x, -r * 0.6, r * 1.2, r, STONE, 0.3, solid=0.2)
    return pic.done()


def hearth(rng):
    """Bigger than a camp's fire: the flames are drawn by the game."""
    pic, coal = Pic(24, 18, 24, 3), ramp("1d1717", "2a2020", "3a2a26", "57352a")
    for x in (-16, -10, -4, 3, 9, 15):
        a.facets(rng, pic, x + rng.uniform(-1, 1), -3, 3.6, 2.8, STONE[:4], 0)
    for p, q in (((-12, -1), (5, -11)), ((12, -1), (-4, -12)), ((-9, -2), (10, -6)), ((0, -1), (2, -13)), ((9, -2), (-9, -7))):
        beam(pic, rng, p, q, 1.8, coal, 0.5, 0.05)
    hot = a.noise(rng, 48, 21, 2, 1.5) > 0.42
    X, Y = pic.grid()
    y, x = np.nonzero(hot & pic.a & (np.abs(X) < 11) & (Y > -7))
    pic.put(x - pic.ox, y - pic.oy, ramp("d8602a", "f0964a")[rng.integers(0, 2, len(x))], solid=0.0,
            glow=EMBER * rng.uniform(0.4, 1.2, len(x))[:, None].astype(np.float32))
    for x in (-19, -13, -6, 1, 7, 13, 19):
        a.facets(rng, pic, x + rng.uniform(-0.7, 0.7), -0.8, rng.uniform(3.0, 4.2), 3.4, STONE[:5], 0.15)
    return pic.done()


# ── the files ──
def files():
    """name → (frames, tags {name: [first, last]}, seconds per frame, loops {tag: bool})"""
    out = {}

    def one(name, *frames):
        out[name] = list(frames), {}, 0.1

    def tagged(name, clips, seconds=0.12):
        frames, tags = [], {}
        for k, f in clips.items():
            tags[k] = [len(frames), len(frames) + len(f) - 1]
            frames += f
        out[name] = frames, tags, seconds

    rng = lambda *k: np.random.default_rng((1, 90) + k)
    tagged("hero", hero(), 0.2)
    one("bow", bow_arm())
    tagged("raider", raider())
    tagged("runner", runner())
    tagged("bat", bat(), 0.08)
    tagged("brute", giant(1.0, lambda h, ang: club(h, ang, 13, 1.7)))
    tagged("warlord", giant(1.45, great_axe, horns=True, cape=RED, skin="7a6a5c", cloth=ramp("1c181e", "2a2228", "3b2f34", "4f3f40")))
    for name, fn in (("wall", wall), ("tower", tower), ("spikes", spikes), ("brazier", brazier)):
        tagged(name, {f"level{lv}": [fn(lv, d) for d in range(3)] for lv in (1, 2, 3)})
    one("tree", a.spruce(rng(1), 104, width=0.20), a.scots_pine(rng(2), 118), a.birch(rng(3), 108))
    one("stump", a.stump(rng(4), 6))
    one("rock", *(a.rock(rng(5, i), 21 + 2 * i, 15 + 2 * i, 0.25, 1) for i in range(3)))
    one("rubble", rubble(rng(6)))
    one("hearth", hearth(rng(7)))
    one("arrow", arrow())
    one("ember", ember())
    tagged("icon", icons())
    one("cursor", cursor())

    group = {}
    for k, v in (a.trees(1) | a.undergrowth(1) | a.ground(1) | a.camp(1) | a.ruins(1)).items():
        group.setdefault(k.split("/")[0], []).append(v)
    for folder, names in (("forest", "near spruce pine birch far canopy"), ("brush", "bush fern reed grass heather toadstool rock stump log"),
                          ("camp", "tent seat lantern_pole jetty boat stores"), ("ruins", "arch pillar menhir")):
        for n in names.split():
            one(f"{folder}/{n}", *group[n])
    one("ground", *group["ground"])
    folks = a.folks(1)
    for who, clips in (("stag", "idle graze run"), ("doe", "idle graze run"), ("crow", "fly"), ("heron", "idle fish")):
        frames, tags, secs = [], {}, []
        for c in clips.split():
            s = a.CLIPS[f"{who}/{c}"][0]
            tags[c] = [len(frames), len(frames) + len(s) - 1]
            frames += [folks[f"{who}/{c}/{i}"] for i in range(len(s))]
            secs += s
        out[f"animals/{who}"] = frames, tags, secs
    return out


def save(path, frames, tags, seconds):
    """All frames on one canvas, standing on one pivot; what glows and what shines go on layers of those names."""
    pad = 2
    left, up = (math.ceil(max(f[1][k] for f in frames)) + pad for k in (0, 1))
    w = left + math.ceil(max(f[0].shape[1] - f[1][0] for f in frames)) + pad
    h = up + math.ceil(max(f[0].shape[0] - f[1][1] for f in frames)) + pad
    layers, cels, note = ["drawing"], [], {}
    top = max((f[2].get("glow_strength", 0.0) for f in frames if "glow" in f[2]), default=0.0)
    glows, shines = top > 0, any("gloss" in f[2] for f in frames)
    if glows:
        layers.append({"name": "glow", "visible": False})
        note["glow_strength"] = round(top, 3)
    if shines:
        layers.append({"name": "gloss", "visible": False})
    solid = []
    for i, (rgba, (ox, oy), more) in enumerate(frames):
        at = dict(frame=i, x=left - math.floor(ox), y=up - math.floor(oy))
        cels.append(at | dict(layer=0, pixels=rgba))
        solid.append(float(np.mean(more["solid"][rgba[..., 3] > 0])) if "solid" in more else 0.0)
        if "glow" in more:
            g = more["glow"].copy()
            g[..., :3] = np.round(to_srgb(to_linear(g[..., :3] / 255) * more["glow_strength"] / top) * 255)
            cels.append(at | dict(layer=1, pixels=g))
        if "gloss" in more:
            v = np.round(np.clip(more["gloss"], 0, 1) * 255).astype(np.uint8)
            cels.append(at | dict(layer=len(layers) - 1, pixels=np.dstack([v, v, v, np.where(v > 0, 255, 0).astype(np.uint8)])))
    solid = round(float(np.mean(solid)), 2)
    if abs(solid - SOLID) > 0.03:
        note["solid"] = solid
    path.parent.mkdir(parents=True, exist_ok=True)
    ms = [round(1000 * s) for s in np.broadcast_to(seconds, len(frames)).tolist()]
    aseprite.write(path, (w, h), layers, cels, ms, [dict(name=k, first=v[0], last=v[1]) for k, v in tags.items()],
                   [dict(name="pivot", keys=[(0, 0, 0, w, h, (left, up))])])
    if note:
        path.with_suffix(".json").write_text(json.dumps(note) + "\n", encoding="utf8", newline="\n")


def main(args):
    if "--sheet" in args:
        i = args.index("--sheet")
        shown = {f"{k}/{j}": f for k, (frames, *_) in files().items() if not args[:i] or k in args[:i] for j, f in enumerate(frames)}
        return a.save_png(args[i + 1], a.contact_sheet(shown, width=640, zoom=3))
    ART.mkdir(parents=True, exist_ok=True)
    if not (ART / "defaults.json").exists():
        (ART / "defaults.json").write_text(json.dumps({"normal": "auto", "solid": SOLID}) + "\n", encoding="utf8", newline="\n")
    for name, (frames, tags, seconds) in files().items():
        path = ART / f"{name}.aseprite"
        if args and name not in args:
            continue
        if path.exists():
            print("kept   ", name)
            continue
        save(path, frames, tags, seconds)
        print("written", name, len(frames))


if __name__ == "__main__":
    main(sys.argv[1:])
