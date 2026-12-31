"""Screenshots without a window: the bot plays, and moments are saved to shots/. `python tools/shots.py [seed]`"""
import sys
from pathlib import Path

from emberhold.bot import Bot
from emberhold.game import Emberhold
from emberhold.sim import DAY
from kor.app import App

OUT = Path("shots")


class Played(Emberhold):
    bot = Bot()

    def command(self, inp):
        c = self.bot(self.sim)
        inp.mouse = (c.aim[0] - self.cam, 222 - c.aim[1]) if c.shoot or c.build else inp.mouse
        return c


def main(seed):
    OUT.mkdir(exist_ok=True)
    app, game = App(canvas=(480, 270)), Played(seed, music=False)

    def save(name):
        app.headless(game, 0).image(2).save(OUT / f"{name}.png")

    app.headless(game, 60)
    save("title")
    game.state = "play"
    want = {"day1": lambda s: s.night == 0 and s.t > 20, "dusk": lambda s: s.night == 1 and s.phase == "day" and s.t > DAY - 4,
            "night2": lambda s: s.night == 2 and s.phase == "night" and any(abs(e.x) < 290 for e in s.enemies),
            "night5": lambda s: any(e.kind == "warlord" and abs(e.x) < 230 for e in s.enemies),
            "night8": lambda s: s.night == 8 and sum(abs(e.x) < 290 for e in s.enemies) > 4,
            "end": lambda s: game.state in ("won", "lost")}
    for _ in range(60 * 60 * 20):
        app.headless(game, 1, draw=False)
        for name in [k for k, f in want.items() if f(game.sim)]:
            del want[name]
            save(name)
        if not want or game.state in ("won", "lost"):
            break
    print("missed:", list(want), "| dropped sprites:", game.world.dropped, game.hud.dropped, "| most per tile:",
          game.world.crowded(), game.hud.crowded())


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
