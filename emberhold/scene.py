"""Everything around the game: the hours of the day, the forest, the river, the weather, what lives there.

Nothing here matters to the rules (sim.py), and nothing here draws from its random numbers. What the player and the
enemies do is drawn by game.py, between back() and front()."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
from kor.actors import Actors
from kor.backdrop import Fires, Land, Ridge, Sky, mix
from kor.finish import DAY, DUSK, NIGHT, STORM, Water
from kor.gbuffer import to_linear
from kor.particles import Particles

from .sim import DAY as DAY_LONG
from .sim import EDGE

W, H = 480, 270
GROUND, SHORE = 190, 204                                      # canvas rows: where people walk, where the river begins
LEFT, RIGHT = -EDGE - 340, EDGE - 160                         # how far the camera's left edge gets
CAMP = 150                                                    # no forest this close to the hearth


def hx(s, k=1.0):
    return tuple(float(v) * k for v in to_linear([int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)]))


# ── the day ──
SKY_DAWN = Sky(hx("4d6076"), hx("a58d90"), hx("f0c08a"), 176, (0.42, 0.34, 0.30), 0.0, (352.0, 158.0, 11.0), hx("ffe2b0", 1.6), 0.5, 0.35,
               hx("caa6a0"))
SKY_DAY = Sky(hx("6f9fb6"), hx("a9c6c8"), hx("e2dfc8"), 176, (0.66, 0.66, 0.58), 0.0, (352.0, 40.0, 9.0), hx("fff4d8", 1.5), 0.25, 0.42,
              hx("e8e8e0"))
SKY_DUSK = Sky(hx("454066"), hx("a85a68"), hx("f3a25c"), 172, (0.36, 0.23, 0.21), 0.10, (128.0, 150.0, 11.0), hx("ffd08a", 1.8), 0.75,
               0.40, hx("c47a72"))
SKY_NIGHT = Sky(hx("0a1426"), hx("152744"), hx("284a66"), 176, (0.055, 0.085, 0.140), 1.0, (300.0, 40.0, 13.0), hx("dfe8ee", 0.95), 0.12,
                0.22, hx("1d2c44"))
SKY_STORM = Sky(hx("39444c"), hx("56636a"), hx("7b8685"), 176, (0.24, 0.27, 0.29), 0.0, (300.0, 40.0, 0.0), clouds=1.0,
                cloud_color=hx("5a666c"))
DAWN = replace(mix(DAY, DUSK, 0.45), mist=2.1, mist_low=0.55, mist_rise=52.0, mist_color=(0.92, 0.78, 0.68), sun=(0.75, 0.44, 0.24),
               sun_from=(0.80, -0.60))
DAY = replace(DAY, sun=(0.55, 0.50, 0.38), sun_from=(0.50, -0.86))
DUSK = replace(DUSK, sun=(0.85, 0.38, 0.16), sun_from=(-0.82, -0.57))
# lighter than a real night: who comes out of the forest must be seen
NIGHT = replace(NIGHT, ambient=(0.040, 0.062, 0.100), sun=(0.085, 0.130, 0.200), sun_from=(0.55, -0.83), mist=1.5)
HOURS = [(0.0, NIGHT, SKY_NIGHT), (4.8, NIGHT, SKY_NIGHT), (6.6, DAWN, SKY_DAWN), (9.0, DAY, SKY_DAY), (16.0, DAY, SKY_DAY),
         (18.6, DUSK, SKY_DUSK), (19.3, DUSK, SKY_DUSK), (21.2, NIGHT, SKY_NIGHT), (24.0, NIGHT, SKY_NIGHT)]
WATER = Water(SHORE)


def mood(hour):
    """The look and the sky at an hour of the day."""
    hour %= 24
    for (h0, l0, s0), (h1, l1, s1) in zip(HOURS, HOURS[1:]):
        if h0 <= hour <= h1:
            k = (hour - h0) / (h1 - h0)
            k = k * k * (3 - 2 * k)
            sky = mix(s0, s1, k)
            if s0.disc != s1.disc:                            # sun and moon don't slide into each other: one sinks, one rises
                a, up = (s0, 1 - 2 * k) if k < 0.5 else (s1, 2 * k - 1)
                sky = replace(sky, disc=(a.disc[0], a.disc[1] + 70 * (1 - up), a.disc[2]), halo=a.halo * up,
                              disc_color=tuple(c * min(1, 1.6 * up) for c in a.disc_color))
            return mix(l0, l1, k), sky


def hour_of(sim):
    """What the clock says for the state of a game: a day from sunrise to dusk; a night that slowly nears its end."""
    if sim.phase == "day":
        late = DAY_LONG - 13
        return 6.8 + 9.4 * sim.t / late if sim.t < late else 16.2 + 3.1 * min(1.0, (sim.t - late) / 13)
    return 19.3 + 2.2 * min(1.0, sim.t / 9) + 6 * (1 - math.exp(-sim.t / 60))


def hills(rng, n, amp, waves):
    """A line of n heights that joins up with itself."""
    x = np.arange(n) / n * 2 * np.pi
    y = sum(rng.uniform(0.4, 1) / k * np.sin(k * x + rng.uniform(0, 6.3)) for k in waves)
    return amp * (y - y.min()) / np.ptp(y)


class Scene:
    def __init__(self, stage, sheet, clips, seed=3):
        self.stage, self.sheet, self.clips = stage, sheet, clips
        self.t, self.hour, self.storm = 0.0, 20.4, 0.0
        self.rng = rng = np.random.default_rng(seed)
        self.hills = Land([
            Ridge(20 + hills(rng, 1024, 70, (2, 3, 7, 13)), 150, hx("7d93a0"), 0.03, 0.95, grain=0.04),
            Ridge(14 + hills(rng, 1024, 46, (3, 5, 9, 17)) + rng.uniform(0, 3, 1024), 174, hx("66808a"), 0.07, 0.86, grain=0.03),
            Ridge(8 + hills(rng, 1024, 30, (4, 7, 11)) + rng.uniform(0, 7, 1024), 174, hx("56706f"), 0.11, 0.78, grain=0.05)])
        self.rise = Land([Ridge(hills(rng, 1300, 12, (4, 7, 12)), 177, hx("3f5145"), 0.42, 0.42, edge=2, edge_color=hx("4b6044"))])
        self.ground = Land([Ridge([0.0], GROUND + 2, hx("41372e"), 1.0, 0.0, solid=1.0, grain=0.2)])
        self._forest(rng)
        self._banks(rng)
        self._life(rng)
        self.leaves, self.flies = Particles(200, seed=seed), Particles(120, glow=True, seed=seed + 1, power=1.6)
        self.fires = Fires(48)
        self._mood()

    # ── what stands there ──
    def kinds(self, name, picks=None):
        """The variants of a picture: the frames of its file."""
        frames = self.clips[name].frames
        return [frames[i % len(frames)] for i in picks] if picks else list(frames)

    def actors(self, capacity):
        return Actors(self.sheet, capacity, clips=self.clips)

    def _row(self, rng, names, step, y, parallax, clear=0, cap=400, **look):
        """Trees at one depth along all of the world, unevenly spaced."""
        a, x, middle = self.actors(cap), LEFT * parallax - 160, W / 2 * (1 - parallax)
        while x < RIGHT * parallax + W + 160:
            if abs(x - middle) > clear:
                a.add(str(rng.choice(names)), x, y + rng.uniform(-1, 3), flip=bool(rng.random() < 0.5), z=float(rng.random()), **look)
            x += step * rng.uniform(0.35, 1.7)
        return a, parallax

    def _forest(self, rng):
        far, spruce, pine, birch = (self.kinds(f"forest/{n}") for n in ("far", "spruce", "pine", "birch"))
        self.rows = [self._row(rng, far, 15, 173, 0.16, far=0.72, sway=1.5),
                     self._row(rng, far + spruce[2:], 21, 177, 0.28, far=0.52, sway=2)]
        self.mid = [self._row(rng, spruce * 2 + pine * 2 + birch, 40, 185, 0.55, clear=40, far=0.27, sway=3),
                    self._row(rng, self.kinds("forest/near"), 150, 188, 0.8, clear=130, far=0.17, sway=2)]
        f = self.near_eye = self.actors(256)                  # before the water: reeds and leaves close to the eye
        lo, hi = LEFT * 1.5 - 100, RIGHT * 1.5 + W + 100
        for x in rng.uniform(lo, hi, int((hi - lo) / 75)):
            f.add(self.kinds("brush/reed")[rng.integers(3)], x, H + rng.integers(4, 14), far=-1.0, sway=5, tint=(0.5, 0.55, 0.6))
        for x in np.arange(lo, hi, 260):
            if rng.random() < 0.6 and abs(x + W * 0.25) > 330:
                f.add(str(rng.choice(self.kinds("forest/canopy"))), x + rng.uniform(-60, 60), -rng.integers(8, 24), far=-1.0, sway=4,
                      tint=(0.5, 0.55, 0.6))

    def _banks(self, rng):
        """The strip people walk on: what grows behind them (behind) and before their feet (before)."""
        a, b = self.behind, self.before = self.actors(700), self.actors(900)
        lo, hi, y = LEFT - 60, RIGHT + W + 60, GROUND
        for i, x in enumerate(range(lo, hi, 128)):
            a.add(self.kinds("ground")[i % 4], x, y - 1, z=-1)
        small = self.kinds("brush/bush") + self.kinds("brush/fern") * 2 + self.kinds("brush/heather") + self.kinds("brush/toadstool")
        for x in np.arange(lo, hi, 15) + rng.uniform(-7, 7, len(np.arange(lo, hi, 15))):
            if abs(x) > CAMP or rng.random() < 0.2:           # (no loose rocks or stumps: those would look like something to mine)
                a.add(str(rng.choice(small)), x, y + rng.integers(0, 3), z=rng.random(), sway=1)
        grass, reed = self.kinds("brush/grass"), self.kinds("brush/reed")
        for x in rng.uniform(lo, hi, 480):                    # low, and below the feet: nobody may hide in it
            b.add(grass[rng.integers(len(grass))], x, y + rng.integers(5, 9), z=rng.random(), sway=1.5)
        self.reeds = [(b.add(reed[rng.integers(len(reed))], x, SHORE + rng.integers(5, 9), z=2 + rng.random(), sway=3), x)
                      for x in rng.uniform(lo, hi, 60) if abs(x - 40) > 90]
        a.add("camp/tent", -92, y + 1, z=1.2)
        a.add("camp/stores/0", -136, y + 1, z=1.3)
        a.add("camp/stores/2", 84, y + 1, z=1.2)
        a.add("camp/lantern_pole", 58, y + 1, z=1.2)
        a.add("camp/seat/0", -30, y + 2, z=1.4)
        a.add("camp/seat/1", 31, y + 2, z=1.4)
        for x, name in ((-560, "ruins/arch"), (640, "ruins/menhir/0"), (676, "ruins/menhir/1"), (612, "ruins/menhir/2"), (-900, "ruins/pillar"),
                        (330, "ruins/pillar")):
            a.add(name, x, y + 1, z=0.5, far=0.08)
        b.add("camp/jetty", 64, SHORE - 5, z=3, far=-0.01)
        self.boat = b.add("camp/boat", 128, SHORE + 3, z=3.1, far=-0.01)
        b.add("animals/heron/idle", -214, SHORE + 1, z=3, flip=True)

    def clear(self, places):
        """No reeds before these places: what can be gathered there must be seen."""
        for h, x in self.reeds:
            self.before.set(h, alpha=0.0 if any(abs(x - p) < 24 for p in places) else 1.0)

    # ── what lives there ──
    def _life(self, rng):
        self.herd = self.actors(8)
        self.deer = [dict(h=self.herd.add(f"animals/{k}/graze", x, GROUND + 1, start=-2.1 * i), kind=k, x=float(x), home=float(x),
                          state="graze", until=3.0 + 2 * i, face=1) for i, (k, x) in
                     enumerate((("stag", 415), ("doe", 455), ("doe", -380), ("stag", -760), ("doe", -720), ("doe", 860)))]
        self.birds = self.actors(16)
        for i in range(14):                                   # they fly by themselves: position and frame are the GPU's work
            self.birds.add("animals/crow/fly", -900, 62 + 7 * (i % 2 * 2 - 1) * (i // 2) * .5 + rng.uniform(-3, 3), start=-rng.uniform(0, 1),
                           far=0.55)
        self.flock = 60.0

    def _deer(self, dt, scares, cam):
        """They run from people, and leave when it gets dark."""
        dark = self.hour > 18.9 or self.hour < 6
        for d in self.deer:
            x, old = d["x"], d["state"]
            if old == "gone":
                if not dark and abs(d["home"] - cam - W / 2) > 330:
                    d["x"], d["state"], d["until"] = d["home"], "graze", 5.0
                    self.herd.set(d["h"], x=d["x"], alpha=1.0, clip=f"animals/{d['kind']}/graze", start=self.t)
                continue
            d["until"] -= dt
            near = next((s for s in scares if abs(s - x) < 95), None)
            if old != "run" and (dark or near is not None):
                d["state"], d["until"] = "run", 1.6
                d["face"] = (1 if x > near else -1) if near is not None else (1 if x > 0 else -1)
            elif d["until"] < 0 and not dark:
                d["state"], d["until"] = ("idle", 2.2) if old != "idle" else ("graze", 5.0 + abs(d["home"]) % 3)
            if d["state"] == "run":
                d["x"] += d["face"] * 118 * dt
                if abs(d["x"]) > EDGE + 60 or abs(d["x"]) < CAMP:       # the world ends; the camp is no place for them
                    d["face"] = 1 if abs(d["x"]) < CAMP and d["x"] > 0 or d["x"] < -EDGE else -1
                    if dark and abs(d["x"]) > CAMP:
                        d["state"] = "gone"
                        self.herd.set(d["h"], alpha=0.0)
                        continue
            if d["state"] != old or d["state"] == "run":
                more = dict(clip=f"animals/{d['kind']}/{d['state']}", start=self.t) if d["state"] != old else {}
                self.herd.set(d["h"], x=d["x"], flip=d["face"] < 0, **more)

    # ── time ──
    def cut(self, hour):
        """Another world, or the same at another time, at once."""
        self.hour, self.storm = hour, 0.0
        self._mood()
        self.stage.cut()

    def update(self, dt, hour, storm=0.0, cam=0.0, scares=()):
        """hour: what the clock should say; it hurries there. storm: 0 … 1, likewise. scares: where people are."""
        self.t += dt
        self.hour = (self.hour + ((hour - self.hour + 6) % 24 - 6) * (1 - math.exp(-1.6 * dt))) % 24
        self.storm += min(max(storm - self.storm, -dt / 6), dt / 6)
        wind = self.stage.wind
        wind.steady, wind.gust = 0.13 + 0.42 * self.storm, 0.35 + 0.55 * self.storm
        wind.update(dt)
        self._mood()
        self._deer(dt, scares, cam)
        self.before.set(self.boat, y=SHORE + 3 + round(0.7 * math.sin(self.t * 1.1)))
        self._air(dt, cam)

    def _mood(self):
        s = self.stage
        s.look, self.sky = mood(self.hour)
        s.water = WATER
        if self.storm > 0:
            bright = min(1.0, sum(self.sky.light) / 1.6)      # a storm at night is dark, too
            wild = replace(STORM, saturation=0.84, ambient=tuple(a + (b - a) * bright for a, b in zip(s.look.ambient, STORM.ambient)))
            s.look, clear = mix(s.look, wild, self.storm * 0.85), max(0.0, 1 - 2.8 * self.storm)
            self.sky = replace(mix(self.sky, SKY_STORM, self.storm * 0.8 * bright),
                               clouds=self.sky.clouds + (1.0 - self.sky.clouds) * self.storm,
                               disc=(*self.sky.disc[:2], self.sky.disc[2] if clear else 0.0),
                               disc_color=tuple(c * clear for c in self.sky.disc_color), halo=self.sky.halo * clear)
            s.water = replace(WATER, ripple=1.0 + 0.8 * self.storm)

    def _air(self, dt, cam):
        """Leaves by day, fireflies by night, crows now and then."""
        r, p, wind = self.rng, self.leaves, self.stage.wind
        if r.random() < dt * (2.2 + 9 * self.storm):
            p.emit(1, cam + r.uniform(-80, W), r.uniform(10, 120), speed=(2, 12), life=(6, 11), drag=0.9, gravity=16,
                   color=((.80, .55, .16), (.70, .38, .14), (.45, .47, .18))[r.integers(3)], floor=GROUND + r.uniform(0, 5))
        fall = (p.life > 0) & (p.pos[:, 1] < p.floor)
        if fall.any():
            at = p.pos[fall]
            p.vel[fall, 0] += (70 * wind.at(at[:, 0]) + 14 * np.sin(self.t * 2.6 + at[:, 1] * 0.13)) * dt
        p.update(dt)
        dark = self.hour > 20.3 or self.hour < 4.5
        if dark and self.storm < 0.3 and r.random() < dt * 7:
            self.flies.emit(1, cam + r.uniform(0, W), GROUND - 3 - r.random() ** 2 * 60, speed=(2, 9), life=(1.2, 3.6),
                            color=(.62, .85, .22), jitter=.25)
        self.flies.vel += r.normal(0, 14, self.flies.vel.shape) * dt
        self.flies.update(dt)
        self.flock += dt
        if self.flock > 70 and 7 < self.hour < 18:
            self.flock = 0.0
            i = np.arange(14)
            self.birds.set(i, x=cam * 0.1 - 60 - 7.0 * i, vx=17.0, since=self.t)

    # ── a frame ──
    def back(self, cam, cy, t):
        """All that lies behind the people."""
        s = self.stage
        s.begin((cam, cy), t)
        s.sky(self.sky)
        s.land(self.hills)
        if self.flock < 45:                                   # (a layer costs the same whether anyone is in sight or not)
            s.actors(self.birds, 0.1)
        for row, parallax in self.rows:
            s.actors(row, parallax)
        s.land(self.rise)
        for row, parallax in self.mid:
            s.actors(row, parallax)
        s.land(self.ground)
        s.actors(self.behind)
        if any(d["state"] != "gone" and -40 < d["x"] - cam < W + 40 for d in self.deer):
            s.actors(self.herd)

    def front(self):
        """What is nearer than the people, and the weather."""
        s = self.stage
        s.particles(self.leaves)
        s.particles(self.flies)
        s.actors(self.before)
        s.actors(self.near_eye, 1.5)
        s.rain(self.storm)

    def reloaded(self):
        """A picture was saved while the game runs."""
        for a in (self.behind, self.before, self.near_eye, self.herd, self.birds, *(r for r, _ in self.rows + self.mid)):
            a.set_clips(self.clips)
