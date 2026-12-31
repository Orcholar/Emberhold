# Emberhold — handoff

A side-scrolling base-defence game in pixel art on the kor engine: gather and build by day, hold the fire by night, ten
nights. First playable written 2026-12-31. "Emberhold" is a working title. README.md has the controls, options and tools.

## Decisions (the user's)

- Genre: side-scrolling base defence with little or no character progression (despite the folder name, RPG).
- Look: pixel art, not kor's character cells.
- Engine work goes into kor itself, "like a proper framework/engine"; pushing kor's `main` is allowed.
  Keep kor free of game specifics, with tests and docs for what is added.

## Environment

- uv only. `uv run emberhold`; Python 3.14; Windows 11, RTX 3060 Ti, 360 Hz screen.
- kor is pinned to a GitHub commit in `pyproject.toml` (0.4.0, aecc515), so the game installs anywhere. Edits in the local
  checkout (`C:\Users\fevzi\Projects\kor`) don't apply by themselves: try them with
  `uv run --with-editable C:\Users\fevzi\Projects\kor emberhold`, then push kor, change `rev` and run `uv sync`.
- **kor's checkout holds uncommitted work that isn't part of this game** (`midi.py`, key-release in `window.py`, arrows
  in `cells.py`, a few lines of `CLAUDE.md`; claude fm's play mode uses it). Leave it out of commits: stage by file or
  hunk. The game doesn't depend on it.

## How it fits together

- `sim.py` is the whole game without graphics, sound or clock: `Sim.step(Cmd, dt)`; results come out as `events` tuples.
  y is height above ground there, and y down on screen (`GROUND - h` in `game.py`). All balance numbers live here.
  Same seed and commands → same game (a test checks it), so use `sim.rng`, never `random`, inside it. Nothing outside may
  draw from `sim.rng` (the bot has its own) or change the sim's state (hit flashes fade in `Sim.fade`).
- `game.py` maps input → `Cmd`, events → sound, particles and notes, and draws. States: title, play, pause, won, lost.
- Keys: `ACTIONS` in `menus.py` can all be rebound and share one conflict group; Esc and Start (`FIXED`) can't be taken.
  `inp.device` ("keys" or "pad", the last one used) decides aim, ghost, prompts and pointer; `aim.py` turns the stick into
  a point. Mouse play must not change when pad code does (`test_the_mouse_plays_as_before`).
- Saves: `saves.pack/unpack` cover **every** field of `Sim`; a loaded run goes on tick for tick like the original (tests).
  Adding a field to `sim.py` that isn't a plain scalar fails a test until `saves.py` knows it; raise `saves.VERSION` whenever
  the fields change. Older saves are then refused with a note on the title, not converted. Numbers no real run has
  (`FAR`, `MOST` in `saves.py`) are refused too: they could overflow the drawing or make planning a night take forever.
- Saved at dawn (`react`, "day"), deleted when that run is lost. A new game leaves the old save until its own first dawn:
  no question to answer, and nothing is lost by a mis-click. Quitting in a night goes back to the last dawn.
- Without `store=` the game keeps everything in `saves.Memory`: tests and tools never see the player's files (`conftest.py`
  fences the real folder as well). Only `__main__.py` passes a real `Store`.
- Music volume 0 is mute: M switches between 0 and the volume before.
- Frame order: backdrop → lit sprites → dust → `canvas.light()` → flames → sparks → glow sprites → HUD (`TextLayer`) → crosshair
  (`top`, by itself: it moves all the time, and the HUD is only sent again when something in it changed).
- `art.py` draws every sprite in code; `tools/sheet.py` shows them. Sprite names are `plan/level/damage`,
  `kind/walk`, `kind/hit`; `test_sprite_names_all_exist` catches missing ones.
- Music: two decks, each composed in its own process (`calm`, `war`), crossfaded at nightfall and dawn.
- kor's `k_fire_*` simulation looks streaky at one pixel per sample; use `k_flame` (`fire.py`).

## Verified 2026-12-31

- 161 game tests pass, in about 12 s. The suites and test files are independent: run them in parallel.
- After the review fixes (knockback through walls, the dead striking, jitter on the end screens): 24 bot games per skill,
  mean last night 9.9 / 9.5 / 6.8 at skill 1 / 0.4 / 0, about as before the fixes (9.8 / 9.4 / 6.6).
- Real window, bot at 3x speed through a night: ~353 fps, frame p50 2.8 / p99 5.1 ms, 0 audio underruns, both music
  changes happened, no composer processes left after closing.
- With pads, menus and saving (kor 0.3.0): real window, silent, 7 s with a dawn's save, a pause menu and simulated pad
  input: 360 fps, p50 2.8 / p99 2.9 ms (F11 to fullscreen and back works). Packing a run takes
  well under 1 ms on the main thread, a thread writes it in ~3 ms.
  **No real gamepad was tried**: pad input was fed to kor's `Input` by hand; feel of the aim and rumble strength are guesses.
- With kor 0.4.0 (2027-01-01): pictures of a bot game are the same pixels as with 0.3.0, but for one spark a pixel aside (a rounding
  kor fixed). Real window, silent, bot at 3x through a night: 360 fps, p50 2.8 / p99 3.0 ms, 0 audio underruns.
- Keyboard and mouse gave the same commands and worlds, tick for tick, as the version before pads (random input, 12 runs of
  up to 150 s). Pushing the pad's stick within 5 degrees of an enemy hits about as often as the mouse on its middle.
- Balance is tuned with the bot only: gathering, building and shooting falls on nights 9–10; never shooting on 3–8. The bot
  has never won, and doesn't try to pick up every ember or upgrade well. **No person has play-tested it yet.**

## Open

- Play-test by hand: difficulty, pace of the 60 s day, feel of the bow and jump. Whether ten nights can be won is unproven.
- Try a real pad (see above); `NEAR`, `FAR`, `HELP` in `aim.py` and `RUMBLE` in `game.py` are the values to tune.
- **The look of kor's river scene isn't in the game yet** (kor 0.4.0: `Stage`, `examples/river.py`; the user wants the mood of the
  Kingdom series and will draw the art, probably in Aseprite). It means moving `game.py`'s drawing, `art.py`, `backdrop.py` and
  `fire.py` from `Canvas` to `Stage`; `sim.py` stays as it is.
- claude fm's `.venv` still points at kor's old folder (`C:\Users\fevzi\kor`) and can't import it; `uv sync` there should
  fix it (not done). With the right path it ran fine on kor 0.2.0.
- Delta sync failed for the session that wrote this ("returned a different thread"): it began before the repo had a commit.
  A new session should get its own thread.
