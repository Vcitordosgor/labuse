"""OUTIL-PLU-FIX-14 (LOT 1) — MESURE : passe TOUS les libellés de zonage graphique des 21 communes
servies sur « hauteur », « implantation », « stationnement » et classe chaque recherche avec les lettres
d'Astra (rapport 01-PLU-ASTRA-4) :

  J — article applicable retrouvé, zone/secteur identifié dans le texte (carte PROPRE à la zone)
  R — renvoi EXPRÈS correct (chapitre « AU indicée », renvoi configuré/texte vers une autre zone)
  F — renvoi ANNONCÉ FAUX : le bandeau (renvoi_note) annonce une provenance que les cartes contredisent
  X — règle d'une AUTRE zone présentée sous le filtre (carte d'un chapitre étranger)
  A — règle absente de l'extrait (recherche vide, ou cartes « titres seuls »)
  T — texte commun / de zone mère servi SANS mention qui explique le rattachement
  C — chapitre servi en bloc, article demandé non isolé
  I — rattachement du libellé graphique au règlement écrit impossible à certifier

Source des libellés : `parcel_zone_plu.zone_lib` (le zonage graphique, pas nos YAML). Appelle la ROUTE
réelle `plu_annuaire_search`. La provenance de CHAQUE carte est lue dans le champ `cas` (OUTIL-PLU-FIX-14
LOT 2/3) quand il existe ; sinon recalculée ici (même logique) pour pouvoir mesurer AVANT la correction.

Déterministe, rejouable à l'identique (avant/après). Usage :
  LABUSE_PLU_CORPUS_DSN=... PYTHONPATH=src python scripts/plu_fix14_mesure.py [--insee 97412] [--csv out]
"""
from __future__ import annotations

import argparse
import re
import os
import sys
from collections import Counter, OrderedDict

sys.path.insert(0, "src")
from sqlalchemy import create_engine, text          # noqa: E402
from sqlalchemy.orm import sessionmaker             # noqa: E402

from labuse.api import modules as M                 # noqa: E402
from labuse.ingestion import plu_ingest as P        # noqa: E402

DSN = os.environ.get("LABUSE_PLU_CORPUS_DSN", "postgresql+psycopg://openclaw@localhost:5432/labuse")
THEMES = ["hauteur", "implantation", "stationnement"]
_BLOC_CHAPITRE = 6          # une carte couvrant ≥ 6 pages = chapitre en bloc (non isolé)


def _labels(s, insee: str) -> list[str]:
    return [z for z in s.execute(text(
        "SELECT DISTINCT zone_lib FROM parcel_zone_plu WHERE idu LIKE :p AND zone_lib IS NOT NULL "
        "ORDER BY zone_lib"), {"p": f"{insee}%"}).scalars().all() if z and z.strip()]


def _card_zone(card: dict) -> str:
    """Zone EFFECTIVE de la carte : le code lu dans l'en-tête d'article via le MÊME analyseur que
    l'ingestion (`_ZONE_FROM_ART` : « ARTICLE U3 10 » → U3, « Article U8 - » → U, « ARTICLE Ucv3 » → UCV),
    sinon l'étiquette `zone` (Saint-Paul « Article 6- » → bannière)."""
    m = P._ZONE_FROM_ART.match((card.get("article_ref") or "").strip())
    ref_z = P._valid_zone(m.group(1)) if m else None
    return (ref_z or (card.get("zone") or "")).upper()


def _provenance(card: dict, label: str, insee: str, s) -> str:
    """Un des 5 cas de provenance d'une carte. Lit `cas` si la route le fournit, sinon le recalcule."""
    if card.get("cas"):
        return card["cas"]
    czone = _card_zone(card)
    label_up = P._norm(label).upper()
    cands = {c.upper() for c in P.zone_candidats(label)}
    scope = P._secteurs_regis(card)
    if czone == "AUINDICEE":
        return "renvoi_expres"
    if czone == label_up:
        return "propre"
    if any(label_up == e or label_up.startswith(e) for e in scope):
        return "propre"                                    # l'article régit la zone (ou un sur-secteur)
    if czone and czone != label_up and label_up.startswith(czone) and czone in cands:
        return "zone_mere"
    if czone in cands and czone != label_up:
        return "zone_mere"
    try:
        cible = P._renvoi_cible(label, insee, s)
    except Exception:  # noqa: BLE001
        cible = None
    if cible and czone in {c.upper() for c in P.zone_candidats(cible)}:
        return "renvoi_expres"
    # zone AU servie par la U de même indice (renvoi générique « de même indice »)
    ueq = P._zone_u_equivalente(label)
    if ueq and czone in {c.upper() for c in P.zone_candidats(ueq)}:
        return "renvoi_expres"
    # phasage du plan de zonage : 1AUto → chapitre AUto (préfixe de phase retiré)
    strip = P._sans_prefixe_chiffre(label)
    if strip and czone in {c.upper() for c in P.zone_candidats(strip)}:
        return "renvoi_expres"
    return "foreign"


def _is_title_only(card: dict) -> bool:
    """Carte « titre seul » : le corps n'est qu'un en-tête, sans la règle qui suit."""
    tv = (card.get("texte_verbatim") or "").strip()
    net = len("".join(tv.split()))
    # Une réponse expresse très courte reste une disposition complète (AUst 10 p. 84).
    return net < 60 and not re.search(r"(?:^|\n)\s*Sans objet[.]?\s*$", tv, re.I)


def _is_chapter_block(card: dict) -> bool:
    """Carte = chapitre servi EN BLOC, article demandé NON isolé. Signatures : (a) l'en-tête n'est pas un
    article (« ZONE/CHAPITRE… », ou fragment de titre « ET PAYSAGERES ») et le texte s'étend sur plusieurs
    pages ; (b) le texte contient PLUSIEURS numéros d'article distincts (deux articles fondus)."""
    span = (card.get("page_fin") or 0) - (card.get("page_debut") or 0)
    tv = card.get("texte_verbatim") or ""
    ref = (card.get("article_ref") or "")
    if ref.upper().startswith(("ZONE", "CHAPITRE", "TITRE", "SECTION")):
        return True
    nums = {n for n in (P._art_num(m.group(0)) for m in P._HEADER.finditer(tv)) if n}
    if len(nums) >= 2:
        return True
    if P._art_num(ref) is None and span >= 3:     # bloc fusionné sans en-tête d'article (ET PAYSAGERES)
        return True
    return False


import re as _re
# zone de DESTINATION explicitement annoncée par un bandeau de RENVOI (« renvoie au règlement de la zone
# Umut de même indice », « le règlement renvoie à Uc »). Le bandeau « articles du chapitre « 1AU » » ne
# cite PAS de zone de destination étrangère : il décrit le chapitre servi (pas un renvoi → pas de F).
_ANNONCE_RENVOI = _re.compile(r"(?i)renvoie\s+(?:au\s+r[èe]glement\s+de\s+la\s+zone|à)\s+([0-9A-Za-z]+)")


def classify(s, insee: str, label: str, theme: str) -> str:
    r = M.plu_annuaire_search(q=theme, insee=insee, zone=label, limit=25, offset=0, db=s)
    res = r.get("resultats") or []
    dc = r.get("dispositions_communes") or []
    note = r.get("renvoi_note")
    cats = [_provenance(c, label, insee, s) for c in res]
    # X — règle étrangère sous le filtre (prime sur tout, comme Astra)
    if "foreign" in cats:
        return "X"
    # F — le bandeau ANNONCE un renvoi vers une zone X que les cartes servies ne portent PAS (Le Port
    # annonçait « renvoie à Umut » en servant des articles 1AU). On ne retient F que pour une annonce
    # EXPLICITE de zone de destination, pas pour un bandeau qui décrit le chapitre réellement servi.
    m = _ANNONCE_RENVOI.search(note or "")
    if m and res:
        ann = m.group(1).upper()
        ann_fam = {c.upper() for c in P.zone_candidats(ann)}
        if not any(_card_zone(c) == ann or _card_zone(c) in ann_fam or _card_zone(c).startswith(ann)
                   for c in res):
            return "F"
    # A — rien de servi, ou titres seuls (ni carte zonée ni disposition commune portant la règle)
    if not res and not dc:
        return "A"
    if res and all(_is_title_only(c) for c in res):
        return "A"
    # C — chapitre servi en bloc
    if any(_is_chapter_block(c) for c in res):
        return "C"
    # J / R / T / I
    if "propre" in cats:
        return "J"
    if "renvoi_expres" in cats:
        return "R"
    if "zone_mere" in cats or dc:
        return "T"
    return "I"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--insee", default=None)
    ap.add_argument("--csv", default=None)
    args = ap.parse_args()
    s = sessionmaker(bind=create_engine(DSN))()
    communes = s.execute(text("SELECT DISTINCT insee, commune FROM plu_reglement_extrait ORDER BY insee")).all()
    grand = Counter()
    lignes = []
    print(f"{'INSEE':6} {'commune':22} " + " ".join(f"{l:>3}" for l in "JRFXATCI") + "  total")
    for insee, commune in communes:
        if args.insee and insee != args.insee:
            continue
        per = Counter()
        for label in _labels(s, insee):
            for theme in THEMES:
                try:
                    lt = classify(s, insee, label, theme)
                except Exception as e:  # noqa: BLE001
                    lt = "A"
                    print(f"   !! {insee} {label} {theme}: {e}", file=sys.stderr)
                per[lt] += 1
                grand[lt] += 1
                lignes.append((insee, commune, label, theme, lt))
        tot = sum(per.values())
        print(f"{insee:6} {commune[:22]:22} " + " ".join(f"{per.get(l,0):>3}" for l in "JRFXATCI") + f"  {tot}")
    print("-" * 60)
    print(f"{'TOTAL':29} " + " ".join(f"{grand.get(l,0):>3}" for l in "JRFXATCI") + f"  {sum(grand.values())}")
    if args.csv:
        with open(args.csv, "w") as f:
            f.write("insee,commune,label,theme,lettre\n")
            for row in lignes:
                f.write(",".join(str(x) for x in row) + "\n")
        print(f"\nCSV → {args.csv} ({len(lignes)} lignes)")
    s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
