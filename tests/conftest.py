"""One headless game per test file, and a fence around the player's real files."""

import kor.store
import pytest
from kor.app import App

from emberhold.game import Emberhold


@pytest.fixture(autouse=True, scope="session")
def no_real_files():
    """The game's data folder must stay out of reach of every test, whatever a test forgets."""
    def fence(app):
        raise AssertionError("a test reached for the player's own data folder")
    kor.store.data_folder = fence


@pytest.fixture(scope="module")
def played():
    app, g = App(dev="cpu"), Emberhold(1, music=False)
    app.headless(g, 5)
    return app, g


@pytest.fixture
def fresh(played):
    """The title screen of a first start: default settings, nothing saved."""
    app, g = played
    app.input.held.clear()
    app.input.end_tick()
    app.input.apply({})
    app.input.sticks = {"left": (0.0, 0.0), "right": (0.0, 0.0)}
    app.input.device, app.input.mouse, app.quitting = "keys", (0.0, 0.0), False
    g.store.data.clear()
    g.settings.reset()
    g.used, g.seed = False, 1
    g.to_title()
    return app, g


@pytest.fixture
def tap(fresh):
    app, g = fresh

    def press(*keys):
        for key in keys:
            app.input.key_down(key)
            app.headless(g, 1, draw=False)
            app.input.key_up(key)
            app.headless(g, 1, draw=False)
    return press
