"""Every picture in emberhold/art, as it is there now, on one image: shots/sheet.png. `uv run python tools/sheet.py`"""
from pathlib import Path

from river_art import contact_sheet, save_png

from emberhold.game import ART
from kor.assets import Assets

pictures = {name: (rgba, origin, more) for _, p in sorted(Assets(ART).pictures.items()) for name, rgba, origin, more in p.sprites}
Path("shots").mkdir(exist_ok=True)
save_png("shots/sheet.png", contact_sheet(pictures, width=640, zoom=3))
print(len(pictures), "pictures in shots/sheet.png")
