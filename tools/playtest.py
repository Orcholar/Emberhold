"""The bot plays in the real window, with sound, through the first dusk and night: the music, frame times and event sounds.
`python tools/playtest.py [seconds]`; time runs 3x so that a night fits."""
import sys

from emberhold.game import make_app

from shots import Played


class Fast(Played):
    log = []

    def update(self, dt):
        for _ in range(3):
            super().update(dt)
        m = self.app.mixer
        now = (self.sim.phase, m.current, {k: round(d.gain, 1) for k, d in m.decks.items()})
        if not self.log or self.log[-1][0] != now[0]:
            self.log.append(now)
        self.last = now


if __name__ == "__main__":
    app, game = make_app("Emberhold playtest"), Fast(2, music=True, state="play")
    out = app.run(game, seconds=float(sys.argv[1]) if len(sys.argv) > 1 else 45)
    print({k: round(v, 2) for k, v in out.items()})
    print("phases:", game.log, "| at the end:", game.last)
    print("underruns:", {k: d.engine.underruns for k, d in app.mixer.decks.items()}, "kills:", game.sim.kills, "night:", game.sim.night)
