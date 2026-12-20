"""Accès à l'API Discogs : classement des albums les plus collectionnés et pochettes.

Le jeton est lu dans la variable d'environnement DISCOGS_TOKEN (jamais dans le code).
Doc : https://www.discogs.com/developers
"""
import os
import re
import time

import requests

API = "https://api.discogs.com"
USER_AGENT = "BlockyCovers/1.0"


class DiscogsError(RuntimeError):
    pass


def _headers():
    token = os.environ.get("DISCOGS_TOKEN")
    if not token:
        raise DiscogsError("Variable d'environnement DISCOGS_TOKEN absente.")
    return {"User-Agent": USER_AGENT, "Authorization": f"Discogs token={token}"}


def _get(url, **params):
    for attempt in range(4):
        r = requests.get(url, headers=_headers(), params=params or None, timeout=30)
        if r.status_code == 429:            # limite de débit : on attend et on réessaie
            time.sleep(20 * (attempt + 1))
            continue
        if r.status_code != 200:
            raise DiscogsError(f"Discogs a répondu {r.status_code} pour {url}")
        return r
    raise DiscogsError("Limite de débit Discogs atteinte après 4 essais.")


def clean_artist(name):
    """« Prince (2) » -> « Prince », « Sade* » -> « Sade »."""
    return re.sub(r"\s*\(\d+\)$", "", name.replace("*", "")).strip()


def top_masters(limit=5000, per_page=100, max_pages=100):
    """Albums (fiches « master ») classés par nombre de collectionneurs, décroissant.

    Retourne une liste de dicts {rank, master_id, artist, title, year, have}.
    Les compilations multi-artistes (« Various ») sont écartées.
    """
    albums, seen, previous_have = [], set(), None
    for page in range(1, max_pages + 1):
        data = _get(f"{API}/database/search", type="master", format="Album",
                    sort="have", sort_order="desc", per_page=per_page, page=page).json()
        results = data.get("results", [])
        if not results:
            break
        for r in results:
            have = (r.get("community") or {}).get("have", 0)
            # Contrôle : si l'API ignorait le tri, les chiffres ne décroîtraient pas.
            if previous_have is not None and have > previous_have * 1.05 + 50:
                raise DiscogsError(
                    "Le classement renvoyé par Discogs n'est pas trié par nombre de "
                    f"collectionneurs (page {page}). Le tri « Most collected » n'est "
                    "peut-être pas disponible via l'API.")
            previous_have = have
            master_id = r.get("master_id") or r.get("id")
            artist, _, title = (r.get("title") or "").partition(" - ")
            artist = clean_artist(artist)
            if not title or master_id in seen or artist.lower() == "various":
                continue
            seen.add(master_id)
            albums.append({"rank": len(albums) + 1, "master_id": master_id,
                           "artist": artist, "title": title.strip(),
                           "year": r.get("year") or "", "have": have})
            if len(albums) >= limit:
                return albums
        pages = (data.get("pagination") or {}).get("pages", page)
        if page >= pages:
            break
        time.sleep(1.1)                     # reste sous 60 requêtes par minute
    return albums


def master_cover_url(master_id):
    """URL de la pochette principale d'un album (fiche « master »)."""
    detail = _get(f"{API}/masters/{master_id}").json()
    images = detail.get("images") or []
    primary = [i for i in images if i.get("type") == "primary"] or images
    if not primary:
        raise DiscogsError(f"Pas de pochette pour le master {master_id}.")
    return primary[0]["uri"]


def download_image(url, dest):
    """Télécharge la pochette (requête authentifiée, URL signée à ne pas modifier)."""
    r = _get(url)
    with open(dest, "wb") as f:
        f.write(r.content)
    return dest
