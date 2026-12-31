"""Keys and menus: what every action is bound to, and the title, pause, settings and keys menus."""

from __future__ import annotations

from kor.input import key_label
from kor.menu import KEYS as MENU_KEYS
from kor.menu import Action, KeyBind, Menu, Slider, Toggle

from .sim import ORDER, PLANS

# what the player can rebind, in the order of the keys menu: action → (its name there, keys and buttons)
ACTIONS = {
    "left": ("Walk left", "a", "left", "pad_l_left", "pad_left"),
    "right": ("Walk right", "d", "right", "pad_l_right", "pad_right"),
    "jump": ("Jump", "space", "w", "up", "pad_a"),
    "fire": ("Shoot, place", "mouse_left", "pad_rt"),
    "use": ("Gather, repair", "e", "pad_x"),
    "upgrade": ("Upgrade", "r", "pad_y"),
    **{f"slot{i}": (PLANS[k].name, str(i + 1)) for i, k in enumerate(ORDER)},
    "prev": ("Previous building", "pad_lb"),
    "next": ("Next building", "pad_rb"),
    "cancel": ("Cancel building", "mouse_right", "pad_b"),
    "night": ("Call the night", "n", "pad_back"),
    "mute": ("Music on, off", "m"),
    "pause": ("Pause", "p"),
}
# the way out of everything: not in the keys menu, and no other action can take these keys
FIXED = {"menu": ("escape", "pad_start"), "ok": ("enter", "pad_start"), "leave": ("escape", "pad_back")}
KEPT = FIXED["menu"]


def bind(inp):
    for a, (_, *keys) in ACTIONS.items():
        inp.bind(a, *keys)
    for a, keys in (FIXED | MENU_KEYS).items():
        inp.bind(a, *keys)


def apply(inp, custom):
    """The player's own keys; anything else in the file is ignored."""
    inp.apply({a: k for a, k in custom.items() if a in ACTIONS})


def busy(inp):
    """A menu's own key came down in this tick, so it mustn't do anything else as well."""
    return any(inp.pressed(a) for a in MENU_KEYS)


def let_go(inp):
    """The key that has just closed a menu counts as released; what was held all along (walking, shooting) goes on."""
    for a in ("menu_ok", "menu_click", "menu_back"):
        if inp.pressed(a):
            inp.held.difference_update(MENU_KEYS[a])


class Key(KeyBind):
    """A row of the keys menu. All actions share one group: they are all listened to at the same time."""

    def __init__(self, inp, action):
        super().__init__(ACTIONS[action][0], inp, action, among=tuple(ACTIONS))

    def value(self):
        v = super().value()
        if v == "-" and self.inp.device == "keys" and self.action in ("prev", "next"):
            return "Wheel up" if self.action == "prev" else "Wheel down"
        if v == "-" and self.action == "pause":
            return key_label(KEPT[self.inp.device == "pad"])
        return v

    def hear(self):
        if self.inp.heard in KEPT:                            # Esc or Start: keep the old key
            self.inp.heard = None
        return super().hear()


class Opens(Action):
    """A row that leads to another menu."""

    def value(self):
        return ">"


def keys_menu(inp):
    m = Menu("Keys", [*(Key(inp, a) for a in ACTIONS), Action("Defaults", lambda: inp.apply({})),
                      Action("Back", lambda: False)], width=190)
    m.ROW = 12                                                # so that all of them fit
    return m


def settings_menu(game):
    s = game.settings
    return Menu("Settings", [
        Slider("Music", s, "music", game.set_volume), Slider("Effects", s, "effects", game.set_volume),
        Toggle("Screen shake", s, "shake"), Toggle("Rumble", s, "rumble", lambda on: on and game.rumble(0.5, 0.3, 0.2)),
        Toggle("Fullscreen", game, "full", game.app.fullscreen), Opens("Keys", keys_menu(game.app.input)),
        Action("Defaults", game.default_settings), Action("Back", lambda: False)], width=190)


def title_menu(game):
    items = [Action("New game", game.new_game), Action("Settings", settings_menu(game)), Action("Quit", game.app.quit)]
    if game.saved is not None:
        items.insert(0, Action(f"Continue (day {game.saved.night + 1})", game.go_on))
    return Menu("", items, width=130, sound=game.click)


def pause_menu(game):
    return Menu("", [Action("Resume", lambda: False), Action("Settings", settings_menu(game)),
                     Action("Back to the title", game.to_title), Action("Quit", game.app.quit)], width=130, sound=game.click)


def deepest(menu):
    while menu.child is not None:
        menu = menu.child
    return menu


def label(inp, action):
    return inp.label(action) or "-"


def both(inp, a, b):
    """A prompt for two keys that belong together: A/D, 1-4, L-stick."""
    x, y = label(inp, a), label(inp, b)
    stick = x.rsplit(" ", 1)[0]
    if stick in ("L-stick", "R-stick", "D-pad") and stick == y.rsplit(" ", 1)[0]:   # "L-stick left" and "L-stick right"
        return stick
    return f"{x}-{y}" if x.isdigit() and y.isdigit() else f"{x}/{y}"


def footer(menu, inp, back):
    """The line of help under an open menu. back: what leaving the outermost one does."""
    m = deepest(menu)
    if getattr(m.items[m.at], "waiting", False):
        return f"press the new key     {' or '.join(map(key_label, KEPT))}: keep the old one"
    do = "change" if isinstance(m.items[m.at], Key) else "choose"
    return f"{label(inp, 'menu_ok')}: {do}     {label(inp, 'menu_back')}: {back if m is menu else 'back'}"
