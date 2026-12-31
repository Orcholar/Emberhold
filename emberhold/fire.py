"""Flames for the hearth and the braziers."""

from __future__ import annotations

import math

import numpy as np
import warp as wp
from kor.fx import k_flame
from kor.launch import launch
from kor.util import F32

COLOURS = np.array([(120, 28, 30), (214, 66, 30), (250, 134, 40), (255, 204, 88), (255, 246, 206)], F32) / 255


class Flames:
    def __init__(self, dev):
        self.dev = dev
        self.fx = wp.array(np.linspace(0.2, 1, 5, dtype=F32), dtype=float, device=dev)
        self.fc = wp.array(COLOURS, dtype=wp.vec3, device=dev)

    def draw(self, cv, x, base, w, h, t, seed=0):
        """A flame w wide and h high standing on canvas position (x, base)."""
        # floor, not kor's ceil: in a row past 1.25 h the kernel's formula turns over and draws a white dash
        launch(self, k_flame, dim=(math.floor(1.25 * h), math.ceil(1.5 * w)), device=self.dev,
               inputs=[cv.color, float(x), float(base), float(w), float(h), float(t), int(seed), cv.H, cv.W, self.fx,
                       self.fc, 5])
