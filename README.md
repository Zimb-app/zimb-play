# Jeux NC : Android vérifié en Nouvelle-Calédonie, sorties Steam et jeux PC offerts

Site : https://play.zimb.app

```
GitHub Actions (quotidien, 06:41 heure NC)                      GitHub Pages (play.zimb.app)
fetch_play.py ── IGDB (dates de sortie Android, phases de test) ─┐
              └─ Play Store « Nouveaux jeux » (gl=NC) ───────────┤
                 Fiche Play Store de chaque jeu (gl=NC) ─────────┴─> jeux_nc.json ──> index.html
```

| Fichier | Rôle |
|---|---|
| `fetch_play.py` | Relève les jeux, retrouve leur fiche Play Store, vérifie la disponibilité en NC. Bibliothèque standard Python uniquement. |
| `index.html` | Le site, en deux plateformes. **Android** : Accès anticipé, Sorties, Bientôt. **PC** : Sorties de la semaine (Steam), Offerts (Epic, Steam). Filtres prix, genre, styles ; tris. |
| `steam.py` | Sorties PC des 7 derniers jours sur Steam (nouveautés populaires, prix pour la NC) → `sorties_pc.json`. |
| `offerts.py` | Jeux PC payants en temps normal, offerts à garder (Epic, Steam) → `offerts.json`. |
| `promos.py` | Baisses de prix Steam avec leur période → `promos_pc.json`. |
| `api.py` | Construit le site dans `_site/` : API `api/v1/` (contrat commun zimb, révisions par la base), fiches `f/`, page et données. |
| `zimb_db.py`, `zimb_etat.py` | Base commune zimb (Supabase) : publication du catalogue ; fichiers d'état des relevés. |
| `zimb_images.py` | Images légères (WebP) dans le bucket `images` de la base zimb : `details.images` (voir plus bas). |
| `.github/workflows/quotidien.yml` | Chaque jour à 06:41 (NC) : Android, Steam, site. |
| `.github/workflows/offres.yml` | Toutes les 6 heures, et à chaque push : jeux offerts, promos, site. Même groupe de concurrence. |
| `igdb.env` | Identifiants IGDB pour un lancement local. **Jamais versionné** (`.gitignore`). |

## Sources

- **IGDB** (API gratuite de Twitch) : dates de sortie sur Android (plateforme 34) avec leur statut :
  accès anticipé, bêta, alpha (12 derniers mois et annonces), sortie complète (60 derniers jours).
  Le lien Play Store vient des liens IGDB du jeu ; sinon, une recherche Play Store par nom, retenue
  seulement si le titre correspond.
- **Play Store** : collection « Nouveaux jeux » vue depuis la NC.

Seule la phase **Android** compte : un jeu en accès anticipé sur Steam mais sorti sur Android est une sortie.
Un jeu en test sur Android qui a depuis eu une sortie complète quitte l'onglet Accès anticipé.

**Confirmation par le Play Store.** IGDB n'est pas toujours mis à jour quand un jeu sort de sa phase de test
(ex. Among the Sleep, marqué « Early Access » depuis mars 2026 avec plus de 6 000 avis). Le Play Store ne marque
pas l'accès anticipé dans ses pages web ; un jeu reste donc dans l'onglet Accès anticipé seulement si sa fiche
le confirme : **pas d'avis publics** (en accès anticipé, les retours vont en privé au développeur) ou une
**description** qui parle d'accès anticipé ou de bêta. Sinon il passe en sortie, avec la mention de ce que
disait IGDB. Des **recherches Play Store** (« early access », « bêta »…) complètent IGDB ; leurs résultats ne
sont gardés que pour un jeu, avec une description qui parle de test et moins de 50 avis publics.

**La liste n'est pas exhaustive** : la rubrique « Accès anticipé » du Play Store n'existe que dans l'application
Android, sans équivalent public sur le web.

## PC : sorties Steam et jeux offerts

- **Sorties de la semaine** : la liste « nouveautés populaires » de Steam triée par date (`filter=popularnew`,
  `sort_by=Released_DESC`, `cc=nc`), limitée aux 7 derniers jours (`JOURS_PC`). Pour chaque jeu, la fiche
  `appdetails` (description, genres, captures, prix). Les avis (« très positives, 92 % ») viennent des résultats
  de recherche. Un jeu du genre Steam n° 70 est marqué **accès anticipé**. Les styles sont détectés comme pour Android.
- **Jeux offerts** : payants en temps normal (prix normal > 0), gratuits à garder (prix promotionnel = 0).
  Les jeux gratuits en permanence sont écartés.
  - Epic : `freeGamesPromotions?country=NC` donne l'offre en cours et celle de la semaine suivante, avec les dates.
  - Steam : recherche `specials=1&maxprice=free` (`cc=nc`), puis vérification de chaque jeu avec `appdetails`.
    La date de fin n'est pas dans l'API : elle est lue sur la page du jeu (« La promotion prend fin le… »).
  - Une boutique injoignable garde ses offres précédentes ; les offres terminées restent 30 jours dans `passes`.
- Steam traite la NC comme la France (mêmes prix en euros) ; Epic affiche des prix en dollars pour la NC.

## Fiches

Chaque jeu a sa page, `f/<slug>/` (par exemple `f/steam-5052710/`), et son endpoint JSON,
`api/v1/elements/<slug>.json`. Les deux sont écrits par `api.py` avec le module commun `fiches.py`, copié d'api.zimb.app.
L'icône et le titre de chaque carte de play.zimb.app y mènent.

- **Vidéo** : une seule bande-annonce par jeu, `videos.py`, avec un cache dans `videos_jeux.json`.
  - Android : la vidéo de la fiche Play Store, sinon celle d'IGDB.
  - Steam : IGDB, par le numéro Steam. Epic : IGDB, par le titre exact.
  - Un jeu est recherché à nouveau après 30 jours, ou après 7 jours s'il n'avait pas de vidéo.
  - Le lecteur YouTube sans cookies ne se charge qu'au clic.
- **Promos Steam** : résumé court, éditeur, genres et captures sont lus une fois par jeu (`appdetails`).

## Vérification NC

La fiche Play Store est ouverte avec `gl=NC`. Ses données contiennent un champ de disponibilité
(`ds:5`, chemin `[1][2][42][0]`) : `1` si le jeu est proposé dans le pays, `3` sinon. Contrôlé sur des
jeux réservés au Japon (Fate/Grand Order JP, Umamusume), indisponibles en NC et disponibles avec `gl=JP`.
Le paramètre `gl` l'emporte sur l'adresse IP : le workflow peut tourner depuis les serveurs GitHub.

Si Google change la structure de la page, `fetch_play.py` signale « fiche illisible » dans le journal.

## Données : rien dans Git

Le dépôt ne contient que le code. Les fichiers d'état (`jeux_nc.json`, `etat_jeux.json`, `sorties_pc.json`, `offerts.json`,
`promos_pc.json`, `videos_jeux.json`) sont gardés dans la base commune zimb (table `zimb.etat`) : chaque relevé les
télécharge, les met à jour et les renvoie (`zimb_etat.py`). Le site est construit dans `_site/` puis mis en ligne
sur GitHub Pages par le workflow ; `etat_jeux.json` et le cache des vidéos ne sont pas publiés.

## Mise en place

1. Secrets de l'organisation Zimb-app : `SUPABASE_SECRET_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET`.
2. GitHub Pages en mode « GitHub Actions », domaine `play.zimb.app`.
3. DNS : un enregistrement `CNAME play → zimb-app.github.io`.

Lancement local : `python fetch_play.py` (lit `igdb.env`). Variables facultatives : `PAYS` (NC),
`JOURS_RECENTS` (60), `JOURS_TEST` (365), `PAUSE` entre deux requêtes Play Store (0,4 s).

## Images légères (application Zimb)

Les images du Play Store sont des PNG lourds (icône 512 px ≈ 350 Ko, bannière ≈ 900 Ko). `api.py` en dépose une
version WebP dans le bucket public `images` de la base zimb et la donne dans `details.images` :

| Clé | Jeux Android | Jeux PC |
|---|---|---|
| `carre` | icône 480 × 480 (`play/<slug>/icone-480.webp`, ≈ 25 Ko) | première capture (1920 × 1080), sinon l'image du jeu, recadrée au carré en 480 px (`carre-480.webp`, ≈ 20 Ko) |
| `paysage` | bannière 1024 px de large (`banniere-1024.webp`, ≈ 70 Ko) | — |

Une image n'est envoyée que si elle a changé (adresse source puis empreinte de l'original, état `play/images` de la
base) ; le paramètre `?v=` de l'adresse change avec elle. Les images des jeux sortis du catalogue sont retirées du
bucket à chaque relevé. Les captures restent chez les boutiques.
