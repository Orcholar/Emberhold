"""A simple player, for balancing and tests: gathers and builds by day, shoots by night."""

from __future__ import annotations

import random

from .sim import DAY, KINDS, Cmd, PLANS, Sim, upgrade_cost, MAX_LEVEL

SLOTS = [("wall", 104), ("tower", 72), ("spikes", 120), ("wall", 136), ("tower", 56), ("brazier", 88), ("spikes", 152),
         ("tower", 168), ("wall", 184)]


class Bot:
    def __init__(self, skill=1.0, seed=0):
        self.skill = skill                                    # chance per tick to act when it could
        self.rng = random.Random(seed)                        # not the world's: the same seed keeps the same waves

    def __call__(self, s: Sim) -> Cmd:
        p, c = s.player, Cmd()
        if p.dead > 0:
            return c
        if s.phase == "night":
            return self.fight(s, c)
        if s.t > DAY - 9:
            return self.walk(s, c, 0)
        for b in s.buildings:
            if b.hp < b.max_hp * 0.8 and s.wood > 3:
                if abs(b.x - p.x) < 10:
                    c.use = True
                    return c
                return self.walk(s, c, b.x)
        for b in s.buildings:
            st, em = upgrade_cost(b)
            if b.plan in ("tower", "wall") and b.level < MAX_LEVEL and s.stone >= st + 8 and s.ember >= em:
                if abs(b.x - p.x) < 10:
                    c.upgrade = True
                    return c
                return self.walk(s, c, b.x)
        sides = s.sides if len(s.sides) == 1 else (-1, 1)
        for plan, x in SLOTS:
            for side in sides:
                at = s.snap(side * x)
                if any(abs(b.x - at) < 16 for b in s.buildings):
                    continue
                block = next((n for n in s.nodes if n.left and abs(n.x - at) < 14), None)
                if block:                                     # nothing can be built before it is cleared
                    return self.harvest(s, c, block)
                pl = PLANS[plan]
                if s.wood >= pl.wood and s.stone >= pl.stone:
                    if abs(at - p.x) < 100:
                        c.build, c.aim = plan, (at, 5)
                        return c
                    return self.walk(s, c, at)
                want = "rock" if s.stone < pl.stone else "tree"
                return self.gather(s, c, want)
        return self.gather(s, c, "rock")

    def walk(self, s, c, x):
        d = x - s.player.x
        c.move = 0 if abs(d) < 4 else 1 if d > 0 else -1
        return c

    def gather(self, s, c, kind):
        nodes = [n for n in s.nodes if n.left and n.kind == kind] or [n for n in s.nodes if n.left]
        if not nodes:
            return c
        return self.harvest(s, c, min(nodes, key=lambda n: abs(n.x - s.player.x) + abs(n.x) * 0.3))

    def harvest(self, s, c, n):
        if abs(n.x - s.player.x) < 8:
            c.use = True
            return c
        return self.walk(s, c, n.x)

    def fight(self, s, c):
        p = s.player
        foes = [e for e in s.enemies if abs(e.x - p.x) < 260]
        if foes:
            e = min(foes, key=lambda e: abs(e.x))
            k = KINDS[e.kind]
            c.aim = (e.x, e.y + k.height / 2)
            c.shoot = self.rng.random() < self.skill * 0.2
            if abs(e.x - p.x) < 34:                           # keep out of reach
                c.move = -1 if e.x > p.x else 1
                return c
        elif s.enemies:
            e = min(s.enemies, key=lambda e: abs(e.x))
            return self.walk(s, c, 60 if e.x > 0 else -60)
        near = [m for m in s.embers if abs(m.x) < 260]
        if near and not foes:
            return self.walk(s, c, near[0].x)
        return c


def play(seed=0, nights=10, skill=1.0, limit=3600.0, dt=1 / 60):
    """Runs a whole game; returns the Sim and a line per night."""
    s, bot, log, seen = Sim(seed), Bot(skill, seed), [], 0
    t = 0.0
    while s.phase != "lost" and t < limit and not (s.phase == "day" and s.night >= nights):
        s.step(bot(s), dt)
        t += dt
        if s.phase == "day" and s.night > seen:
            seen = s.night
            log.append((s.night, round(s.hearth.hp), len(s.buildings), s.wood, s.stone, s.ember, round(t)))
        s.events.clear()
    return s, log
