"""Fichiers d'état des relevés, gardés dans la base commune zimb au lieu de Git (version de référence).

    python zimb_etat.py telecharger <projet> fichier.json ...   avant les relevés : écrit les fichiers locaux
    python zimb_etat.py envoyer     <projet> fichier.json ...   après les relevés : les enregistre dans la base

Clé dans la base (table zimb.etat) : le nom du fichier sans « .json ». Les scripts de relevé lisent et écrivent
leurs fichiers comme avant ; seul le workflow les fait transiter par la base.

Migration : si AMORCE est défini (URL d'un dossier, par exemple l'ancien dépôt sur raw.githubusercontent.com),
un fichier encore absent de la base y est repris une fois, pour ne pas repartir de zéro.
"""
import json, os, sys, urllib.request

import zimb_db


def cle_de(nom):
    base = os.path.basename(nom)
    return base[:-5] if base.endswith(".json") else base


def telecharger(projet, fichiers):
    amorce = (os.environ.get("AMORCE") or "").rstrip("/")
    for f in fichiers:
        v = zimb_db.etat_lire(projet, cle_de(f))
        origine = "base"
        if v is None and amorce:
            try:
                with urllib.request.urlopen(f"{amorce}/{os.path.basename(f)}", timeout=60) as r:
                    v, origine = json.loads(r.read().decode("utf-8")), "amorce"
            except Exception as e:
                print(f"  {f} : rien dans la base ni à l'amorce ({e})")
        if v is None:
            print(f"  {f} : absent, le relevé partira de zéro")
            continue
        with open(f, "w", encoding="utf-8") as o:
            json.dump(v, o, ensure_ascii=False, separators=(",", ":"))
        print(f"  {f} : {os.path.getsize(f) // 1024} Ko ({origine})")


def envoyer(projet, fichiers):
    for f in fichiers:
        if not os.path.exists(f):
            print(f"  {f} : absent, non envoyé")
            continue
        with open(f, encoding="utf-8") as o:
            zimb_db.etat_ecrire(projet, cle_de(f), json.load(o))
        print(f"  {f} : enregistré ({os.path.getsize(f) // 1024} Ko)")


if __name__ == "__main__":
    action, projet, fichiers = sys.argv[1], sys.argv[2], sys.argv[3:]
    {"telecharger": telecharger, "envoyer": envoyer}[action](projet, fichiers)
