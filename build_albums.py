#!/usr/bin/env python3
"""Construit data/albums.csv : les 5000 albums les plus collectionnés sur Discogs.

    python3 build_albums.py            # 5000 albums (DISCOGS_TOKEN requis)
    python3 build_albums.py --limit 200
"""
import argparse
import csv
import os
import sys

import discogs

HERE = os.path.dirname(os.path.abspath(__file__))
ALBUMS = os.path.join(HERE, "data", "albums.csv")
FIELDS = ["rank", "master_id", "artist", "title", "year", "have"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=5000)
    a = p.parse_args()
    try:
        albums = discogs.top_masters(limit=a.limit)
    except discogs.DiscogsError as e:
        print(f"ÉCHEC : {e}")
        return 1
    if len(albums) < a.limit:
        print(f"Attention : seulement {len(albums)} albums récupérés sur {a.limit}.")
    with open(ALBUMS, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(albums)
    print(f"{len(albums)} albums écrits dans data/albums.csv")
    for row in albums[:10]:
        print(f"  {row['rank']:>4}. {row['artist']} - {row['title']} ({row['year']}) : "
              f"{row['have']} collectionneurs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
