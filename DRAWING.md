# Drawing for Emberhold

Every picture is a file in `emberhold/art`. Those there now are stand-ins made by code; paint over them one at a time.

    uv run emberhold --draw

Open a file from `emberhold/art` in Aseprite, paint, save: it shows in the running game within a second. If a file can't be
used, the old picture stays and the reason is written on the screen. To get a stand-in back, delete the file and run
`uv run python tools/make_art.py`. `uv run python tools/sheet.py` puts all pictures on one image.

## What you draw, and what the engine adds

Draw everything as on a clear, shadowless day. Light, shadows, night, mist, reflections, glow, wind and flames are computed:
shadows or a dark night painted into a picture would be there twice.

- **Size**: one pixel in the file is one pixel in the game; the screen is 480 × 270 of them. Canvas and frame count are free.
- **Direction**: people and animals look to the right. The game mirrors them.
- **Origin**: the pivot of the slice called `pivot` stands on the ground (for things in the air: their middle). Move it if you
  move the feet. Without a slice it is the middle of the bottom edge.
- **Tags**: the game looks for the names below; keep them. A tag may have more or fewer frames.
- **Layers** with these names aren't seen but describe the material; all others are the picture:
  `glow` (what gives off light: eyes, torches, in its colour), `gloss` (white: wet or metal), `solid` (white: stops light and
  throws a shadow), `normal` (a normal map; without one the engine guesses the shape from the outline).
- `name.json` beside a picture holds two numbers, both optional: `glow_strength`, and `solid` for the whole picture.

## The files

| file | tags (frames now) | size about | |
| --- | --- | --- | --- |
| `hero` | `stand` 6, `run` 8, `air` 1, `work` 4 | 21 × 27 | work: raised, on the way down, the blow, recover. Without the bow |
| `bow` | | 13 × 17 | the arm that holds it out; origin: the shoulder. Turns to where the player aims |
| `raider`, `runner`, `brute`, `warlord` | `walk` 8, `hit` 3 | 23 × 29, 20 × 18, 35 × 41, 57 × 66 | hit: raised, on the way, through |
| `bat` | `fly` 4 | 26 × 12 | origin: its middle |
| `wall`, `tower`, `spikes`, `brazier` | `level1`, `level2`, `level3`, 3 each | 20 × 43, 28 × 66, 26 × 19, 17 × 17 | the 3 frames: whole, damaged, nearly gone. The brazier's flame isn't drawn |
| `tree`, `rock` | (each frame is a kind, 3) | 62 × 128, 55 × 20 | what can be gathered: must stand out |
| `stump`, `rubble` | | 30 × 14, 19 × 6 | what is left of them |
| `hearth` | | 44 × 14 | logs and stones, without the flame |
| `arrow` | | 15 × 3 | origin: the tip |
| `ember`, `cursor` | | 5 × 5, 11 × 11 | origin: the middle |
| `icon` | `wood`, `stone`, `ember`, `heart` | 11 × 9 | origin: top left |
| `ground` | (4) | 128 × 25 | the bank, side by side in turn; 3 rows of grass above the origin |
| `forest/…` | (each frame is a kind) | up to 180 × 263 | `far` is a flat shape; `near` the big trunks; `canopy` hangs from the top |
| `brush/…` | (each frame is a kind) | | `grass` and `reed` are also before the people's feet: keep the grass low |
| `camp/…`, `ruins/…` | | | things that only stand there |
| `animals/stag`, `doe` | `idle` 6, `graze` 6, `run` 8 | 34 × 36, 30 × 26 | |
| `animals/crow`, `heron` | `fly` 6; `idle` 3, `fish` 5 | 10 × 6, 12 × 16 | |

Feet don't slide as long as one round of `run` or `walk` covers this many pixels: hero 46, raider 18, runner 32, brute 23,
warlord 34 (`STRIDE` in `game.py`; change it with the drawing).
