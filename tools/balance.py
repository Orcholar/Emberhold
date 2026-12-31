"""How far the bot gets: one process per game. `python tools/balance.py [games] [skill]`"""
import sys
from concurrent.futures import ProcessPoolExecutor

from emberhold.bot import play


def one(a):
    s, log = play(*a)
    return a, s.night, s.phase, s.kills, log


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    skills = [float(x) for x in sys.argv[2:]] or [1.0, 0.4, 0.0]
    with ProcessPoolExecutor(6) as ex:
        for a, night, phase, kills, log in ex.map(one, [(i, 10, k) for k in skills for i in range(n)]):
            print(f"seed {a[0]} skill {a[2]}: {'lost on' if phase == 'lost' else 'survived'} night {night}, {kills} kills; "
                  f"hearth {[r[1] for r in log]} buildings {[r[2] for r in log]} ember {log[-1][5] if log else 0}")
