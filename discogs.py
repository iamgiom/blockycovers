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
    Le tri de Discogs est approximatif (son index de recherche n'est pas toujours à
    jour) : on récupère un peu plus d'albums que demandé, on vérifie la tendance
    globale, puis on retrie nous-mêmes par nombre de collectionneurs.
    """
    target = int(limit * 1.1) + 100
    albums, seen, page_medians = [], set(), []
    for page in range(1, max_pages + 1):
        data = _get(f"{API}/database/search", type="master", format="Album",
                    sort="have", sort_order="desc", per_page=per_page, page=page).json()
        results = data.get("results", [])
        if not results:
            break
        haves = sorted((r.get("community") or {}).get("have", 0) for r in results)
        page_medians.append(haves[len(haves) // 2])
        for r in results:
            master_id = r.get("master_id") or r.get("id")
            artist, _, title = (r.get("title") or "").partition(" - ")
            artist = clean_artist(artist)
            if not title or master_id in seen or artist.lower() == "various":
                continue
            seen.add(master_id)
            albums.append({"master_id": master_id, "artist": artist, "title": title.strip(),
                           "year": r.get("year") or "",
                           "have": (r.get("community") or {}).get("have", 0)})
        if len(albums) >= target:
            break
        pages = (data.get("pagination") or {}).get("pages", page)
        if page >= pages:
            break
        time.sleep(1.1)                     # reste sous 60 requêtes par minute

    # Contrôle : si l'API ignorait le tri, la première page ne dominerait pas la dernière.
    if len(page_medians) >= 3 and page_medians[0] < 2 * page_medians[-1]:
        raise DiscogsError(
            "Le classement renvoyé par Discogs ne semble pas trié par nombre de "
            f"collectionneurs (médianes par page : {page_medians}).")
    print("Collectionneurs (médiane par page) : "
          + ", ".join(str(m) for m in page_medians[:: max(1, len(page_medians) // 10)]))

    albums.sort(key=lambda a: a["have"], reverse=True)
    albums = albums[:limit]
    for i, a in enumerate(albums, 1):
        a["rank"] = i
    return albums


def master_info(master_id):
    """Pochette et indices d'un album (fiche « master ») :
    {image_url, genre, year, label}. Le label vient de l'édition principale."""
    detail = _get(f"{API}/masters/{master_id}").json()
    images = detail.get("images") or []
    primary = [i for i in images if i.get("type") == "primary"] or images
    if not primary:
        raise DiscogsError(f"Pas de pochette pour le master {master_id}.")
    label = ""
    if detail.get("main_release"):
        try:
            release = _get(f"{API}/releases/{detail['main_release']}").json()
            labels = release.get("labels") or []
            if labels:
                label = clean_artist(labels[0].get("name", ""))
        except DiscogsError:
            pass                            # le label n'est qu'un indice : on s'en passe
    genres = detail.get("genres") or []
    return {"image_url": primary[0]["uri"],
            "genre": genres[0] if genres else "",
            "year": str(detail.get("year") or ""),
            "label": label}


def download_image(url, dest):
    """Télécharge la pochette (requête authentifiée, URL signée à ne pas modifier)."""
    r = _get(url)
    with open(dest, "wb") as f:
        f.write(r.content)
    return dest
