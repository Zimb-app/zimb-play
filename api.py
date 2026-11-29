"""API publique v1 de play.zimb.app, écrite à partir de jeux_nc.json.

Contrat commun aux projets zimb (tv, play, cine, news) :
  api/v1/index.json      description du projet et liste des fichiers
  api/v1/catalogue.json  éléments sous une forme commune, pour une recherche transversale :
      id, type, titre, sous_titre, description, image, url, etiquettes, dispo_nc, date, note (sur 10), details
Les noms de champs ne changent pas au sein d'une version ; un changement incompatible donnera api/v2.

Lancement seul : python api.py  (relit jeux_nc.json)
"""
import json, os

import shutil

import zimb_db    # base commune zimb (Supabase) : révisions, journal, fichiers de l'API
import zimb_images  # versions légères (WebP) des icônes, bannières et captures : details.images
import fiches     # un endpoint et une page par jeu
import videos     # bandes-annonces (Play Store, IGDB)
from datetime import datetime, timedelta, timezone

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.abspath(os.environ.get("SORTIE") or os.path.join(ICI, "_site"))  # le site publié, jamais commité
SITE_FICHIERS = ("index.html", "CNAME", "jeux_nc.json", "offerts.json", "sorties_pc.json", "promos_pc.json")
SITE = "https://play.zimb.app"
PHASES = {"acces_anticipe": "Accès anticipé", "beta": "Bêta", "alpha": "Alpha", "test": "En test",
          "sortie": "Sortie", "nouveaute_play": "Nouveauté Play"}


def element(j):
    play = f"https://play.google.com/store/apps/details?id={j['pkg']}"
    return {
        "id": f"play:{j['pkg']}",
        "type": "jeu",
        "titre": j.get("titre"),
        "sous_titre": " · ".join(x for x in (j.get("editeur"), j.get("genre")) if x) or None,
        "description": j.get("resume") or j.get("igdb_resume"),
        "image": (j["icone"] + "=w256-h256") if j.get("icone") else None,
        "url": play,
        "etiquettes": [PHASES.get(j.get("phase"), j.get("phase"))] + (j.get("styles") or []),
        "dispo_nc": j.get("dispo_nc"),
        "date": j.get("date") or j.get("vu_le"),
        "note": round(j["note"] * 2, 1) if isinstance(j.get("note"), (int, float)) else None,
        "details": {
            "paquet": j["pkg"],
            "phase": j.get("phase"),
            "a_venir": j.get("a_venir"),
            "preuves_test": j.get("preuves") or [],
            "editeur": j.get("editeur"),
            "genre": j.get("genre"),
            "styles": j.get("styles") or [],
            "installations": j.get("installs"),
            "installations_n": j.get("installs_n"),
            "note_play": j.get("note"),
            "votes": j.get("votes"),
            "prix": j.get("prix"),
            "devise": j.get("devise"),
            "achats_integres": j.get("achats_integres"),
            "age": j.get("age"),
            "maj_play": j.get("maj_play"),
            "captures": [u + "=h720" for u in j.get("captures") or []],
            "banniere": (j["banniere"] + "=w1024") if j.get("banniere") else None,
            "description_complete": j.get("description"),
            "igdb": j.get("igdb_url"),
            "video_play": j.get("video"),
            "vu_le": j.get("vu_le"),
            "dispo_nc_depuis": j.get("dispo_depuis"),
        },
    }


def variantes_images(e):
    """Images légères hébergées dans le bucket « images » de la base zimb (details.images) : icône 480 × 480 et
    bannière 1024 px des jeux Android ; jeux PC : la première capture (1920 × 1080), sinon l'image du jeu,
    recadrée au carré en 480 px. Les captures restent chez les boutiques."""
    d, V = e["details"], zimb_images.Variante
    if d.get("plateforme") == "Android":
        out = []
        if (e.get("image") or "").endswith("=w256-h256"):
            out.append(V("carre", "icone-480.webp", e["image"][:-len("=w256-h256")] + "=w512-h512", 480, 480))
        if d.get("banniere"):
            out.append(V("paysage", "banniere-1024.webp", d["banniere"], 1024))
        return out
    caps = d.get("captures") or []
    source = caps[0].replace(".600x338.", ".1920x1080.") if caps else e.get("image")
    return [V("carre", "carre-480.webp", source, 480, 480)] if source else []


def element_offert(o):
    """Jeu PC payant en temps normal, offert pour une durée limitée (offerts.json)."""
    a_venir = o.get("statut") == "a_venir"
    MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
    def jour(iso):  # « 2026-12-03T16:00+00:00 » → « 4 déc. » (heure de Nouméa)
        if not iso:
            return None
        d = datetime.fromisoformat(iso).astimezone(timezone(timedelta(hours=11)))
        return f"{d.day} {MOIS[d.month - 1]}"
    quand = (f"offert à partir du {jour(o.get('debut'))}" if a_venir else
             (f"offert jusqu'au {jour(o.get('fin'))}" if o.get("fin") else (o.get("fin_texte") or "offert")))
    return {
        "id": f"play:{o['id']}",
        "type": "jeu",
        "titre": o.get("titre"),
        "sous_titre": " · ".join(x for x in (o.get("boutique"), "PC", quand) if x),
        "description": o.get("description"),
        "image": o.get("image_large") or o.get("image"),
        "url": o.get("lien"),
        "etiquettes": ["Bientôt offert" if a_venir else "Offert", o.get("boutique"), "PC"],
        "dispo_nc": True,  # prix et disponibilité relevés avec la NC comme pays
        "date": o.get("debut") or o.get("vu_le"),
        "note": None,
        "details": {
            "phase": "offert", "plateforme": "PC", "boutique": o.get("boutique"), "a_venir": a_venir,
            "debut": o.get("debut"), "fin": o.get("fin"), "fin_texte": o.get("fin_texte"),
            "prix_normal": o.get("prix_normal"), "devise": o.get("devise"), "vu_le": o.get("vu_le"),
        },
    }


def element_steam(j):
    """Sortie PC récente sur Steam (sorties_pc.json)."""
    phase = "acces_anticipe" if j.get("acces_anticipe") else "sortie"
    prix = "Gratuit" if j.get("gratuit") or not j.get("prix") else f"{j['prix']:.2f} {j.get('devise') or 'EUR'}".replace(".", ",")
    return {
        "id": f"play:{j['id']}",
        "type": "jeu",
        "titre": j.get("titre"),
        "sous_titre": " · ".join(x for x in (j.get("editeur"), j.get("genre"), "Steam") if x) or None,
        "description": j.get("resume"),
        "image": j.get("image"),
        "url": j.get("lien"),
        "etiquettes": [PHASES[phase], "Steam", "PC"] + (j.get("styles") or []),
        "dispo_nc": True,  # prix relevés avec la NC comme pays (cc=nc)
        "date": j.get("date"),
        "note": round(j["avis_pct"] / 10, 1) if isinstance(j.get("avis_pct"), int) else None,
        "details": {
            "phase": phase, "plateforme": "PC", "boutique": "Steam", "editeur": j.get("editeur"),
            "genre": j.get("genre"), "genres": j.get("genres") or [], "styles": j.get("styles") or [],
            "prix": j.get("prix"), "prix_initial": j.get("prix_initial"), "remise": j.get("remise"), "devise": j.get("devise"),
            "prix_texte": prix, "avis": j.get("avis_txt"), "avis_pct": j.get("avis_pct"), "avis_total": j.get("avis_total"),
            "captures": j.get("captures") or [], "description_complete": j.get("description"), "vu_le": j.get("vu_le"),
        },
    }


def element_promo(p):
    """Baisse de prix Steam, avec sa période (promos_pc.json)."""
    fin = date_fr(p.get("fin"))
    prix = lambda v: f"{v:.2f} {p.get('devise') or 'EUR'}".replace(".", ",")
    return {
        "id": f"play:promo:{p['id']}",
        "type": "jeu",
        "titre": p.get("titre"),
        "sous_titre": f"−{p.get('remise')} % · {prix(p['prix'])} au lieu de {prix(p['prix_initial'])} · Steam" + (f" · jusqu'au {fin}" if fin else ""),
        "description": p.get("resume"),
        "image": p.get("image"),
        "url": p.get("lien"),
        "etiquettes": [f"Promo −{p.get('remise')} %", "Steam", "PC"],
        "dispo_nc": True,
        "date": p.get("debut"),
        "note": round(p["avis_pct"] / 10, 1) if isinstance(p.get("avis_pct"), int) else None,
        "details": {
            "phase": "promo", "plateforme": "PC", "boutique": "Steam", "prix": p.get("prix"), "prix_initial": p.get("prix_initial"),
            "remise": p.get("remise"), "devise": p.get("devise"), "debut": p.get("debut"), "fin": p.get("fin"),
            "fin_texte": p.get("fin_texte"), "avis": p.get("avis_txt"), "avis_pct": p.get("avis_pct"), "avis_total": p.get("avis_total"),
            "editeur": p.get("editeur"), "genre": p.get("genre"), "genres": p.get("genres") or [], "sortie": p.get("sortie"),
            "captures": p.get("captures") or [],
        },
    }


MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def date_fr(iso, heure=False):
    """« 2026-12-03 » → « 3 déc. 2026 » ; date et heure ISO → heure de Nouméa (« 4 déc. 2026, 05:00 »)."""
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)
    if d.tzinfo:
        d = d.astimezone(timezone(timedelta(hours=11)))
    txt = f"{d.day} {MOIS[d.month - 1]} {d.year}"
    return txt + (f", {d:%H:%M}" if heure and len(str(iso)) > 10 else "")


def euros(v, devise="EUR"):
    return "Gratuit" if not v else f"{v:.2f} {devise or 'EUR'}".replace(".", ",")


def appid_steam(e):
    i = e["id"].split(":")
    return i[-1] if "steam" in i else None


def slug_igdb(d):
    return d["igdb"].rstrip("/").rsplit("/", 1)[-1] if d.get("igdb") else None


def medias_et_actions(elements):
    """Une bande-annonce par jeu et le libellé du bouton vers la boutique."""
    demandes = {}
    for e in elements:
        d = e["details"]
        if d.get("plateforme") == "Android":
            if not d.get("video_play") and slug_igdb(d):
                demandes["igdb:" + slug_igdb(d)] = ("igdb", slug_igdb(d))
        elif appid_steam(e):
            demandes["steam:" + appid_steam(e)] = ("steam", appid_steam(e))
        elif e.get("titre"):
            demandes["nom:" + e["titre"]] = ("nom", e["titre"])
    trouves = videos.chercher(demandes)
    for e in elements:
        d = e["details"]
        if d.get("plateforme") == "Android":
            e["action"] = "Voir sur Google Play"
            e["medias"] = ([{"type": "youtube", "id": d["video_play"], "titre": "Bande-annonce (Play Store)", "langue": None}]
                           if d.get("video_play") else trouves.get("igdb:" + (slug_igdb(d) or "")) or [])
        else:
            b = d.get("boutique") or "la boutique"
            e["action"] = f"Récupérer sur {b}" if d.get("phase") == "offert" and not d.get("a_venir") else f"Voir sur {b}"
            cle = "steam:" + appid_steam(e) if appid_steam(e) else "nom:" + (e.get("titre") or "")
            e["medias"] = trouves.get(cle) or []


def sections_fiche(maj):
    E = fiches.E
    VERT, ROUGE = "color:var(--green)", "color:var(--red)"
    PREUVES = {"description": "la description parle d'une phase de test",
               "sans_avis": "pas encore d'avis publics (les testeurs écrivent en privé au développeur)"}
    NOTE_PROMO = ("Steam ne publie pas le début d'une promotion : c'est le jour où le relevé l'a vue pour la première fois. "
                  "Prix relevés depuis la Nouvelle-Calédonie, que Steam affiche en euros.")

    def ligne(k, v, style=""):
        return f'<li><span>{E(k)}</span><span style="{style}">{v}</span></li>' if v not in (None, "") else ""

    def nombre(n):
        return f"{n:,}".replace(",", " ")

    def galerie(caps, hauteur):
        if not caps:
            return None
        imgs = "".join(f'<img src="{E(u)}" alt="" loading="lazy" style="height:{hauteur}px;width:auto;flex:none;border:1px solid var(--faint)">'
                       for u in caps[:4])
        return ("Captures", f'<div style="display:flex;gap:8px;overflow-x:auto;padding-bottom:4px">{imgs}</div>')

    def avis(d):
        if not d.get("avis"):
            return None
        return E(d["avis"][:1].upper() + d["avis"][1:]) + (f" ({d['avis_pct']} % de {nombre(d['avis_total'])} évaluations)" if d.get("avis_pct") and d.get("avis_total") else "")

    def sections(e):
        d = e["details"]
        out, g = [], None
        if d.get("plateforme") == "Android":
            verifie = E(date_fr(maj))
            dispo = (ligne("Disponibilité", f"disponible sur le Play Store de Nouvelle-Calédonie (vérifié le {verifie})", VERT) if e.get("dispo_nc")
                     else ligne("Disponibilité", f"absent du Play Store de Nouvelle-Calédonie (vérifié le {verifie})", ROUGE))
            phase = PHASES.get(d.get("phase"), d.get("phase"))
            preuves = [PREUVES[x] for x in d.get("preuves_test") or [] if x in PREUVES]
            prix = ("Gratuit" if not d.get("prix") else E(euros(d["prix"], d.get("devise")))) + (" · achats intégrés" if d.get("achats_integres") else "")
            note = None
            if d.get("note_play"):
                note = f"{d['note_play']:.1f}".replace(".", ",") + " / 5" + (f" ({nombre(d['votes'])} avis)" if d.get("votes") else "")
            out.append(("Sur le Play Store", '<ul class="lignes">' + dispo
                        + ligne("Phase", E(phase) + (f" : {E(', '.join(preuves))}" if preuves else ""))
                        + ligne("Date annoncée" if d.get("a_venir") else "Date", E(date_fr(e.get("date"))))
                        + ligne("Prix", prix) + ligne("Installations", E(d.get("installations")))
                        + ligne("Note", E(note) if note else None) + ligne("Âge", E(d.get("age")))
                        + ligne("Mise à jour", E(date_fr(d.get("maj_play")))) + "</ul>"))
            g = galerie([u.replace("=h720", "=h360") for u in d.get("captures") or []], 200)
        elif d.get("phase") == "promo":
            fin = date_fr(d.get("fin"), heure=True) or d.get("fin_texte")
            heure_nc = " (heure de Nouméa)" if d.get("fin") and len(str(d.get("fin"))) > 10 else ""
            out.append(("La promotion", '<ul class="lignes">'
                        + ligne("Remise", f"−{E(d.get('remise'))} %", VERT)
                        + ligne("Prix en NC", f"{E(euros(d.get('prix'), d.get('devise')))} au lieu de {E(euros(d.get('prix_initial'), d.get('devise')))}")
                        + ligne("Vue depuis le", E(date_fr(d.get("debut"))))
                        + ligne("Jusqu'au", E(fin) + heure_nc if fin else None)
                        + ligne("Avis Steam", avis(d)) + "</ul>"
                        + f'<p class="note">{E(NOTE_PROMO)}</p>'))
            g = galerie(d.get("captures"), 150)
        elif d.get("phase") == "offert":
            out.append(("L'offre", '<ul class="lignes">'
                        + ligne("Boutique", E(d.get("boutique")))
                        + ligne("À partir du", E(date_fr(d.get("debut"), heure=True)))
                        + ligne("Jusqu'au", E(date_fr(d.get("fin"), heure=True) or d.get("fin_texte")))
                        + ligne("Prix normal", E(euros(d.get("prix_normal"), d.get("devise"))) if d.get("prix_normal") else None)
                        + "</ul>" + '<p class="note">Le jeu reste à vous une fois récupéré pendant la période. Heures de Nouméa.</p>'))
        else:  # sortie Steam
            prix = E(d.get("prix_texte"))
            if d.get("remise"):
                prix += f" (−{d['remise']} % au lieu de {E(euros(d.get('prix_initial'), d.get('devise')))})"
            out.append(("Sur Steam", '<ul class="lignes">'
                        + ligne("Sortie", E(date_fr(e.get("date"))))
                        + ligne("Prix en NC", prix)
                        + ligne("Accès anticipé", "oui" if d.get("phase") == "acces_anticipe" else None)
                        + ligne("Avis Steam", avis(d)) + "</ul>"))
            g = galerie(d.get("captures"), 150)
        if g:
            out.append(g)
        return out

    def infos(e):
        d = e["details"]
        igdb = d.get("igdb")
        vid = (e.get("medias") or [{}])[0]
        source_video = ("Play Store" if d.get("video_play") else "IGDB") if vid.get("id") else None
        if d.get("plateforme") == "Android":
            donnees = "Google Play" + (", IGDB" if igdb or source_video == "IGDB" else "")
        else:
            donnees = (d.get("boutique") or "") + (", IGDB (vidéo)" if source_video == "IGDB" else "")
        return [("Plateforme", E(d.get("plateforme"))),
                ("Boutique", E(d.get("boutique"))),
                ("Éditeur", E(d.get("editeur"))),
                ("Genre", E(", ".join(d.get("genres") or []) or d.get("genre"))),
                ("Styles", E(", ".join(d.get("styles") or []))),
                ("Sortie", E(d.get("sortie"))),
                ("Paquet Android", f"<code>{E(d.get('paquet'))}</code>" if d.get("paquet") else None),
                ("Fiche IGDB", f'<a href="{E(igdb)}" rel="noopener">igdb.com</a>' if igdb else None),
                ("Vidéo", E(source_video)),
                ("Sources", E(donnees))]
    return sections, infos


def charge(nom, cle):
    f = os.path.join(ICI, nom)
    return json.load(open(f, encoding="utf-8")).get(cle, []) if os.path.exists(f) else []


def ecrire(donnees=None):
    if donnees is None:
        donnees = json.load(open(os.path.join(ICI, "jeux_nc.json"), encoding="utf-8"))
    offerts = charge("offerts.json", "offerts")
    steam = charge("sorties_pc.json", "jeux")
    promos = charge("promos_pc.json", "promos")
    dossier = os.path.join(SORTIE, "api", "v1")
    os.makedirs(dossier, exist_ok=True)
    maj = donnees.get("maj") or datetime.now(timezone.utc).isoformat(timespec="minutes")
    elements = [element(j) for j in donnees["jeux"]]
    for e in elements:
        e["details"]["plateforme"] = "Android"
    elements += [element_steam(j) for j in steam]
    elements += [element_offert(o) for o in offerts]
    elements += [element_promo(p) for p in promos]
    vus, uniques = set(), []
    for e in elements:  # un jeu Steam à la fois sorti cette semaine et offert : on garde la première fiche
        if e["id"] not in vus:
            vus.add(e["id"])
            uniques.append(e)
    elements = uniques
    medias_et_actions(elements)
    fiches.preparer(elements, SITE)
    # images légères envoyées dans le bucket (seulement celles qui ont changé) ; celles des jeux sortis du
    # catalogue en sont retirées
    images = zimb_images.appliquer("play", {fiches.slug(e["id"]): variantes_images(e) for e in elements})
    for e in elements:
        if images.get(fiches.slug(e["id"])):
            e["details"]["images"] = images[fiches.slug(e["id"])]
    catalogue = {"version": 1, "projet": "play", "maj": maj, "elements": elements}
    index = {
        "version": 1,
        "projet": "play",
        "nom": "Jeux NC",
        "description": "Jeux Android en accès anticipé et nouveautés, vérifiés sur le Play Store de Nouvelle-Calédonie ; sorties PC de la semaine sur Steam et jeux PC offerts (Epic, Steam).",
        "site": SITE,
        "maj": maj,
        "frequence": "Android et Steam : quotidienne (06:41, heure de Nouméa) ; jeux offerts : toutes les 6 heures",
        "fichiers": {"catalogue": f"{SITE}/api/v1/catalogue.json", "manifeste": f"{SITE}/api/v1/manifeste.json",
                     "element": f"{SITE}/api/v1/elements/<slug>.json", "page": f"{SITE}/f/<slug>/"},
        "types": ["jeu"],
        "valeurs": {"phase": list(PHASES) + ["offert", "promo"], "plateforme": ["Android", "PC"], "styles": donnees.get("styles") or []},
        "offerts": "Jeux PC payants en temps normal, offerts à garder pour une durée limitée (Epic, Steam) : details.phase = « offert ».",
        "promos": "Baisses de prix Steam (≥ 20 %, meilleures ventes et offres en vedette) avec leur période : details.phase = « promo », details.debut (première fois vue) et details.fin.",
        "total": len(catalogue["elements"]),
    }
    # Catalogue, manifeste et journal : une révision seulement si un jeu a changé. Les installations et
    # le nombre d'avis bougent tous les jours : ils ne créent pas de révision à eux seuls.
    volatils = ("details.installations_n", "details.votes", "details.avis_total")
    r = zimb_db.publier("play", catalogue["elements"], volatils=volatils,
                        # arrivée : début de l'offre (jeux offerts), sinon date de sortie
                        nouveaute=lambda e: (e["details"].get("debut") or e.get("date")) if e["details"].get("phase") in ("offert", "promo") else e.get("date"),
                        score=lambda e: e.get("note") or 0)
    rev = zimb_db.exporter(dossier, "play", SITE, entete={"maj": maj}, volatils=volatils)
    a, m, sup = r["ajouts"], r["modifs"], r["suppressions"]
    index["revision"] = rev
    sections, infos = sections_fiche(maj)
    ecr, sup_f = fiches.publier(SORTIE, SITE, "Jeux NC", elements, sections=sections, infos=infos, couleur="#047857",
                                mention='Jeux : <a href="https://www.igdb.com" rel="noopener">IGDB.com</a>, Google Play, Steam, Epic Games Store. '
                                        "Noms, images et vidéos appartiennent à leurs éditeurs.")
    print(f"Fiches : {ecr} fichiers écrits, {sup_f} supprimés")
    with open(os.path.join(dossier, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
    for nom in SITE_FICHIERS:  # la page et les données qu'elle lit
        if os.path.exists(os.path.join(ICI, nom)):
            shutil.copy(os.path.join(ICI, nom), os.path.join(SORTIE, nom))
    print(f"révision {rev} : {a} ajouts, {m} modifs, {sup} suppressions")
    return len(catalogue["elements"])


if __name__ == "__main__":
    print("api/v1 :", ecrire(), "éléments")
