"""Aiming the bow with a stick: a direction becomes a point in the world, helped a little towards an enemy."""

from __future__ import annotations

import math

from .sim import KINDS, REACH, Sim

BOW = 11                          # height of the bow above the feet
NEAR, FAR = 60, 180               # where a light and a full push aim; an arrow can reach any point this close
HELP, SIGHT = 0.2, 250            # radians off the line, and pixels away, up to which an enemy draws the aim


def aim_at(s: Sim, stick):
    """The point (x, height) to shoot at. stick: (x, y), y down. At rest it aims where the player looks."""
    p = s.player
    x0, y0 = p.x, p.y + BOW
    push = min(1.0, math.hypot(*stick))
    dx, dy = (stick[0] / push, -stick[1] / push) if push else (float(p.face), 0.0)
    best, point = 9.0, None
    for e in s.enemies:
        tall = KINDS[e.kind].height
        ex, ey = e.x - x0, e.y + tall / 2 - y0
        far, along, off = math.hypot(ex, ey), ex * dx + ey * dy, abs(ex * dy - ey * dx)
        room = max(HELP * far, tall / 2 + 2)
        if along > 0 and far < SIGHT and off < room:
            score = off / room + 2 * far / SIGHT              # of two in line the nearer one, unless the stick is on the other
            if score < best:
                best, point = score, (e.x, e.y + tall / 2)
    if point is not None:
        return point
    reach = NEAR + (FAR - NEAR) * (push or 0.7)
    if dy < 0:
        reach = min(reach, (y0 - 2) / -dy)                    # downwards: where the line meets the ground
    return x0 + dx * reach, y0 + dy * reach


def shift(offset, stick_x, dt):
    """The building in hand, relative to the player: the stick pushes it along, never out of reach."""
    room = REACH - 9                                          # it snaps to a grid of 16, half a step either way
    return max(-room, min(room, offset + 200 * stick_x * dt))
