"""The rules, without graphics, sound or a clock: Sim.step(cmd, dt) advances the world by one tick.

Units are pixels and seconds; x grows to the right with the hearth at 0, y is the height above the ground.
What happens is reported in `events` as tuples (name, x, y, *extra); the view drains them for sound and particles."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

GRID = 16
EDGE = 1000                       # the world runs from -EDGE to EDGE
SPAWN = 760
REACH = 150                       # how far from the player one can build
CLEAR = 40                        # no building this close to the hearth
DAY = 60.0
NIGHTS = 10
ARROW_G = 260.0


@dataclass(frozen=True)
class Kind:
    hp: float
    speed: float
    damage: float
    every: float                  # seconds between blows
    width: float
    height: float
    cost: int                     # share of a night's budget
    ember: int
    first: int                    # first night it appears
    flies: bool = False


KINDS = {
    "raider": Kind(30, 30, 8, 0.9, 10, 18, 2, 1, 1),
    "runner": Kind(16, 64, 5, 0.6, 10, 12, 2, 1, 2),
    "bat": Kind(14, 48, 5, 0.8, 10, 8, 3, 1, 3, True),
    "brute": Kind(130, 18, 28, 1.6, 18, 28, 7, 4, 4),
    "warlord": Kind(620, 15, 45, 1.8, 26, 40, 0, 25, 5),
}


@dataclass(frozen=True)
class Plan:
    name: str
    wood: int
    stone: int
    hp: float
    solid: bool
    hint: str


PLANS = {
    "wall": Plan("Wall", 8, 0, 130, True, "blocks the way"),
    "tower": Plan("Tower", 20, 8, 110, True, "shoots on its own"),
    "spikes": Plan("Spikes", 6, 0, 60, False, "hurt what walks over them"),
    "brazier": Plan("Brazier", 6, 6, 70, False, "towers nearby shoot faster"),
}
ORDER = tuple(PLANS)
MAX_LEVEL = 3


def upgrade_cost(b):
    """(stone, ember) for the next level."""
    return 6 * b.level, 5 * b.level


@dataclass
class Cmd:
    """The player's wishes for one tick."""
    move: int = 0
    jump: bool = False
    shoot: bool = False
    aim: tuple = (100.0, 10.0)    # world x, height
    use: bool = False             # held: chop, mine, repair
    upgrade: bool = False
    build: str | None = None      # place this plan at the aim
    skip: bool = False            # call the night early


@dataclass
class Body:
    x: float
    y: float = 0.0
    px: float = 0.0               # position before this tick, for smooth drawing
    py: float = 0.0
    hp: float = 1.0
    max_hp: float = 1.0
    face: int = 1
    hurt: float = 0.0             # flash after a blow, 1 → 0
    cool: float = 0.0
    walk: float = 0.0             # distance walked: drives the leg animation

    def __post_init__(self):
        self.px, self.py = self.x, self.y


@dataclass
class Player(Body):
    vy: float = 0.0
    dead: float = 0.0             # seconds until back on their feet
    work: float = 0.0
    drawn: float = 9.0            # seconds since the last shot


@dataclass
class Enemy(Body):
    kind: str = "raider"
    push: float = 0.0
    strike: float = 0.0           # attack animation, 1 → 0
    phase: float = 0.0


@dataclass
class Building(Body):
    plan: str = "wall"
    level: int = 1


@dataclass
class Node(Body):
    kind: str = "tree"            # or "rock"
    left: int = 4
    variant: int = 0


@dataclass
class Arrow:
    x: float
    y: float
    vx: float
    vy: float
    damage: float
    px: float = 0.0
    py: float = 0.0
    life: float = 3.0


@dataclass
class Ember:
    x: float
    y: float
    vx: float
    vy: float
    life: float = 40.0
    px: float = 0.0
    py: float = 0.0


@dataclass
class Sim:
    seed: int = 0
    phase: str = "day"            # day, night, lost
    night: int = 0                # nights begun
    t: float = 0.0                # seconds into the phase
    wood: int = 24
    stone: int = 8
    ember: int = 0
    kills: int = 0
    won: bool = False
    events: list = field(default_factory=list)

    def __post_init__(self):
        self.rng = random.Random(self.seed)
        self.player = Player(-26.0, hp=100, max_hp=100)
        self.hearth = Body(0.0, hp=300, max_hp=300)
        self.enemies: list[Enemy] = []
        self.buildings: list[Building] = []
        self.arrows: list[Arrow] = []
        self.embers: list[Ember] = []
        self.queue: list[tuple] = []                          # (time, kind, side), soonest last
        self.nodes: list[Node] = []
        for side in (-1, 1):
            x = 170.0
            while x < EDGE - 60:
                x += self.rng.uniform(22, 62)
                rock = self.rng.random() < 0.3
                self.nodes.append(Node(side * x, kind="rock" if rock else "tree", left=5 if rock else 4,
                                       variant=self.rng.randrange(3)))
        self.sides = self.next_sides()

    def say(self, name, x, y, *extra):
        self.events.append((name, x, y, *extra))

    # ── nights ──
    def next_sides(self):
        """Where the coming night attacks from: one side on the first two nights, then mostly both."""
        n = self.night + 1
        if n <= 2:
            return (self.rng.choice((-1, 1)),)
        return (-1, 1)

    def plan_night(self, n):
        budget, out = 6 + 5 * n + int(1.25 * n * n), []
        kinds = [k for k, v in KINDS.items() if v.cost and v.first <= n]
        while budget > 0:
            k = self.rng.choice(kinds)
            if KINDS[k].cost > budget:
                k = "raider"
            budget -= KINDS[k].cost
            out.append(k)
        span = min(50.0, 16 + 3.5 * n)
        waves = 1 + min(3, n // 2)                            # enemies come in bunches with a breath between
        q = []
        for i, k in enumerate(out):
            w = i % waves
            q.append((2 + span * w / waves + self.rng.uniform(0, 0.55) * span / waves, k, self.rng.choice(self.sides)))
        if n % 5 == 0:
            q.append((span * 0.6, "warlord", self.rng.choice(self.sides)))
        return sorted(q, reverse=True)

    def begin_night(self):
        self.night += 1
        self.phase, self.t = "night", 0.0
        self.queue = self.plan_night(self.night)
        self.say("night", 0, 0, self.night)

    def begin_day(self):
        self.phase, self.t = "day", 0.0
        self.hearth.hp = min(self.hearth.max_hp, self.hearth.hp + 60)
        self.player.hp = self.player.max_hp
        self.sides = self.next_sides()
        for nd in self.nodes:                                 # the forest grows back slowly
            if nd.left == 0 and self.rng.random() < 0.4:
                nd.left = 5 if nd.kind == "rock" else 4
        if self.night >= NIGHTS and not self.won:
            self.won = True
            self.say("won", 0, 0)
        self.say("day", 0, 0, self.night)

    # ── one tick ──
    def step(self, cmd: Cmd, dt: float):
        self.fade(dt)
        if self.phase == "lost":
            return
        self.t += dt
        if self.phase == "day":
            if self.t >= DAY or cmd.skip:
                self.begin_night()
        else:
            while self.queue and self.queue[-1][0] <= self.t:
                _, kind, side = self.queue.pop()
                self.spawn(kind, side)
            if not self.queue and not self.enemies:
                self.begin_day()
        self.step_player(cmd, dt)
        self.step_buildings(dt)
        self.bury()                                           # at once, so that the dead neither strike nor draw fire
        self.step_enemies(dt)
        self.step_arrows(dt)
        self.bury()
        self.step_embers(dt)
        if self.hearth.hp <= 0:
            self.hearth.hp = 0
            self.phase = "lost"
            self.say("lost", 0, 0)

    def fade(self, dt):
        """The flash after a blow dies away, even once the game is lost."""
        for things, rate in (((self.player, self.hearth, *self.buildings), 5), (self.enemies, 6), (self.nodes, 4)):
            for b in things:
                if b.hurt:
                    b.hurt = max(0.0, b.hurt - rate * dt)

    def spawn(self, kind, side):
        k = KINDS[kind]
        hp = k.hp * (1 + 0.12 * max(0, self.night - 1))
        y = self.rng.uniform(34, 62) if k.flies else 0.0
        e = Enemy(side * (SPAWN + self.rng.uniform(0, 30)), y, hp=hp, max_hp=hp, face=-side, kind=kind,
                  phase=self.rng.uniform(0, 6.28))
        self.enemies.append(e)
        if kind == "warlord":
            self.say("warlord", e.x, 0)
        return e

    # ── the player ──
    def step_player(self, cmd, dt):
        p = self.player
        p.px, p.py = p.x, p.y
        p.cool = max(0.0, p.cool - dt)
        p.drawn += dt
        if p.dead > 0:
            p.dead -= dt
            if p.dead <= 0:
                p.dead, p.hp, p.x, p.y, p.vy = 0.0, p.max_hp, -20.0, 0.0, 0.0
                p.px, p.py = p.x, p.y
                self.say("revive", p.x, 10)
            return
        if cmd.move:
            p.face = cmd.move
            p.x = max(-EDGE, min(EDGE, p.x + cmd.move * 95 * dt))
            p.walk += 95 * dt
        if cmd.jump and p.y == 0:
            p.vy = 190.0
            self.say("jump", p.x, 0)
        if p.y > 0 or p.vy > 0:
            p.vy -= 620 * dt
            p.y = max(0.0, p.y + p.vy * dt)
            if p.y == 0:
                p.vy = 0.0
                self.say("land", p.x, 0)
        if abs(p.x) < 60 and self.phase == "day":
            p.hp = min(p.max_hp, p.hp + 12 * dt)              # the fire's warmth
        if cmd.shoot and p.cool == 0:
            self.loose(p.x, p.y + 11, cmd.aim, 12.0, 330.0)
            p.cool, p.drawn = 0.36, 0.0
            p.face = 1 if cmd.aim[0] >= p.x else -1
        if cmd.build:
            self.build(cmd.build, cmd.aim[0])
        b = self.building_near(p.x)
        if cmd.upgrade and b is not None:
            self.upgrade(b)
        if cmd.use:
            p.work += dt
            if p.work >= 0.5:
                p.work = 0.0
                self.work(b)
        else:
            p.work = 0.3                                      # the first blow lands quickly

    def work(self, b):
        """One blow of the tool: repair a damaged building nearby, else chop or mine."""
        p = self.player
        if b is not None and b.hp < b.max_hp and self.wood > 0:
            self.wood -= 1
            b.hp = min(b.max_hp, b.hp + 30)
            self.say("repair", b.x, 10)
            return
        nd = self.node_near(p.x)
        if nd is None:
            if b is not None and b.hp < b.max_hp:
                self.say("denied", b.x, 30, "not enough wood")
            return
        p.face = 1 if nd.x >= p.x else -1
        nd.left -= 1
        nd.hurt = 1.0
        if nd.kind == "tree":
            self.wood += 2
            self.say("chop", nd.x, 8, nd.left == 0)
        else:
            self.stone += 1
            self.say("mine", nd.x, 6, nd.left == 0)

    def node_near(self, x, reach=20):
        near = [n for n in self.nodes if n.left > 0 and abs(n.x - x) < reach]
        return min(near, key=lambda n: abs(n.x - x)) if near else None

    def building_near(self, x, reach=18):
        near = [b for b in self.buildings if abs(b.x - x) < reach]
        return min(near, key=lambda b: abs(b.x - x)) if near else None

    def loose(self, x, y, aim, damage, speed, friendly_lead=0.0):
        """An arrow towards aim, raised so that it falls onto it (or at 45° if that is out of range)."""
        dx, dy = aim[0] + friendly_lead - x, aim[1] - y
        d = max(1.0, abs(dx))
        k = ARROW_G * d * d / (2 * speed * speed)
        disc = d * d - 4 * k * (k + dy)                       # k·tan² − d·tan + (k + dy) = 0, the flatter root
        tan = (d - math.sqrt(disc)) / (2 * k) if disc >= 0 else 1.0
        c = 1 / math.sqrt(1 + tan * tan)
        self.arrows.append(Arrow(x, y, math.copysign(speed * c, dx), speed * c * tan, damage, x, y))
        self.say("shoot", x, y)

    # ── buildings ──
    @staticmethod
    def snap(x):
        return math.floor(x / GRID) * GRID + GRID / 2

    def why_not(self, plan, x):
        """None if `plan` can be built at x, else the reason."""
        x, pl = self.snap(x), PLANS[plan]
        if abs(x) < CLEAR:
            return "too close to the hearth"
        if abs(x - self.player.x) > REACH:
            return "too far away"
        if abs(x) > EDGE - 40:
            return "the edge of the world"
        if any(abs(b.x - x) < GRID for b in self.buildings):
            return "something stands there"
        if any(abs(e.x - x) < GRID and e.y < 20 for e in self.enemies):
            return "enemies in the way"
        if any(n.left > 0 and abs(n.x - x) < 14 for n in self.nodes):
            return "clear the ground first"
        if self.wood < pl.wood or self.stone < pl.stone:
            return "not enough " + ("wood" if self.wood < pl.wood else "stone")
        return None

    def build(self, plan, x):
        why = self.why_not(plan, x)
        if why:
            self.say("denied", x, 20, why)
            return None
        pl = PLANS[plan]
        self.wood -= pl.wood
        self.stone -= pl.stone
        b = Building(self.snap(x), hp=pl.hp, max_hp=pl.hp, plan=plan, face=1 if x > 0 else -1)
        self.buildings.append(b)
        self.say("build", b.x, 8)
        return b

    def upgrade(self, b):
        stone, ember = upgrade_cost(b)
        why = ("already at its best" if b.level >= MAX_LEVEL else "not enough stone" if self.stone < stone
               else "not enough ember" if self.ember < ember else None)
        if why:
            self.say("denied", b.x, 30, why)
            return False
        self.stone -= stone
        self.ember -= ember
        b.level += 1
        b.max_hp = PLANS[b.plan].hp * (1 + 0.7 * (b.level - 1))
        b.hp = b.max_hp
        self.say("upgrade", b.x, 16)
        return True

    def step_buildings(self, dt):
        fires = [b.x for b in self.buildings if b.plan == "brazier"]
        for b in self.buildings:
            if b.plan == "tower":
                warm = any(abs(f - b.x) < 80 for f in fires)
                b.cool -= dt * (1.5 if warm else 1.0)
                if b.cool <= 0:
                    reach = 200 + 20 * b.level
                    foes = [e for e in self.enemies if abs(e.x - b.x) < reach]
                    if foes:
                        e = min(foes, key=lambda e: abs(e.x - b.x))
                        k = KINDS[e.kind]
                        speed = 300.0
                        going = -math.copysign(k.speed, e.x) if not self.blocked(e) else 0.0
                        self.loose(b.x, 36, (e.x, e.y + k.height * 0.5), 5.0 + 4 * b.level, speed,
                                   going * abs(e.x - b.x) / speed)
                        b.face = 1 if e.x > b.x else -1
                        b.cool = 1.15
                    else:
                        b.cool = 0.1
            elif b.plan == "spikes":
                for e in self.enemies:
                    if e.y < 4 and abs(e.x - b.x) < 8 + KINDS[e.kind].width / 2:
                        d = (9 + 7 * b.level) * dt
                        self.damage(e, d, quiet=True)
                        b.hp -= d * 0.35
        self.raze()

    def raze(self):
        for b in self.buildings:
            if b.hp <= 0:
                self.say("razed", b.x, 8, b.plan)
        self.buildings = [b for b in self.buildings if b.hp > 0]

    # ── enemies ──
    def blocked(self, e):
        """The building an enemy on foot is standing against, on its way to the hearth."""
        if KINDS[e.kind].flies:
            return None
        s = 1 if e.x > 0 else -1
        half = 8 + KINDS[e.kind].width / 2
        for b in self.buildings:
            if PLANS[b.plan].solid and b.x * s > 0 and 0 <= (e.x - b.x) * s <= half + 1:
                return b
        return None

    def step_enemies(self, dt):
        p = self.player
        for e in self.enemies:
            k = KINDS[e.kind]
            e.px, e.py = e.x, e.y
            e.cool = max(0.0, e.cool - dt)
            e.strike = max(0.0, e.strike - 3 * dt)
            e.phase += dt
            goal = 0.0
            near = p.dead <= 0 and abs(p.x - e.x) < k.width / 2 + 9 and p.y < e.y + k.height and e.y < p.y + 20
            if k.flies and p.dead <= 0 and abs(p.x - e.x) < 130:
                goal = p.x
            target = None
            if near:
                target = p
            elif abs(e.x) < 14 + k.width / 2:
                target = self.hearth
            else:
                target = self.blocked(e)
            if target is None or (k.flies and target is not p and abs(e.x - goal) > 6):
                e.face = 1 if goal > e.x else -1
                e.x += e.face * k.speed * dt
                e.walk += k.speed * dt
            elif e.cool == 0:
                e.cool, e.strike = k.every, 1.0
                e.face = 1 if target.x > e.x else -1
                self.hit(target, k.damage * (1 + 0.06 * (self.night - 1)))
            if e.push * e.x < 0 and self.blocked(e):
                e.push = 0.0                                  # an arrow from outside can't knock it through the wall
            if e.push:
                e.x += e.push * dt
                e.push *= math.exp(-9 * dt)
                if abs(e.push) < 1:
                    e.push = 0.0
            if k.flies:                                       # swoop down close to the goal
                low = 8.0 if abs(e.x - goal) < 50 else 46.0
                e.y += (low + 6 * math.sin(e.phase * 3) - e.y) * min(1.0, 2.2 * dt)
        self.raze()

    def bury(self):
        """Takes the dead off the field and leaves their embers."""
        dead = [e for e in self.enemies if e.hp <= 0]
        if dead:
            self.enemies = [e for e in self.enemies if e.hp > 0]
            for e in dead:
                self.kills += 1
                self.say("kill", e.x, e.y + KINDS[e.kind].height / 2, e.kind)
                for _ in range(KINDS[e.kind].ember):
                    self.embers.append(Ember(e.x, e.y + 8, self.rng.uniform(-40, 40), self.rng.uniform(60, 130)))

    def hit(self, target, damage):
        target.hp -= damage
        target.hurt = 1.0
        if target is self.player:
            self.say("ouch", target.x, target.y + 10)
            if target.hp <= 0:
                target.hp, target.dead = 0, 4.0
                self.hearth.hp -= 40                          # the hearth pays for the return
                self.say("fall", target.x, 8)
        elif target is self.hearth:
            self.say("hearth", 0, 10)
        else:
            self.say("bash", target.x, 10)

    def damage(self, e, amount, push=0.0, quiet=False):
        e.hp -= amount
        if not quiet:
            e.hurt = 1.0
            e.push += push / max(1.0, KINDS[e.kind].width / 10) ** 2
            self.say("hit", e.x, e.y + KINDS[e.kind].height / 2, e.kind)

    # ── things in the air ──
    def step_arrows(self, dt):
        keep = []
        for a in self.arrows:
            a.px, a.py = a.x, a.y
            a.vy -= ARROW_G * dt
            a.x += a.vx * dt
            a.y += a.vy * dt
            a.life -= dt
            lo, hi = min(a.px, a.x), max(a.px, a.x)
            struck = None
            for e in self.enemies:
                k = KINDS[e.kind]
                if e.hp > 0 and lo - k.width / 2 <= e.x <= hi + k.width / 2 and e.y - 2 <= a.y <= e.y + k.height + 2:
                    if struck is None or abs(e.x - a.px) < abs(struck.x - a.px):
                        struck = e
            if struck is not None:
                self.damage(struck, a.damage, math.copysign(55, a.vx))
            elif a.y <= 0:
                self.say("thud", a.x, 0)
            elif a.life > 0:
                keep.append(a)
        self.arrows = keep

    def step_embers(self, dt):
        p, keep = self.player, []
        for m in self.embers:
            m.px, m.py = m.x, m.y
            m.life -= dt
            dx, dy = p.x - m.x, p.y + 8 - m.y
            d = math.hypot(dx, dy)
            if p.dead <= 0 and d < 70:
                m.vx += dx / max(d, 1) * 900 * dt
                m.vy += dy / max(d, 1) * 900 * dt
                m.vx *= math.exp(-3 * dt)
                m.vy *= math.exp(-3 * dt)
            else:
                m.vy -= 300 * dt
            m.x += m.vx * dt
            m.y += m.vy * dt
            if m.y < 2:
                m.y, m.vy = 2.0, abs(m.vy) * 0.3
                m.vx *= math.exp(-6 * dt)
            if p.dead <= 0 and d < 11:
                self.ember += 1
                self.say("ember", m.x, m.y)
            elif m.life > 0:
                keep.append(m)
        self.embers = keep

    # ── for the view ──
    def darkness(self):
        """0 at noon … 1 in the night."""
        if self.phase != "day":
            return min(1.0, 0.75 + self.t / 12)
        dawn = max(0.0, 1 - self.t / 6) if self.night else 0.0
        dusk = max(0.0, (self.t - (DAY - 12)) / 12) * 0.75
        return min(1.0, max(dawn, dusk))

    def remaining(self):
        return len(self.queue) + len(self.enemies)
