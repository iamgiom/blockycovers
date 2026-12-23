#!/usr/bin/env python3
"""Publie un post sur Instagram via l'API officielle (connexion unifiée) :
un carrousel (slide_*.jpg) ou un Reel (reel.mp4), selon le contenu du dossier.

    python3 instagram.py posts/2026-11-12             # publie
    python3 instagram.py posts/2026-11-12 --dry-run   # affiche ce qui serait publié

Variables d'environnement :
    INSTAGRAM_TOKEN        jeton d'accès généré dans l'application Meta (secret)
    INSTAGRAM_ACCOUNT_ID   facultatif : identifiant du compte, sinon détecté tout seul
    MEDIA_BASE_URL    adresse publique du dépôt, ex.
                      https://raw.githubusercontent.com/iamgiom/blockycovers/main

    INSTAGRAM_MUSIC        mettre à 0 pour ne pas chercher de musique pour les Reels

Carrousel : Meta télécharge chaque image depuis son URL (JPEG, dépôt public).
Reel : la vidéo est envoyée directement à Meta (envoi « resumable »). On tente d'y
attacher un morceau de l'album via l'API Audio d'Instagram ; si ce n'est pas
possible, le Reel est publié sans musique.
Doc : https://developers.facebook.com/docs/instagram-platform/content-publishing/
"""
import argparse
import glob
import json
import os
import re
import sys
import time

import requests

# Connexion unifiée : serveur graph.facebook.com (et non graph.instagram.com).
API = os.environ.get("INSTAGRAM_API", "https://graph.facebook.com/v27.0")
HERE = os.path.dirname(os.path.abspath(__file__))


class InstagramError(RuntimeError):
    pass


def _call(method, path, token, **params):
    params["access_token"] = token
    r = requests.request(method, f"{API}/{path}", params=params, timeout=60)
    try:
        data = r.json()
    except ValueError:
        raise InstagramError(f"Réponse illisible d'Instagram ({r.status_code}).")
    if r.status_code != 200 or "error" in data:
        err = data.get("error", {})
        raise InstagramError(
            f"Instagram a refusé {method} /{path.split('/')[-1]} : "
            f"{err.get('message', r.status_code)} (code {err.get('code')})")
    return data


def wait_public(urls, timeout=180):
    """Attend que les images soient en ligne (délai de propagation après le push)."""
    deadline = time.time() + timeout
    pending = list(urls)
    while pending:
        pending = [u for u in pending if requests.head(u, timeout=30).status_code != 200]
        if not pending:
            return
        if time.time() > deadline:
            raise InstagramError(
                "Images inaccessibles publiquement (le dépôt est-il bien public ?) : "
                + pending[0])
        time.sleep(10)


def wait_ready(container_id, token, timeout=300):
    deadline = time.time() + timeout
    while True:
        status = _call("GET", container_id, token, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED") or time.time() > deadline:
            raise InstagramError(f"Préparation du média échouée (statut {status}).")
        time.sleep(5)


def find_account(token):
    """Identifiant du compte Instagram rattaché au jeton."""
    forced = os.environ.get("INSTAGRAM_ACCOUNT_ID")
    if forced:
        return forced
    accounts = _call("GET", "me/assigned_instagram_accounts", token).get("data", [])
    if not accounts:
        raise InstagramError("Aucun compte Instagram n'est rattaché à ce jeton.")
    if len(accounts) > 1:
        print(f"{len(accounts)} comptes rattachés au jeton, le premier est utilisé.")
    account = accounts[0]
    if "id" not in account:
        raise InstagramError(f"Réponse inattendue pour le compte : champs {sorted(account)}")
    return account["id"]


def publish_carousel(urls, caption, token):
    """Crée les médias, le carrousel, puis publie. Retourne (compte, identifiant du post)."""
    user = find_account(token)
    children = []
    for url in urls:
        c = _call("POST", f"{user}/media", token, image_url=url, is_carousel_item="true")
        children.append(c["id"])
    for c in children:
        wait_ready(c, token)
    carousel = _call("POST", f"{user}/media", token, media_type="CAROUSEL",
                     children=",".join(children), caption=caption)
    wait_ready(carousel["id"], token)
    post = _call("POST", f"{user}/media_publish", token, creation_id=carousel["id"])
    try:
        name = _call("GET", user, token, fields="username").get("username", user)
    except InstagramError:
        name = user
    return name, post["id"]


def _norm(name):
    name = re.sub(r"^the\s+", "", name.lower().strip())
    return re.sub(r"[^a-z0-9]+", "", name)


def find_music(user, token, artist, title):
    """Cherche un morceau de l'album dans le catalogue de l'API Audio. Retourne
    (audio_id, description) ou (None, raison). Ne lève jamais d'erreur."""
    if os.environ.get("INSTAGRAM_MUSIC", "1") == "0":
        return None, "désactivée"
    try:
        for query in (f"{artist} {title}", artist):
            results = _call("GET", "ig_audio", token, audio_type="music", user_id=user,
                            search_query=query).get("data", [])
            for r in results:
                if r.get("audio_id") and _norm(r.get("display_artist", "")) == _norm(artist):
                    return r["audio_id"], f"{r.get('display_artist')} - {r.get('title')}"
        return None, "aucun morceau de cet artiste dans le catalogue"
    except InstagramError as e:
        return None, str(e)


def publish_reel(video, caption, token, artist="", title=""):
    """Envoie la vidéo, attache la musique si possible, publie. Retourne
    (compte, identifiant du post, musique utilisée ou raison de son absence)."""
    user = find_account(token)
    audio_id, music = find_music(user, token, artist, title) if artist else (None, "")
    params = dict(media_type="REELS", upload_type="resumable", caption=caption,
                  share_to_feed="true")
    container = None
    if audio_id:
        try:
            container = _call("POST", f"{user}/media", token, **params,
                              audio_configuration=json.dumps(
                                  {"audio_id": audio_id, "audio_volume": 100, "video_volume": 1}))
        except InstagramError as e:
            music = f"refusée à la création ({e})"
    if container is None:
        container = _call("POST", f"{user}/media", token, **params)
        if audio_id:
            audio_id = None
    with open(video, "rb") as f:
        data = f.read()
    upload_url = container.get("uri") or \
        f"https://rupload.facebook.com/ig-api-upload/{API.rstrip('/').split('/')[-1]}/{container['id']}"
    r = requests.post(upload_url, data=data, timeout=300, headers={
        "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))})
    if r.status_code != 200:
        raise InstagramError(f"Envoi de la vidéo refusé ({r.status_code}) : {r.text[:200]}")
    wait_ready(container["id"], token)
    post = _call("POST", f"{user}/media_publish", token, creation_id=container["id"])
    try:
        name = _call("GET", user, token, fields="username").get("username", user)
    except InstagramError:
        name = user
    return name, post["id"], (music if audio_id else f"sans musique ({music})")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("post_dir", help="dossier du post, ex. posts/2026-11-12")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()

    post_dir = os.path.abspath(a.post_dir)
    with open(os.path.join(post_dir, "caption.txt"), encoding="utf-8") as f:
        caption = f.read().strip()
    video = os.path.join(post_dir, "reel.mp4")
    if os.path.exists(video):
        meta = {}
        if os.path.exists(os.path.join(post_dir, "meta.json")):
            with open(os.path.join(post_dir, "meta.json"), encoding="utf-8") as f:
                meta = json.load(f)
        if a.dry_run:
            print(f"Reel : {video}\n---\n{caption}")
            return 0
        token = os.environ.get("INSTAGRAM_TOKEN")
        if not token:
            print("Variable INSTAGRAM_TOKEN absente.")
            return 1
        try:
            username, post_id, music = publish_reel(video, caption, token,
                                                    meta.get("artist", ""), meta.get("title", ""))
        except InstagramError as e:
            print(f"ÉCHEC : {e}")
            return 1
        print(f"Reel publié sur @{username} (post {post_id}), musique : {music}.")
        return 0

    slides = sorted(glob.glob(os.path.join(post_dir, "slide_*.jpg")))
    if len(slides) < 2:
        print(f"Aucun carrousel ni Reel dans {a.post_dir}.")
        return 1

    base = os.environ.get("MEDIA_BASE_URL", "").rstrip("/")
    if not base:
        print("Variable MEDIA_BASE_URL absente.")
        return 1
    urls = [f"{base}/{os.path.relpath(s, HERE).replace(os.sep, '/')}" for s in slides]

    if a.dry_run:
        print("\n".join(urls))
        print("---\n" + caption)
        return 0

    token = os.environ.get("INSTAGRAM_TOKEN")
    if not token:
        print("Variable INSTAGRAM_TOKEN absente.")
        return 1
    try:
        wait_public(urls)
        username, post_id = publish_carousel(urls, caption, token)
    except InstagramError as e:
        print(f"ÉCHEC : {e}")
        return 1
    print(f"Publié sur @{username} (post {post_id}, {len(urls)} slides).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
