"""Title, pause, settings and keys menus, and what is kept of a run: worked as a player would, headless."""

import random

import pytest
from kor.store import Store

from emberhold import menus
from emberhold.game import SETTINGS, Emberhold, make_app
from emberhold.saves import Memory
from emberhold.sim import Sim


def rows(g):
    return [i.label for i in menus.deepest(g.menus[g.state]).items]


def choose(g, tap, *labels):
    for name in labels:
        m = menus.deepest(g.menus[g.state])
        n = [i.label for i in m.items].index(name) - m.at
        tap(*["down" if n > 0 else "up"] * abs(n), "enter")


def dawn(app, g):
    """The night is over within a tick."""
    g.state = "play"
    g.sim.phase, g.sim.night, g.sim.queue, g.sim.enemies = "night", g.sim.night + 1, [], []
    app.headless(g, 1, draw=False)


def die(app, g):
    g.sim.hearth.hp = 0
    app.headless(g, 1, draw=False)


def test_without_a_store_nothing_reaches_the_disk():
    """tools/shots.py, playtest.py and video.py rely on it."""
    assert isinstance(Emberhold(1).store, Memory)


# ── the saved run ──
def test_each_dawn_is_saved_and_can_be_continued(fresh, tap):
    app, g = fresh
    assert rows(g) == ["New game", "Settings", "Quit"]
    tap("enter")
    dawn(app, g)
    dawn(app, g)
    g.sim.wood = 77                                           # after the dawn: not in the save
    tap("escape")
    choose(g, tap, "Back to the title")
    assert g.state == "title" and rows(g)[0] == "Continue (day 3)"
    tap("enter")
    assert g.state == "play" and g.sim.night == 2 and g.sim.phase == "day" and g.sim.wood == 24


def test_a_lost_run_is_gone(fresh):
    app, g = fresh
    dawn(app, g)
    assert g.saves.load() is not None
    die(app, g)
    assert g.state == "lost" and g.saves.load() is None


def test_a_continued_run_that_is_lost_is_gone_too(fresh, tap):
    """Nobody may go back to the last dawn after losing, not even by way of the title."""
    app, g = fresh
    dawn(app, g)
    g.to_title()
    tap("enter")
    assert g.sim.night == 1
    die(app, g)
    tap("escape")
    assert g.state == "title" and rows(g)[0] == "New game"


def test_the_player_is_told_when_the_disk_refuses(fresh, tap, monkeypatch):
    app, g = fresh

    def full(name, data):
        raise OSError("disk full")
    monkeypatch.setattr(g.store, "save", full)
    tap("enter")
    dawn(app, g)
    tap("escape")
    g.saves.load()                                            # waits for the writer
    seen = []
    monkeypatch.setattr("emberhold.game.text", lambda b, s, *a, **k: (seen.append(s), 0)[1])
    app.headless(g, 0)
    assert "this run could not be saved" in seen


def test_a_new_game_keeps_the_old_run_until_its_first_dawn(fresh, tap):
    app, g = fresh
    dawn(app, g)
    dawn(app, g)
    g.to_title()
    choose(g, tap, "New game")
    assert g.sim.night == 0
    die(app, g)                                               # before its first dawn
    tap("escape")
    assert g.state == "title" and rows(g)[0] == "Continue (day 3)"
    choose(g, tap, "New game")
    dawn(app, g)
    assert g.saves.load().night == 1


def test_a_won_run_goes_on_after_a_break(fresh, tap):
    app, g = fresh
    g.sim.night = 9
    dawn(app, g)
    assert g.state == "won"
    tap("escape")
    assert rows(g)[0] == "Continue (day 11)"
    tap("enter")
    assert g.state == "play" and g.sim.won


def test_a_save_nobody_can_read(fresh, tap):
    app, g = fresh
    g.store.save("run", {"version": 99})
    g.to_title()
    app.headless(g, 1)
    assert rows(g)[0] == "New game" and g.saves.unreadable
    tap("enter")
    assert g.state == "play"


def test_each_new_game_is_another_world_but_the_first_has_the_given_seed(fresh, tap):
    app, g = fresh
    tap("enter")
    assert g.sim.nodes == Sim(1).nodes
    die(app, g)
    tap("enter")
    assert g.state == "play" and g.sim.nodes != Sim(1).nodes


# ── leaving ──
def test_escape_leads_out(fresh, tap):
    app, g = fresh
    tap("escape")
    assert not app.quitting                                   # first to "Quit", so that nobody falls out by accident
    tap("escape")
    assert app.quitting


@pytest.mark.parametrize("key", ["p", "pad_start"])
def test_the_pause_key_resumes_from_any_depth(fresh, tap, key):
    app, g = fresh
    tap("enter", "escape")
    choose(g, tap, "Settings", "Keys")
    assert rows(g)[0] == "Walk left"
    tap(key)
    assert g.state == "play"


def test_the_click_on_resume_looses_no_arrow(fresh, tap):
    app, g = fresh
    tap("enter", "escape")
    app.headless(g, 1)
    x, y = g.menus["pause"].top
    app.input.mouse = (x, y + 5)
    app.input.key_down("mouse_left")
    app.headless(g, 5)
    assert g.state == "play" and not g.sim.arrows
    app.input.key_up("mouse_left")
    app.headless(g, 1)
    tap("mouse_left")
    assert g.sim.arrows


def test_what_was_held_through_the_pause_goes_on(fresh, tap):
    app, g = fresh
    tap("enter")
    app.input.key_down("mouse_left")
    app.input.key_down("d")
    app.headless(g, 1, draw=False)
    tap("escape", "escape")
    c = g.command(app.input)
    assert g.state == "play" and c.shoot and c.move == 1


def test_leaving_the_menu_with_a_button_that_shoots(fresh, tap):
    app, g = fresh
    tap("enter")
    app.input.rebind("fire", "pad_b", tuple(menus.ACTIONS))
    tap("pad_start")
    app.input.key_down("pad_b")
    app.headless(g, 5, draw=False)
    assert g.state == "play" and not g.sim.arrows


# ── settings ──
def test_settings_are_remembered(tmp_path):
    def start():
        app, g = make_app(dev="cpu"), Emberhold(1, music=False, store=Store("Emberhold", tmp_path))
        app.headless(g, 1)

        def press(*keys):
            for k in keys:
                app.input.key_down(k)
                app.headless(g, 1, draw=False)
                app.input.key_up(k)
                app.headless(g, 1, draw=False)
        return app, g, press

    app, g, press = start()
    choose(g, press, "Settings")
    press("left", "left", "down", "right", "down", "enter", "down", "enter", "down", "enter")
    assert app.want_fullscreen is True
    choose(g, press, "Keys", "Jump")
    press("j")
    g.close()
    app, g, press = start()
    s = g.settings
    assert (s.music, s.effects, s.shake, s.rumble, s.fullscreen) == (0.4, 0.9, False, False, True)
    assert (app.mixer.music, app.mixer.sfx, app.want_fullscreen) == (0.4, 0.9, True)
    assert app.input.label("jump") == "J" and "pad_a" in app.input.bindings["jump"]
    app.fullscreen()                                          # F11
    choose(g, press, "Settings", "Defaults")
    assert {k: getattr(s, k) for k in SETTINGS if k != "keys"} == {k: v for k, v in SETTINGS.items() if k != "keys"}
    assert app.input.label("jump") == "J" and app.want_fullscreen is False and app.mixer.sfx == SETTINGS["effects"]
    choose(g, press, "Keys", "Defaults")
    assert app.input.label("jump") == "Space"
    g.close()
    assert start()[1].settings.keys == {}


@pytest.mark.parametrize("junk", [{"music": 7.0, "effects": -1, "keys": {"jump": [3], "fire": "x", "menu": [], "nope": ["a"]}},
                                  {"music": "loud", "shake": 1, "keys": ["a"]}, [1], "x"])
def test_a_damaged_settings_file_does_no_harm(junk):
    app, store = make_app(dev="cpu"), Memory()
    store.save("settings", junk)
    g = Emberhold(1, music=False, store=store)
    app.headless(g, 1)
    assert 0 <= g.settings.music <= 1 and 0 <= app.mixer.sfx <= 1 and g.settings.shake is True
    assert app.input.bindings["menu"] == menus.KEPT and app.input.label("jump") == "Space"


def test_mute_and_the_volume_agree(fresh, tap):
    app, g = fresh
    tap("enter", "m")
    assert g.settings.music == 0
    tap("escape", "m")
    assert g.settings.music == 0.6 and app.mixer.music == 0.6
    choose(g, tap, "Settings")
    tap(*["left"] * 6)
    assert g.settings.music == 0
    tap("m")                                                  # not to the last step of the slider
    assert g.settings.music == 0.6
    tap(*["left"] * 6, "escape", "escape", "m")
    assert g.state == "play" and g.settings.music == 0.6 == app.mixer.music


def test_mute_brings_back_the_volume_the_player_chose(fresh, tap):
    app, g = fresh
    choose(g, tap, "Settings")
    tap("left", "left", "left", "escape")                     # 0.3; written now, not only at the end of the game
    assert g.store.load("settings")["music"] == 0.3
    tap("enter", *["left"] * 3, "escape", "m")
    assert g.settings.music == 0.3 == app.mixer.music


def test_a_menus_own_key_does_nothing_else(fresh, tap):
    app, g = fresh
    app.input.rebind("mute", "s", tuple(menus.ACTIONS))
    tap("s")
    assert g.menus["title"].at == 1 and g.settings.music == 0.6
    g.state = "play"
    tap("s")
    assert g.settings.music == 0


def test_music_at_zero_rests_and_comes_back_with_the_right_deck(fresh, tap, monkeypatch):
    app, g = fresh
    asked = []
    monkeypatch.setattr(g, "music", True)
    monkeypatch.setattr(app.mixer, "play_music", lambda name, fade=3.0: (asked.append(name), setattr(app.mixer, "current", name)))
    tap("enter", "m")
    assert asked[-1] is None
    g.sim.begin_night()
    app.headless(g, 1, draw=False)
    assert asked[-1] is None                                  # nightfall doesn't break the silence
    tap("m")
    assert asked[-1] == "war"


def test_screen_shake_can_be_switched_off(fresh, monkeypatch):
    app, g = fresh
    seen = []
    real = g.scene.back
    monkeypatch.setattr(g.scene, "back", lambda cam, cy, t: (seen.append(cam), real(cam, cy, t)))
    g.state = "play"
    for on in (True, False):
        g.settings.shake = on
        seen.clear()
        for _ in range(12):
            g.shake = 3.0
            g.draw(app.canvas, 1.0)
        assert (len(set(seen)) > 1) == on


# ── keys ──
def keys(g, tap):
    tap("enter", "escape")
    choose(g, tap, "Settings", "Keys")


def test_every_action_can_be_rebound_and_works(fresh, tap):
    app, g = fresh
    keys(g, tap)
    choose(g, tap, "Walk right")
    tap("l")
    tap("pad_start")
    x = g.sim.player.x
    app.input.key_down("l")
    app.headless(g, 10, draw=False)
    app.input.key_up("l")
    assert g.sim.player.x > x
    x = g.sim.player.x
    tap("d", "right")
    assert g.sim.player.x == x


def test_a_key_taken_from_another_action_is_swapped(fresh, tap):
    app, g = fresh
    keys(g, tap)
    choose(g, tap, "Upgrade")
    tap("e")
    assert (app.input.label("upgrade"), app.input.label("use")) == ("E", "R")
    assert app.input.label("upgrade", "pad") == "Y"           # the pad's stay


@pytest.mark.parametrize("key", menus.KEPT)
def test_escape_and_start_are_never_lost(fresh, tap, key):
    app, g = fresh
    keys(g, tap)
    before = dict(app.input.bindings)
    choose(g, tap, "Jump")
    tap(key)
    assert app.input.bindings == before and rows(g)[0] == "Walk left"
    tap("escape", "escape", "escape")
    assert g.state == "play"


def test_after_any_mess_of_keys_there_is_a_way_back(fresh, tap):
    """Random rebinding: menus still work, no two actions share a key, and Defaults repairs it all."""
    app, g = fresh
    keys(g, tap)
    rng, names = random.Random(0), [n for n, *_ in menus.ACTIONS.values()]
    for _ in range(60):
        choose(g, tap, rng.choice(names))
        tap(rng.choice(["w", "s", "up", "enter", "space", "mouse_left", "x", "1", "p", "m", "pad_a", "pad_b", "pad_x"]))
        app.input.device = "keys"
    used = [k for a in menus.ACTIONS for k in app.input.bindings[a]]
    assert len(used) == len(set(used))
    choose(g, tap, "Defaults")
    assert app.input.custom() == {}
    tap("escape", "escape", "escape")
    assert g.state == "play"
