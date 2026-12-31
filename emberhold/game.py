"""The game on screen: input → sim commands, sim events → sound and particles, and the drawing."""

from __future__ import annotations

import math
import random

import numpy as np
from kor.app import Game
from kor.font import add_font, text
from kor.particles import Particles
from kor.sound import SR, RemoteComposer
from kor.sprites import Sheet, SpriteBatch

from . import art, sounds
from .backdrop import Backdrop, mix3
from .fire import Flames
from .sim import DAY, KINDS, MAX_LEVEL, ORDER, PLANS, Cmd, Sim, upgrade_cost

GROUND = 222
WHITE, DIM, GOLD, RED = (0.96, 0.94, 0.88), (0.8, 0.79, 0.84), (1.0, 0.78, 0.38), (0.95, 0.4, 0.36)
AMBIENT = [np.array(c) for c in ((1.0, 1.0, 1.0), (0.86, 0.62, 0.58), (0.4, 0.44, 0.68))]
KEYS = {"left": ("a", "left"), "right": ("d", "right"), "jump": ("space", "w", "up"), "fire": ("mouse_left",),
        "cancel": ("mouse_right",), "use": ("e",), "upgrade": ("r",), "night": ("n",), "pause": ("escape", "p"),
        "ok": ("enter",), "mute": ("m",), "quit": ("q",)}


def lerp(a, b, k):
    return a + (b - a) * k


class Emberhold(Game):
    def __init__(self, seed=None, music=True, state="title"):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.music, self.state = music, state

    def load(self, app):
        for k, v in KEYS.items():
            app.input.bind(k, *v)
        for i in range(len(ORDER)):
            app.input.bind(f"slot{i}", str(i + 1))
        dev = app.canvas.dev
        self.sheet = Sheet()
        art.fill(self.sheet)
        add_font(self.sheet)
        self.sheet.build(dev)
        self.world = SpriteBatch(self.sheet)
        self.glow = SpriteBatch(self.sheet, capacity=512, lit=0.0)
        self.hud = SpriteBatch(self.sheet, lit=0.0)
        self.dust = Particles(2048)
        self.sparks = Particles(1024, glow=True, seed=1)
        self.backdrop, self.fire = Backdrop(dev), Flames(dev)
        self.sounds = sounds.make()
        if self.music:                                        # each composes in its own process, ahead of time
            app.mixer.add_deck("calm", RemoteComposer(self.seed))
            app.mixer.add_deck("war", RemoteComposer(self.seed + 1, "war"))
            app.mixer.play_music("calm", fade=4)
        self.muted = False
        self.reset()

    def reset(self):
        self.sim = Sim(self.seed)
        self.t = self.kick = self.shake = 0.0
        self.cam = self.cam0 = -240.0
        self.plan = None
        self.notes = []                                       # floating texts: [text, x, y, age, colour]
        self.banner = ("", 0.0, WHITE)

    # ── a tick ──
    def update(self, dt):
        inp, app = self.app.input, self.app
        self.t += dt
        info, kick, pos = app.mixer.beat()
        self.kick = math.exp(-(pos - kick) / SR * 7) if kick is not None and pos >= kick else 0.0
        if inp.pressed("mute") and self.music:
            self.muted = not self.muted
            app.mixer.play_music(None if self.muted else self.deck(), fade=0.6)
        if self.state == "play":
            if inp.pressed("cancel") and self.plan:
                self.plan = None
            elif inp.pressed("pause"):
                if self.plan:
                    self.plan = None
                else:
                    self.state = "pause"
            else:
                self.sim.step(self.command(inp), dt)
                self.react()
        elif self.state == "pause":
            if inp.pressed("pause") or inp.pressed("ok"):
                self.state = "play"
            elif inp.pressed("quit"):
                app.quit()
        elif inp.pressed("ok") or (self.state == "title" and inp.pressed("fire")):
            if self.state in ("title", "won"):
                self.state = "play"
            else:                                             # lost: a new world
                self.seed += 1
                self.reset()
                self.state = "play"
                self.set_music()
        elif self.state == "title" and inp.pressed("pause"):
            app.quit()
        if self.state in ("won", "lost"):
            self.sim.fade(dt)
        if self.state != "pause":
            self.animate(dt)

    def command(self, inp):
        s, c = self.sim, Cmd()
        for i, name in enumerate(ORDER):
            if inp.pressed(f"slot{i}"):
                self.plan = None if self.plan == name else name
        if inp.wheel:
            i = ORDER.index(self.plan) if self.plan else (-1 if inp.wheel < 0 else 0)
            self.plan = ORDER[(i - int(math.copysign(1, inp.wheel))) % len(ORDER)]
        c.move, c.jump = inp.axis("left", "right"), inp.down("jump")
        c.aim = (inp.mouse[0] + self.cam, GROUND - inp.mouse[1])
        c.use, c.upgrade = inp.down("use"), inp.pressed("upgrade")
        if self.plan:
            c.build = self.plan if inp.pressed("fire") else None
        else:
            c.shoot = inp.down("fire")
        c.skip = inp.pressed("night") and s.phase == "day"
        return c

    def deck(self):
        return "war" if self.sim.phase == "night" and self.state != "title" else "calm"

    def set_music(self, fade=3.0):
        if self.music and not self.muted:
            self.app.mixer.play_music(self.deck(), fade)

    def animate(self, dt):
        p = self.sim.player
        self.cam0 = self.cam
        look = 0.22 * (self.app.input.mouse[0] - 240) if self.state == "play" else 0.0
        self.cam += (p.x + look - 240 - self.cam) * (1 - math.exp(-7 * dt))
        self.shake = max(0.0, self.shake - 9 * dt)
        self.dust.update(dt)
        self.sparks.update(dt)
        for n in self.notes:
            n[3] += dt
        self.notes = [n for n in self.notes if n[3] < 1.4]
        self.banner = (self.banner[0], max(0.0, self.banner[1] - dt), self.banner[2])
        if self.sim.hearth.hp > 0 and random.random() < 0.12 + 0.3 * self.kick:
            self.sparks.emit(1, 0, GROUND - 22, angle=(-2.0, -1.1), speed=(18, 46), life=(0.8, 2.0), color=(1, 0.55, 0.2),
                             gravity=-10, drag=0.4, spread=(7, 4))

    # ── what happened ──
    def sound(self, name, x=None, gain=1.0, vary=0.08):
        pan = 0.0
        if x is not None:
            d = (x - self.cam - 240) / 240
            pan, gain = max(-0.8, min(0.8, d * 0.7)), gain / (1 + max(0.0, abs(d) - 0.8) * 2.5)
        if gain > 0.03:
            self.app.mixer.play(self.sounds[name], gain, pan, 1 + random.uniform(-vary, vary))

    def note(self, s, x, h, color=WHITE):
        self.notes = [n for n in self.notes if not (n[0] == s and n[3] < 0.5)]
        self.notes.append([s, x, GROUND - h, 0.0, color])

    def react(self):
        for name, x, h, *extra in self.sim.events:
            y = GROUND - h
            if name in self.sounds and name not in ("denied", "warlord", "night", "day", "won", "lost"):
                self.sound(name, x, vary=0.0 if name in ("upgrade", "revive") else 0.08)
            if name == "hit":
                self.dust.emit(5, x, y, speed=(20, 80), color=(0.62, 0.16, 0.2), gravity=320, floor=GROUND, life=(0.3, 0.7))
            elif name == "kill":
                self.dust.emit(24 if extra[0] != "warlord" else 120, x, y, speed=(20, 120), color=(0.5, 0.14, 0.2), gravity=320,
                               floor=GROUND + 1, life=(0.5, 1.6), size=2, spread=(5, 7))
            elif name in ("chop", "mine"):
                col = (0.66, 0.48, 0.3) if name == "chop" else (0.6, 0.62, 0.7)
                self.dust.emit(8, x, y, speed=(20, 70), angle=(-2.8, -0.3), color=col, gravity=300, floor=GROUND, life=(0.3, 0.8))
                self.note("+2" if name == "chop" else "+1", x, h + 26, GOLD if name == "chop" else WHITE)
                if extra[0]:
                    self.sound("crash", x, 0.5)
                    self.dust.emit(26, x, y - 14, speed=(5, 50), gravity=220, floor=GROUND, life=(0.4, 1.2), spread=(9, 18),
                                   color=(0.2, 0.34, 0.3) if name == "chop" else col)
            elif name in ("build", "repair", "upgrade", "bash"):
                self.dust.emit(8, x, GROUND - 6, speed=(10, 45), color=(0.55, 0.46, 0.38), gravity=160, floor=GROUND, spread=(7, 6))
                if name == "repair":
                    self.sound("chop", x, 0.7)
                if name == "upgrade":
                    self.sparks.emit(30, x, y, speed=(20, 80), color=(1, 0.75, 0.3), drag=2, life=(0.4, 1.0))
            elif name == "razed":
                self.sound("crash", x)
                self.dust.emit(50, x, y - 6, speed=(20, 110), color=(0.5, 0.38, 0.28), gravity=320, floor=GROUND, size=2,
                               spread=(7, 14), life=(0.6, 1.6))
                self.note(f"{PLANS[extra[0]].name} lost!", x, 50, RED)
                self.shake = max(self.shake, 1.5)
            elif name == "ember":
                self.sparks.emit(6, x, y, speed=(10, 40), color=(1, 0.6, 0.2), life=(0.2, 0.5))
            elif name == "hearth":
                self.shake = max(self.shake, 2.0)
                self.sparks.emit(24, 0, GROUND - 14, speed=(30, 110), angle=(-2.7, -0.4), color=(1, 0.5, 0.15), gravity=140)
            elif name == "fall":
                self.shake = 3.0
                self.note("the hearth pays for your return", x, 40, RED)
            elif name == "denied":
                self.sound("denied", vary=0)
                self.note(extra[0], x, h + 24, RED)
            elif name in ("night", "day", "warlord", "won", "lost"):
                self.sound(name, vary=0)
                if name == "night":
                    self.banner = (f"Night {extra[0]}", 3.5, (0.76, 0.82, 1.0))
                elif name == "day" and self.state != "won":   # the end screen has its own words
                    self.banner = ("Dawn breaks", 3.5, GOLD)
                elif name == "warlord":
                    self.banner = ("A warlord comes", 3.5, RED)
                    self.shake = 2.5
                elif name in ("won", "lost"):
                    self.state = name
                    self.plan = None
                self.set_music()
        self.sim.events.clear()

    # ── a frame ──
    def draw(self, cv, alpha):
        s = self.sim
        if self.state == "pause":
            alpha = 1.0
        cam = lerp(self.cam0, self.cam, alpha)
        cy = 0.0
        if self.shake > 0:
            cam += random.uniform(-1, 1) * self.shake
            cy = random.uniform(-1, 1) * self.shake
        cam, cy = math.floor(cam), math.floor(cy)
        dark = 0.62 if self.state == "title" else s.darkness()
        progress = min(1.0, s.t / DAY) if s.phase == "day" else min(0.9, 0.12 + s.t / 110)
        self.backdrop.draw(cv, cam, GROUND - cy, dark, self.t, 0.9 if self.state == "title" else progress)
        self.seen = (cam - 40, cam + cv.W + 40)
        w, g = self.world, self.glow
        w.begin((cam, cy))
        g.begin((cam, cy))
        lights = []
        self.draw_world(w, g, lights, alpha if self.state == "play" else 1.0)   # the world stands still: no blending
        w.flush(cv)
        self.dust.flush(cv, (cam, cy))
        cv.light(mix3(dark, *AMBIENT), [(x - cam, y - cy, *rest) for x, y, *rest in lights
                                        if -rest[0] < x - cam < cv.W + rest[0]], halo=0.16 * dark, bands=7)
        if s.hearth.hp > 0:
            f = s.hearth.hp / s.hearth.max_hp
            self.fire.draw(cv, -cam, GROUND - 5 - cy, 16 + 12 * f, (14 + 26 * f) * (1 + 0.15 * self.kick), self.t)
        for b in self.visible(s.buildings):
            if b.plan == "brazier":
                self.fire.draw(cv, b.x - cam, GROUND - 13 - cy, 11, 14 + 2 * self.kick, self.t, int(b.x) + 2000)
        self.sparks.flush(cv, (cam, cy))
        g.flush(cv)
        h = self.hud
        h.begin()
        {"title": self.draw_title, "play": self.draw_hud, "pause": self.draw_hud, "won": self.draw_end,
         "lost": self.draw_end}[self.state](h, cam)
        h.flush(cv)

    def visible(self, items):
        a, b = self.seen
        return (i for i in items if a < i.x < b)

    def draw_world(self, w, g, lights, k):
        s, p = self.sim, self.sim.player
        w.draw("tent", -58, GROUND + 1)
        for n in self.visible(s.nodes):
            name = (f"{n.kind}/{n.variant}" if n.left > 0 else "stump" if n.kind == "tree" else "rubble")
            w.draw(name, n.x + (math.sin(n.hurt * 20) * 1.5 if n.hurt else 0), GROUND + 1, flip=n.x < 0 and n.variant == 1)
        flick = 1 + 0.05 * math.sin(self.t * 13) + 0.04 * math.sin(self.t * 23.7) + 0.12 * self.kick
        life = s.hearth.hp / s.hearth.max_hp
        w.draw("hearth", 0, GROUND + 3, flash=0.5 * s.hearth.hurt)
        if life > 0:
            r = (90 + 90 * life) * flick
            lights.append((0, GROUND - 18, r, 1.25, 0.72, 0.36))
        for b in self.visible(s.buildings):
            f = b.hp / b.max_hp
            w.draw(f"{b.plan}/{b.level}/{0 if f > 0.66 else 1 if f > 0.33 else 2}", b.x, GROUND + 1, flip=b.face < 0,
                   flash=0.45 * b.hurt)
            if b.plan == "brazier":
                lights.append((b.x, GROUND - 18, (74 + 14 * b.level) * flick, 1.0, 0.56, 0.26))
            elif b.plan == "tower":
                lights.append((b.x, GROUND - 40, 34, 0.55, 0.36, 0.2))
        for e in sorted(self.visible(s.enemies), key=lambda e: KINDS[e.kind].height, reverse=True):
            self.draw_enemy(w, e, k)
        self.draw_player(w, lights, k)
        for a in self.visible(s.arrows):
            w.draw("arrow", lerp(a.px, a.x, k), GROUND - lerp(a.py, a.y, k), angle=math.atan2(-a.vy, a.vx) or 1e-6, lit=0.4)
        for m in self.visible(s.embers):
            x, y = lerp(m.px, m.x, k), GROUND - lerp(m.py, m.y, k)
            pulse = 0.7 + 0.3 * math.sin(self.t * 6 + m.x)
            g.rect(x - 1, y - 2, 3, 3, (1, 0.5 * pulse, 0.14))
            g.rect(x, y - 1, 1, 1, (1, 0.95, 0.7))
            if len(lights) < 90:
                lights.append((x, y, 20, 0.6 * pulse, 0.3 * pulse, 0.1))
        if self.plan and self.state == "play" and p.dead <= 0:
            x = s.snap(self.app.input.mouse[0] + self.cam)
            why = s.why_not(self.plan, x)
            g.draw(f"{self.plan}/1/0", x, GROUND + 1, flip=x < 0, alpha=0.6, tint=(1, 0.4, 0.4) if why else (0.6, 1, 0.7))
            text(g, why or PLANS[self.plan].hint, x, GROUND + 8, RED if why else WHITE, align=0.5)

    def draw_player(self, w, lights, k):
        s, p = self.sim, self.sim.player
        if p.dead > 0:
            return
        x, y = lerp(p.px, p.x, k), GROUND + 1 - lerp(p.py, p.y, k)
        w.rect(x - 5, GROUND + 1, 10, 1, (0, 0, 0), 0.35)
        inp = self.app.input
        working = self.state == "play" and inp.down("use") and (s.node_near(p.x) or s.building_near(p.x))
        if p.y > 0:
            r = "hero/air"
        elif working:
            r = f"hero/work/{min(3, int(p.work / 0.5 * 4))}"
        elif p.x != p.px:
            r = self.sheet.frame("hero/run", p.walk / 72, 8)
        else:
            r = "hero/stand"
        w.draw(r, x, y, flip=p.face < 0, flash=0.7 * p.hurt)
        if p.drawn < 0.5:
            a = [a for a in s.arrows if abs(a.x - p.x) < 200]
            aim = (inp.mouse[0] + self.cam - p.x, GROUND - inp.mouse[1] - p.y - 11) if not a or self.state == "play" else (1, 0)
            w.draw("bow", x, y - 13, angle=math.atan2(-aim[1], aim[0]) or 1e-6)
        lights.append((x, y - 10, 46, 0.34, 0.27, 0.2))

    def draw_enemy(self, w, e, k):
        kd = KINDS[e.kind]
        x, y = lerp(e.px, e.x, k), GROUND + 1 - lerp(e.py, e.y, k)
        w.rect(x - kd.width / 2, GROUND + 1, kd.width, 1, (0, 0, 0), 0.35)
        if kd.flies:
            r = self.sheet.frame("bat/walk", e.phase, 12)
        elif e.strike > 0:
            r = f"{e.kind}/hit/{min(2, int(e.strike * 3))}"
        else:
            r = self.sheet.frame(f"{e.kind}/walk", e.walk / (kd.height * 1.6), 8)
        w.draw(r, x, y, flip=e.face < 0, flash=0.8 * e.hurt)
        if e.hp < e.max_hp:
            bw = int(kd.width) + 4
            top = y - kd.height - 8
            w.rect(x - bw // 2, top, bw, 2, (0.12, 0.08, 0.12), 0.9, lit=0)
            w.rect(x - bw // 2, top, max(1, round(bw * max(0, e.hp) / e.max_hp)), 2, RED, lit=0)

    # ── words and bars ──
    def bar(self, h, x, y, w, f, color, back=(0.13, 0.1, 0.15)):
        h.rect(x - 1, y - 1, w + 2, 7, (0.04, 0.03, 0.06), 0.85)
        h.rect(x, y, w, 5, back)
        h.rect(x, y, round(w * max(0.0, min(1.0, f))), 5, color)
        h.rect(x, y, round(w * max(0.0, min(1.0, f))), 1, tuple(min(1, c * 1.35) for c in color))

    def draw_hud(self, h, cam):
        s, p, W = self.sim, self.sim.player, self.app.canvas.W
        h.draw("icon/ember", 5, 5)
        life = s.hearth.hp / s.hearth.max_hp
        low = 0.5 + 0.5 * math.sin(self.t * 9) if life < 0.35 else 0.0   # the bar throbs when the fire is in danger
        self.bar(h, 19, 8, 90, life, (0.95, 0.5 - 0.3 * low, 0.2), back=(0.13 + 0.4 * low, 0.1, 0.15))
        h.draw("icon/heart", 5, 18)
        self.bar(h, 19, 21, 60, p.hp / p.max_hp, (0.8, 0.27, 0.3))
        x = W - 8
        for name in ("ember", "stone", "wood"):
            x -= text(h, str(getattr(s, name)), x, 8, align=1.0) + 14
            h.draw(f"icon/{name}", x, 6)
            x -= 9
        if s.phase == "day":
            left = max(0, math.ceil(DAY - s.t))
            head, sub = f"Day {s.night + 1}", f"night falls in {left}s   N: now"
            side = "both sides" if len(s.sides) == 2 else "the west" if s.sides[0] < 0 else "the east"
            text(h, f"they will come from {side}", W / 2, 28, RED if left < 15 else WHITE, align=0.5)
        else:
            head, sub = f"Night {s.night}", f"{s.remaining()} enemies left"
        text(h, head, W / 2, 6, GOLD if s.phase == "day" else (0.76, 0.82, 1.0), align=0.5)
        text(h, sub, W / 2, 17, WHITE, align=0.5)
        for side in (-1, 1):                                  # who is beyond the edge of the screen
            n = sum(1 for e in s.enemies if (e.x < cam - 8 if side < 0 else e.x > cam + W + 8))
            if n:
                text(h, f"< {n}" if side < 0 else f"{n} >", 6 if side < 0 else W - 6, 150, RED, align=0.0 if side < 0 else 1.0)
        x0 = W // 2 - 2 * 62
        for i, name in enumerate(ORDER):
            pl, x = PLANS[name], x0 + i * 62
            on, can = self.plan == name, s.wood >= pl.wood and s.stone >= pl.stone
            h.rect(x, 246, 60, 21, GOLD if on else (0.3, 0.27, 0.34), 0.9)
            h.rect(x + 1, 247, 58, 19, (0.09, 0.07, 0.11), 0.92)
            text(h, f"{i + 1} {pl.name}", x + 4, 248, WHITE if can else DIM)
            cost = f"{pl.wood}w" + (f" {pl.stone}s" if pl.stone else "")
            text(h, cost, x + 4, 257, GOLD if can else RED, shadow=None)
        b = s.building_near(p.x)
        n = s.node_near(p.x)
        tip, tint = None, WHITE
        if b is not None and b.hp < b.max_hp - 1:
            tip, tint = "hold E: repair (1 wood)", WHITE if s.wood else RED
        elif b is not None and b.level < MAX_LEVEL:
            st, em = upgrade_cost(b)
            tip, tint = f"R: upgrade ({st} stone, {em} ember)", WHITE if s.stone >= st and s.ember >= em else RED
        elif n is not None:
            tip = "hold E: " + ("chop" if n.kind == "tree" else "mine")
        elif s.night == 0 and s.t < 24:
            tip = ("A/D walk, space jump, mouse shoots", "trees and rocks stand to both sides",
                   "1-4 pick a building, click to place it")[int(s.t // 8)]
        if p.dead > 0:
            tip, tint = f"back in {math.ceil(p.dead)}", WHITE
        if tip:
            text(h, tip, W / 2, 235, tint, align=0.5)
        for t, x, y, age, col in self.notes:
            text(h, t, x - cam, y - 16 * (1 - math.exp(-3 * age)), col, align=0.5, alpha=min(1.0, 3 * (1.4 - age)))
        if self.banner[1] > 0:
            text(h, self.banner[0], W / 2, 62, self.banner[2], align=0.5, scale=3, alpha=min(1.0, self.banner[1]))
        if self.state == "pause":
            h.rect(0, 0, W, 270, (0.03, 0.02, 0.06), 0.6)
            text(h, "Paused", W / 2, 96, GOLD, align=0.5, scale=3)
            text(h, "Esc: back   Q: quit   M: music   F11: fullscreen", W / 2, 134, align=0.5)
        else:
            h.draw("cursor", *self.app.input.mouse)

    def draw_title(self, h, cam):
        W = self.app.canvas.W
        text(h, "EMBERHOLD", W / 2, 48, GOLD, align=0.5, scale=5)
        text(h, "keep the fire alive for ten nights", W / 2, 96, align=0.5)
        if math.sin(self.t * 4) > -0.5:
            text(h, "Enter or click to begin", W / 2, 122, align=0.5)
        text(h, "A/D walk   space jump   mouse shoot   E gather and repair   1-4 build   R upgrade", W / 2, 254, DIM, align=0.5)

    def draw_end(self, h, cam):
        s, W, won = self.sim, self.app.canvas.W, self.state == "won"
        h.rect(0, 0, W, 270, (0.03, 0.02, 0.06), 0.55)
        text(h, "The fire still burns" if won else "The fire is out", W / 2, 80, GOLD if won else RED, align=0.5, scale=3)
        when = f"{s.night} nights held" if won else f"it went out on night {s.night}"
        text(h, f"{when}, {s.kills} enemies felled", W / 2, 118, align=0.5)
        text(h, "Enter: hold on, without end" if won else "Enter: light it again", W / 2, 140, DIM, align=0.5)
