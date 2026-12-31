"""Sky, mountains and ground: one kernel per frame, coloured by the time of day."""

from __future__ import annotations

import numpy as np
import warp as wp
from kor.canvas import bayer4
from kor.gpu import hash01
from kor.launch import launch
from kor.util import F32, fbm1d

SPAN = 2048                                                   # the ridges repeat after this many pixels


@wp.kernel
def k_backdrop(color: wp.array2d(dtype=wp.vec3), mask: wp.array2d(dtype=float), ridge: wp.array2d(dtype=float),
               cols: wp.array(dtype=wp.vec3), cam: float, ground: int, H: int, dark: float, t: float, sun: wp.vec4):
    i, j = wp.tid()
    y = float(i)
    x = float(j)
    if i >= ground:                                           # soil, with grass on top; fixed to the world
        wx = j + int(cam)
        d = i - ground
        n = hash01(wx >> 1, i >> 1, 3)
        c = cols[6] * (0.86 + 0.28 * n) * (1.0 - 0.45 * float(d) / float(H - ground))
        if d < 3 + int(3.0 * hash01(wx, 0, 5)):
            c = cols[5] * (0.8 + 0.4 * hash01(wx, d, 6))
        elif hash01(wx // 5, i // 3, 9) > 0.965:
            c = c * 1.35
        color[i, j] = c
        mask[i, j] = 1.0
        return
    # the sky in dithered bands
    g = wp.clamp(y / float(ground), 0.0, 1.0)
    g = wp.floor(g * 14.0 + bayer4(i, j)) / 14.0
    c = cols[0] + (cols[1] - cols[0]) * wp.pow(g, 1.4)
    if dark > 0.3 and hash01(j, i, 1) > 0.9965:
        tw = 0.65 + 0.35 * wp.sin(t * (1.0 + 2.0 * hash01(j, i, 2)) + 6.0 * hash01(i, j, 4))
        c = c + wp.vec3(0.8, 0.85, 1.0) * ((dark - 0.3) * tw * (1.0 - g) * 1.2)
    dx = x - sun[0]
    dy = y - sun[1]
    r = wp.sqrt(dx * dx + dy * dy)
    if r < sun[2]:
        c = cols[7]
        if sun[3] > 0.5 and hash01(int(dx + 40.0) // 4, int(dy + 40.0) // 4, 8) > 0.72:
            c = c * 0.86                                      # the moon's seas
    else:
        gl = wp.floor(wp.exp(-(r - sun[2]) / 26.0) * 5.0 + bayer4(i, j)) / 5.0
        c = c + cols[7] * (gl * 0.22)
    for k in range(3):
        p = 0.06 + 0.12 * float(k)
        wx = (j + int(cam * p) + 100000 * ridge.shape[1]) % ridge.shape[1]
        top = float(ground) - ridge[k, wx]
        if y >= top:
            c = cols[2 + k]
            if y < top + 2.0:
                c = c * 1.18
            haze = wp.clamp((y - top) / 90.0, 0.0, 1.0)
            c = c + (cols[1] - c) * (0.28 * wp.floor(haze * 5.0 + bayer4(i, j)) / 5.0)
    color[i, j] = c
    mask[i, j] = 0.0


def ridges():
    rng = np.random.default_rng(12)
    x = np.arange(SPAN) / SPAN

    def loop(cells, octaves, rough):                          # noise that ends where it began
        n = fbm1d(np.concatenate([x, x + 1]) * cells, rng, octaves, rough)
        a, b, w = n[:SPAN], n[SPAN:], x
        return a * w + b * (1 - w)

    far = 104 + 46 * loop(9, 6, 0.5)
    mid = 66 + 34 * loop(15, 6, 0.55)
    near = 34 + 12 * loop(20, 3, 0.5)
    pines, at = np.zeros(SPAN), 0
    while at < SPAN:                                          # a treeline: overlapping triangles
        h, w = rng.uniform(10, 27), rng.uniform(4, 7)
        d = np.abs((np.arange(SPAN) - at + SPAN // 2) % SPAN - SPAN // 2)
        pines = np.maximum(pines, h * np.clip(1 - np.floor(d) / w, 0, 1))
        at += rng.uniform(3, 11)
    return np.stack([far, mid, near + pines]).astype(F32)


#            sky top          sky low          far ridge        mid ridge        treeline         grass            soil             sun / moon
DAY = np.array([(96, 156, 206), (206, 222, 214), (142, 172, 190), (100, 138, 148), (54, 88, 88), (112, 142, 74), (108, 82, 62),
                (255, 244, 206)], F32) / 255
DUSK = np.array([(74, 66, 122), (246, 150, 96), (146, 98, 122), (98, 68, 98), (50, 44, 70), (112, 142, 74), (108, 82, 62),
                 (255, 196, 120)], F32) / 255
NIGHT = np.array([(12, 14, 36), (44, 52, 92), (36, 42, 78), (25, 30, 58), (15, 19, 38), (112, 142, 74), (108, 82, 62),
                  (226, 232, 246)], F32) / 255


def mix3(d, day, dusk, night):
    """day → dusk → night as darkness goes 0 → 0.5 → 1."""
    return day + (dusk - day) * (2 * d) if d < 0.5 else dusk + (night - dusk) * (2 * d - 1)


class Backdrop:
    def __init__(self, dev):
        self.ridge = wp.array(ridges(), dtype=float, device=dev)
        self.cols = wp.array(NIGHT, dtype=wp.vec3, device=dev)
        self.shown = None

    def draw(self, cv, cam, ground, dark, t, progress):
        """progress: 0..1 through the day or night, moves the sun or moon across the sky."""
        key = round(dark, 3)
        if key != self.shown:
            self.shown = key
            self.cols.assign(mix3(dark, DAY, DUSK, NIGHT).astype(F32))
        moon = dark > 0.7
        x = cv.W * (0.1 + 0.8 * progress)
        y = 34 + 130 * (abs(progress - 0.5) * 2) ** 2.2
        launch(self, k_backdrop, dim=(cv.H, cv.W), device=cv.dev,
               inputs=[cv.color, cv.mask, self.ridge, self.cols, float(cam), int(ground), cv.H, float(dark), float(t),
                       wp.vec4(float(int(x)), float(int(y)), 10.0 if moon else 13.0, float(moon))])
