from __future__ import annotations

import argparse


def main():
    ap = argparse.ArgumentParser(prog="emberhold", description="Keep the fire alive for ten nights.")
    ap.add_argument("--seed", type=int, help="the world to play in")
    ap.add_argument("--silent", action="store_true", help="no sound at all")
    ap.add_argument("--no-music", action="store_true", help="sound effects only")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--seconds", type=float, help="close after this long and print frame times")
    ap.add_argument("--data", metavar="DIR", help="keep the settings and the saved run there, not in the user's data folder")
    a = ap.parse_args()
    from kor.app import App
    from kor.store import Store

    from .game import Emberhold
    app = App("Emberhold")
    game = Emberhold(a.seed, music=not (a.silent or a.no_music), store=Store("Emberhold", a.data), fullscreen=a.fullscreen)
    out = app.run(game, silent=a.silent, seconds=a.seconds)
    if a.seconds:
        print({k: round(v, 2) for k, v in out.items()}, app.mixer.backend)


if __name__ == "__main__":
    main()
