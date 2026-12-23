#!/usr/bin/env python3
"""Post quotidien de Blocky Covers.

    python3 run_daily.py prepare                  # tire un album, génère slides et légende
    python3 run_daily.py prepare --format reel    # idem, mais en vidéo Reel
    python3 run_daily.py prepare --image x.jpg    # test hors ligne, sans Discogs
    python3 run_daily.py record posts/2026-12-20_45678  # note le post comme publié

« prepare » tire au hasard un album de data/albums.csv qui n'a jamais été publié
(d'après data/published.csv). « record » n'est lancé qu'après une publication
réussie, pour qu'un échec ne bloque pas l'album.
"""
import argparse
import csv
import datetime
import json
import os
import random
import sys
import tempfile
from zoneinfo import ZoneInfo

import pixel_carousel
import reel

HERE = os.path.dirname(os.path.abspath(__file__))
ALBUMS = os.path.join(HERE, "data", "albums.csv")        # les 5000 albums (build_albums.py)
PUBLISHED = os.path.join(HERE, "data", "published.csv")  # journal des posts publiés
OUTPUT = os.path.join(HERE, "posts")                     # un dossier par date
PUBLISHED_FIELDS = ["number", "date", "format", "master_id", "artist", "title", "year"]
FORMATS = ("carousel", "reel")
TZ = ZoneInfo("Europe/Paris")


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def album_key(row):
    return (row["artist"].strip().lower(), row["title"].strip().lower())


def pick_album(albums, published, rng=random):
    """Un album au hasard, jamais publié (contrôle par identifiant et par nom)."""
    done_ids = {p["master_id"] for p in published if p.get("master_id")}
    done_names = {album_key(p) for p in published}
    candidates = [a for a in albums
                  if a["master_id"] not in done_ids and album_key(a) not in done_names]
    rng.shuffle(candidates)
    return candidates


HASHTAGS = "#guessthealbum #albumcover #vinyl #musicquiz #pixelart"


def post_format(row):
    return row.get("format") or "carousel"      # les premières lignes n'avaient pas ce champ


def reel_caption(number, day):
    """Légende du Reel : numéro et date, appel au commentaire, hashtags."""
    return "\n".join([f"Reel #{number:04d} · {day.strftime('%d.%m.%Y')}",
                      "Pause the moment you know it 👀 Drop the album in the comments, "
                      "answer at the end.",
                      HASHTAGS])


def caption(number, day, genre="", year="", label=""):
    """Légende : numéro et date, accroche, indices (du plus vague au plus précis), hashtags."""
    lines = [f"#{number:04d} · {day.strftime('%d.%m.%Y')}",
             "Guess the album cover 🎵 Swipe to unblur, answer on the last slide."]
    hints = [("Genre", genre), ("Year", year if year not in ("", "0") else ""), ("Label", label)]
    hints = [(name, value) for name, value in hints if value]
    lines += [f"Hint {i} · {name}: {value}" for i, (name, value) in enumerate(hints, 1)]
    lines.append(HASHTAGS)
    return "\n".join(lines)


def prepare(image=None, albums_path=ALBUMS, skip_if_done=False, fmt="carousel"):
    albums, published = read_csv(albums_path), read_csv(PUBLISHED)
    today_iso = datetime.datetime.now(TZ).date().isoformat()
    if skip_if_done and any(p["date"] == today_iso and post_format(p) == fmt
                            for p in published):
        print(f"Un {fmt} a déjà été publié aujourd'hui : rien à faire.")
        return 0
    candidates = pick_album(albums, published)
    if not candidates:
        print("Plus aucun album à publier : relance build_albums.py ou agrandis la liste.")
        return 1

    today = datetime.datetime.now(TZ).date()
    number = sum(1 for p in published if post_format(p) == fmt) + 1   # un compteur par format

    album, cover, info = None, None, {}
    for candidate in candidates[:5]:                # pochette absente : on en tire un autre
        if image:
            album, cover, info = candidate, image, {"year": candidate.get("year", "")}
            break
        import discogs
        try:
            info = discogs.master_info(candidate["master_id"])
            cover = discogs.download_image(info["image_url"],
                                           os.path.join(tempfile.mkdtemp(), "cover.jpg"))
            album = candidate
            break
        except discogs.DiscogsError as e:
            print(f"Ignoré : {candidate['artist']} - {candidate['title']} ({e})")
    if album is None:
        print("ÉCHEC : aucune pochette récupérée après 5 essais.")
        return 1

    # Un dossier par post (date + album) : jamais réécrit, donc pas de vieille image en cache.
    suffix = "_reel" if fmt == "reel" else ""
    outdir = os.path.join(OUTPUT, f"{today.isoformat()}_{album['master_id']}{suffix}")
    os.makedirs(outdir, exist_ok=True)
    if fmt == "reel":
        reel.build(cover, os.path.join(outdir, "reel.mp4"))
        text, made = reel_caption(number, today), "1 vidéo"
    else:
        made = f"{len(pixel_carousel.build(cover, outdir))} slides"
        text = caption(number, today, info.get("genre", ""),
                       info.get("year") or album.get("year", ""), info.get("label", ""))
    with open(os.path.join(outdir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    meta = {"number": number, "date": today.isoformat(), "format": fmt,
            "master_id": album["master_id"],
            "artist": album["artist"], "title": album["title"],
            "year": info.get("year") or album.get("year", ""),
            "genre": info.get("genre", ""), "label": info.get("label", "")}
    with open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    gh_out = os.environ.get("GITHUB_OUTPUT")      # transmet le dossier aux étapes suivantes
    if gh_out:
        with open(gh_out, "a", encoding="utf-8") as f:
            f.write(f"post_dir={os.path.relpath(outdir, HERE)}\n")
    print(f"{fmt} #{number:04d} {today} : {album['artist']} - {album['title']} "
          f"({made}) -> {outdir}")
    return 0


def record(post_dir):
    with open(os.path.join(post_dir, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    published = read_csv(PUBLISHED)
    if any(p["master_id"] == str(meta["master_id"]) for p in published):
        print(f"Déjà noté : {meta['artist']} - {meta['title']}")
        return 0
    rows = [{**p, "format": post_format(p)} for p in published]   # ajoute la colonne si besoin
    rows.append({k: meta.get(k, "") for k in PUBLISHED_FIELDS})
    rows[-1]["format"] = meta.get("format", "carousel")
    with open(PUBLISHED, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PUBLISHED_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"Noté comme publié : {rows[-1]['format']} #{meta['number']:04d} "
          f"{meta['artist']} - {meta['title']}")
    return 0


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("prepare")
    pp.add_argument("--image", help="image locale : saute Discogs (test hors ligne)")
    pp.add_argument("--albums", default=ALBUMS, help=argparse.SUPPRESS)
    pp.add_argument("--skip-if-done", action="store_true",
                    help="ne rien faire si ce format a déjà été publié aujourd'hui")
    pp.add_argument("--format", choices=FORMATS, default="carousel")
    pr = sub.add_parser("record")
    pr.add_argument("post_dir")
    a = p.parse_args()
    if a.cmd == "prepare":
        return prepare(a.image, a.albums, a.skip_if_done, a.format)
    return record(a.post_dir)


if __name__ == "__main__":
    sys.exit(main())
