# Emberhold

A side-scrolling base-defence game. By day you gather wood and stone and build; by night they come for the fire.
Keep it alive for ten nights. Built on [kor](https://github.com/Desto2000/Kor): pixel art in Aseprite files; light, mist, water,
weather and flames made on the GPU; music composed while you play. It needs an NVIDIA graphics card.

    uv run emberhold            # or: uv run python -m emberhold

| keyboard and mouse | gamepad | |
| --- | --- | --- |
| A / D, arrows | left stick, D-pad | walk |
| Space, W | A | jump |
| mouse, left button | right stick, RT | aim and shoot |
| 1–4, wheel | LB / RB | choose wall, tower, spikes, brazier |
| left button | A or RT | place it; with a pad it stands in front of you and the right stick moves it |
| right button, Esc | B | put it away |
| E (hold) | X (hold) | chop, mine, repair |
| R | Y | upgrade the building you stand at |
| N | Back | call the night early |
| Esc, P | Start | pause |
| M, F11 | | music, fullscreen |

All but Esc, Start and F11 can be changed under Settings → Keys, for the device you are using; the hints on screen follow.
With a pad the bow leans a little towards an enemy near the line you point along. Settings also has the volumes, screen
shake, rumble and fullscreen.

The run is saved at every dawn; the title then offers "Continue". Losing deletes the save. Starting a new game doesn't:
the old run stays until the new one sees its first dawn. Saves and settings are in `%LOCALAPPDATA%\Emberhold`
(Linux `~/.local/share/Emberhold`, macOS `~/Library/Application Support/Emberhold`).

Enemies drop embers, which pay for upgrades. Towers near a brazier shoot faster. If you fall, the hearth pays 40 health
for your return.

Options: `--draw` (pictures show as soon as they are saved, see [DRAWING.md](DRAWING.md)), `--seed N`, `--no-music`, `--silent`, `--fullscreen`, `--data DIR` (saves and settings go there), `--seconds N`
(then prints frame times).

## Code

| file | |
| --- | --- |
| `emberhold/sim.py` | the rules: no graphics, sound or clock. All balance numbers are here |
| `emberhold/game.py` | input → commands, events → sound and particles, drawing, HUD |
| `emberhold/menus.py` | keys of every action, and the title, pause, settings and keys menus |
| `emberhold/aim.py` | aiming the bow and moving a building with a stick |
| `emberhold/saves.py` | a run as JSON and back, written by a thread |
| `emberhold/scene.py` | all around the game: hours of the day, forest, river, weather, animals |
| `emberhold/art/` | every picture, as Aseprite files; [DRAWING.md](DRAWING.md) says what the game expects of them |
| `emberhold/sounds.py` | sound effects, made by code |
| `emberhold/bot.py` | a simple player, for tests and balancing |

`pyproject.toml` pins kor to a commit on GitHub. To run the game with a local kor checkout instead:

    uv run --with-editable C:\Users\fevzi\Projects\kor emberhold

Tests and tools:

    uv run pytest                          # rules, whole bot games, headless drawing
    uv run python tools/balance.py 6       # how far the bot gets, by seed and skill
    uv run python tools/shots.py           # screenshots of a bot game, in shots/
    uv run python tools/sheet.py           # every picture, in shots/sheet.png
    uv run python tools/make_art.py        # writes stand-ins for pictures that are missing
    uv run python tools/playtest.py 45     # the bot in the real window at 3x speed
