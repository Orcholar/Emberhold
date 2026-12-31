"""The game on screen, headless on the CPU device: input goes in, pixels and states come out."""

import numpy as np
import pytest

from emberhold.sim import DAY


def test_start_walk_pause_and_resume(fresh, tap):
    app, g = fresh
    tap("enter")
    assert g.state == "play"
    x = g.sim.player.x
    app.input.key_down("d")
    app.headless(g, 30, draw=False)
    app.input.key_up("d")
    assert g.sim.player.x == pytest.approx(x + 47.5, abs=2)
    tap("escape")
    t = g.sim.t
    app.headless(g, 10)
    assert g.state == "pause" and g.sim.t == t
    tap("escape")
    assert g.state == "play"


def test_mouse_builds_where_the_ghost_stands(fresh, tap):
    app, g = fresh
    g.state = "play"
    g.sim.nodes = []
    tap("1")
    assert g.plan == "wall"
    app.input.mouse = (320, 200)
    app.headless(g, 1)
    want = g.sim.snap(320 + g.cam)
    tap("mouse_left")
    assert [b.x for b in g.sim.buildings] == [want] and not g.sim.arrows
    tap("escape")                                     # first cancels the plan, doesn't pause
    assert g.plan is None and g.state == "play"


def test_every_state_draws(fresh):
    app, g = fresh
    for st in ("title", "play", "pause", "won", "lost"):
        g.state = st
        img = np.asarray(app.headless(g, 0).image())
        assert img.max() > 150 and img.min() < 50, st


def test_losing_then_enter_starts_over(fresh, tap):
    app, g = fresh
    g.state = "play"
    g.sim.hearth.hp = 0
    app.headless(g, 2)
    assert g.state == "lost"
    old = g.sim
    tap("enter")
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
    assert g.world.dropped == g.built.dropped == 0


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


def test_drawing_changes_nothing_in_the_world(fresh):
    """The scene, its animals and its weather have their own random numbers."""
    from emberhold.saves import pack
    app, g = fresh
    runs = []
    for draw in (True, False):
        g.reset()
        g.state = "play"
        g.sim.t = DAY - 1                                     # nightfall comes in between
        for _ in range(4):
            app.headless(g, 30, draw=draw)
        runs.append(pack(g.sim))
    assert runs[0] == runs[1]


def test_a_felled_tree_falls_away_from_the_player(fresh):
    app, g = fresh
    g.state = "play"
    n = next(n for n in g.sim.nodes if n.kind == "tree" and n.x > 0)
    p = g.sim.player
    p.x = p.px = n.x - 8
    app.input.key_down("e")
    ticks = 0
    while n.left and ticks < 600:
        app.headless(g, 1, draw=False)
        ticks += 1
    app.input.key_up("e")
    (x, picture, side, age), = g.falling
    assert (x, side) == (n.x, 1) and picture == g.tree(n)
    app.headless(g, 1)
    app.headless(g, 150, draw=False)
    assert not g.falling


def test_the_storm_comes_with_the_warlord(fresh):
    app, g = fresh
    g.state = "play"
    for night, storm in ((4, False), (5, True)):
        g.reset()
        g.sim.phase, g.sim.night, g.sim.queue = "night", night, [(1e9, "raider", 1)]
        app.headless(g, 60, draw=False)
        assert (g.scene.storm > 0) == storm, night


def test_the_clock_never_jumps_and_nights_are_dark(fresh):
    from emberhold.scene import hour_of, mood
    app, g = fresh
    s = g.sim
    last = None
    for phase, ts in (("day", range(0, int(DAY) + 1)), ("night", range(0, 200))):
        s.phase = phase
        for s.t in ts:
            h = hour_of(s)
            assert last is None or 0 <= h - last < 0.6, (phase, s.t)
            last = h
    assert 24 < last < 28.8                                   # a night waits for its dawn, however long it lasts
    lights = [sum(mood(h)[1].light) for h in (12, 18.6, 23)]
    assert lights == sorted(lights, reverse=True)


def test_a_picture_saved_while_the_game_runs_shows(tmp_path, monkeypatch):
    import shutil

    from kor.aseprite import read

    from emberhold import game
    art = tmp_path / "art"
    shutil.copytree(game.ART, art)
    monkeypatch.setattr(game, "ART", art)
    app, g = game.make_app(dev="cpu"), game.Emberhold(1, music=False, state="play", watch=True)
    app.headless(g, 2)
    old, frames = g.stage.image(), len(g.art.clips["hero/run"].frames)
    shutil.copy(art / "warlord.aseprite", art / "hearth.aseprite")
    (art / "arrow.aseprite").write_bytes(b"half a file")
    g.cam = g.cam0 = -240
    for _ in range(3):
        g.art.poll(now=True)
    app.headless(g, 1)
    assert any("arrow" in str(k) for k in g.art.errors)       # told on screen, and the old picture stays
    assert len(g.art.clips["hero/run"].frames) == frames
    assert np.abs(np.asarray(g.stage.image(), np.int16) - np.asarray(old, np.int16)).max() > 40
    assert read(art / "hearth.aseprite")
