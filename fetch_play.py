"""Jeux Android : accès anticipé et sorties récentes, vérifiés sur le Play Store de Nouvelle-Calédonie.

Sources
  - IGDB (API Twitch) : dates de sortie Android (plateforme 34) avec leur statut
    (accès anticipé, bêta, alpha, sortie complète), et lien Play Store quand il est connu.
  - Play Store : collection « Nouveaux jeux » vue depuis la NC (gl=NC).
Vérification
  - Chaque jeu est ouvert sur sa fiche Play Store avec gl=NC. Le champ de disponibilité
    vaut 1 si le jeu est proposé dans le pays, 3 sinon (testé sur des jeux réservés au Japon).

Variables d'environnement : IGDB_CLIENT_ID, IGDB_CLIENT_SECRET (ou fichier igdb.env à côté).
Écrit : jeux_nc.json (le site), etat_jeux.json (premières apparitions, historique).
"""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

ICI = os.path.dirname(os.path.abspath(__file__))
PAYS = os.environ.get("PAYS", "NC")
JOURS_RECENTS = int(os.environ.get("JOURS_RECENTS", "60"))
JOURS_TEST = int(os.environ.get("JOURS_TEST", "365"))
PAUSE = float(os.environ.get("PAUSE", "0.4"))
NOUMEA = timezone(timedelta(hours=11))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
ANDROID = 34
STATUTS = {1: "alpha", 2: "beta", 3: "acces_anticipe", 6: "sortie"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- HTTP

def http(url, data=None, headers=None, essais=3):
    h = {"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"}
    h.update(headers or {})
    for i in range(essais):
        try:
            req = urllib.request.Request(url, data=data, headers=h, method="POST" if data is not None else "GET")
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return e.code, ""
            if e.code == 429 or e.code >= 500:
                time.sleep(3 * (i + 1)); continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(3 * (i + 1))
    return 0, ""


# ---------------------------------------------------------------- IGDB

def igdb_identifiants():
    cid, sec = os.environ.get("IGDB_CLIENT_ID"), os.environ.get("IGDB_CLIENT_SECRET")
    f = os.path.join(ICI, "igdb.env")
    if (not cid or not sec) and os.path.exists(f):
        for ligne in open(f, encoding="utf-8-sig"):
            if "=" in ligne:
                k, v = ligne.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))
        cid, sec = os.environ.get("IGDB_CLIENT_ID"), os.environ.get("IGDB_CLIENT_SECRET")
    if not cid or not sec:
        sys.exit("IGDB_CLIENT_ID / IGDB_CLIENT_SECRET manquants")
    return cid.strip(), sec.strip()  # un secret collé avec un retour à la ligne est refusé par Twitch


class IGDB:
    def __init__(self):
        self.cid, sec = igdb_identifiants()
        _, txt = http("https://id.twitch.tv/oauth2/token?" + urllib.parse.urlencode(
            {"client_id": self.cid, "client_secret": sec, "grant_type": "client_credentials"}), data=b"")
        self.tok = json.loads(txt)["access_token"]

    def q(self, endpoint, corps):
        time.sleep(0.3)  # 4 requêtes/s maximum
        _, txt = http("https://api.igdb.com/v4/" + endpoint, data=corps.encode(),
                      headers={"Client-ID": self.cid, "Authorization": "Bearer " + self.tok, "Accept": "application/json"})
        return json.loads(txt or "[]")

    def tout(self, endpoint, corps, maxi=2000):
        out, off = [], 0
        while off < maxi:
            page = self.q(endpoint, f"{corps} limit 500; offset {off};")
            out += page
            if len(page) < 500:
                break
            off += 500
        return out


CHAMPS_JEU = ("game.id,game.name,game.slug,game.url,game.summary,game.first_release_date,game.game_status,"
              "game.websites.url,game.websites.type,game.external_games.uid,game.external_games.external_game_source,"
              "game.cover.image_id,game.genres.name,game.game_type,game.total_rating,game.total_rating_count,game.hypes,"
              "game.keywords.name,game.themes.name,game.game_modes.name,game.player_perspectives.name")


def pkg_depuis_igdb(g):
    for w in g.get("websites", []) or []:
        m = re.search(r"play\.google\.com/store/apps/details\?id=([\w.]+)", w.get("url", ""))
        if m:
            return m.group(1)
    for e in g.get("external_games", []) or []:
        if e.get("external_game_source") == 15 and re.fullmatch(r"[\w.]+\.[\w.]+", e.get("uid", "") or ""):
            return e["uid"]
    return None


def collecte_igdb(api):
    maintenant = int(time.time())
    vus = {}

    def ajoute(rd, statut):
        g = rd.get("game") or {}
        if not g.get("id"):
            return
        e = vus.setdefault(g["id"], {"igdb": g, "dates": {}})
        # on garde, par statut, la date la plus récente
        d = rd.get("date")
        if d and (statut not in e["dates"] or d > e["dates"][statut]):
            e["dates"][statut] = d

    # Phases de test (alpha, bêta, accès anticipé) sur Android depuis un an, y compris annoncées
    for rd in api.tout("release_dates", f"fields date,status,{CHAMPS_JEU}; where platform = {ANDROID} & status = (1,2,3) "
                                         f"& date > {maintenant - JOURS_TEST * 86400};"):
        ajoute(rd, STATUTS[rd["status"]])
    # Sorties Android récentes (sortie complète ou statut non précisé)
    for rd in api.tout("release_dates", f"fields date,status,{CHAMPS_JEU}; where platform = {ANDROID} "
                                         f"& date > {maintenant - JOURS_RECENTS * 86400} & date <= {maintenant} "
                                         f"& (status = 6 | status = null);"):
        ajoute(rd, "sortie")
    return vus


# ---------------------------------------------------------------- Play Store

def blocs(html):
    out = {}
    for m in re.finditer(r"AF_initDataCallback\(\{key: '(ds:\d+)'.*?data:(.*?), sideChannel: \{\}\}\);", html, re.S):
        try:
            out[m.group(1)] = json.loads(m.group(2))
        except ValueError:
            pass
    return out


def at(o, *chemin):
    for i in chemin:
        try:
            o = o[i]
        except (IndexError, KeyError, TypeError):
            return None
    return o


def texte(html_txt):
    if not html_txt:
        return ""
    t = re.sub(r"<br\s*/?>", "\n", html_txt)
    t = re.sub(r"<[^>]+>", "", t)
    for a, b in (("&amp;", "&"), ("&#39;", "'"), ("&quot;", '"'), ("&lt;", "<"), ("&gt;", ">"), ("&nbsp;", " ")):
        t = t.replace(a, b)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


EA_MOTS = re.compile(r"(?i)\b(early access|acc[eè]s anticip[ée]|open beta|closed beta|b[êe]ta (ouverte|ferm[ée]e|publique)|"
                     r"(en|version) b[êe]ta|soft launch|en d[ée]veloppement actif|work in progress|still in development|"
                     r"toujours en d[ée]veloppement|pas encore termin[ée])\b")


# Styles de jeu : cherchés dans les mots-clés, genres et thèmes IGDB, puis dans le titre et la description Play Store.
# Chaque style : (libellé, motif). L'ordre est celui de l'affichage.
STYLES = [
    ("A-RPG", r"\ba-?rpg\b|action[- ]?rpg|rpg d.action|hack[ -]?(and|n|&|'n')[ -]?slash|diablo[- ]?like|dungeon crawler"),
    ("Roguelite", r"rogue-?(lite|like)|roguevania"),
    ("Survivors-like", r"survivors?-?like|bullet[ -]heaven|horde survival|vampire survivors|survivor\.io|\bsurvivor\b"),
    ("Deckbuilder", r"deck-?build|construction de (deck|paquet)|card battler|jeu de cartes? (strat|tactique)"),
    ("Metroidvania", r"metroidvania"),
    ("Soulslike", r"souls-?like|soulslike"),
    ("MMORPG", r"\bmmo(rpg)?\b|massively multiplayer"),
    ("Gacha", r"\bgacha\b|hero collector|collect(ion)? de h[ée]ros"),
    ("Idle / AFK", r"\bidle\b|incr[ée]mental|\bafk\b|clicker|jeu inactif"),
    ("Tower defense", r"tower[ -]?defen[cs]e"),
    ("Auto-battler", r"auto[- ]?(battler|chess)"),
    ("Tactique / tour par tour", r"tour par tour|turn[- ]based|tactical rpg|\bsrpg\b|rpg tactique|strat[ée]gie au tour"),
    ("Stratégie 4X", r"\b4x\b|grand strategy|grande strat[ée]gie"),
    ("Survie / crafting", r"\bsurvival\b|\bsurvie\b|crafting|artisanat"),
    ("Gestion / construction", r"city[- ]?build|tycoon|management|\bgestion\b|construction de (ville|base|colonie)|colony sim"),
    ("Plateformes", r"platformer|plates?-?formes?\b"),
    ("Shoot'em up", r"shoot.?em.?up|\bshmup\b|bullet hell|danmaku"),
    ("FPS / tir", r"\bfps\b|first[- ]person shooter|third[- ]person shooter|jeu de tir|\bshooter\b"),
    ("Battle royale", r"battle royale"),
    ("MOBA", r"\bmoba\b"),
    ("Combat / baston", r"fighting game|jeu de combat|beat.?em.?up|brawler"),
    ("Horreur", r"\bhorror\b|horreur|survival horror"),
    ("Puzzle / match-3", r"match[- ]?3|\bpuzzle\b|casse-t[eê]te|r[ée]flexion"),
    ("Merge", r"\bmerge\b"),
    ("Narratif / visual novel", r"visual novel|roman visuel|interactive fiction|point[- ]and[- ]click|narrati(ve|f)|story[- ]rich"),
    ("Simulation de vie / ferme", r"farming|\bferme\b|\bcozy\b|life sim|simulation de vie"),
    ("Course", r"\bracing\b|course automobile|\bdrift|kart"),
    ("Sandbox / monde ouvert", r"sandbox|bac [àa] sable|open[- ]world|monde ouvert"),
    ("Coop / multijoueur", r"\bco-?op\b|coop[ée]rati|multijoueur|multiplayer|\bpvp\b"),
    ("Hors ligne", r"\boffline\b|hors[- ]ligne|sans (connexion|internet|wi-?fi)|no (wifi|internet)"),
    ("Portage PC / console", r"\bport(age)?\b.*\b(pc|console|steam|switch)\b|from (pc|console)|version (pc|console)"),
]
STYLES_RE = [(nom, re.compile(m, re.I)) for nom, m in STYLES]


def styles_de(igdb, fiche, desc_complete):
    """Les mots-clés IGDB comptent en entier ; dans la description, seuls les 2 500 premiers caractères."""
    morceaux = []
    for champ in ("keywords", "genres", "themes", "game_modes", "player_perspectives"):
        morceaux += [x.get("name", "") for x in (igdb or {}).get(champ, []) or []]
    morceaux += [fiche.get("titre") or "", fiche.get("genre") or "", fiche.get("resume") or "", desc_complete[:2500]]
    txt = " | ".join(morceaux)
    return [nom for nom, rx in STYLES_RE if rx.search(txt)]


def fiche_play(pkg):
    st, html = http(f"https://play.google.com/store/apps/details?id={urllib.parse.quote(pkg)}&hl=fr&gl={PAYS}")
    if st == 404:
        return {"pkg": pkg, "existe": False}
    if st != 200:
        return None
    d = at(blocs(html).get("ds:5"), 1, 2)
    if not d or not at(d, 0, 0):
        return None
    dispo = at(d, 42, 0)
    prix = at(d, 57, 0, 0, 0, 0, 1, 0, 0)
    desc = texte(at(d, 72, 0, 1))
    captures = [u for u in (at(s, 3, 2) for s in (at(d, 78, 0) or [])) if u][:4]
    maj = at(d, 145, 0, 1, 0)
    video = re.search(r"yt:movie:([A-Za-z0-9_-]{11})", str(at(d, 100, 0, 0, 3, 2) or ""))
    return {
        "pkg": pkg,
        "existe": True,
        "titre": at(d, 0, 0),
        "dispo_nc": dispo == 1,
        "code_dispo": dispo,
        "icone": at(d, 95, 0, 3, 2),
        "banniere": at(d, 96, 0, 3, 2),
        "captures": captures,
        "video": video.group(1) if video else None,
        "editeur": at(d, 68, 0),
        "genre": at(d, 79, 0, 0, 0),
        "genre_id": at(d, 79, 0, 0, 2),
        "note": round(at(d, 51, 0, 1), 1) if isinstance(at(d, 51, 0, 1), (int, float)) else None,
        "votes": at(d, 51, 2, 1),
        "installs": at(d, 13, 0),
        "installs_n": at(d, 13, 2),
        "prix": (prix / 1e6) if isinstance(prix, (int, float)) else None,
        "devise": at(d, 57, 0, 0, 0, 0, 1, 0, 1),
        "achats_integres": bool(at(d, 19, 0)),
        "resume": texte(at(d, 73, 0, 1)),
        "description": desc if len(desc) <= 900 else desc[:900].rsplit(" ", 1)[0] + "…",
        "mots_test": bool(EA_MOTS.search(desc)),
        "_desc": desc,
        "maj_play": datetime.fromtimestamp(maj, timezone.utc).date().isoformat() if isinstance(maj, int) else None,
        "age": at(d, 9, 0),
    }


# Recherches Play Store qui font remonter des jeux en test. Le Play Store n'a pas de liste publique
# de l'accès anticipé sur le web : ces jeux ne sont gardés que si leur fiche est un jeu et que la
# description parle d'accès anticipé ou de bêta.
RECHERCHES_TEST = ["early access", "accès anticipé", "open beta", "bêta", "beta test", "alpha test",
                   "early access rpg", "early access roguelike", "early access multiplayer", "jeu en développement"]


def recherches_test():
    pkgs = []
    for q in RECHERCHES_TEST:
        st, html = http(f"https://play.google.com/store/search?q={urllib.parse.quote(q)}&c=apps&hl=fr&gl={PAYS}")
        if st == 200:
            for p in re.findall(r"details\?id=([\w.]+)", html):
                if p not in pkgs:
                    pkgs.append(p)
        time.sleep(PAUSE)
    return pkgs


def collection_nouveaux_jeux():
    pkgs = []
    for url in (f"https://play.google.com/store/apps/collection/promotion_battlestar_collection_new_games?hl=fr&gl={PAYS}",
                f"https://play.google.com/store/games?hl=fr&gl={PAYS}"):
        st, html = http(url)
        if st != 200:
            continue
        if "collection" in url:
            ids = re.findall(r"details\?id=([\w.]+)", html)
        else:  # page Jeux : uniquement les liens marqués « new_games »
            ids = re.findall(r"details\?id=([\w.]+)&amp;pcampaignid=merch_published_cluster_promotion_battlestar_collection_new_games", html)
        for p in ids:
            if p not in pkgs:
                pkgs.append(p)
    return pkgs


def normalise(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[™®©]", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def cherche_pkg(nom):
    """Repli : recherche Play Store par nom, retenue seulement si le titre correspond."""
    st, html = http(f"https://play.google.com/store/search?q={urllib.parse.quote(nom)}&c=apps&hl=fr&gl={PAYS}")
    if st != 200:
        return None
    cible = normalise(nom)
    for pkg in list(dict.fromkeys(re.findall(r"details\?id=([\w.]+)", html)))[:4]:
        i = html.find(f"details?id={pkg}")
        bout = html[i:i + 4000]
        for t in re.findall(r'"([^"\\]{2,90})"', bout)[:30]:
            n = normalise(t)
            if n and (n == cible or (n.startswith(cible + " ") and len(cible) >= 6)):
                return pkg
    return None


# ---------------------------------------------------------------- Assemblage

def charge(nom, defaut):
    f = os.path.join(ICI, nom)
    if os.path.exists(f):
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    return defaut


def ecrit(nom, obj):
    f = os.path.join(ICI, nom)
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, f)


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else None


def main():
    aujourdhui = datetime.now(NOUMEA).date().isoformat()
    etat = charge("etat_jeux.json", {"jeux": {}, "pkg_igdb": {}})
    api = IGDB()

    log("IGDB : dates de sortie Android…")
    igdb = collecte_igdb(api)
    log(f"  {len(igdb)} jeux")

    candidats = {}  # pkg -> infos
    sans_pkg = 0
    for gid, e in igdb.items():
        g = e["igdb"]
        pkg = pkg_depuis_igdb(g) or etat["pkg_igdb"].get(str(gid))
        if pkg is None and str(gid) not in etat["pkg_igdb"]:
            pkg = cherche_pkg(g["name"])
            etat["pkg_igdb"][str(gid)] = pkg  # mémorisé, même vide, pour ne pas rechercher chaque jour
            time.sleep(PAUSE)
        if not pkg:
            sans_pkg += 1
            continue
        candidats[pkg] = {"igdb": g, "dates": e["dates"], "sources": ["igdb"]}
    log(f"  {len(candidats)} avec une fiche Play Store, {sans_pkg} sans")

    log("Play Store : collection « Nouveaux jeux »…")
    for pkg in collection_nouveaux_jeux():
        candidats.setdefault(pkg, {"igdb": None, "dates": {}, "sources": []})["sources"].append("play_nouveautes")
    log("Play Store : recherches « early access », « bêta »…")
    for pkg in recherches_test():
        candidats.setdefault(pkg, {"igdb": None, "dates": {}, "sources": []})["sources"].append("play_recherche")
    log(f"  {len(candidats)} jeux à vérifier")

    hier = {j["pkg"]: j for j in charge("jeux_nc.json", {}).get("jeux", [])}
    jeux = []
    for i, (pkg, c) in enumerate(candidats.items(), 1):
        f = fiche_play(pkg)
        time.sleep(PAUSE)
        if f is None:
            if pkg in hier:
                log(f"  ? {pkg} : fiche illisible, on garde celle de la veille")
                jeux.append(hier[pkg])
            else:
                log(f"  ? {pkg} : fiche illisible")
            continue
        if not f["existe"]:
            continue
        if c["sources"] == ["play_recherche"] and not (str(f.get("genre_id") or "").startswith("GAME") and f["mots_test"]
                                                      and (f["votes"] or 0) < 50):
            # Résultat de recherche : il faut un jeu, une description qui parle de test, et (presque) pas
            # d'avis publics. Sinon « bêta » ou « accès anticipé » désigne un événement ou un mode de jeu.
            continue
        g = c["igdb"] or {}
        dates = c["dates"]
        test = [s for s in ("acces_anticipe", "beta", "alpha") if s in dates]
        # Un jeu en test sur Android qui a depuis eu une sortie complète n'est plus en test.
        if test and "sortie" in dates and dates["sortie"] > max(dates[s] for s in test):
            test = []
        # IGDB n'est pas toujours mis à jour quand un jeu sort de sa phase de test : on exige une
        # confirmation par le Play Store. Un jeu en accès anticipé Play n'a pas d'avis publics
        # (les testeurs écrivent en privé au développeur) ; sinon, la description doit le dire.
        preuves = []
        if f["mots_test"]:
            preuves.append("description")
        if not f["votes"]:
            preuves.append("sans_avis")
        igdb_disait = None
        if test and not preuves:
            igdb_disait, date_test = test[0], dates[test[0]]
            test = []
            dates = dict(dates, sortie=max(dates.get("sortie", 0), date_test))
        if test:
            phase = test[0]
            date_phase = dates[phase]
        elif "sortie" in dates:
            phase, date_phase = "sortie", dates["sortie"]
        else:
            phase, date_phase = ("test" if f["mots_test"] else "nouveaute_play"), None
        hist = etat["jeux"].setdefault(pkg, {"vu_le": aujourdhui})
        hist["vu"] = aujourdhui
        if hist.get("dispo_nc") != f["dispo_nc"]:
            hist["dispo_nc"], hist["dispo_depuis"] = f["dispo_nc"], aujourdhui
        f.update({
            "phase": phase,
            "preuves": preuves if phase in ("acces_anticipe", "beta", "alpha", "test") else [],
            "igdb_disait": igdb_disait,
            "date": iso(date_phase),
            "a_venir": bool(date_phase and date_phase > time.time()),
            "sources": c["sources"],
            "vu_le": hist["vu_le"],
            "dispo_depuis": hist.get("dispo_depuis"),
            "igdb_url": g.get("url"),
            "igdb_resume": (g.get("summary") or "")[:600] or None,
            "igdb_genres": [x["name"] for x in g.get("genres", []) or []],
            "hype": g.get("hypes"),
            "styles": styles_de(g, f, f.pop("_desc", "")),
        })
        if not f["titre"] and g.get("name"):
            f["titre"] = g["name"]
        jeux.append(f)
        if i % 25 == 0:
            log(f"  {i}/{len(candidats)}")

    # nettoyage de l'état : on oublie les jeux absents depuis 60 jours
    limite = (datetime.now(NOUMEA).date() - timedelta(days=60)).isoformat()
    etat["jeux"] = {k: v for k, v in etat["jeux"].items() if v.get("vu", "") >= limite}

    jeux.sort(key=lambda j: (j["date"] or j["vu_le"]), reverse=True)
    n_nc = sum(j["dispo_nc"] for j in jeux)
    ecrit("jeux_nc.json", {
        "maj": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "pays": PAYS,
        "total": len(jeux),
        "dispo_nc": n_nc,
        "styles": [nom for nom, _ in STYLES],
        "jeux": jeux,
    })
    ecrit("etat_jeux.json", etat)
    log(f"Terminé : {len(jeux)} jeux, {n_nc} disponibles en {PAYS}, {len(jeux) - n_nc} non disponibles.")


if __name__ == "__main__":
    main()
