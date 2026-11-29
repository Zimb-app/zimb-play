"""Baisses de prix sur Steam, avec leur période, vues depuis la Nouvelle-Calédonie (cc=nc).

Sources :
  - featuredcategories (« offres spéciales » en vedette) : prix et heure de fin exacte (discount_expiration) ;
  - recherche « meilleures ventes en promotion » (filter=topsellers&specials=1) : prix, remise, avis ;
    la date de fin est lue sur la page du jeu (« La promotion prend fin le 10 décembre »), une seule fois par promo.
Début de la période : Steam ne le publie pas ; c'est le jour où le relevé a vu la promotion pour la première fois.

Écrit promos_pc.json : promotions en cours (remise ≥ REMISE_MIN %), et celles terminées depuis 14 jours.
"""
import html as H, json, os, re, sys, time, unicodedata
from datetime import date, datetime, timedelta, timezone

from offerts import get

ICI = os.path.dirname(os.path.abspath(__file__))
PAYS = os.environ.get("PAYS", "NC").lower()
NB = int(os.environ.get("PROMOS_NB", "40"))
REMISE_MIN = int(os.environ.get("REMISE_MIN", "20"))
NOUMEA = timezone(timedelta(hours=11))
MOIS = {"janv": 1, "fevr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "aout": 8, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def fin_depuis_texte(t):
    """« La promotion prend fin le 10 décembre » → « 2026-12-10 » (année suivante si le mois est déjà passé)."""
    a = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    m = re.search(r"(\d{1,2})\s+([a-z]+)", a.split("fin le")[-1] if "fin le" in a else a)
    if not m:
        return None
    mois = next((v for k, v in MOIS.items() if m.group(2).startswith(k)), None)
    if not mois:
        return None
    auj = datetime.now(NOUMEA).date()
    an = auj.year + (1 if mois < auj.month - 1 else 0)
    try:
        return date(an, mois, int(m.group(1))).isoformat()
    except ValueError:
        return None


def en_vedette():
    out = {}
    f = get(f"https://store.steampowered.com/api/featuredcategories?cc={PAYS}&l=french")
    for x in (f.get("specials") or {}).get("items", []):
        if not x.get("discounted") or not x.get("original_price"):
            continue
        out[str(x["id"])] = {
            "titre": x.get("name"), "image": x.get("header_image") or x.get("large_capsule_image"),
            "prix_initial": x["original_price"] / 100, "prix": (x.get("final_price") or 0) / 100,
            "remise": x.get("discount_percent") or 0, "devise": x.get("currency") or "EUR",
            "fin": datetime.fromtimestamp(x["discount_expiration"], timezone.utc).isoformat(timespec="minutes") if x.get("discount_expiration") else None,
        }
    return out


def meilleures_ventes():
    out = {}
    for start in range(0, NB, 50):
        r = get(f"https://store.steampowered.com/search/results/?query&start={start}&count={min(50, NB - start)}&infinite=1"
                f"&filter=topsellers&specials=1&category1=998&cc={PAYS}&l=french")
        for b in re.split(r'(?=<a href="https://store.steampowered.com/app/)', r.get("results_html", ""))[1:]:
            a = re.search(r'data-ds-appid="(\d+)"', b)
            rem = re.search(r'data-discount="(\d+)"', b)
            fin = re.search(r'data-price-final="(\d+)"', b)
            ori = re.search(r'discount_original_price">([^<]+)<', b)
            if not (a and rem and fin and ori) or "," in a.group(1):
                continue
            initial = float(re.sub(r"[^\d,]", "", ori.group(1)).replace(",", ".") or 0)
            rv = re.search(r'search_review_summary[^"]*"\s+data-tooltip-html="([^"]+)"', b)
            avis_txt = avis_pct = avis_total = None
            if rv:
                t = H.unescape(rv.group(1)); avis_txt = t.split("<br>")[0].strip()
                m = re.search(r"(\d+)\s*%\D+([\d\s  .,]+)\s+évaluations", t)
                if m:
                    avis_pct, avis_total = int(m.group(1)), int(re.sub(r"\D", "", m.group(2)))
            img = re.search(r'<img src="([^"]+)"', b)
            out[a.group(1)] = {
                "titre": H.unescape((re.search(r'<span class="title">([^<]+)', b) or [None, ""])[1]),
                "image": img.group(1) if img else None,
                "prix_initial": initial, "prix": int(fin.group(1)) / 100, "remise": int(rem.group(1)), "devise": "EUR",
                "avis_txt": avis_txt, "avis_pct": avis_pct, "avis_total": avis_total,
            }
        time.sleep(0.5)
    return out


def infos_jeu(appid):
    """Résumé court de Steam, éditeur, genres et captures (appdetails) ; {} si Steam ne répond pas."""
    r = get(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc={PAYS}&l=french").get(appid) or {}
    x = r.get("data") if r.get("success") else None
    if not x:
        return {}
    genres = [g["description"] for g in x.get("genres") or []]
    return {
        "resume": re.sub(r"<[^>]+>", "", H.unescape(x.get("short_description") or "")).strip() or None,
        "editeur": ", ".join(x.get("developers") or x.get("publishers") or []) or None,
        "genres": genres,
        "genre": next((g for g in genres if g not in ("Accès anticipé", "Indépendant")), genres[0] if genres else None),
        "captures": [s.get("path_thumbnail") for s in (x.get("screenshots") or [])[:4] if s.get("path_thumbnail")],
        "sortie": (x.get("release_date") or {}).get("date") or None,
    }


CHAMPS_JEU = ("resume", "editeur", "genres", "genre", "captures", "sortie")


def main():
    f = os.path.join(ICI, "promos_pc.json")
    ancien = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"promos": [], "passes": []}
    avant = {p["id"]: p for p in ancien.get("promos", [])}
    aujourdhui = datetime.now(NOUMEA).date().isoformat()
    try:
        vedette, ventes = en_vedette(), meilleures_ventes()
    except Exception as e:
        sys.exit(f"Steam injoignable : {e} (on garde les promotions précédentes)")
    vus = {}
    for appid, x in list(ventes.items()) + list(vedette.items()):  # la vedette, plus précise sur la fin, l'emporte
        vus[appid] = dict(vus.get(appid, {}), **{k: v for k, v in x.items() if v is not None})
    promos = []
    connus = {p["id"]: p for p in ancien.get("passes", []) + ancien.get("promos", []) if "resume" in p}
    for appid, x in vus.items():
        if x.get("remise", 0) < REMISE_MIN or not x.get("prix_initial"):
            continue
        pid = f"steam:{appid}"
        p = avant.get(pid)
        meme = p and p.get("prix") == x["prix"] and p.get("remise") == x["remise"]
        o = dict(x, id=pid, boutique="Steam", lien=f"https://store.steampowered.com/app/{appid}/",
                 debut=(p.get("debut") if meme else None) or aujourdhui)
        if not o.get("fin"):
            if meme and (p.get("fin") or p.get("fin_texte")):
                o["fin"], o["fin_texte"] = p.get("fin"), p.get("fin_texte")
            else:
                try:
                    page = get(f"https://store.steampowered.com/app/{appid}/?cc={PAYS}&l=french", json_=False)
                    m = re.search(r'game_purchase_discount_countdown">\s*([^<]+?)\s*<', page)
                    o["fin_texte"] = m.group(1).strip() if m else None
                    # heure exacte quand la page affiche un compte à rebours (« prend fin dans… »), sinon la date du texte
                    ts = re.search(r"InitDailyDealTimer\(\s*\$DiscountCountdown,\s*(\d{9,11})", page)
                    o["fin"] = (datetime.fromtimestamp(int(ts.group(1)), timezone.utc).isoformat(timespec="minutes") if ts
                                else fin_depuis_texte(o["fin_texte"]))
                except Exception:
                    o["fin"] = None
                time.sleep(0.6)
        deja = connus.get(pid)
        if deja:
            o.update({k: deja.get(k) for k in CHAMPS_JEU})
        else:
            try:
                infos = infos_jeu(appid)
            except Exception:
                infos = {}
            if infos:  # sinon redemandé au prochain relevé
                o.update(infos)
            time.sleep(0.6)
        promos.append(o)
    actuels = {p["id"] for p in promos}
    limite = (datetime.now(NOUMEA).date() - timedelta(days=14)).isoformat()
    passes = [dict(p, termine_le=aujourdhui) for p in ancien.get("promos", []) if p["id"] not in actuels]
    passes += [p for p in ancien.get("passes", []) if p["id"] not in actuels and p["id"] not in {q["id"] for q in passes}]
    passes = [p for p in passes if p.get("termine_le", "") >= limite][:80]
    promos.sort(key=lambda p: (-p["remise"], p["titre"] or ""))
    nouveau = {"pays": PAYS.upper(), "remise_min": REMISE_MIN, "promos": promos, "passes": passes}
    if {k: v for k, v in ancien.items() if k != "maj"} == nouveau:
        print("Aucun changement.")
        return
    json.dump(dict(nouveau, maj=datetime.now(timezone.utc).isoformat(timespec="minutes")),
              open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"promos_pc.json : {len(promos)} promotions (≥ {REMISE_MIN} %), dont {sum(1 for p in promos if p.get('fin'))} avec date de fin ; "
          f"{len(passes)} terminées récemment")


if __name__ == "__main__":
    main()
