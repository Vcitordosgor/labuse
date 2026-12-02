"""Bloc « 10. Sources, limites et mentions ». Ce que le document ne peut pas dire (renvois vers
les tiers compétents) + les sources RÉELLEMENT servies (data_sources de la fiche), avec leur
MILLÉSIME. FIX-NU3-3 (L-CHN-02) revient sur la doctrine « noms seuls » (EXPORTS-REBRANCHEMENT-1
lot 2 / PAGE-SOURCES-1 18/09) : le client doit voir de quand datent cadastre/DVF/PLU/PPR, et une
source avancée doit se voir au PDF comme en fiche. Le millésime affiché est celui, déjà composé et
nettoyé, de la fiche (millesime_source.composer) — une source, une seule vérité écran↔PDF."""
from __future__ import annotations

import re as _re

from ..lignes import val
from ..rendu import esc, ligne_kv, note, section, table_kv

IDS = ("run_label_servi", "potentiel_verdict")

#: EXPORTS-FIX-1 D3 — alias de source → nom canonique unique (le client ne voit qu'une entrée).
_SOURCE_ALIAS = {
    "Potentiel foncier Région (Région ODS)": "Potentiel foncier — Région Réunion (Opendatasoft)",
    "data.regionreunion.com — Potentiel foncier": "Potentiel foncier — Région Réunion (Opendatasoft)",
    # EXPORTS-DA-FIX-1 (décision 9) — un identifiant de réservoir n'est jamais imprimé : son nom de source.
    "cadastre_epoque": "Cadastre d'époque (Etalab / PCI vecteur DGFiP)",
}

_LIMITES = [
    ("Constructibilité définitive", "Certificat d'urbanisme — mairie, service instructeur"),
    ("Valeur vénale", "Avis de valeur — notaire, expert"),
    ("État du bâti, servitudes privées", "Visite et acte notarié"),
    ("Coût de démolition, de dépollution", "Devis d'entreprise"),
    ("Réseaux et raccordements chiffrés", "Gestionnaires, DT-DICT"),
    ("Position du propriétaire, prix demandé", "Contact direct ou apporteur d'affaires"),
]


def corps_sources(valeurs, *, millesime_pm: str | None = None) -> str:
    """EXPORTS-REBRANCHEMENT-2 lot 1 — le CORPS de la clôture (limites + noms des sources), sans
    l'en-tête de section : le miroir le rend en §12 (numérotation unique dans miroir.rendu_sections)."""
    corps = "<h3>Ce que ce document ne peut pas dire</h3>"
    corps += table_kv([ligne_kv(k, esc(v), "") for k, v in _LIMITES])
    ds = val(valeurs, "run_label_servi") or []
    # EXPORTS-FIX-1 D2 — une source CITÉE sans aucune ligne servie sort de la liste : on ne garde que
    # les sources RÉELLEMENT lues (celles qui ont alimenté une section, via les réservoirs des Valeur).
    # Ainsi RPG (non ingéré ici), ONF, INPN, Parc national, Cartofriches, 50 pas, classement sonore,
    # érosion côtière, BODACC/INPI (silencieuses sur ces parcelles) ne se citent plus « pour rien ».
    from ..pieds import sources_lues
    # EXPORTS-FIX-4 (E12) — liste des sources = sources RÉELLEMENT CITÉES : celles des valeurs imprimées
    # (une valeur absente ne cite rien — ABF/Mérimée lu pour dire « rien » ne s'inscrit plus), et TOUTES
    # celles-là (DVF, Sitadel, INSEE, DGFiP, Arcep… manquaient faute d'être aussi dans la liste de la fiche).
    _citees = sources_lues([v for v in valeurs.values()
                            if v is not None and v.valeur not in (None, "", [], {})])
    _servies = {nom for nom, _m in _citees}
    _ds_noms = {_SOURCE_ALIAS.get(x.get("nom"), x.get("nom")) for x in ds if isinstance(x, dict)}
    ds = list(ds) + [{"nom": nom, "millesime": mill} for nom, mill in _citees
                     if _SOURCE_ALIAS.get(nom, nom) not in _ds_noms]
    # CHIRURGICAL-FIX-1 (LOT K 3e) — dans l'annexe, le plan LITTORAL (PPRL) s'appelle « PPR littoral »,
    # comme au §Risques : on repère sa/ses date(s) d'approbation (via les aléas) pour relabéliser la
    # source PPR dont le millésime correspond (AM0838 : 16/03/2017).
    _dates_littoral: set[str] = set()
    for _a in (val(valeurs, "aleas_parcelle_liste") or []):
        if not isinstance(_a, dict):
            continue
        for _p in ((_a.get("ppr") or []) + (_a.get("ppr_commune_autres") or [])):
            if str((_p or {}).get("document") or "").upper() in ("PPRL", "PPR LITTORAL"):
                _ap = str((_p or {}).get("approbation") or "")
                if len(_ap) >= 10:
                    _dates_littoral.add(f"{_ap[8:10]}/{_ap[5:7]}/{_ap[0:4]}")
    lignes = []
    _vus: set[str] = set()
    for s in ds:
        if not isinstance(s, dict) or not s.get("nom"):
            continue
        # EXPORTS-FIX-1 D3 — un ALIAS ne se cite pas à côté de sa source canonique (« Potentiel
        # foncier Région (ODS) » ET « data.regionreunion.com — Potentiel foncier » = une seule source).
        nom = _SOURCE_ALIAS.get(s["nom"], s["nom"])
        if nom in _vus:
            continue
        # D2 — non servie sur cette parcelle → hors liste (ni ligne, ni citation orpheline).
        if s["nom"] not in _servies and nom not in _servies:
            continue
        _vus.add(nom)
        # FIX-NU3-3 (L-CHN-02) — le PDF montre désormais le MILLÉSIME de chaque source, pas seulement
        # son nom : le client exportait un document sans savoir de quand datent cadastre/DVF/PLU/PPR,
        # et une source AVANCÉE (nouveau millésime) restait invisible au PDF alors que la fiche la
        # montre. On sert le millésime DÉJÀ COMPOSÉ par la fiche (millesime_source.composer, notes
        # internes nettoyées) — même source, même vérité écran↔PDF. Cellule vide si pas de millésime.
        mill = s.get("millesime")
        # EXPORTS-FIX-4 — personnes morales : le millésime RÉELLEMENT servi (2026), comme la fiche.
        if millesime_pm and nom == "DGFiP — parcelles des personnes morales":
            mill = millesime_pm
        # LOT K 3e — le plan de 2017 (PPRL) prend son nom « PPR littoral » dans l'annexe.
        if ("ppr" in nom.lower() and "littoral" not in nom.lower() and mill
                and any(d in str(mill) for d in _dates_littoral)):
            nom = _re.sub(r"\bPPR\b", "PPR littoral", nom, count=1)
        fournisseur = esc(s.get("fournisseur") or "")
        droite = f"{fournisseur} — {esc(mill)}" if mill else fournisseur
        lignes.append(ligne_kv(nom, droite, ""))
    # RECETTE-11 A3 — quand une hauteur a été MESURÉE au LiDAR HD, la source doit être citée ici
    # (elle n'y était pas). On l'ajoute avec son survol si elle n'apparaît pas déjà.
    pv = val(valeurs, "potentiel_verdict") or {}
    if isinstance(pv, dict) and pv.get("hauteur_nature") == "sourcé" \
            and not any("lidar" in (l or "").lower() for l in lignes):
        lignes.append(ligne_kv("LiDAR HD (MNS) — hauteurs mesurées", "IGN / Géoplateforme", ""))
    if lignes:
        corps += "<h3>Sources</h3>" + table_kv(lignes)
    corps += note("Document d'information établi à partir de données publiques. Il ne constitue "
                  "ni un document d'urbanisme opposable, ni une étude de faisabilité réglementaire, "
                  "ni un conseil juridique, et ne remplace pas un certificat d'urbanisme. "
                  "Fonds cartographiques : © IGN, © contributeurs OpenStreetMap (ODbL).")
    # RECETTE-12 D4 — la ligne « Sources : BD TOPO… CoSIA… » (pied) imprimée APRÈS les mentions
    # légales, à la fin du §10, est RETIRÉE : le §10 porte déjà sa propre liste « Sources et
    # millésimes » ci-dessus ; ce pied faisait doublon (et fuyait les libellés techniques, D5).
    return corps


def rendu(valeurs) -> str:
    # EXPORTS-REBRANCHEMENT-1 lot 1 — la clôture suit les 11 sections du miroir : plus de numéro.
    return section("Sources, limites et mentions", corps_sources(valeurs))
