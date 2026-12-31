"""Saved runs: what comes back is the same world with the same future, and nonsense never crashes."""

import copy
import json

import pytest
from kor.store import Store

from emberhold.bot import Bot
from emberhold.saves import LISTS, ONES, SCALARS, Saves, pack, unpack
from emberhold.sim import Cmd, Sim

DT = 1 / 60


def play_until(s, bot, stop):
    while not stop(s):
        s.step(bot(s), DT)
        s.events.clear()
    return s


def disk(data):
    return json.loads(json.dumps(data, allow_nan=False))


def state(s):
    """Everything in a Sim, comparable."""
    plain = {k: v for k, v in vars(s).items() if k not in ("rng", "events")}
    return plain | {"rng": s.rng.getstate()}


@pytest.fixture(scope="module")
def dawn():
    """The third dawn of a bot's game, and the bot."""
    bot = Bot(0.6, 3)
    return play_until(Sim(3), bot, lambda s: s.night == 2 and s.phase == "day"), bot


@pytest.mark.parametrize("night, moment", [(2, "dawn"), (3, "in the thick of it")])
def test_a_loaded_run_has_exactly_the_same_future(night, moment):
    bot = Bot(0.6, 3)
    s = play_until(Sim(3), bot, (lambda s: s.night == night and s.phase == "day") if moment == "dawn" else
                   (lambda s: s.night == night and len(s.enemies) > 2 and s.arrows and s.queue))
    loaded, bot2 = unpack(disk(pack(s))), copy.deepcopy(bot)
    assert state(loaded) == state(s) and loaded is not s
    for tick in range(60 * 130):                              # over the next night and into the day after
        s.step(bot(s), DT)
        loaded.step(bot2(loaded), DT)
        assert loaded.events == s.events, tick
        s.events.clear()
        loaded.events.clear()
    assert state(loaded) == state(s) and s.night > night and s.kills > 5


def test_nothing_in_the_sim_is_left_out():
    """A field added to the rules must be added to the save (and VERSION raised)."""
    assert set(vars(Sim())) == {f.name for f in SCALARS} | set(ONES) | set(LISTS) | {"sides", "queue", "rng", "events"}


def test_a_save_is_a_copy(dawn):
    s = copy.deepcopy(dawn[0])
    data = pack(s)
    before = json.dumps(data)
    for _ in range(300):
        s.step(Cmd(move=1, use=True, shoot=True, aim=(200, 30)), DT)
    assert json.dumps(data) == before


def test_nonsense_is_refused(dawn):
    good = disk(pack(dawn[0]))
    assert unpack(good) is not None
    for junk in (None, 3, "x", [], {}, {"version": 1}, good | {"version": 0}, good | {"version": 99},
                 good | {"rng": [3, "00", None]},
                 good | {"sides": [0]}, good | {"queue": [[1.0, "dragon", 1]]}, good | {"queue": [[1.0]]}):
        assert unpack(junk) is None
    for part, key, v in (("sim", "wood", -1), ("sim", "phase", "noon"), ("sim", "night", 2.5), ("sim", "wood", True),
                         ("player", "x", "left"), ("player", "hp", float("nan")), ("hearth", "hp", 0), ("player", "face", 0)):
        bad = copy.deepcopy(good)
        bad[part][key] = v
        assert unpack(bad) is None, (part, key, v)
    for part, key, v in (("buildings", "plan", "castle"), ("buildings", "level", 9),
                         ("nodes", "kind", "bush"), ("nodes", "x", None)):
        bad = copy.deepcopy(good)
        bad[part][0][key] = v
        assert unpack(bad) is None, (part, key, v)


def test_numbers_no_run_has_are_refused(dawn):
    """They are valid JSON of the right type, but drawing would overflow, or planning the night never end."""
    good = disk(pack(dawn[0]))
    for part, key, v in (("sim", "night", 10 ** 6), ("sim", "night", 10 ** 400), ("sim", "wood", 10 ** 30), ("sim", "kills", -1),
                         ("sim", "t", -1e300), ("sim", "t", 1e300), ("player", "x", 1e300), ("player", "vy", -1e300),
                         ("hearth", "hurt", 1e300)):
        bad = copy.deepcopy(good)
        bad[part][key] = v
        assert unpack(bad) is None, (part, key, v)


def test_whatever_field_is_missing_or_too_many_it_is_refused(dawn):
    good = disk(pack(dawn[0]))
    for part in good:
        assert unpack({k: v for k, v in good.items() if k != part}) is None, part
    for part in ("sim", *ONES, *LISTS):
        bad = copy.deepcopy(good)
        d = bad[part] if isinstance(bad[part], dict) else bad[part][0] if bad[part] else None
        if d is not None:
            d["luck"] = 7
            assert unpack(bad) is None, part


def test_on_disk(tmp_path, dawn):
    store = Store("Emberhold", tmp_path / "data")
    saves = Saves(store)
    assert saves.load() is None and not saves.unreadable
    saves.keep(dawn[0])
    assert state(saves.load()) == state(dawn[0]) and not saves.failed()
    later = copy.deepcopy(dawn[0])
    later.wood += 5
    saves.keep(later)
    assert saves.load().wood == later.wood
    store.path("run").write_text("{half a fi", encoding="utf-8")   # the dawn before is still there
    assert saves.load().wood == dawn[0].wood
    store.path("run").with_suffix(".bak").write_bytes(b"\xff\x00")
    assert saves.load() is None and saves.unreadable
    saves.drop()
    assert saves.load() is None and not saves.unreadable and not list(store.folder.iterdir())
    saves.close()


def test_a_disk_that_refuses_is_reported_not_raised(tmp_path, dawn):
    (tmp_path / "file").write_text("no folder")
    saves = Saves(Store("Emberhold", tmp_path / "file"))
    saves.keep(dawn[0])
    assert saves.load() is None and saves.failed()
    saves.close()
