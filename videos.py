"""Bandes-annonces YouTube des jeux, pour les fiches (cache : videos_jeux.json).

  Android : la vidéo de la fiche Play Store (champ « video » de jeux_nc.json), sinon celle d'IGDB (par le slug IGDB) ;
  Steam   : IGDB, par le numéro Steam (external_game_source = 1) ;
  Epic    : IGDB, par le titre exact.
Une seule vidéo par jeu, la plus représentative (bande-annonce de lancement d'abord). Un jeu trouvé est
recherché à nouveau tous les 30 jours, un jeu sans vidéo tous les 7 jours. Sans identifiants IGDB
(relevé sans les secrets), seul le cache sert.
"""
import json, os
from datetime import date, timedelta

ICI = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(ICI, "videos_jeux.json")
RANG = ["launch trailer", "release date trailer", "release trailer", "official trailer", "trailer",
        "gameplay trailer", "announcement trailer", "reveal trailer", "teaser"]
PAR_REQUETE = 100


def _rang(v):
    n = (v.get("name") or "").strip().lower()
    return RANG.index(n) if n in RANG else len(RANG) + (0 if "trailer" in n else 1)


def _choix(videos):
    vs = sorted([v for v in videos or [] if v.get("video_id")], key=_rang)
    return [{"type": "youtube", "id": vs[0]["video_id"], "titre": vs[0].get("name") or "Bande-annonce", "langue": None}] if vs else []


def _igdb():
    try:
        import fetch_play
        return fetch_play.IGDB()
    except (SystemExit, Exception) as e:  # pas de secrets IGDB, ou Twitch injoignable
        print(f"Vidéos : IGDB indisponible ({e}), cache seul")
        return None


def _liste(valeurs):
    return ",".join('"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"' for v in valeurs)


def chercher(demandes):
    """demandes : {cle: (genre, valeur)} avec genre « steam » (numéro), « igdb » (slug) ou « nom » (titre).
    Retourne {cle: [media]} pour toutes les clés connues du cache après mise à jour."""
    cache = json.load(open(F, encoding="utf-8")) if os.path.exists(F) else {}
    avant = json.dumps(cache, sort_keys=True)
    auj = date.today()
    perime = lambda c: c not in cache or cache[c].get("vu", "") < (auj - timedelta(days=30 if cache[c].get("videos") else 7)).isoformat()
    a_faire = {c: d for c, d in demandes.items() if perime(c)}
    ig = _igdb() if a_faire else None
    if ig:
        trouves = {}
        for genre, endpoint, champ, filtre in (("steam", "external_games", "uid", "external_game_source = 1 & uid"),
                                               ("igdb", "games", "slug", "slug")):
            cles = {str(v): c for c, (g, v) in a_faire.items() if g == genre}
            vals = list(cles)
            for i in range(0, len(vals), PAR_REQUETE):
                lot = vals[i:i + PAR_REQUETE]
                pref = "game." if endpoint == "external_games" else ""
                try:
                    res = ig.q(endpoint, f"fields {champ},{pref}videos.video_id,{pref}videos.name; where {filtre} = ({_liste(lot)}); limit 500;")
                except Exception as e:
                    print(f"Vidéos : requête IGDB refusée ({e})")
                    continue
                for x in res:
                    vids = (x.get("game") or {}).get("videos") if endpoint == "external_games" else x.get("videos")
                    c = cles.get(str(x.get(champ)))
                    if c and vids and not trouves.get(c):
                        trouves[c] = _choix(vids)
                for v in lot:  # cherché, même sans résultat
                    trouves.setdefault(cles[v], [])
        for c, (g, v) in a_faire.items():
            if g != "nom":
                continue
            try:
                res = ig.q("games", f'fields name,videos.video_id,videos.name; where name = {_liste([v])} & videos != null; limit 3;')
            except Exception:
                continue
            trouves[c] = _choix((res[0] if res else {}).get("videos"))
        for c, vids in trouves.items():
            cache[c] = {"vu": auj.isoformat(), "videos": vids}
    if json.dumps(cache, sort_keys=True) != avant:
        with open(F, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print(f"Vidéos : {len(a_faire)} jeux à chercher, {sum(1 for c in demandes if (cache.get(c) or {}).get('videos'))}/{len(demandes)} avec vidéo")
    return {c: (cache.get(c) or {}).get("videos") or [] for c in demandes}
