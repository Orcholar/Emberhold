"""Playing with a gamepad: aiming, building, prompts, rumble. The mouse must notice nothing of it."""

import math
import sys
import types

import pytest

from emberhold.aim import FAR, aim_at, shift
from emberhold.game import GROUND, Emberhold
from emberhold.menus import both
from emberhold.sim import KINDS, REACH, Cmd, Sim

DT = 1 / 60


@pytest.fixture
def play(fresh, tap):
    app, g = fresh
    tap("enter")
    g.sim.nodes = []
    app.input.device = "pad"
    return app, g, tap


def hold(app, g, ticks, *keys, **sticks):
    for k in keys:
        app.input.key_down(k)
    app.input.sticks |= {k: v for k, v in sticks.items()}
    app.headless(g, ticks, draw=False)
    for k in keys:
        app.input.key_up(k)
    for k in sticks:
        app.input.sticks[k] = (0.0, 0.0)


# ── aiming ──
@pytest.mark.parametrize("angle", range(0, 360, 15))
@pytest.mark.parametrize("push", [0.3, 1.0])
def test_an_arrow_flies_where_the_stick_points(angle, push):
    s = Sim(0)
    a = math.radians(angle)
    x, y = aim_at(s, (push * math.cos(a), -push * math.sin(a)))
    p = s.player
    if y > 3:                                                 # not cut short by the ground
        assert math.atan2(y - p.y - 11, x - p.x) == pytest.approx(math.atan2(math.sin(a), math.cos(a)), abs=1e-6)
    s.step(Cmd(shoot=True, aim=(x, y)), 0.0)
    near = 1e9
    arrow = s.arrows[0]
    for _ in range(600):
        near = min(near, math.hypot(arrow.x - x, arrow.y - y))
        s.step(Cmd(), 1 / 600)
    assert near < 4
    assert math.hypot(x - p.x, y - p.y - 11) <= FAR + 0.01


def test_the_aim_leans_to_an_enemy_near_the_line_only():
    s = Sim(0)
    s.phase, s.night, s.queue = "night", 1, [(1e9, "raider", 1)]
    e = s.spawn("raider", 1)
    e.x = s.player.x + 140
    middle = (e.x, KINDS["raider"].height / 2)
    assert aim_at(s, (1.0, -0.1)) == middle                   # some 6 degrees off
    assert aim_at(s, (1.0, -0.7)) != middle
    assert aim_at(s, (-1.0, 0.0))[0] < s.player.x             # never behind one's back
    e.x = s.player.x + 400
    assert aim_at(s, (1.0, -0.1)) != middle and aim_at(s, (1.0, -0.1))[0] < s.player.x + 200   # too far to help
    bat = s.spawn("bat", 1)
    bat.x, bat.y = s.player.x + 90, 90.0
    assert aim_at(s, (0.7, -0.7)) == (bat.x, 90 + KINDS["bat"].height / 2)


def test_of_two_in_line_the_nearer_one():
    s = Sim(0)
    for d in (160, 60):
        s.spawn("raider", 1).x = s.player.x + d
    assert aim_at(s, (1.0, 0.0))[0] == s.player.x + 60


def test_with_the_stick_at_rest_it_aims_where_the_player_looks():
    s = Sim(0)
    for face in (-1, 1):
        s.player.face = face
        assert (aim_at(s, (0.0, 0.0))[0] - s.player.x) * face > 60


# ── playing ──
def test_walk_jump_and_shoot(play):
    app, g, tap = play
    x = g.sim.player.x
    hold(app, g, 30, "pad_l_right", left=(1.0, 0.0))
    assert g.sim.player.x == pytest.approx(x + 47.5, abs=2)
    tap("pad_left")
    assert g.sim.player.face == -1
    hold(app, g, 5, "pad_a")
    assert g.sim.player.y > 5
    app.headless(g, 60, draw=False)
    hold(app, g, 1, "pad_rt", right=(-0.9, -0.3))
    a, = g.sim.arrows
    assert a.vx < 0 < a.vy and g.sim.player.face == -1


@pytest.mark.parametrize("place", ["pad_a", "pad_rt"])
def test_a_building_goes_where_the_ghost_stands(play, place):
    app, g, tap = play
    g.sim.player.x = g.sim.player.px = 100.0
    tap("pad_rb")
    assert g.plan == "wall"
    tap("pad_rb", "pad_lb")
    assert g.plan == "wall"
    first = g.site()
    assert 20 < first - 100 < 60                              # in front of the player
    hold(app, g, 20, right=(1.0, 0.0))
    assert g.site() > first + 40
    want = g.sim.snap(g.site())
    hold(app, g, 5, place)
    assert [b.x for b in g.sim.buildings] == [want]
    assert g.sim.player.y == 0 and not g.sim.arrows           # it neither jumps nor shoots
    tap("pad_b")
    assert g.plan is None and g.state == "play"
    tap("pad_rb")
    assert g.site() == first                                  # taken out anew, it is back in front


def test_the_ghost_stays_within_reach():
    for x in (-500.0, -7.9, 0.0, 333.3):
        for push in (-1, 1):
            assert abs(Sim.snap(x + shift(0, push, 100)) - x) <= REACH


def test_start_pauses_with_a_building_in_hand_and_back_calls_the_night(play):
    app, g, tap = play
    tap("pad_rb", "pad_start")
    assert g.state == "pause"
    tap("pad_a")
    assert g.state == "play" and g.sim.phase == "day" and not g.sim.buildings
    tap("pad_back")
    assert g.sim.phase == "night"


def test_the_whole_way_from_the_end_screen_by_pad(play):
    app, g, tap = play
    g.sim.hearth.hp = 0
    app.headless(g, 1, draw=False)
    tap("pad_a")                                              # may still be held from the fight
    assert g.state == "lost"
    tap("pad_start")
    assert g.state == "play"
    g.sim.hearth.hp = 0
    app.headless(g, 1, draw=False)
    tap("pad_back")
    assert g.state == "title"
    tap("pad_a")
    assert g.state == "play"


def test_start_begins_from_the_title_but_not_from_its_settings(play):
    app, g, tap = play
    g.to_title()
    tap("pad_down", "pad_a", "pad_start")                     # New game → Settings, opened
    assert g.state == "title" and g.menus["title"].child is not None
    tap("pad_b", "pad_start")
    assert g.state == "play"


# ── prompts, pointer, rumble ──
def words(app, g, monkeypatch):
    seen = []
    for name in ("emberhold.game.text", "kor.menu.text"):
        monkeypatch.setattr(name, lambda b, s, *a, **k: (seen.append(s), 0)[1])
    app.headless(g, 0)
    monkeypatch.undo()
    return " | ".join(seen)


def test_prompts_name_the_keys_of_the_device_in_use(play, monkeypatch):
    app, g, tap = play
    g.sim.wood = 24
    pad = words(app, g, monkeypatch)
    assert "Back: now" in pad and "L-stick walk, A jump, R-stick aim, RT shoot" in pad and "LB" in pad
    app.input.device = "keys"
    keyed = words(app, g, monkeypatch)
    assert "N: now" in keyed and "A/D walk, Space jump, Left click shoot" in keyed and "2 Tower" in keyed
    app.input.rebind("night", "k")
    assert "K: now" in words(app, g, monkeypatch)
    g.sim.build("wall", 100)
    g.sim.player.x = 100
    assert "R: upgrade" in words(app, g, monkeypatch)
    app.input.device = "pad"
    assert "Y: upgrade" in words(app, g, monkeypatch)
    g.plan = "tower"
    assert "RT: place     B: put away" in words(app, g, monkeypatch)
    tap("pad_start")
    assert "A: choose     B: resume" in words(app, g, monkeypatch)


def test_a_pair_of_keys_in_a_prompt(play):
    app, g, tap = play
    inp = app.input
    for device, a, b, say in (("pad", "pad_l_left", "pad_l_right", "L-stick"), ("pad", "pad_left", "pad_right", "D-pad"),
                              ("keys", "num_4", "num_6", "Num 4/Num 6"),
                              ("keys", "1", "4", "1-4"), ("pad", "pad_lb", "pad_rb", "LB/RB")):
        inp.device = device
        inp.bindings |= {"left": (a,), "right": (b,)}
        assert both(inp, "left", "right") == say


def test_the_crosshair_moves_as_smoothly_as_the_player(play, monkeypatch):
    app, g, tap = play
    hold(app, g, 30, "pad_l_right", right=(1.0, 0.0))
    app.input.key_down("pad_l_right")
    app.input.sticks["right"] = (1.0, 0.0)
    app.headless(g, 2, draw=False)
    p, real, at = g.sim.player, g.hud.draw, []
    monkeypatch.setattr(g.hud, "draw", lambda name, x, y, **k: at.append(x) if name == "cursor" else real(name, x, y, **k))
    for alpha in (0.0, 0.25, 0.5, 1.0):
        g.draw(app.canvas, alpha)
        drawn = p.px + (p.x - p.px) * alpha
        assert at[-1] + math.floor(g.cam0 + (g.cam - g.cam0) * alpha) - drawn == pytest.approx(FAR), alpha


def test_why_it_cannot_stand_there_is_readable_beside_the_fire(play):
    """Red letters on ground lit by the hearth: a dark strip must lie behind them."""
    app, g, tap = play
    tap("pad_rb")
    app.headless(g, 60, draw=False)                           # the player looks at the hearth from 26 pixels away
    assert g.sim.why_not("wall", g.site()) == "too close to the hearth"
    img = app.headless(g, 0).color.numpy()
    x = int(g.sim.snap(g.site()) - g.cam)
    row = img[GROUND + 2, x - 50:x + 50]                      # above the letters, inside the strip
    assert row.max() < 0.35


def test_the_pointer_hides_while_the_pad_is_in_use(play, monkeypatch):
    app, g, tap = play
    seen = []
    app.input.device = "keys"
    app.headless(g, 1, draw=False)
    monkeypatch.setattr(g, "show_pointer", seen.append)
    tap("pad_x", "pad_x")
    app.input.mouse, app.input.device = (5, 5), "keys"        # as a moving mouse does
    app.headless(g, 2, draw=False)
    assert seen == [False, True]


def test_the_pointer_of_every_window_is_switched(monkeypatch):
    class Window:
        def set_mouse_visible(self, on):
            self.on = on
    w = Window()
    monkeypatch.setitem(sys.modules, "pyglet", types.SimpleNamespace(app=types.SimpleNamespace(windows=[w])))
    Emberhold.show_pointer(False)
    assert w.on is False


def test_rumble_for_what_happens_to_the_player_if_wanted(play, monkeypatch):
    app, g, tap = play
    felt, s = [], g.sim
    monkeypatch.setattr(app.pads, "rumble", lambda strong=0.5, weak=0.0, seconds=0.2: felt.append((strong, weak, seconds)))
    s.phase, s.night, s.queue = "night", 1, [(1e9, "raider", 1)]
    tap("pad_rt")
    assert len(felt) == 1 and felt[0][0] == 0
    felt.clear()
    s.wood, s.stone = 99, 99
    s.build("tower", 100)
    e = s.spawn("raider", 1)
    e.x = 200                                                 # the tower's shots are its own business
    app.headless(g, 40, draw=False)
    assert e.hp < e.max_hp and not felt
    for target in (s.player, s.hearth):
        felt.clear()
        s.hit(target, 5)
        app.headless(g, 1, draw=False)
        assert len(felt) == 1, target
        g.settings.rumble = False
        s.hit(target, 5)
        app.headless(g, 1, draw=False)
        assert len(felt) == 1
        g.settings.rumble = True


# ── the mouse ──
def test_the_mouse_plays_as_before(play, monkeypatch):
    app, g, tap = play
    inp = app.input
    inp.device, inp.mouse = "keys", (300.0, 100.0)
    inp.sticks["right"] = (1.0, 0.0)                          # a pad lying about, its stick leaning on something
    inp.key_down("mouse_left")
    inp.key_down("space")
    c = g.command(inp)
    assert c.shoot and c.jump and c.aim == (300.0 + g.cam, 122.0) and c.build is None
    x, real, at = g.sim.player.x, g.hud.draw, []
    app.headless(g, 180, draw=False)
    assert g.cam == pytest.approx(g.sim.player.x - 240 + 0.22 * 60, abs=0.5) and g.sim.player.x == x    # it looks ahead
    monkeypatch.setattr(g.hud, "draw", lambda name, *a, **k: at.append(a) if name == "cursor" else real(name, *a, **k))
    app.headless(g, 0)
    assert at == [(300.0, 100.0)]
    for wheel, plan in ((-1, "wall"), (-1, "tower"), (1, "wall"), (1, "brazier")):
        inp.wheel = wheel
        g.command(inp)
        assert g.plan == plan
    inp.wheel = 0
    c = g.command(inp)
    assert not c.shoot and c.jump and c.build is None and c.aim[0] == 300.0 + g.cam   # jumping with a building in hand
    inp.held.clear()
    tap("mouse_right")
    assert g.plan is None
