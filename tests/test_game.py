"""The game on screen, headless on the CPU device: input goes in, pixels and states come out."""

import pytest
from kor.app import App

from emberhold.game import Emberhold


@pytest.fixture(scope="module")
def played():
    app, g = App(dev="cpu"), Emberhold(1, music=False)
    app.headless(g, 5)
    return app, g


@pytest.fixture
def fresh(played):
    app, g = played
    app.input.held.clear()
    app.input.end_tick()
    g.reset()
    g.state = "title"
    return app, g


def tap(app, g, key):
    app.input.key_down(key)
    app.headless(g, 1, draw=False)
    app.input.key_up(key)
    app.headless(g, 1, draw=False)


def test_start_walk_pause_and_resume(fresh):
    app, g = fresh
    tap(app, g, "enter")
    assert g.state == "play"
    x = g.sim.player.x
    app.input.key_down("d")
    app.headless(g, 30, draw=False)
    app.input.key_up("d")
    assert g.sim.player.x == pytest.approx(x + 47.5, abs=2)
    tap(app, g, "escape")
    t = g.sim.t
    app.headless(g, 10)
    assert g.state == "pause" and g.sim.t == t
    tap(app, g, "escape")
    assert g.state == "play"


def test_mouse_builds_where_the_ghost_stands(fresh):
    app, g = fresh
    g.state = "play"
    g.sim.nodes = []
    tap(app, g, "1")
    assert g.plan == "wall"
    app.input.mouse = (320, 200)
    app.headless(g, 1)
    want = g.sim.snap(320 + g.cam)
    tap(app, g, "mouse_left")
    assert [b.x for b in g.sim.buildings] == [want] and not g.sim.arrows
    tap(app, g, "escape")                                     # first cancels the plan, doesn't pause
    assert g.plan is None and g.state == "play"


def test_every_state_draws(fresh):
    app, g = fresh
    for st in ("title", "play", "pause", "won", "lost"):
        g.state = st
        img = app.headless(g, 0).color.numpy()
        assert img.max() > 0.5 and img.min() < 0.2, st


def test_losing_then_enter_starts_over(fresh):
    app, g = fresh
    g.state = "play"
    g.sim.hearth.hp = 0
    app.headless(g, 2)
    assert g.state == "lost"
    old = g.sim
    tap(app, g, "enter")
    assert g.state == "play" and g.sim is not old and g.sim.hearth.hp > 0


def test_sprite_names_all_exist(fresh):
    """Every kind, plan, level and damage state on one screen: a missing sprite would raise."""
    from emberhold.sim import KINDS, PLANS, Building
    app, g = fresh
    g.state = "play"
    s = g.sim
    s.phase, s.queue = "night", [(1e9, "raider", 1)]
    for i, k in enumerate(KINDS):
        for hit in (0.0, 0.2, 0.5, 1.0):
            e = s.spawn(k, 1)
            e.x = e.px = 60 + 10 * i
            e.strike = hit
    for i, p in enumerate(PLANS):
        for lv in (1, 2, 3):
            for f in (0.1, 0.5, 1.0):
                s.buildings.append(Building(-200 + 12 * i, hp=100 * f, max_hp=100, plan=p, level=lv))
    app.headless(g, 0)
    assert g.world.dropped == 0


def test_dawn_is_announced_after_winning_too(fresh):
    from emberhold.sim import NIGHTS
    app, g = fresh
    for n, state, banner in ((3, "play", "Dawn breaks"), (NIGHTS, "won", ""), (NIGHTS + 1, "play", "Dawn breaks")):
        g.state, g.banner = "play", ("", 0.0, (1, 1, 1))
        g.sim.phase, g.sim.night, g.sim.queue = "night", n, []
        app.headless(g, 1, draw=False)
        assert (g.state, g.banner[0]) == (state, banner), n


def test_the_world_stands_still_once_the_game_is_lost(fresh, monkeypatch):
    """Drawn between two ticks, a stopped world must not swing between the last two positions."""
    app, g = fresh
    g.state = "play"
    g.sim.phase, g.sim.queue = "night", [(1e9, "raider", 1)]
    e = g.sim.spawn("raider", 1)
    e.x = e.px = 100
    app.headless(g, 5)
    assert e.x != e.px
    seen, real = [], g.world.draw
    monkeypatch.setattr(g.world, "draw", lambda r, x, y, **kw: (seen.append(x), real(r, x, y, **kw)))
    for state, still in (("play", False), ("won", True), ("lost", True)):
        g.state = state
        frames = []
        for alpha in (0.0, 1.0):
            seen.clear()
            g.draw(app.canvas, alpha)
            frames.append([x for x in seen if 85 < x < 115])  # the raider, the only thing there
        assert frames[0] and (frames[0] == frames[1]) == still, state


def test_no_dashes_float_above_a_flame():
    """Past 1.25 times its height k_flame's formula turns over and fills the row; near the tip only the middle burns."""
    import numpy as np
    from emberhold.fire import Flames
    from kor.canvas import Canvas
    cv = Canvas(64, 80, dev="cpu")
    fire = Flames(cv.dev)
    for h in np.arange(13, 48, 0.35):
        cv.clear()
        fire.draw(cv, 32, 70, 0.6 * h, h, 1.0)
        above = cv.color.numpy()[:int(70 - 1.17 * h)].sum(2) > 0
        assert above.sum(1).max() <= 3, h
