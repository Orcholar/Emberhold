"""A playthrough video with sound, without a window: the bot plays seed 4 and the moments in CLIPS go to
shots/emberhold.mp4. `uv run --with imageio-ffmpeg python tools/video.py`

Every tick is one frame (60 fps) and pulls its 1/60 s from the real mixer, so picture and sound can't drift however slowly
it renders. Between clips the game goes on unrecorded. A change to the rules or the bot changes the game: choose CLIPS anew."""
import random
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from kor.app import App
from kor.sound import SR

from shots import Played

OUT, SEED, FPS, SCALE = Path("shots"), 4, 60, 4
CLIPS = [(0.0, 5.3), (17.0, 22.0), (55.5, 63.5), (81.0, 90.0),    # seconds of play: building, gathering, nightfall, dawn
         (312.0, 315.5), (481.0, 484.5), (518.5, 530.0),          # an upgrade; the warlord comes, fights and falls
         (746.0, 753.5), (995.0, 1003.0), (1154.0, None)]         # walls fall; the ninth night; the last one, to its end
TITLE, END, FADE = 3.5, 5.5, 0.3


class Recorder:
    def __init__(self, app, game, video):
        self.app, self.game, self.video, self.sound, self.frames = app, game, video, [], 0

    def frame(self, dim=1.0):
        app = self.app
        app.headless(self.game, 1)
        img = np.clip(app.canvas.color.numpy() * dim, 0, 1)
        self.video.stdin.write((img * 255 + 0.5).astype(np.uint8).tobytes())
        for d in app.mixer.decks.values():                    # the composers must stay ahead: wait for them
            while d.engine.queued < SR:
                time.sleep(0.01)
        self.sound.append(app.mixer.pull(SR // FPS))
        self.frames += 1

    def clip(self, seconds=None, until=None):
        """Records for so long, or until something is true; fades in, and out where the end is known."""
        for d in self.app.mixer.decks.values():
            d.rate = 1 / 0.8                                  # music that changed while nobody listened: catch up
        n = round(seconds * FPS) if seconds else None
        i = 0
        while i < n if n else not until():
            ends = (n - i) / (FADE * FPS) if n else 1.0
            self.frame(min(1.0, (i + 1) / (FADE * FPS), ends))
            i += 1


def main():
    OUT.mkdir(exist_ok=True)
    random.seed(1)
    app, game = App(canvas=(480, 270)), Played(SEED)
    app.headless(game, 1, draw=False)                         # loads, and starts the composers
    mixer, cv = app.mixer, app.canvas
    for d in mixer.decks.values():
        d.engine.position = lambda e=d.engine: e.played       # flames follow the beat: by samples, not the wall clock
    silent, final = OUT / "video.tmp.mp4", OUT / "emberhold.mp4"
    ff = [get_ffmpeg_exe(), "-y", "-loglevel", "error"]
    video = subprocess.Popen([*ff, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{cv.W}x{cv.H}", "-r", str(FPS), "-i", "-",
                              "-vf", f"scale=iw*{SCALE}:ih*{SCALE}:flags=neighbor,format=yuv420p", "-c:v", "libx264",
                              "-preset", "medium", "-crf", "23", str(silent)], stdin=subprocess.PIPE)
    rec = Recorder(app, game, video)
    try:
        mixer.running = True
        rec.clip(TITLE)
        game.state, tick = "play", 0
        for start, end in CLIPS:
            mixer.running = False                             # no sounds from what isn't shown
            while tick < round(start * FPS):
                app.headless(game, 1, draw=False)
                tick += 1
            mixer.running = True
            print(f"{rec.frames / FPS:5.1f} s: play from {start}, night {game.sim.night}", flush=True)
            if end is None:
                rec.clip(until=lambda: game.state != "play")
            else:
                rec.clip(end - start)
                tick += round((end - start) * FPS)
        rec.clip(END)
    finally:
        video.stdin.close()
        video.wait()
        mixer.close()
    pcm = np.concatenate(rec.sound) * 0.65                    # room for the peaks that AAC adds
    n = int(1.5 * SR)
    pcm[-n:] *= np.linspace(1, 0, n)[:, None]
    print(f"{rec.frames / FPS:.1f} s, {game.state} on night {game.sim.night}; sound peak {np.abs(pcm).max():.2f}, "
          f"rms {np.sqrt((pcm ** 2).mean()):.3f}; underruns {[d.engine.underruns for d in mixer.decks.values()]}")
    with wave.open(str(OUT / "video.tmp.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((pcm * 32767).astype("<i2").tobytes())
    subprocess.run([*ff, "-i", str(silent), "-i", str(OUT / "video.tmp.wav"), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(final)], check=True)
    silent.unlink(), (OUT / "video.tmp.wav").unlink()
    print(final, round(final.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
