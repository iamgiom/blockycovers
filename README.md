# Blocky Covers

Publie chaque jour sur Instagram une pochette d'album à deviner : un carrousel
de 4 images en 1080×1080, plein cadre et sans texte (pochette pixelisée en
8, 16 puis 32 blocs, puis l'originale). La légende donne le numéro du post et
la date, une accroche, trois indices tirés de Discogs (genre, année, label) et
5 hashtags. Le texte se modifie dans la fonction `caption` de `run_daily.py`.

En plus, un **Reel** est publié chaque soir vers 19h07 sur un autre album : une
vidéo verticale de 10 secondes où la pochette passe de 3 blocs à l'image nette
(`reel.py`). Le script tente d'y attacher un morceau de l'album via l'API Audio
d'Instagram ; si ce n'est pas possible, le Reel part sans musique.

## Les fichiers de données

- `data/albums.csv` : les 5000 albums les plus collectionnés sur Discogs
  (« Most collected »), avec leur rang et leur nombre de collectionneurs.
  Reconstruit par le workflow **Build album list**.
- `data/published.csv` : le journal des posts publiés (numéro, date, format,
  album). Un album qui y figure n'est jamais retiré, quel que soit le format.
  Carrousels et Reels ont chacun leur propre numérotation.

## Le déroulé d'un post

1. `run_daily.py prepare` tire au hasard un album de la liste absent du journal,
   récupère sa pochette sur Discogs et range les slides dans `posts/DATE_ID/`.
2. `instagram.py` publie le carrousel.
3. `run_daily.py record` ajoute le post au journal, seulement si la publication
   a réussi : un échec ne « grille » pas l'album.

## Les workflows (onglet Actions)

- **Build album list** : à lancer à la main pour (re)construire la liste.
- **Daily reel** : le Reel du soir, même fonctionnement que le carrousel.
- **Daily carousel** : le post du jour, publié automatiquement chaque jour à
  15h15 (heure de Paris, été comme hiver ; GitHub peut prendre quelques minutes
  de retard). Un seul post par jour au maximum. En lancement manuel, il ne
  publie que si la case « Publier sur Instagram » est cochée.
  Pour mettre en pause : onglet Actions > Daily carousel > « ... » > Disable workflow.

## Secrets (Settings > Secrets and variables > Actions)

- `DISCOGS_TOKEN` : jeton personnel Discogs.
- `INSTAGRAM_TOKEN` : jeton généré dans l'application Meta (connexion unifiée).

Le dépôt doit rester public pour que Meta puisse télécharger les slides.

## Tester sur son ordinateur

```bash
pip install -r requirements.txt
python3 pixel_carousel.py ma_pochette.jpg sortie/
```
