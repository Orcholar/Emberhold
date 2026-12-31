"""The game on screen: input → sim commands, sim events → sound and particles, and the drawing."""

from __future__ import annotations

import math
import random
from pathlib import Path

from kor.actors import ActorBatch
from kor.app import App, Game
from kor.assets import Assets
from kor.font import add_font, text, width
from kor.particles import Particles
from kor.sound import SR, RemoteComposer
from kor.sprites import Sheet, SpriteBatch
from kor.stage import Stage
from kor.store import Settings

from . import menus, sounds
from .aim import aim_at, shift
from .menus import both, busy, label
from .saves import Memory, Saves
from .scene import GROUND, H, W, Scene, hour_of
from .sim import DAY, KINDS, MAX_LEVEL, ORDER, PLANS, Cmd, Sim, upgrade_cost

ART = Path(__file__).with_name("art")
STRIDE = {"hero": 46, "raider": 18, "runner": 32, "brute": 23, "warlord": 34}      # pixels a round of the legs takes: no foot slides
EVENING = 20.3                                                # the hour on the title
WHITE, DIM, GOLD, RED = (0.96, 0.94, 0.88), (0.8, 0.79, 0.84), (1.0, 0.78, 0.38), (0.95, 0.4, 0.36)
SETTINGS = dict(music=0.6, effects=0.8, unmuted=0.6, shake=True, rumble=True, fullscreen=False, keys={})
RUMBLE = {"shoot": (0.0, 0.3, 0.06), "ouch": (0.5, 0.3, 0.15), "hearth": (0.7, 0.2, 0.25), "fall": (1.0, 0.6, 0.5)}


def lerp(a, b, k):
    return a + (b - a) * k


def make_app(title="Emberhold", **options):
    dev = options.pop("dev", None)
    return App(title, canvas=Stage(W, H, dev), dev=dev, **options)


class Emberhold(Game):
    def __init__(self, seed=None, music=True, state="title", store=None, fullscreen=False, watch=False):
        """store: a kor Store for the settings and the saved run; without one, nothing is kept.
        watch: pictures saved in emberhold/art while the game runs show at once."""
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.used = state != "title"                          # this seed's world was played: the next game takes another
        self.music, self.state = music, state
        self.store, self.full = store or Memory(), fullscreen
        self.settings = self.saved = None
        self.watch = watch

    def load(self, app):
        menus.bind(app.input)
        self.load_settings(app)
        self.saves = Saves(self.store)
        self.stage, self.art, self.sheet = app.canvas, Assets(ART), Sheet()
        add_font(self.sheet)
        self.art.fill(self.sheet).build(app.canvas.dev)
        clips = self.art.clips
        self.art.on_reload(self.reloaded)
        self.built = ActorBatch(self.sheet, 512, clips)       # behind the flames: trees to fell, buildings
        self.world = ActorBatch(self.sheet, 1024, clips)      # before them: people, enemies, what flies
        self.hud = SpriteBatch(self.sheet)
        self.top = SpriteBatch(self.sheet, capacity=64)       # the crosshair
        self.dust = Particles(2048)
        self.sparks = Particles(1024, glow=True, seed=1, power=3.0)
        self.scene = Scene(app.canvas, self.sheet, clips)
        self.sounds = sounds.make()
        if self.music:                                        # each composes in its own process, ahead of time
            app.mixer.add_deck("calm", RemoteComposer(self.seed))
            app.mixer.add_deck("war", RemoteComposer(self.seed + 1, "war"))
        self.menus = {"pause": menus.pause_menu(self)}
        start = self.state
        self.to_title()
        if start != "title":
            self.reset()
            self.state = start
        self.set_music(4)

    def reset(self):
        self.show(Sim(self.seed))

    def show(self, sim):
        """A world comes on stage: a new one or a saved one."""
        self.sim = sim
        self.t = self.kick = self.shake = 0.0
        self.cam = self.cam0 = -240.0
        self.plan = self.ghost = None                         # the building in hand; with a pad, how far the stick moved it
        self.notes = []                                       # floating texts: [text, x, y, age, colour]
        self.banner = ("", 0.0, WHITE)
        self.mine = False                                     # the saved run is this one
        self.point0 = self.point = None                       # where the pad aims, at the last two ticks
        self.falling = []                                     # felled trees on their way down: [x, picture, side, age]
        self.scene.clear([n.x for n in sim.nodes if n.kind == "rock"])
        self.scene.cut(self.hour())

    def hour(self):
        return EVENING if self.state == "title" else hour_of(self.sim)

    def reloaded(self, names):
        for a in (self.built, self.world):
            a.set_clips(self.art.clips)
        self.scene.reloaded()

    # ── settings ──
    def load_settings(self, app):
        s = self.settings = Settings(self.store, **SETTINGS)
        for k in ("music", "effects", "unmuted"):             # the file may hold any number
            setattr(s, k, min(1.0, max(0.0, getattr(s, k))))
        s.unmuted = s.unmuted or SETTINGS["unmuted"]
        menus.apply(app.input, s.keys)
        self.kept = self.values()
        app.mixer.sfx, app.mixer.music = s.effects, s.music or s.unmuted
        self.pointer = True
        switch, self.full = app.fullscreen, self.full or s.fullscreen

        def fullscreen(on=None):                              # F11 and Alt+Enter come through here too
            self.full = s.fullscreen = not self.full if on is None else bool(on)
            switch(self.full)

        app.fullscreen = fullscreen
        if self.full:
            switch(True)

    def values(self):
        self.settings.keys = self.app.input.custom()
        return {k: getattr(self.settings, k) for k in SETTINGS}

    def remember(self):
        """On leaving a menu, not at each step of a slider: M must bring back the volume from before it went to 0."""
        self.settings.unmuted = self.settings.music or self.settings.unmuted
        now = self.values()
        if now != self.kept and self.settings.save():
            self.kept = now

    def default_settings(self):
        self.settings.reset()                                 # not the keys: values() reads them from the input again
        self.set_volume()
        if self.full:
            self.app.fullscreen(False)

    def set_volume(self, _=None):
        """Music at 0 is off: its composer rests."""
        s, m = self.settings, self.app.mixer
        m.sfx = s.effects
        if s.music > 0:
            m.music = s.music
            if m.current is None:
                self.set_music(0.6)
        else:
            m.play_music(None, 0.6)

    def mute(self):
        s = self.settings
        if s.music > 0:
            s.unmuted, s.music = s.music, 0.0
        else:
            s.music = s.unmuted
        self.set_volume()

    def rumble(self, strong, weak=0.0, seconds=0.2):
        if self.settings.rumble:
            self.app.pads.rumble(strong, weak, seconds)

    def close(self):
        if self.settings is not None:
            self.remember()
        if hasattr(self, "saves"):
            self.saves.close()

    # ── from screen to screen ──
    def to_title(self):
        self.state, self.saved = "title", self.saves.load()
        self.show(self.saved or Sim(self.seed))               # one's own fort stands behind the title
        self.menus["title"] = menus.title_menu(self)
        self.set_music()

    def new_game(self):
        """An older run stays saved until this one sees its first dawn."""
        if self.used or self.state != "title":
            self.seed += 1
        self.used = True
        self.reset()
        self.begin()

    def go_on(self):
        self.mine, self.dawn = True, self.sim.night + 1
        self.banner = (f"Day {self.sim.night + 1}", 3.5, GOLD)
        self.begin()

    def begin(self):
        self.state = "play"
        menus.let_go(self.app.input)                          # the click on "Resume" mustn't loose an arrow
        self.set_music()

    # ── a tick ──
    def update(self, dt):
        inp, app = self.app.input, self.app
        self.t += dt
        info, kick, pos = app.mixer.beat()
        self.kick = math.exp(-(pos - kick) / SR * 7) if kick is not None and pos >= kick else 0.0
        menu = self.menus.get(self.state)
        if inp.pressed("mute") and not (menu and busy(inp)):
            self.mute()
        if self.state == "play":
            pad, stop = inp.device == "pad", inp.pressed("menu") or inp.pressed("pause")
            if self.plan and (inp.pressed("cancel") or stop and not pad):
                self.plan = None
            elif stop:
                self.state = "pause"
                self.menus["pause"].reset()
            else:
                self.sim.step(self.command(inp), dt)
                self.react()
        elif menu:
            self.step_menu(menu, inp, dt)
        elif inp.pressed("ok"):
            if self.state == "won":
                self.begin()
            else:
                self.new_game()
        elif inp.pressed("leave"):
            self.to_title()
        if self.state in ("won", "lost"):
            self.sim.fade(dt)
        if self.state != "pause":
            self.animate(dt)
        if self.pointer != (inp.device != "pad"):
            self.pointer = not self.pointer
            self.app.pointer(self.pointer)

    def step_menu(self, menu, inp, dt):
        child, at, last = menu.child, menu.at, len(menu.items) - 1
        if self.state == "pause" and not busy(inp) and (inp.pressed("menu") or inp.pressed("pause")):
            menu.reset()                                      # Start leaves from any depth
            left = True
        elif self.state == "title" and child is None and not busy(inp) and inp.device == "pad" and inp.pressed("menu"):
            return self.go_on() if self.saved else self.new_game()      # Start starts, whatever row is chosen
        else:
            left = not menu.update(inp, dt)
        if child is not None and menu.child is None:
            self.remember()
        if left and self.state == "pause":
            self.begin()
        elif left:                                            # Esc on the title: to "Quit", and from there out
            if at == last:
                self.app.quit()
            menu.at = last

    def aim(self):
        """Where the bow points, in the world."""
        inp = self.app.input
        if inp.device == "pad":
            return aim_at(self.sim, inp.stick("right"))
        return inp.mouse[0] + self.cam, GROUND - inp.mouse[1]

    def site(self):
        """Where the building in hand would stand (before it snaps to the grid)."""
        if self.app.input.device != "pad":
            return self.app.input.mouse[0] + self.cam
        p = self.sim.player
        return p.x + (self.ghost if self.ghost is not None else 40 * p.face)

    def command(self, inp):
        s, c, pad = self.sim, Cmd(), inp.device == "pad"
        plan = self.plan
        for i, name in enumerate(ORDER):
            if inp.pressed(f"slot{i}"):
                self.plan = None if self.plan == name else name
        turn = int(inp.pressed("next")) - int(inp.pressed("prev"))
        turn = turn or (-int(math.copysign(1, inp.wheel)) if inp.wheel else 0)
        if turn:
            i = ORDER.index(self.plan) if self.plan else (-1 if turn > 0 else 0)
            self.plan = ORDER[(i + turn) % len(ORDER)]
        if self.plan is None or plan is None:
            self.ghost = None                                 # each time it is taken out, it stands in front of the player
        c.move = inp.axis("left", "right")
        if self.plan:
            if pad and inp.stick("right")[0]:
                self.ghost = shift(self.site() - s.player.x, inp.stick("right")[0], self.app.clock.dt)
            c.aim = (self.site(), 5.0) if pad else self.aim()
            c.build = self.plan if inp.pressed("fire") or pad and inp.pressed("jump") else None
        else:
            c.aim, c.shoot = self.aim(), inp.down("fire")
        c.jump = inp.down("jump") and not (pad and self.plan)   # there the jump button places it
        c.use, c.upgrade = inp.down("use"), inp.pressed("upgrade")
        c.skip = inp.pressed("night") and s.phase == "day"
        return c

    def deck(self):
        return "war" if self.sim.phase == "night" and self.state != "title" else "calm"

    def set_music(self, fade=3.0):
        if self.music and self.settings.music > 0:
            self.app.mixer.play_music(self.deck(), fade)

    def animate(self, dt):
        inp = self.app.input
        self.cam0 = self.cam
        x, look = self.sim.player.x if self.state != "title" else -26.0, 0.0
        if self.state == "play":
            look = 0.22 * (240 * inp.stick("right")[0] if inp.device == "pad" else inp.mouse[0] - 240)
        self.cam += (x + look - 240 - self.cam) * (1 - math.exp(-7 * dt))
        now = self.aim() if self.state == "play" and inp.device == "pad" else None
        self.point0, self.point = self.point or now, now
        self.shake = max(0.0, self.shake - 9 * dt)
        s = self.sim
        wild = 0.85 if s.phase == "night" and s.night % 5 == 0 and self.state != "title" else 0.0       # a warlord brings the storm
        if self.watch:
            self.art.poll()
        self.scene.update(dt, self.hour(), wild, self.cam, () if s.player.dead > 0 or self.state == "title" else (s.player.x,))
        for f in self.falling:
            f[3] += dt
        self.falling = [f for f in self.falling if f[3] < 2.2]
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

    def click(self, name):
        """The menus' sounds."""
        self.sound(name, vary=0)

    def note(self, s, x, h, color=WHITE):
        self.notes = [n for n in self.notes if not (n[0] == s and n[3] < 0.5)]
        self.notes.append([s, x, GROUND - h, 0.0, color])

    def react(self):
        p = self.sim.player
        for name, x, h, *extra in self.sim.events:
            y = GROUND - h
            if name in RUMBLE and (name != "shoot" or p.drawn == 0 and x == p.x):   # towers shoot as well
                self.rumble(*RUMBLE[name])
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
                    if name == "chop":
                        n = next((n for n in self.sim.nodes if n.x == x), None)
                        self.falling.append([x, self.tree(n), 1 if x >= p.x else -1, 0.0])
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
                if name == "day":
                    self.saves.keep(self.sim)
                    self.mine, self.dawn = True, self.sim.night + 1
                elif name == "lost" and self.mine:
                    self.saves.drop()
                    self.mine = False
                self.set_music()
        self.sim.events.clear()

    # ── a frame ──
    def draw(self, cv, alpha):
        if self.state == "pause":
            alpha = 1.0
        self.alpha = alpha
        cam = lerp(self.cam0, self.cam, alpha)
        cy = 0.0
        if self.shake > 0 and self.settings.shake:
            cam += random.uniform(-1, 1) * self.shake
            cy = random.uniform(-1, 1) * self.shake
        cam, cy = math.floor(cam), math.floor(cy)
        self.seen = (cam - 70, cam + W + 70)
        t = self.t - (1 - alpha) / 60
        dark = min(1.0, max(0.0, 1.5 - 2 * sum(self.scene.sky.light)))
        self.lit, self.pale = 1 - 0.28 * dark, (1 + 0.6 * dark,) * 3    # at night, whoever moves is lighter than the light makes them
        b, w, h = self.built, self.world, self.hud
        for batch in (b, w, h, self.top):
            batch.begin()
        self.scene.back(cam, cy, t)
        self.draw_world(b, w, h, cam, alpha if self.state == "play" else 1.0)   # the world stands still: no blending
        cv.actors(b)
        cv.fires(self.scene.fires)
        cv.actors(w)
        cv.particles(self.dust)
        cv.particles(self.sparks)
        self.scene.front()
        {"title": self.draw_title, "play": self.draw_hud, "pause": self.draw_pause, "won": self.draw_end,
         "lost": self.draw_end}[self.state](h, cam)
        for i, (path, why) in enumerate(list(self.art.errors.items())[:5] if self.watch else ()):
            text(h, f"{Path(path).name}: {why.removeprefix(path).lstrip(': ')}"[:76], 6, 40 + 10 * i, RED)
        cv.overlay.show(h, self.top)

    def visible(self, items):
        a, b = self.seen
        return (i for i in items if a < i.x < b)

    def pose(self, clip, k):
        """The picture of a clip at k = 0 … 1 of its length (k may be any number: it goes round)."""
        frames = self.art.clips[clip].frames
        return frames[int(k % 1.0 * len(frames))]

    def tree(self, n):
        frames = self.art.clips["tree"].frames
        return frames[(n.variant if n else 0) % len(frames)]

    def flame(self, x, y, w, h, seed, light, smoke=1.0):
        f = self.scene.fires
        if f.n < len(f.rows):
            f.rows[f.n] = x, y, w, h, seed, smoke, 0.0, light
            f.n += 1

    def draw_world(self, b, w, h, cam, k):
        """b: what stands behind the flames, w: before them, h: over everything, in canvas pixels."""
        s, p = self.sim, self.sim.player
        self.scene.fires.n = 0
        for n in self.visible(s.nodes):
            dx = math.sin(n.hurt * 20) * 1.5 if n.hurt else 0
            if n.left <= 0:
                b.draw("stump" if n.kind == "tree" else "rubble", n.x, GROUND + 2)
            elif n.kind == "tree":
                b.draw(self.tree(n), n.x + dx, GROUND + 2, flip=int(n.x) % 2 == 0, sway=3, far=0.03)
            else:
                b.draw(self.pose("rock", n.variant / 3 + 0.01), n.x + dx, GROUND + 2, flip=n.x < 0, tint=(1.9, 1.85, 1.75))
        for x, picture, side, age in self.falling:            # slowly at first, then all at once
            b.draw(picture, x, GROUND + 2, angle=side * min(math.pi / 2, 1.9 * age * age * age + 0.02), alpha=min(1.0, 2 * (2.2 - age)))
        life = s.hearth.hp / s.hearth.max_hp
        b.draw("hearth", 0, GROUND + 4, flash=0.2 * s.hearth.hurt, glow=1.0 if life > 0 else 0.0)
        beat = 1 + 0.15 * self.kick
        if life > 0:
            self.flame(0, GROUND + 1, 15 + 10 * life, (15 + 17 * life) * beat, 3, (0.45 + 0.85 * life) * (1 + 0.1 * self.kick))
        for i in self.visible(s.buildings):
            f = i.hp / i.max_hp
            b.draw(self.art.clips[f"{i.plan}/level{i.level}"].frames[0 if f > 0.66 else 1 if f > 0.33 else 2], i.x, GROUND + 2,
                   flip=i.face < 0, flash=0.2 * i.hurt, tint=(1.45, 1.4, 1.35))
            if i.plan == "brazier":
                self.flame(i.x, GROUND - 12, 9 + i.level, (12 + 2 * i.level) * beat, int(i.x) + 2000, 0.45 + 0.1 * i.level, 0.5)
        for e in sorted(self.visible(s.enemies), key=lambda e: KINDS[e.kind].height, reverse=True):
            self.draw_enemy(w, h, e, cam, k)
        self.draw_player(w, k)
        for a in self.visible(s.arrows) if self.state != "title" else ():   # a saved run's would hang in the air there
            w.draw("arrow", lerp(a.px, a.x, k), GROUND - lerp(a.py, a.y, k), angle=math.atan2(-a.vy, a.vx) or 1e-6, lit=0.6)
        for m in self.visible(s.embers):
            w.draw("ember", lerp(m.px, m.x, k), GROUND - lerp(m.py, m.y, k), glow=0.45 + 0.2 * math.sin(self.t * 6 + m.x))
        if self.plan and self.state == "play" and p.dead <= 0:
            x = s.snap(self.site())
            why = s.why_not(self.plan, x)
            w.draw(self.art.clips[f"{self.plan}/level1"].frames[0], x, GROUND + 2, flip=x < 0, alpha=0.8, lit=0.0, glow=0.4,
                   flash=0.12, tint=(4.0, 0.7, 0.6) if why else (1.4, 3.4, 1.7))
            self.words(h, why or PLANS[self.plan].hint, x - cam, GROUND + 6, RED if why else WHITE)

    def draw_player(self, w, k):
        s, p = self.sim, self.sim.player
        if p.dead > 0:
            return
        x, y = lerp(p.px, p.x, k), GROUND + 2 - lerp(p.py, p.y, k)
        inp = self.app.input
        working = self.state == "play" and inp.down("use") and (s.node_near(p.x) or s.building_near(p.x))
        if p.y > 0:
            r = "hero/air"
        elif working:                                         # the blow lands when `work` begins again
            q, frames = p.work / 0.5, self.art.clips["hero/work"].frames
            r = frames[(2 if q < 0.2 else 3 if q < 0.4 else 0 if q < 0.85 else 1) % len(frames)]
        elif p.x != p.px:
            r = self.pose("hero/run", p.walk / STRIDE["hero"])
        else:
            r = "hero/stand"
        w.draw(r, x, y, flip=p.face < 0, flash=0.3 * p.hurt, lit=self.lit)
        if p.drawn < 0.5:
            a = [a for a in s.arrows if abs(a.x - p.x) < 200]
            ax, ay = self.aim() if not a or self.state == "play" else (p.x + 1, p.y + 11)
            aim = (ax - p.x, ay - p.y - 11)
            w.draw("bow", x, y - 13, angle=math.atan2(-aim[1], aim[0]) or 1e-6)
        self.stage.lamp(x, y - 12, 5, (1.7, 1.05, 0.55))      # whoever plays must see themselves, and what stands before them

    def draw_enemy(self, w, h, e, cam, k):
        kd = KINDS[e.kind]
        x, y = lerp(e.px, e.x, k), GROUND + 2 - lerp(e.py, e.y, k)
        if kd.flies:
            r = self.pose(f"{e.kind}/fly", e.phase * 3)
        elif e.strike > 0:
            r = self.pose(f"{e.kind}/hit", min(0.99, 1 - e.strike))
        else:
            r = self.pose(f"{e.kind}/walk", e.walk / STRIDE[e.kind])
        w.draw(r, x, y - (6 if kd.flies else 0), flip=e.face < 0, flash=0.25 * e.hurt, lit=self.lit,
               tint=self.pale)
        if e.hp < e.max_hp:
            bw = int(kd.width) + 4
            left, top = x - cam - bw // 2, y - kd.height - 13
            h.rect(left, top, bw, 2, (0.12, 0.08, 0.12), 0.9)
            h.rect(left, top, max(1, round(bw * max(0, e.hp) / e.max_hp)), 2, RED)

    # ── words and bars ──
    @staticmethod
    def words(batch, s, x, y, color):
        """A line on the ground. Red would drown in the glow of the fire: it gets a dark strip."""
        if color is RED:
            w = width(batch.sheet, s)
            batch.rect(int(x - w / 2) - 3, y - 1, w + 6, 10, (0.04, 0.03, 0.06), 0.8)
        text(batch, s, x, y, color, align=0.5)

    def bar(self, h, x, y, w, f, color, back=(0.13, 0.1, 0.15)):
        h.rect(x - 1, y - 1, w + 2, 7, (0.04, 0.03, 0.06), 0.85)
        h.rect(x, y, w, 5, back)
        h.rect(x, y, round(w * max(0.0, min(1.0, f))), 5, color)
        h.rect(x, y, round(w * max(0.0, min(1.0, f))), 1, tuple(min(1, c * 1.35) for c in color))

    def draw_hud(self, h, cam):
        s, p, inp = self.sim, self.sim.player, self.app.input
        pad = inp.device == "pad"
        h.draw(self.pose("icon/ember", 0), 5, 5)
        life = s.hearth.hp / s.hearth.max_hp
        low = 0.5 + 0.5 * math.sin(self.t * 9) if life < 0.35 else 0.0   # the bar throbs when the fire is in danger
        self.bar(h, 19, 8, 90, life, (0.95, 0.5 - 0.3 * low, 0.2), back=(0.13 + 0.4 * low, 0.1, 0.15))
        h.draw(self.pose("icon/heart", 0), 5, 18)
        self.bar(h, 19, 21, 60, p.hp / p.max_hp, (0.8, 0.27, 0.3))
        x = W - 8
        for name in ("ember", "stone", "wood"):
            x -= text(h, str(getattr(s, name)), x, 8, align=1.0) + 14
            h.draw(self.pose(f"icon/{name}", 0), x, 6)
            x -= 9
        if s.phase == "day":
            left = max(0, math.ceil(DAY - s.t))
            head, sub = f"Day {s.night + 1}", f"night falls in {left}s   {label(inp, 'night')}: now"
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
        if self.state == "pause":                             # the menu needs the rest of the screen
            return
        x0 = W // 2 - 2 * 62
        for i, name in enumerate(ORDER):
            pl, x = PLANS[name], x0 + i * 62
            on, can = self.plan == name, s.wood >= pl.wood and s.stone >= pl.stone
            h.rect(x, 246, 60, 21, GOLD if on else (0.3, 0.27, 0.34), 0.9)
            h.rect(x + 1, 247, 58, 19, (0.09, 0.07, 0.11), 0.92)
            key = inp.label(f"slot{i}")
            key = f"{key} " if key and width(h.sheet, f"{key} {pl.name}") <= 53 else ""
            text(h, key + pl.name, x + 4, 248, WHITE if can else DIM)
            cost = f"{pl.wood}w" + (f" {pl.stone}s" if pl.stone else "")
            text(h, cost, x + 4, 257, GOLD if can else RED, shadow=None)
        if pad:
            text(h, label(inp, "prev"), x0 - 8, 252, DIM, align=1.0)
            text(h, label(inp, "next"), x0 + 4 * 62 + 6, 252, DIM)
        b = s.building_near(p.x)
        n = s.node_near(p.x)
        use = f"hold {label(inp, 'use')}: "
        tip, tint = None, WHITE
        if self.plan:
            tip = f"{label(inp, 'fire')}: place     {label(inp, 'cancel')}: put away"
        elif b is not None and b.hp < b.max_hp - 1:
            tip, tint = use + "repair (1 wood)", WHITE if s.wood else RED
        elif b is not None and b.level < MAX_LEVEL:
            st, em = upgrade_cost(b)
            tip = f"{label(inp, 'upgrade')}: upgrade ({st} stone, {em} ember)"
            tint = WHITE if s.stone >= st and s.ember >= em else RED
        elif n is not None:
            tip = use + ("chop" if n.kind == "tree" else "mine")
        elif s.night == 0 and s.t < 24:
            pick, fire = both(inp, *(("prev", "next") if pad else ("slot0", "slot3"))), label(inp, "fire")
            tip = (f"{both(inp, 'left', 'right')} walk, {label(inp, 'jump')} jump, {'R-stick aim, ' if pad else ''}{fire} shoot",
                   "trees and rocks stand to both sides", f"{pick} pick a building, {fire} place it")[int(s.t // 8)]
        if p.dead > 0:
            tip, tint = f"back in {math.ceil(p.dead)}", WHITE
        if tip:
            self.words(h, tip, W / 2, 235, tint)
        for t, x, y, age, col in self.notes:
            text(h, t, x - cam, y - 16 * (1 - math.exp(-3 * age)), col, align=0.5, alpha=min(1.0, 3 * (1.4 - age)))
        if self.banner[1] > 0:
            text(h, self.banner[0], W / 2, 62, self.banner[2], align=0.5, scale=3, alpha=min(1.0, self.banner[1]))
        if not pad:
            self.top.draw("cursor", *inp.mouse)
        elif self.point and self.plan is None and p.dead <= 0 and (any(inp.stick("right")) or p.drawn < 1):
            x, y = (lerp(a, b, self.alpha) for a, b in zip(self.point0, self.point))   # it moves as smoothly as the player
            self.top.draw("cursor", x - cam, GROUND - y)

    def draw_menu(self, h, menu, y, back):
        """Submenus take the whole screen. back: what Esc does at the top."""
        if menu.child is not None:
            h.rect(0, 0, W, H, (0.03, 0.02, 0.06), 0.76)
            y = (H - 16 - menus.deepest(menu).height) // 2
        menu.draw(h, W / 2, y)
        text(h, menus.footer(menu, self.app.input, back), W / 2, 256, DIM, align=0.5)

    def draw_pause(self, h, cam):
        menu = self.menus["pause"]
        if menu.child is None:
            self.draw_hud(h, cam)
            h.rect(0, 0, W, H, (0.03, 0.02, 0.06), 0.68)
            text(h, "Paused", W / 2, 72, GOLD, align=0.5, scale=3)
            kept = f"saved at the dawn of day {self.dawn}" if self.mine else "the run is saved at every dawn"
            text(h, "this run could not be saved" if self.saves.failed() else kept, W / 2, 240,
                 RED if self.saves.failed() else DIM, align=0.5)
        self.draw_menu(h, menu, 84, "resume")

    def draw_title(self, h, cam):
        menu = self.menus["title"]
        if menu.child is None:
            text(h, "EMBERHOLD", W / 2, 40, GOLD, align=0.5, scale=5)
            text(h, "keep the fire alive for ten nights", W / 2, 86, align=0.5)
            if self.saved is not None and menu.items[menu.at].label == "New game":
                text(h, "the saved run stays until your first dawn", W / 2, 240, DIM, align=0.5)
            elif self.saves.unreadable:
                text(h, "there is a saved run, but it can't be read", W / 2, 240, DIM, align=0.5)
        self.draw_menu(h, menu, 82, "quit")

    def draw_end(self, h, cam):
        s, won, inp = self.sim, self.state == "won", self.app.input
        h.rect(0, 0, W, H, (0.03, 0.02, 0.06), 0.55)
        text(h, "The fire still burns" if won else "The fire is out", W / 2, 80, GOLD if won else RED, align=0.5, scale=3)
        when = f"{s.night} nights held" if won else f"it went out on night {s.night}"
        text(h, f"{when}, {s.kills} enemies felled", W / 2, 118, align=0.5)
        text(h, f"{label(inp, 'ok')}: {'hold on, without end' if won else 'light it again'}     {label(inp, 'leave')}: title",
             W / 2, 140, DIM, align=0.5)
