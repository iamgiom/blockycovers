#!/usr/bin/env python3
"""Blocky Covers — générateur de carrousel Instagram.

Chaque post : la pochette pixelisée en 8, 16 puis 32 blocs de côté, puis
l'originale. Plein cadre, sans texte, en 1080x1080 (JPEG, seul format accepté
par l'API Instagram).

Test sur une image locale :
    python3 pixel_carousel.py pochette.jpg dossier_sortie
"""
import os
import sys

from PIL import Image

SIZE = 1080
DEFAULT_LEVELS = (8, 16, 32)


def square(im):
    """Recadre au centre en carré."""
    w, h = im.size
    s = min(w, h)
    left, top = (w - s) // 2, (h - s) // 2
    return im.crop((left, top, left + s, top + s))


def pixelate(im, n):
    """Moyenne par bloc (n x n), puis agrandissement sans lissage."""
    return im.resize((n, n), Image.BOX).resize((SIZE, SIZE), Image.NEAREST)


def contact_sheet(slides, thumb=360, pad=12):
    sheet = Image.new("RGB", (len(slides) * (thumb + pad) + pad, thumb + 2 * pad), (40, 40, 44))
    for i, s in enumerate(slides):
        sheet.paste(s.resize((thumb, thumb), Image.LANCZOS), (pad + i * (thumb + pad), pad))
    return sheet


def build(image_path, outdir, levels=DEFAULT_LEVELS):
    """Génère les slides dans outdir et retourne la liste des fichiers."""
    im = square(Image.open(image_path).convert("RGB"))
    os.makedirs(outdir, exist_ok=True)
    slides = [pixelate(im, n) for n in levels]
    slides.append(im.resize((SIZE, SIZE), Image.LANCZOS))
    paths = []
    for i, s in enumerate(slides, 1):
        p = os.path.join(outdir, f"slide_{i}.jpg")
        s.save(p, "JPEG", quality=95, subsampling=0)
        paths.append(p)
    contact_sheet(slides).save(os.path.join(outdir, "preview.png"))
    return paths


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    out = build(sys.argv[1], sys.argv[2])
    print(f"{sys.argv[2]}: {len(out)} slides")
