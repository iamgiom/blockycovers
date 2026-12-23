#!/usr/bin/env python3
"""Blocky Covers — vidéo Reel : la pochette passe de gros blocs à l'image nette.

Format vertical 1080x1920 (9:16), environ 10 secondes, H.264, sans musique
(piste audio silencieuse pour la compatibilité).

    python3 reel.py pochette.jpg sortie.mp4
"""
import subprocess
import sys

from PIL import Image, ImageEnhance

W, H = 1080, 1920
COVER = 1000                     # côté de la pochette à l'écran
FPS = 30
REVEAL = 8.0                     # durée de la montée en netteté, en secondes
START_BLOCKS, END_BLOCKS = 3, 250  # de 3 blocs de côté jusqu'à une image quasi nette
EASE = 1.0                        # 1 : rythme régulier du début à la fin
FINAL_HOLD = 2.5                 # pochette nette à la fin
BG_BLOCKS = 6                    # le fond ne devient jamais plus net que 6 blocs


def blocks_at(t):
    """Nombre de blocs à l'instant t (0..1) : progression géométrique, lente au début."""
    return round(START_BLOCKS * (END_BLOCKS / START_BLOCKS) ** (t ** EASE))


def square(im):
    w, h = im.size
    s = min(w, h)
    return im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))


def frame(cover, blocks):
    """Une image du Reel : fond = même pixelisation, assombrie ; pochette au centre."""
    if blocks:
        art = cover.resize((blocks, blocks), Image.BOX).resize((COVER, COVER), Image.NEAREST)
    else:
        art = cover.resize((COVER, COVER), Image.LANCZOS)
    # Fond : la pochette en très gros blocs (6 au plus), étirée sur la hauteur et assombrie.
    bg_blocks = min(blocks or BG_BLOCKS, BG_BLOCKS)
    small = cover.resize((bg_blocks, bg_blocks), Image.BOX)
    bg = small.resize((H, H), Image.NEAREST).crop(((H - W) // 2, 0, (H - W) // 2 + W, H))
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    bg.paste(art, ((W - COVER) // 2, (H - COVER) // 2))
    return bg


def build(image_path, out_path):
    cover = square(Image.open(image_path).convert("RGB"))
    n_reveal = round(REVEAL * FPS)
    ffmpeg = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
         "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", out_path],
        stdin=subprocess.PIPE)
    previous, data = None, None
    for i in range(n_reveal):                   # une valeur de blocs par image : fluide
        blocks = blocks_at(i / (n_reveal - 1))
        if blocks != previous:
            data, previous = frame(cover, blocks).tobytes(), blocks
        ffmpeg.stdin.write(data)
    data = frame(cover, None).tobytes()
    for _ in range(round(FINAL_HOLD * FPS)):
        ffmpeg.stdin.write(data)
    ffmpeg.stdin.close()
    if ffmpeg.wait() != 0:
        raise RuntimeError("Échec de l'encodage vidéo.")
    return REVEAL + FINAL_HOLD


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(f"{sys.argv[2]} : {build(sys.argv[1], sys.argv[2]):.1f} s")
