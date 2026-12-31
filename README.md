# Emberhold

A side-scrolling base-defence game. By day you gather wood and stone and build; by night they come for the fire.
Keep it alive for ten nights. Built on [kor](https://github.com/Desto2000/Kor): pixel art drawn by code, lights and
flames on the GPU, music composed while you play.

    uv run emberhold            # or: uv run python -m emberhold

| key | |
| --- | --- |
| A / D, arrows | walk |
| Space, W | jump |
| mouse, left button | aim and shoot; place the chosen building |
| 1–4, wheel | choose wall, tower, spikes, brazier (right button or Esc: cancel) |
| E (hold) | chop, mine, repair |
| R | upgrade the building you stand at |
| N | call the night early |
| Esc, M, F11 | pause, music, fullscreen |

Enemies drop embers, which pay for upgrades. Towers near a brazier shoot faster. If you fall, the hearth pays 40 health
for your return.

Options: `--seed N`, `--no-music`, `--silent`, `--fullscreen`, `--seconds N` (then prints frame times).

## Code

| file | |
| --- | --- |
| `emberhold/sim.py` | the rules: no graphics, sound or clock. All balance numbers are here |
| `emberhold/game.py` | input → commands, events → sound and particles, drawing, HUD |
| `emberhold/art.py`, `sounds.py` | sprites and sound effects, made by code |
| `emberhold/backdrop.py`, `fire.py` | sky, mountains, ground; flames |
| `emberhold/bot.py` | a simple player, for tests and balancing |

`pyproject.toml` pins kor to a commit on GitHub. To run the game with a local kor checkout instead:

    uv run --with-editable C:\Users\fevzi\Projects\kor emberhold

Tests and tools:

    uv run pytest                          # rules, whole bot games, headless drawing
    uv run python tools/balance.py 6       # how far the bot gets, by seed and skill
    uv run python tools/shots.py           # screenshots of a bot game, in shots/
    uv run python tools/sheet.py           # every sprite, in shots/sheet.png
    uv run python tools/playtest.py 45     # the bot in the real window at 3x speed
