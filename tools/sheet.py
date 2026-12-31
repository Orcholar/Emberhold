"""Saves every sprite, enlarged, to shots/sheet.png."""
from pathlib import Path

import numpy as np
from PIL import Image

from emberhold.art import fill
from kor.sprites import Sheet

s = Sheet()
fill(s)
a = s.pack(400)
bg = np.full((*a.shape[:2], 3), (92, 110, 130), np.uint8)
k = a[..., 3:] / 255
Path("shots").mkdir(exist_ok=True)
Image.fromarray((bg * (1 - k) + a[..., :3] * k).astype(np.uint8)).resize((a.shape[1] * 3, a.shape[0] * 3), 0).save("shots/sheet.png")
print(a.shape, len(s.regions))
