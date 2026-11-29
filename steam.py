"""Sorties PC récentes sur Steam, vues depuis la Nouvelle-Calédonie (cc=nc).

Source : la liste « nouveautés populaires » de Steam triée par date de sortie (filtre popularnew),
puis la fiche de chaque jeu (appdetails, cc=nc) : description, genres, prix, captures.
Les avis (« très positives, 92 % ») viennent des résultats de recherche, sans requête de plus.
Un jeu en accès anticipé sur Steam est signalé (genre Steam n° 70).

Écrit sorties_pc.json : les jeux sortis depuis JOURS_PC jours (7 par défaut).
"""
import html as H, json, os, re, sys, time, unicodedata
from datetime import date, datetime, timedelta, timezone

from offerts import get  # même client HTTP que les jeux offerts
from fetch_play import styles_de, STYLES, texte

ICI = os.path.dirname(os.path.abspath(__file__))
PAYS = os.environ.get("PAYS", "NC").lower()
JOURS = int(os.environ.get("JOURS_PC", "7"))
MAXI = int(os.environ.get("MAXI_PC", "150"))
MOIS = {"janv": 1, "fevr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "aout": 8, "sept": 9, "oct": 10, "nov": 11, "dec": 12}
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def date_fr(s):
    """« 27 nov. 2026 », « 21 aout 2012 », « 4 mars 2025 » → date (None si illisible, ex. « Bientôt »)."""
    t = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    m = re.search(r"(\d{1,2})\s+([a-z]+)\.?\s+(\d{4})", t)
    if not m:
        return None
    mois = next((v for k, v in MOIS.items() if m.group(2).startswith(k)), None)
    return date(int(m.group(3)), mois, int(m.group(1))) if mois else None


def liste_recente():
    """[(appid, titre, date, avis_txt, avis_pct, avis_total)] des nouveautés populaires, de la plus récente à la plus ancienne."""
    out, limite = [], date.today() - timedelta(days=JOURS)
    for start in range(0, 400, 50):
        r = get(f"https://store.steampowered.com/search/results/?query&start={start}&count=50&infinite=1"
                f"&filter=popularnew&sort_by=Released_DESC&category1=998&cc={PAYS}&l=french")
        blocs = re.split(r'(?=<a href="https://store.steampowered.com/app/)', r.get("results_html", ""))[1:]
        if not blocs:
            break
        for b in blocs:
            a = re.search(r'data-ds-appid="(\d+)"', b)
            if not a:
                continue
            d = date_fr((re.search(r'search_released[^>]*>\s*([^<]*)<', b) or [None, ""])[1])
            rv = re.search(r'search_review_summary[^"]*"\s+data-tooltip-html="([^"]+)"', b)
            txt = pct = total = None
            if rv:
                t = H.unescape(rv.group(1))
                txt = t.split("<br>")[0].strip()
                m = re.search(r"(\d+)\s*%\D+([\d\s  .,]+)\s+évaluations", t)
                if m:
                    pct, total = int(m.group(1)), int(re.sub(r"\D", "", m.group(2)))
            out.append((a.group(1), d, txt, pct, total))
        derniere = next((x[1] for x in reversed(out) if x[1]), None)
        if derniere and derniere < limite:
            break
        time.sleep(0.5)
    return [x for x in out if x[1] and limite <= x[1] <= date.today()][:MAXI]


def fiche(appid, d, avis_txt, avis_pct, avis_total):
    r = get(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc={PAYS}&l=french").get(appid) or {}
    x = r.get("data") if r.get("success") else None
    if not x or x.get("type") != "game" or (x.get("release_date") or {}).get("coming_soon"):
        return None
    genres = [g["description"] for g in x.get("genres") or []]
    ea = any(str(g.get("id")) == "70" for g in x.get("genres") or [])
    po = x.get("price_overview") or {}
    desc = texte(x.get("detailed_description") or "")
    j = {
        "id": f"steam:{appid}",
        "titre": x.get("name"),
        "editeur": ", ".join(x.get("developers") or x.get("publishers") or []) or None,
        "genre": next((g for g in genres if g not in ("Accès anticipé", "Indépendant")), genres[0] if genres else None),
        "genres": genres,
        "acces_anticipe": ea,
        "resume": re.sub(r"<[^>]+>", "", H.unescape(x.get("short_description") or "")).strip() or None,
        "description": desc[:900] + ("…" if len(desc) > 900 else "") if desc else None,
        "image": x.get("header_image"),
        "captures": [s.get("path_thumbnail") for s in (x.get("screenshots") or [])[:4] if s.get("path_thumbnail")],
        "date": d.isoformat(),
        "gratuit": bool(x.get("is_free")),
        "prix": (po.get("final") or 0) / 100 if po else 0,
        "prix_initial": (po.get("initial") or 0) / 100 if po else 0,
        "remise": po.get("discount_percent") or 0,
        "devise": po.get("currency") or "EUR",
        "avis_txt": avis_txt, "avis_pct": avis_pct, "avis_total": avis_total,
        "lien": f"https://store.steampowered.com/app/{appid}/",
    }
    mots = [{"name": n} for n in genres + [c["description"] for c in x.get("categories") or []]]
    j["styles"] = styles_de({"keywords": mots}, {"titre": j["titre"], "genre": j["genre"], "resume": j["resume"]}, desc)
    return j


def main():
    f = os.path.join(ICI, "sorties_pc.json")
    ancien = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"jeux": []}
    vu = {j["id"]: j.get("vu_le") for j in ancien.get("jeux", [])}
    aujourdhui = datetime.now(timezone(timedelta(hours=11))).date().isoformat()
    liste = liste_recente()
    print(f"Steam : {len(liste)} nouveautés populaires sur {JOURS} jours")
    jeux = []
    for appid, d, txt, pct, total in liste:
        try:
            j = fiche(appid, d, txt, pct, total)
        except Exception as e:
            print(f"  ? {appid} : {e}")
            j = next((k for k in ancien.get("jeux", []) if k["id"] == f"steam:{appid}"), None)
        if j:
            j["vu_le"] = vu.get(j["id"]) or aujourdhui
            jeux.append(j)
        time.sleep(0.4)
    if not jeux and ancien.get("jeux"):
        sys.exit("Aucun jeu relevé : on garde la liste précédente.")
    jeux.sort(key=lambda j: j["date"], reverse=True)
    json.dump({"maj": datetime.now(timezone.utc).isoformat(timespec="minutes"), "pays": PAYS.upper(), "jours": JOURS,
               "styles": [n for n, _ in STYLES], "jeux": jeux},
              open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"sorties_pc.json : {len(jeux)} jeux, dont {sum(j['acces_anticipe'] for j in jeux)} en accès anticipé")


if __name__ == "__main__":
    main()
