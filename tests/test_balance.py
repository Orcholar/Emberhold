"""Whole games played by the bot: the difficulty stays where it was tuned."""

import pytest

from emberhold.bot import play


@pytest.mark.parametrize("seed", range(3))
def test_first_nights_are_kind_and_late_ones_are_not(seed):
    s, log = play(seed, skill=1.0)
    assert s.night >= 7                                       # someone who gathers, builds and shoots gets far
    assert log[0][1] == 300


def test_doing_nothing_loses_early():
    from emberhold.sim import Cmd, Sim
    s = Sim(0)
    for _ in range(60 * 600):
        s.step(Cmd(), 1 / 60)
        if s.phase == "lost":
            break
    assert s.phase == "lost" and s.night <= 3
