"""Jeux PC offerts : payants en temps normal, gratuits à garder pendant une durée limitée.

Sources (prix et disponibilité pour la Nouvelle-Calédonie) :
  - Epic Games Store : freeGamesPromotions?country=NC (offre en cours et offre de la semaine suivante)
  - Steam : recherche « en promotion » + « gratuit » (cc=nc), puis fiche de chaque jeu (appdetails, cc=nc)
Un jeu n'est retenu que si son prix normal est > 0 et son prix promotionnel = 0 :
les jeux gratuits en temps normal (free-to-play) sont écartés.

Écrit offerts.json : les offres en cours et à venir, plus celles des 30 derniers jours.
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

ICI = os.path.dirname(os.path.abspath(__file__))
PAYS = os.environ.get("PAYS", "NC")
UA = "Mozilla/5.0 (compatible; play.zimb.app; jeux offerts)"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def get(url, json_=True):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "fr-FR,fr"})
            with urllib.request.urlopen(req, timeout=40) as r:
                brut = r.read().decode("utf-8", "replace")
                return json.loads(brut) if json_ else brut
        except Exception as e:
            err = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url} : {err}")


def iso(d):
    return d.astimezone(timezone.utc).isoformat(timespec="minutes") if d else None


def date_epic(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


# ---------------------------------------------------------------- Epic

def epic():
    d = get(f"https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions?locale=fr&country={PAYS}&allowCountries={PAYS}")
    out = []
    maintenant = datetime.now(timezone.utc)
    for x in d["data"]["Catalog"]["searchStore"]["elements"]:
        prix = (x.get("price") or {}).get("totalPrice") or {}
        normal = prix.get("originalPrice") or 0
        if normal <= 0:  # gratuit en temps normal (ou jeu « mystère ») : écarté
            continue
        promos = x.get("promotions") or {}
        offres = []
        for cle, a_venir in (("promotionalOffers", False), ("upcomingPromotionalOffers", True)):
            for g in promos.get(cle) or []:
                for o in g.get("promotionalOffers") or []:
                    # discountPercentage = part du prix qui reste à payer : 0 = gratuit
                    if (o.get("discountSetting") or {}).get("discountPercentage") == 0:
                        offres.append((date_epic(o.get("startDate")), date_epic(o.get("endDate")), a_venir))
        if not offres:
            continue
        debut, fin, a_venir = sorted(offres, key=lambda o: o[0] or maintenant)[0]
        if fin and fin < maintenant:
            continue
        images = {i.get("type"): i.get("url") for i in x.get("keyImages") or []}
        slug = None
        for m in ((x.get("catalogNs") or {}).get("mappings") or []) + (x.get("offerMappings") or []):
            if m.get("pageSlug"):
                slug = m["pageSlug"]; break
        slug = slug or x.get("productSlug") or x.get("urlSlug")
        out.append({
            "id": f"epic:{slug or x.get('id')}",
            "boutique": "Epic Games Store",
            "titre": x.get("title"),
            "editeur": (x.get("seller") or {}).get("name"),
            "description": x.get("description"),
            "image": images.get("Thumbnail") or images.get("OfferImageTall") or images.get("OfferImageWide"),
            "image_large": images.get("OfferImageWide") or images.get("DieselStoreFrontWide") or images.get("Thumbnail"),
            "lien": f"https://store.epicgames.com/fr/p/{slug}" if slug else "https://store.epicgames.com/fr/free-games",
            "prix_normal": normal / 10 ** ((prix.get("currencyInfo") or {}).get("decimals", 2)),
            "devise": prix.get("currencyCode") or "USD",
            "debut": iso(debut), "fin": iso(fin), "fin_texte": None,
            "statut": "a_venir" if (a_venir or (debut and debut > maintenant)) else "en_cours",
        })
    return out


# ---------------------------------------------------------------- Steam

def steam():
    out, vus = [], set()
    for start in range(0, 200, 50):
        r = get(f"https://store.steampowered.com/search/results/?query&start={start}&count=50&infinite=1"
                f"&specials=1&maxprice=free&category1=998&cc={PAYS.lower()}&l=french")
        ids = re.findall(r'data-ds-appid="(\d+)"', r.get("results_html", ""))
        if not ids:
            break
        for a in ids:
            if a in vus:
                continue
            vus.add(a)
            d = (get(f"https://store.steampowered.com/api/appdetails?appids={a}&cc={PAYS.lower()}&l=french").get(a) or {})
            data = d.get("data") if d.get("success") else None
            po = (data or {}).get("price_overview") or {}
            if not data or data.get("type") != "game" or not po.get("initial") or po.get("final", 1) != 0:
                continue
            fin_texte = None
            try:  # la date de fin n'est pas dans l'API : elle est écrite sur la page du jeu
                page = get(f"https://store.steampowered.com/app/{a}/?cc={PAYS.lower()}&l=french", json_=False)
                m = re.search(r'game_purchase_discount_countdown">\s*([^<]+?)\s*<', page)
                fin_texte = m.group(1).strip() if m else None
            except Exception:
                pass
            out.append({
                "id": f"steam:{a}",
                "boutique": "Steam",
                "titre": data.get("name"),
                "editeur": ", ".join(data.get("publishers") or []) or None,
                "description": re.sub(r"<[^>]+>", "", data.get("short_description") or "").strip() or None,
                "image": data.get("header_image"), "image_large": data.get("header_image"),
                "lien": f"https://store.steampowered.com/app/{a}/",
                "prix_normal": po["initial"] / 100, "devise": po.get("currency") or "EUR",
                "debut": None, "fin": None, "fin_texte": fin_texte, "statut": "en_cours",
            })
            time.sleep(0.5)
        time.sleep(0.5)
    return out


def main():
    f = os.path.join(ICI, "offerts.json")
    ancien = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"offerts": [], "passes": []}
    aujourdhui = datetime.now(timezone(timedelta(hours=11))).date().isoformat()
    offerts, erreurs = [], []
    for nom, fn in (("Epic", epic), ("Steam", steam)):
        try:
            l = fn(); offerts += l
            print(f"{nom} : {len(l)} jeu(x) offert(s)")
        except Exception as e:
            erreurs.append(f"{nom} : {e}")
            # la boutique n'a pas répondu : on garde ses offres d'avant plutôt que de les effacer
            offerts += [o for o in ancien.get("offerts", []) if o["boutique"].startswith(nom)]
    vu = {o["id"]: o.get("vu_le") for o in ancien.get("offerts", []) + ancien.get("passes", [])}
    for o in offerts:
        o["vu_le"] = vu.get(o["id"]) or aujourdhui
    actuels = {o["id"] for o in offerts}
    limite = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    passes = [dict(o, statut="termine") for o in ancien.get("offerts", []) if o["id"] not in actuels]
    passes += [o for o in ancien.get("passes", []) if o["id"] not in actuels and o["id"] not in {p["id"] for p in passes}]
    passes = [o for o in passes if (o.get("fin") or o.get("vu_le") or "") >= limite[:10]][:60]
    offerts.sort(key=lambda o: (o["statut"] != "en_cours", o.get("fin") or o.get("debut") or "9"))
    nouveau = {"maj": datetime.now(timezone.utc).isoformat(timespec="minutes"), "pays": PAYS, "offerts": offerts, "passes": passes}
    if {k: v for k, v in nouveau.items() if k != "maj"} == {k: v for k, v in ancien.items() if k != "maj"}:
        print("Aucun changement.")
    else:
        json.dump(nouveau, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"offerts.json : {sum(o['statut'] == 'en_cours' for o in offerts)} en cours, "
              f"{sum(o['statut'] == 'a_venir' for o in offerts)} à venir, {len(passes)} passés")
    if erreurs:
        print("Erreurs :", *erreurs, sep="\n  ")
        if len(erreurs) == 2:
            sys.exit(1)


if __name__ == "__main__":
    main()
