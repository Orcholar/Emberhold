"""The rules, without a window or GPU."""

import pytest

from emberhold.bot import SLOTS, Bot, play
from emberhold.sim import DAY, KINDS, NIGHTS, PLANS, Building, Cmd, Node, Sim, upgrade_cost

DT = 1 / 60


def run(s, cmd=None, seconds=1.0):
    seen = []
    for _ in range(round(seconds / DT)):
        s.step(cmd or Cmd(), DT)
        seen += s.events
        s.events.clear()
    return [e[0] for e in seen]


def put(s, plan, x):
    b = Building(s.snap(x), hp=PLANS[plan].hp, max_hp=PLANS[plan].hp, plan=plan)
    s.buildings.append(b)
    return b


def night(s, kind, x):
    """Night with a single enemy at x."""
    s.phase, s.night, s.queue = "night", 1, [(1e9, "raider", 1)]
    e = s.spawn(kind, 1 if x > 0 else -1)
    e.x = e.px = x
    return e


def test_same_seed_same_game():
    a, b = play(3, nights=2)[0], play(3, nights=2)[0]
    assert (a.kills, a.wood, a.stone, a.ember, a.player.x) == (b.kills, b.wood, b.stone, b.ember, b.player.x)


def test_gathering_empties_a_tree():
    s = Sim(1)
    n = next(n for n in s.nodes if n.kind == "tree")
    s.player.x, wood = n.x, s.wood
    s.nodes = [n]
    names = run(s, Cmd(use=True), 4)
    assert n.left == 0 and s.wood == wood + 8 and names.count("chop") == 4


def test_building_rules_and_cost():
    s = Sim(1)
    s.wood = 100
    s.player.x = 60
    s.nodes = []
    assert s.why_not("wall", 10) == "too close to the hearth"
    assert s.why_not("wall", 500) == "too far away"
    b = s.build("wall", 70)
    assert b.x == 72 and s.wood == 100 - PLANS["wall"].wood
    assert s.why_not("spikes", 72) == "something stands there"
    s.stone = 0
    assert s.why_not("tower", 100) == "not enough stone" and s.build("tower", 100) is None


def test_upgrade_raises_and_stops_at_the_top():
    s = Sim(1)
    b = put(s, "wall", 72)
    s.stone = s.ember = 100
    cost = upgrade_cost(b)
    assert s.upgrade(b) and b.level == 2 and b.hp == b.max_hp > PLANS["wall"].hp
    assert (s.stone, s.ember) == (100 - cost[0], 100 - cost[1])
    assert s.upgrade(b) and not s.upgrade(b)


@pytest.mark.parametrize("side", (-1, 1))
@pytest.mark.parametrize("kind", [k for k in KINDS if not KINDS[k].flies])
def test_a_wall_stops_everything_on_foot(kind, side):
    s = Sim(1)
    s.player.x = -side * 300
    w = put(s, "wall", side * 104)
    e = night(s, kind, side * 160)
    names = run(s, seconds=5)
    assert w.hp < w.max_hp and "bash" in names
    if w in s.buildings:
        assert e.x * side > w.x * side


def test_bats_fly_over_walls_to_the_hearth():
    s = Sim(1)
    s.player.x = -400
    w = put(s, "wall", 104)
    night(s, "bat", 200)
    assert "hearth" in run(s, seconds=8) and w.hp == w.max_hp


@pytest.mark.parametrize("dist", (20, 60, 150, 260, 350))
@pytest.mark.parametrize("side", (-1, 1))
def test_arrows_land_where_aimed(dist, side):
    s = Sim(1)
    s.player.x = 0
    e = night(s, "brute", side * dist)
    for _ in range(100):
        e.x = side * dist
        s.step(Cmd(shoot=not s.arrows and e.hp == e.max_hp, aim=(side * dist, 14)), DT)
    assert e.hp < e.max_hp


def test_tower_defends_alone():
    s = Sim(1)
    s.player.x = -400
    put(s, "tower", 72)
    night(s, "raider", 300)
    assert "kill" in run(s, seconds=8)


def test_spikes_hurt_and_wear():
    s = Sim(1)
    s.player.x = -400
    sp = put(s, "spikes", 104)
    e = night(s, "brute", 130)
    run(s, seconds=3)
    assert e.hp < e.max_hp and sp.hp < sp.max_hp


def test_death_costs_the_hearth_and_ends():
    s = Sim(1)
    s.player.x, s.player.hp = 300, 1
    night(s, "raider", 302)
    run(s, seconds=0.5)
    assert s.player.dead > 0 and s.hearth.hp == s.hearth.max_hp - 40
    s.enemies.clear()
    run(s, seconds=4)
    assert s.player.dead == 0 and s.player.hp > 0 and abs(s.player.x) < 60


def test_the_game_is_lost_with_the_hearth_and_then_stands_still():
    s = Sim(1)
    s.player.x, s.hearth.hp = -400, 1
    night(s, "raider", 30)
    assert "lost" in run(s, seconds=3) and s.phase == "lost"
    t = s.t
    run(s, seconds=1)
    assert s.t == t


def test_day_turns_to_night_and_back():
    s = Sim(1)
    assert "night" in run(s, seconds=DAY + 0.1) and s.phase == "night" and s.night == 1
    s.queue.clear()
    s.enemies.clear()
    assert "day" in run(s, seconds=0.1)
    s.step(Cmd(skip=True), DT)
    assert s.phase == "night" and s.night == 2


def test_surviving_ten_nights_wins_once_and_goes_on():
    s = Sim(1)
    s.night, s.phase = NIGHTS, "night"
    assert "won" in run(s, seconds=0.1)
    s.phase, s.night, s.queue = "night", NIGHTS + 1, []
    assert "won" not in run(s, seconds=0.1) and s.phase == "day"


def test_nights_grow_and_warlords_come_every_fifth():
    s = Sim(1)
    cost = [sum(KINDS[k].cost for _, k, _ in s.plan_night(n)) for n in range(1, 13)]
    assert cost == sorted(cost)
    for n in range(1, 13):
        q = s.plan_night(n)
        assert sum(k == "warlord" for _, k, _ in q) == (n % 5 == 0)
        assert all(KINDS[k].first <= n for _, k, _ in q) and q == sorted(q, reverse=True)


@pytest.mark.parametrize("side", (-1, 1))
@pytest.mark.parametrize("kind", [k for k in KINDS if not KINDS[k].flies])
def test_arrows_from_outside_dont_knock_enemies_through_a_wall(kind, side):
    s = Sim(1)
    s.player.x = -side * 400
    w = put(s, "wall", side * 136)
    e = night(s, kind, side * 160)
    w.hp = w.max_hp = e.hp = 1e6
    for _ in range(40):
        s.damage(e, 1, -side * 55)
        run(s, seconds=0.3)
    assert e.x * side > w.x * side and s.hearth.hp == s.hearth.max_hp


def test_arrows_still_knock_enemies_back():
    s = Sim(1)
    s.player.x = -400
    put(s, "wall", 136)
    e = night(s, "raider", 145)
    s.damage(e, 1, 55)
    run(s, seconds=0.1)
    assert e.x > 147


@pytest.mark.parametrize("how", ("arrow", "spikes"))
def test_the_dead_dont_strike(how):
    s = Sim(1)
    s.player.x = -400
    e = night(s, "raider", 10)
    e.hp, e.cool, names = 0.01, 9.0, []
    if how == "arrow":
        s.loose(-20, 9, (10, 9), 12, 330)
        while "hit" not in names:
            names += run(s, seconds=DT)
    else:
        put(s, "spikes", 10)
    e.cool = 0.0                                              # it would strike on the very next tick
    names += run(s, seconds=0.5)
    assert "kill" in names and "hearth" not in names


def test_flashes_fade_even_after_the_end():
    s = Sim(1)
    s.nodes[0].hurt = 1.0
    run(s, seconds=0.1)
    assert 0 < s.nodes[0].hurt < 1
    s.phase, s.hearth.hurt = "lost", 1.0
    run(s, seconds=0.5)
    assert s.nodes[0].hurt == s.hearth.hurt == 0


def test_repair_without_wood_says_why():
    s = Sim(1)
    s.wood, s.nodes, s.player.x = 0, [], 72
    put(s, "wall", 72).hp = 10
    assert "denied" in run(s, Cmd(use=True), 0.6)


def test_the_bot_doesnt_touch_the_worlds_dice():
    s = Sim(1)
    s.player.x = -60
    night(s, "raider", 100)
    bot, before = Bot(1.0), s.rng.getstate()
    assert any(bot(s).shoot for _ in range(100)) and s.rng.getstate() == before


def test_the_bot_clears_the_ground_it_wants_to_build_on():
    s = Sim(1)
    s.sides, s.wood, s.stone = (1,), 100, 0
    for plan, x in SLOTS[:-1]:
        put(s, plan, x)
    s.player.x, s.nodes = 150, [Node(194, kind="tree", left=4)]
    bot = Bot(1.0)
    for _ in range(60 * 8):
        s.step(bot(s), DT)
    assert any(b.x == s.snap(SLOTS[-1][1]) for b in s.buildings)
