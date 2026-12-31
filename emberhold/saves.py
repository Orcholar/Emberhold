"""A run on disk: the whole state of a Sim as plain JSON data, and back.

unpack(pack(sim)) goes on exactly like sim itself: random numbers, arrows in the air and all. What can't be read (another
version, a damaged or edited file) comes back as None, never as a crash or a half-right world."""

from __future__ import annotations

import struct
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields

from .sim import KINDS, MAX_LEVEL, PLANS, Arrow, Body, Building, Ember, Enemy, Node, Player, Sim

VERSION = 1                       # raise it whenever the fields below or in sim.py change
LISTS = {"enemies": Enemy, "buildings": Building, "arrows": Arrow, "embers": Ember, "nodes": Node}
ONES = {"player": Player, "hearth": Body}
SCALARS = [f for f in fields(Sim) if f.name != "events"]      # events are for the view, which has drained them
RNG = struct.Struct("<625I")
FAR, MOST = 1e9, 1000             # no number in a real run comes near; beyond, drawing overflows and a night takes forever


def pack(s: Sim):
    version, words, gauss = s.rng.getstate()
    return {"version": VERSION, "sim": {f.name: getattr(s, f.name) for f in SCALARS},
            "rng": [version, RNG.pack(*words).hex(), gauss], "sides": list(s.sides), "queue": [list(q) for q in s.queue],
            **{k: dict(vars(getattr(s, k))) for k in ONES}, **{k: [dict(vars(i)) for i in getattr(s, k)] for k in LISTS}}


def unpack(data) -> Sim | None:
    try:
        return _unpack(data)
    except Exception:                                         # any shape of nonsense may be in the file
        return None


def _need(ok):
    if not ok:
        raise ValueError


def _check(fs, d):
    """The dict must hold exactly these fields, each of its type."""
    _need({f.name for f in fs} == set(d))
    for f in fs:
        v = d[f.name]
        if f.type == "float":
            _need(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < FAR)       # not NaN either
        else:
            _need(type(v).__name__ == f.type)
    return d


def _make(cls, d):
    _check(fields(cls), d)
    o = cls(**d)
    for k, v in d.items():                                    # __post_init__ has moved px and py
        setattr(o, k, v)
    return o


def _unpack(data):
    _need(data["version"] == VERSION)
    head = _check(SCALARS, data["sim"])
    _need(head["phase"] in ("day", "night") and 0 <= head["night"] <= MOST and head["t"] >= 0)
    _need(all(0 <= head[k] < FAR for k in ("wood", "stone", "ember", "kills")))
    s = Sim(head["seed"])
    for k, v in head.items():
        setattr(s, k, v)
    for k, cls in ONES.items():
        setattr(s, k, _make(cls, data[k]))
    for k, cls in LISTS.items():
        setattr(s, k, [_make(cls, d) for d in data[k]])
    s.sides = tuple(data["sides"])
    s.queue = [(t, kind, side) for t, kind, side in data["queue"]]
    _need(s.sides in ((-1,), (1,), (-1, 1)) and s.hearth.hp > 0 and s.player.face in (-1, 1))
    _need(all(t >= 0 and kind in KINDS and side in (-1, 1) for t, kind, side in s.queue))
    _need(all(e.kind in KINDS for e in s.enemies))
    _need(all(b.plan in PLANS and 1 <= b.level <= MAX_LEVEL for b in s.buildings))
    _need(all(n.kind in ("tree", "rock") and n.variant in (0, 1, 2) for n in s.nodes))
    _need(all(b.max_hp > 0 for b in (s.player, s.hearth, *s.enemies, *s.buildings)))
    version, words, gauss = data["rng"]
    s.rng.setstate((version, RNG.unpack(bytes.fromhex(words)), gauss))
    return s


class Memory:
    """What kor.store.Store does, without a disk: the default, so that no test or tool can touch the player's files."""

    def __init__(self):
        self.data = {}

    def save(self, name, data):
        self.data[name] = data

    def load(self, name, default=None):
        return self.data.get(name, default)

    def delete(self, name):
        self.data.pop(name, None)

    def names(self):
        return list(self.data)


class Saves:
    """The one saved run. A thread does the writing: waiting for the disk would cost frames."""

    def __init__(self, store):
        self.store = store
        self.pool = ThreadPoolExecutor(1, "saves")            # one, so that everything happens in order
        self.last = None
        self.unreadable = False                               # load() found a file, but not a run it knows

    def keep(self, sim):
        self.last = self.pool.submit(self.store.save, "run", pack(sim))

    def drop(self):
        self.last = self.pool.submit(self.store.delete, "run")

    def failed(self):
        """True if the latest writing went wrong (a full disk, no rights)."""
        return self.last is not None and self.last.done() and self.last.exception() is not None

    def load(self):
        """The saved Sim, or None. Waits for what is still being written."""
        def read():
            return self.store.load("run"), "run" in self.store.names()

        try:
            data, there = self.pool.submit(read).result()
        except Exception:                                     # no rights, a path that is no folder …
            data, there = None, False
        sim = unpack(data) if data is not None else None
        self.unreadable = there and sim is None
        return sim

    def close(self):
        self.pool.shutdown()
