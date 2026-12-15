"""IMPLANTATION-3 — le document « Étude de faisabilité » (8 pages + annexe).

L'EXPORT FIGÉ de l'outil : ce module rend en HTML la MÊME réponse que l'écran (le payload de
`POST /modules/etude`, assemblé par `implantation.service.etudier_payload`). Il ne RECALCULE rien :
chaque valeur imprimée est lue dans le payload. Le même builder et le même thème que les autres
documents (`exports.rendu.page_html` + `theme.css` + `render_pdf`).

Verrou « toute ligne du PDF est une ligne de l'outil » (extension de V5d/V5f) : `nombres_hors_payload`
confronte CHAQUE nombre imprimé aux nombres servis par le payload (après normalisation : les
séparateurs de milliers sont retirés) ; seuls quelques jetons de STRUCTURE (pagination, R+n, date,
n° de document, code EPSG, millésime d'année) sont tolérés. Un test rejoue ce crible (0 fuite).

Aucune requête, aucun accès au moteur ici : le payload entre, le HTML sort.
"""
from __future__ import annotations

from .etude_enveloppe import fourchette as _enveloppe_estimee

import hashlib
import re
from typing import Any, Optional

from .rendu import FOOT_LIGNE, Cartouche, entete_marque, esc, page_html, svg_lisible


def _jargon_client(html: str) -> str:
    """EXPORTS-FIX-4 (§4) — vocabulaire client au RENDU du PDF : les libellés produits par le moteur
    d'implantation (hors périmètre, non modifié) disent « servi(es) au PLU » ; le client lit « du PLU »."""
    from ..faits_parcelle import citer_annexes
    html = citer_annexes(html)   # EXPORTS-FIX-4 (E14) — article qui renvoie à une annexe
    return (html.replace("règles PLU servies", "règles du PLU")
                .replace("(servi au PLU)", "(règle du PLU)")
                .replace("non ingéré pour cette commune", "périmètre non publié par la commune"))


def _commit_build() -> Optional[str]:
    """ETUDE-STATIONNEMENT-FIX-2 (LOT 4) — le commit QUI A PRODUIT le document, pour que chaque PDF porte
    sa version de calcul. Priorité à la variable d'env `LABUSE_BUILD_COMMIT` (posée au déploiement) ; à
    défaut, le HEAD du dépôt (régénérations locales) ; None si rien n'est lisible (prod sans git ni env).

    FIX-20c — le HEAD seul MENT quand on régénère AVANT de committer : l'arbre de travail porte alors le code
    qui produit le document, mais `git rev-parse HEAD` renvoie le commit PRÉCÉDENT (c'est ainsi que les PDF de
    FIX-20b ont porté bdfae41a9 au lieu de b9439bc7b). On SIGNALE donc les modifs non commises des fichiers
    SUIVIS par un suffixe « +modifs » : un document ne prétend jamais porter un commit propre qu'on n'a pas.
    Un PDF propre (sans suffixe) → régénéré APRÈS commit, arbre propre = le commit qui l'a réellement produit."""
    import os
    sha = os.environ.get("LABUSE_BUILD_COMMIT")
    if sha:
        return sha.strip()[:12]
    try:
        import subprocess
        cwd = os.path.dirname(__file__)
        head = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True,
                              timeout=2, cwd=cwd)
        if head.returncode != 0 or not head.stdout.strip():
            # MISE-EN-LIGNE-1 — prod = rsync SANS .git : repli sur le marqueur de déploiement
            # (config/deploiement.json, écrit par deploy_app.sh à chaque mise en ligne).
            from ..build_rev import deploiement_sha
            return deploiement_sha()
        short = head.stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                               text=True, timeout=2, cwd=cwd)
        if dirty.returncode == 0 and dirty.stdout.strip():   # modifs non commises (fichiers suivis)
            return short + "+modifs"
        return short
    except Exception:  # noqa: BLE001 — stamp best-effort, jamais bloquant
        pass
    from ..build_rev import deploiement_sha
    return deploiement_sha()


def _donnees_labuse_au_etude(genere_le: str) -> str:
    """DOCS-COHERENCE-1 (A10) — pied unique « Données LABUSE au JJ/MM/AAAA » = date de la DONNÉE
    servie (run servi, `served_manifest.json promoted_at`), identique aux 7 autres documents ;
    repli sur la date de génération si le manifeste est illisible."""
    from .builder import _donnees_labuse_au
    return _donnees_labuse_au() or genere_le


# ── palette (reprise EXACTE de implantation.rendu._COUL, en hex pour le SVG) ──────────────────
_COUL = {
    "parcelle": ("#FBFCFB", "#9AA0A6"),
    "assiette": (None, "#DC2626"),
    "zone": ("#4ADE80", "#146B47"),
    "espace_libre": ("#EDFAF2", "#4ADE80"),
    "allee": ("#D1D5DB", "#9CA3AF"),
    "place": ("#FFFFFF", "#6B7280"),
    "acces": ("#B45309", "#B45309"),
    # EXPORTS-DA-FIX-1 (décision 1) — plus d'aplat sombre : le bâtiment prend le saumon de la planche
    # (« Bâtiment proposé », implantation/planche.py), contour sombre conservé.
    "batiment_emprise": ("#F5C6B8", "#1F2A24"),
    "noyau": ("#9CA3AF", "#4B5563"),
    "coursive": ("#E5E7EB", "#9CA3AF"),
    "module": ("#ECFDF3", "#146B47"),
    "voie": (None, "#B45309"),
    "ppr_rouge": ("#DC2626", "#991B1B"),
    "ppr_bleue": ("#3B82F6", "#1D4ED8"),
    # ETUDE-V6-4 (item 9) — niveau −1 dessiné : emprise enterrée, allée, places, rampe (mêmes clés qu'à l'écran).
    "sous_sol_emprise": ("#E2E8F0", "#64748B"),
    "place_ss": ("#FFFFFF", "#6B7280"),
    "allee_ss": ("#D1D5DB", "#9CA3AF"),
    "rampe": ("#FDE68A", "#B45309"),
}
#: ordre de dessin (z-order) : contexte terrain d'abord, objets du plan ensuite.
_Z = ["parcelle", "assiette", "ppr_rouge", "ppr_bleue", "zone", "espace_libre",
      "sous_sol_emprise", "allee", "allee_ss", "acces", "place", "place_ss", "rampe",
      "batiment_emprise", "coursive", "noyau", "module", "voie"]

# ── CSS scopé à l'Étude (le reste vient de theme.css) ─────────────────────────────────────────
# N'invente aucun nouveau jeton couleur : réutilise les variables de theme.css. Ne porte QUE les
# formes propres à l'Étude (deux statuts, pastilles de contrôle 4 états, citation, grille de synthèse).
_STYLE = """
.cover { page-break-after: auto; }   /* EXPORTS-DA-FIX-1 (décision 8) — la suite remonte sous l'avertissement */
.ef-synth { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8pt; margin: 10pt 0 8pt; }
.ef-synth .tile { border: 1px solid var(--line); border-radius: 3pt; padding: 8pt 10pt; }
.ef-synth .tile .v { font-size: var(--fs-xl); font-weight: 700; line-height: 1.1; }
.ef-synth .tile .l { font-size: var(--fs-xs); color: var(--muted); margin-top: 2pt; }
.ef-status { display: grid; grid-template-columns: 1fr 1fr; gap: 10pt; margin: 8pt 0; }
.ef-status > div { border: 1px solid var(--line); border-radius: 3pt; padding: 7pt 10pt; font-size: var(--fs-md); }
.ef-status b { display: block; font-size: var(--fs-xs); letter-spacing: .04em; text-transform: uppercase; color: var(--muted); margin-bottom: 2pt; }
table.ef-scn { width: 100%; border-collapse: collapse; font-size: var(--fs-md); margin: 6pt 0 4pt; }
table.ef-scn th, table.ef-scn td { padding: 4.5pt 6pt; border-bottom: 1px solid var(--line); text-align: left; }
table.ef-scn th { font-weight: 600; font-size: var(--fs-xs); color: var(--muted); border-bottom: 1.5px solid var(--ink); }
table.ef-scn td.num, table.ef-scn th.num { text-align: right; }
table.ef-scn tr.retenu { background: var(--mint-bg); }
.cite { display: block; font-size: var(--fs-xs); color: var(--muted); margin-top: 1pt; }
.art { border-left: 2pt solid var(--mint); padding: 2pt 0 2pt 7pt; margin: 5pt 0; }
.art-ref { font-size: var(--fs-xs); font-weight: 600; color: var(--mint-ink); }
.art-cit { font-size: var(--fs-sm); font-style: italic; color: var(--ink); margin-top: 1pt; }
.url { font-family: "JetBrains Mono", monospace; font-size: var(--fs-xs); word-break: break-all; color: var(--muted); }
.st { display: inline-block; font-size: var(--fs-xs); padding: 2pt 5pt; border-radius: 2pt; white-space: nowrap; }
.st.ok { color: var(--mint-ink); background: var(--mint-bg); border: 1px solid var(--mint); }
.st.cp { color: var(--amber); background: var(--amber-bg); border: 1px solid var(--amber); }
.st.no { color: var(--rose); background: var(--rose-bg); border: 1px solid #f0b3ac; }
.res { font-weight: 600; font-size: var(--fs-sm); }
.res.ok { color: var(--mint-ink); } .res.ko { color: var(--rose); } .res.ne { color: var(--muted); }
.ef-fig { border: 1px solid var(--line); border-radius: 3pt; padding: 6pt; margin: 6pt 0; background: #FBFCFB; page-break-inside: avoid; }
.ef-fig svg { width: 100%; height: auto; display: block; }
.ef-leg { font-size: var(--fs-xs); color: var(--muted); margin-top: 3pt; display: flex; flex-wrap: wrap; gap: 10pt; }
.ef-leg i { display: inline-block; width: 9pt; height: 9pt; border-radius: 1.5pt; vertical-align: -1pt; margin-right: 3pt; }
/* IMPLANTATION-4 — la PLANCHE plan masse (le MÊME SVG qu'à l'écran) sur une page PAYSAGE pleine. */
@page planche-land { size: A4 landscape; margin: 9mm; }   /* planche pleine page : marges propres (cartouche d'architecte) */
.ef-planche-page { page: planche-land; }
/* le SVG porte width="100%" + viewBox : WeasyPrint le dimensionne seul. Ne PAS forcer height:auto ici
   (sous page paysage nommée, WeasyPrint calcule alors une hauteur nulle → planche blanche). */
.ef-planche { width: 96%; margin: 0 auto; border: 1px solid var(--line); border-radius: 3pt; background: #fff; }
"""

# ── format ────────────────────────────────────────────────────────────────────────────────────
# IMPLANTATION-4 (format des nombres) — LE helper UNIQUE (planche + PDF), miroir de lib/format.ts.
# Milliers en espace INSÉCABLE (retiré par le crible de provenance `_canon`). `_grp`/`_dec`/`_m2`
# deviennent de simples alias pour ne rien changer aux appels existants du document.
from labuse.implantation.format import dec_souple, groupe_fr, m2_borne_fr, m2_fr   # noqa: E402

_grp = groupe_fr
_dec = dec_souple
_m2 = m2_fr


def _statut_court(s: str) -> str:
    s = s or ""
    if s.startswith("exploitable"):
        return "Exploitable"
    if s == "à compléter":
        return "À compléter"
    if s == "ne tient pas":
        return "Ne tient pas"
    return "Simulation impossible"


def _statut_classe(s: str) -> str:
    s = s or ""
    return "ok" if s.startswith("exploitable") else "cp" if s == "à compléter" else "no"


def _gardes_honnete(payload: dict, retenu: dict) -> list:
    """ETUDE-AUDIT-FIX-1 LOT 1 (défaut 1) — les RÉSERVES qui rétrogradent « Exploitable » → « À vérifier »,
    calculées par la SOURCE UNIQUE `implantation.verdict_etude` (lue aussi par l'écran). La comparaison de
    capacité se fait désormais sur TERRAIN NU (meilleure capacité du moteur, bâti supposé démoli), et NON
    contre le plancher résiduel d'une parcelle avec son bâti existant — fin du verdict divergent à l'export."""
    from ..implantation import verdict_etude as _ve
    return _ve.reserves_etude(payload, retenu)


def _bareme_stationnement_absent(payload: dict) -> bool:
    """CAPACITE-1 (B4) — le barème de stationnement de la zone n'est pas servi par LABUSE : le nombre
    de places n'est PAS calculé (un « 0 » afficherait « 0 place exigée », faux : c'est NON vérifié).
    Détection extraite de `_gardes_honnete` (b) pour l'afficher « stationnement non vérifié » partout.
    ETUDE-AUDIT-FIX-1 LOT 1 — délègue à la SOURCE UNIQUE `implantation.verdict_etude`."""
    from ..implantation import verdict_etude as _ve
    return _ve.bareme_stationnement_absent(payload)


def scenario_etude_persiste(db, idu: str) -> dict | None:
    """CAPACITE-1 (LOT C) — le scénario d'implantation PERSISTÉ pour la config PAR DÉFAUT de l'Étude
    (collectif/équilibre/aérien), lu depuis les révisions (ETUDE-FIABLE-1) — SANS rejouer le moteur
    (le Dossier/Comparatif seraient trop lents). Renvoie {"sdp_m2", "stationnement_applique"} ou None
    si aucune Étude n'a été calculée pour cette parcelle. Sert à « surface à retenir » : Dossier et
    Étude lisent alors LE MÊME scénario → même surface à retenir (garde-fou)."""
    try:
        from ..implantation import revisions as _rev
        from ..implantation.service import _study_id
        # CHIRURGICAL-FIX-1 (LOT E) — l'empreinte `_study_id` hache AUSSI `terrain` et `niveaux_sous_sol` :
        # l'Étude persiste sa révision avec les défauts de `EtudeIn` (terrain="libere", niveaux=None), mais
        # ce lookup les OMETTAIT → `terrain` None ≠ "libere" → study_id différent → esquisse introuvable →
        # le Dossier retombait sur l'estimation rapide (la plus grande) pendant que l'Étude retenait
        # l'esquisse (BW2635 : Dossier 3 317 vs Étude 2 625). On reconstitue ICI la config PAR DÉFAUT
        # complète (mêmes clés et mêmes défauts que `EtudeIn`) → même study_id → même esquisse lue.
        cfg = {"idus": [idu], "type_projet": "collectif", "objectif": "equilibre",
               "stationnement": "aerien", "terrain": "libere", "niveaux_sous_sol": None,
               "programme": None, "hypotheses": None}
        payload = _rev.charger(db, _study_id(cfg))
    except Exception:  # noqa: BLE001 — lecture annexe, jamais bloquante pour le Dossier
        return None
    if not payload:
        return None
    retenu = scenario_retenu(payload)
    sdp = ((retenu or {}).get("resume", {}) or {}).get("sdp_m2")
    if sdp is None:
        sdp = (payload.get("capacite_maximale") or {}).get("sdp_m2")
    if sdp in (None, ""):
        return None
    _ech, _mot = _plan_en_echec(retenu)
    return {"sdp_m2": sdp, "stationnement_applique": not _bareme_stationnement_absent(payload),
            "plan_en_echec": _ech, "motif_echec": _mot}


def surface_scenario(payload: dict, variante: dict | None) -> dict:
    from ..faisabilite.surface_retenue import GRANDEUR_ESQUISSE, _m2, surface_a_retenir
    estimation = (payload.get("_garde_fiche") or {}).get("sdp_max_m2")
    sdp = ((variante or {}).get("resume") or {}).get("sdp_m2")
    echec, motif = _plan_en_echec(variante)
    sar = surface_a_retenir(estimation, sdp, plan_en_echec=echec, motif_echec=motif)
    if sdp in (None, "") or echec:
        return sar
    # ETUDE-REPRISE-1 (parcours 4) — dans l'ÉTUDE, l'en-tête annonce la surface du PLAN DESSINÉ (celle que
    # l'écran et le PDF détaillent), et cite l'estimation rapide de la fiche comme comparaison, sans les
    # opposer : plus de « 1 305 m² à retenir » au-dessus d'un plan de 2 295 m² qui tient. La règle partagée
    # (Dossier, Comparatif) n'est pas modifiée. Stationnement : dessiné au plan (aérien ou sous-sol).
    esq = round(float(sdp))
    sous_sol = ((variante or {}).get("stationnement") or {}).get("mode") == "sous_sol"
    phrase = (f"Surface de plancher du plan dessiné : {_m2(esq)} (esquisse d'implantation, places "
              f"{'au sous-sol' if sous_sol else 'dessinées au sol'} ; à faire valider par un architecte).")
    est = sar.get("estimation_rapide_m2")
    if est is not None:
        phrase += f" Pour comparaison, l'estimation rapide de la fiche (méthode sans dessin) donne {_m2(est)}."
    return {**sar, "valeur_m2": esq, "source": GRANDEUR_ESQUISSE, "phrase": phrase}


def _plan_en_echec(scenario: dict | None) -> tuple[bool, str | None]:
    """ETUDE-STATIONNEMENT-FIX-4 (LOT 1) — un scénario est EN ÉCHEC si un contrôle réglementaire ÉCHOUE
    (ex. HT0538 : haie 1,4 m < 1,5 m). Sa surface devient « surface testée », pas « surface à retenir ».
    Renvoie (True, motif court) ou (False, None)."""
    for c in (scenario or {}).get("controles") or []:
        if c.get("resultat") == "Échoué":
            nom = (c.get("nom") or "").replace("Stationnement — ", "")
            mes = c.get("mesure")
            return True, (f"{nom} : {mes}" if mes else nom) or "contrôle non satisfait"
    return False, None


# ── choix du scénario retenu ────────────────────────────────────────────────────────────────
def scenario_retenu(payload: dict, ref: Optional[str] = None) -> Optional[dict]:
    """Le scénario que le document met en avant. ETUDE-V6-6 (item 9) — le PDF décrit L'ÉTUDE DU CLIENT :
    on retient D'ABORD la variante « votre programme » (= le programme saisi, tel qu'affiché par défaut à
    l'écran), pour que le document porte SES chiffres (N logements, niveaux, places), pas le maximum du
    terrain (qui figure en second). `ref` transmise par l'outil = le scénario affiché, honorée en priorité."""
    variantes = [v for v in (payload.get("variantes") or []) if not v.get("absente")]
    scn = payload.get("scenarios") or []
    if ref:   # le scénario explicitement affiché par l'outil (variante OU Pareto)
        for s in variantes + scn:
            if s.get("ref") == ref:
                return s
    # par défaut : « votre programme » (la variante du client), comme l'écran.
    vp = next((v for v in variantes if v.get("ref") == "votre_programme"), None)
    if vp is not None:
        return vp
    # pas de demande saisie (programme proposé) : le mieux classé des scénarios Pareto.
    if scn:
        for s in scn:
            if str(s.get("statut_etude", "")).startswith("exploitable"):
                return s
        return scn[0]
    # ultime repli : la 1ʳᵉ variante présente (demande qui ne tient pas → PDF généré quand même).
    return variantes[0] if variantes else None


def _scn_label(s: dict) -> str:
    """ETUDE-V6-3 (item 10) — libellé AFFICHABLE d'un scénario : jamais un nom technique (« votre_programme »).
    Les scénarios Pareto gardent leur repère A/B/C ; une variante de rôle devient « retenu »."""
    r = str(s.get("ref", ""))
    return "retenu" if r in ("votre_programme", "optimisation", "alternative") else r


def _refs_parcelles(payload: dict) -> str:
    """ETUDE-V6-4 (item 12) — « AW 99, 451, 624, 625 » : section une fois, numéros groupés."""
    idus = payload.get("entrees", {}).get("idus") or [p.get("idu", "") for p in payload.get("terrain", {}).get("parcelles", [])]
    groupes: dict = {}
    for idu in idus:
        if len(idu) >= 11:
            sec, num = idu[8:10], str(int(idu[10:])) if idu[10:].isdigit() else idu[10:]
            groupes.setdefault(sec, []).append(num)
    return " · ".join(f"{sec} {', '.join(nums)}" for sec, nums in groupes.items()) or "—"


def _mode_label(mode: Optional[str]) -> str:
    """ETUDE-V6-4 (item 12) — accents corrects : aerien → « aérien », sous_sol → « sous-sol »."""
    return {"aerien": "aérien", "sous_sol": "sous-sol"}.get(mode or "aerien", "aérien")


_TYPE_PROJET_LABELS = {
    "etudiante": "résidence étudiante", "senior": "résidence senior",
    "foyers": "foyers en studios avec services communs",
    "collectif_villas": "logements collectifs et villas",
    "maisons": "maisons T4 sans division",
    "social": "logement social", "collectif": "logement collectif", "lotissement": "lotissement",
}


def _type_projet_label(tp: Optional[str]) -> str:
    """ETUDE-V6-6 (item 9) — le type de projet EN TOUTES LETTRES (jamais « collectif » nu)."""
    return _TYPE_PROJET_LABELS.get(tp or "", "logement collectif")


def _numero_document(payload: dict) -> str:
    """ETUDE-V6-6 (item 10) — numéro de document = EF-<8 caractères> dérivé du study_id. Même étude →
    même numéro (écran = cartouche) ; deux études différentes → deux numéros. Repli si study_id absent."""
    sid = str(payload.get("study_id") or "")
    if sid.startswith("EF-") and len(sid) >= 11:
        return sid[:11]                       # « EF- » + 8 caractères
    import hashlib
    import json
    brut = json.dumps(payload.get("entrees") or {}, sort_keys=True, ensure_ascii=False, default=str)
    return "EF-" + hashlib.sha1(brut.encode("utf-8")).hexdigest()[:8]


def _mix_str(demande: Optional[dict]) -> str:
    """« 23 T2 · 6 T3 » depuis la demande saisie (dict type→nombre)."""
    if not isinstance(demande, dict):
        return ""
    return " · ".join(f"{int(n)} {t}" for t, n in demande.items() if n)


def _stationnement_label(retenu: dict, entrees: dict) -> str:
    """ETUDE-V6-5 — libellé du stationnement avec le nombre de niveaux CHOISI (« sous-sol 1 niveau »)."""
    mode = retenu.get("stationnement", {}).get("mode") or entrees.get("stationnement") or "aerien"
    if mode != "sous_sol":
        return "aérien"
    niv = retenu.get("stationnement", {}).get("niveaux_sous_sol") or entrees.get("niveaux_sous_sol") or 1
    return f"sous-sol {int(niv)} niveau" + ("x" if int(niv) > 1 else "")


def _stationnement_3lignes(payload: dict, retenu: dict) -> str:
    """ETUDE-V6-4 (items 4/5/11) — stationnement en TROIS lignes (identiques à l'écran, mêmes mots) + mixité."""
    reg = payload.get("stationnement_regimes") or {}
    g = reg.get("general") or {}
    pf = reg.get("plafond_national")
    commune = payload["entrees"].get("commune") or ""
    mode = retenu.get("stationnement", {}).get("mode") or payload["entrees"].get("stationnement") or "aerien"
    places = retenu.get("stationnement", {}).get("places")
    niveaux = retenu.get("stationnement", {}).get("niveaux_sous_sol") or 1
    _rp = g.get("ratio_par_logement")
    regleg = g.get("regle_courte") or (f"{_dec(_rp)} place{'s' if (_rp or 0) >= 2 else ''} / logement" if _rp is not None else "un barème par typologie")
    # ETUDE-V6-5 — le lieu reflète le NOMBRE DE NIVEAUX choisi (−1, ou −1 et −2).
    lieu = (f"au sous-sol ({'niveaux −1 et −2' if niveaux >= 2 else 'niveau −1'})" if mode == "sous_sol"
            else "en aérien (au sol)")
    # DOCS-COHERENCE-1 (F6) — la règle RETENUE peut être la loi (Code de l'urbanisme L151-35/36) quand
    # elle plafonne sous le PLU : le texte le dit (jamais « le PLU exige » un article du Code national).
    _art = _art_label(g.get("article")) or "—"
    _is_loi = str(_art).upper().startswith("L151")
    # EXPORTS-FIX-3 LOT 3 (#5b, relecture) — barème indisponible : JAMAIS « 0 place selon la règle du PLU »
    # ni « exige un barème par typologie ». On le dit en clair : stationnement non vérifié.
    # FIX-2 (LOT 4) — MÊME source unique que le garde-fou (`_bareme_stationnement_absent`, drapeau `validee`)
    # pour que les deux ne se contredisent plus (HT0538 : « absent » ici, « validé » page suivante).
    _bareme_absent = _bareme_stationnement_absent(payload)
    if _bareme_absent:
        # CAPACITE-1 (C4) — ne pas laisser croire que le stationnement n'est pas réglementé : la RÈGLE
        # EXISTE au PLU, elle n'est simplement pas ingérée par LABUSE (donc non déduite ici).
        return ('<section><h2>Stationnement &amp; mixité</h2>'
                '<p><b>Stationnement non vérifié</b> — la règle de stationnement de cette zone existe au '
                'règlement du PLU mais n\'est pas ingérée par LABUSE : le nombre de places n\'est pas '
                'calculé ni déduit ici ; à vérifier au règlement avant de retenir ce programme.</p></section>')
    if _is_loi:
        lignes = [f"Le Code de l'urbanisme (art. {esc(_art)}) plafonne le stationnement à {esc(regleg)} "
                  "— le PLU ne s'applique que s'il est plus favorable ; éligibilité de la catégorie à confirmer."]
    else:
        lignes = [f"Le PLU de {esc(commune)} (art. {esc(_art)}) exige {esc(regleg)}."]
    # Le plafond RÉDUIT « à confirmer » (0,5) n'est signalé que si la règle retenue n'est pas déjà la loi.
    if pf and not _is_loi:
        lignes.append(f"La loi nationale (Code de l'urbanisme, art. {esc(pf.get('reference') or 'L151-35')}) "
                      f"plafonne à {_dec(pf.get('ratio_plafond'))} place / logement si le projet est éligible — à confirmer.")
    lignes.append(f"LABUSE a dessiné {int(places) if places is not None else '—'} places {lieu} "
                  f"selon la règle {'retenue' if _is_loi else 'du PLU'}.")
    mix_html = ""
    mx = next((l for l in payload["regles"].get("lignes", []) if "mixit" in (l.get("nom") or "").lower()), None)
    # ETUDE-AUDIT-FIX-1 (relecture pt5) — en logement social, la mixité est SATISFAITE PAR NATURE (100 % aidé) :
    # on l'écrit, sans compteur « aidés imposés ».
    if retenu.get("programme", {}).get("mixite_satisfaite_social"):
        _art = _art_label((mx or {}).get("article")) if mx else None
        mix_html = (f'<p><b>Mixité sociale</b>{f" (art. {esc(_art)})" if _art else ""} : satisfaite, programme '
                    '100 % logement aidé.</p>')
    elif mx and mx.get("valeur") is not None:
        aides = retenu.get("programme", {}).get("logements_aides_imposes")
        appl = retenu.get("programme", {}).get("mixite_applicable")
        etat = (f"Applicable : {int(aides)} logements aidés imposés." if appl and aides is not None
                else "Non applicable (seuil non atteint).")
        mix_html = (f'<p><b>Mixité sociale</b> (art. {esc(_art_label(mx.get("article")) or "—")}) : {_dec(mx.get("valeur"))} % '
                    f'de logements aidés{" au-delà de " + _grp(mx.get("seuil_m2")) + " m² de SDP" if mx.get("seuil_m2") else ""}. {esc(etat)}</p>')
    return ('<section><h2>Stationnement &amp; mixité</h2>'
            + "".join(f'<p>{l}</p>' for l in lignes) + mix_html + '</section>')


def _fourchette(payload: dict) -> Optional[tuple[int, int]]:
    """Fourchette de logements des scénarios EXPLOITABLE seulement (jamais « ce terrain permet N »)."""
    xs = [int(s["resume"]["logements"]) for s in (payload.get("scenarios") or [])
          if str(s.get("statut_etude", "")).startswith("exploitable")
          and s.get("resume", {}).get("logements") is not None]
    return (min(xs), max(xs)) if xs else None


# ── SVG depuis le GeoJSON (4326) ──────────────────────────────────────────────────────────────
def _rings_of(geom: dict) -> list[list[list[float]]]:
    """Liste d'anneaux [ [ [lon,lat], ... ], ... ] quelle que soit la géométrie (Polygon/MultiPolygon)."""
    t = geom.get("type")
    c = geom.get("coordinates") or []
    if t == "Polygon":
        return c
    if t == "MultiPolygon":
        return [ring for poly in c for ring in poly]
    if t == "LineString":
        return [c]            # traité comme une polyligne (voie)
    return []


def _svg_plan(fc: dict, kinds: list[str], *, w: int = 620, h: int = 440) -> str:
    """Projette les features du GeoJSON (WGS84) en SVG. Projection équirectangulaire locale (x corrigé
    par cos(lat)), cadrée sur l'emprise des features retenues, y inversé. Aucun nombre imprimé (dessin
    seul) : les mesures restent dans les tableaux."""
    feats = [f for f in (fc.get("features") or [])
             if (f.get("properties") or {}).get("kind") in kinds and f.get("geometry")]
    pts: list[tuple[float, float]] = []
    for f in feats:
        for ring in _rings_of(f["geometry"]):
            pts.extend((float(x), float(y)) for x, y in ring)
    if not pts:
        return ""
    lons = [p[0] for p in pts]
    lats = [p[1] for p in pts]
    import math
    lat0 = (min(lats) + max(lats)) / 2.0
    kx = math.cos(math.radians(lat0)) or 1.0
    xs = [lon * kx for lon in lons]
    minx, maxx, miny, maxy = min(xs), max(xs), min(lats), max(lats)
    dx = (maxx - minx) or 1e-9
    dy = (maxy - miny) or 1e-9
    pad = 14.0
    sc = min((w - 2 * pad) / dx, (h - 2 * pad) / dy)
    ox = (w - sc * dx) / 2.0
    oy = (h - sc * dy) / 2.0

    def px(lon, lat):
        X = ox + (lon * kx - minx) * sc
        Y = h - (oy + (lat - miny) * sc)   # inversion y (nord en haut)
        return X, Y

    body: list[str] = ['<rect width="%d" height="%d" fill="#FBFCFB"/>' % (w, h)]
    order = {k: i for i, k in enumerate(_Z)}
    for f in sorted(feats, key=lambda f: order.get((f["properties"] or {}).get("kind"), 99)):
        kind = (f["properties"] or {}).get("kind")
        face, edge = _COUL.get(kind, (None, "#6B7280"))
        g = f["geometry"]
        if g.get("type") == "LineString":
            pts2 = " ".join("%.1f,%.1f" % px(x, y) for x, y in g["coordinates"])
            body.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="3" '
                        'stroke-linecap="round"/>' % (pts2, edge))
            continue
        dash = ' stroke-dasharray="6 3"' if kind == "assiette" else (
            ' stroke-dasharray="4 3"' if kind == "zone" else "")
        op = ' fill-opacity="0.2"' if kind in ("zone", "ppr_rouge", "ppr_bleue", "espace_libre") else ""
        for ring in _rings_of(g):
            d = "M " + " L ".join("%.1f %.1f" % px(x, y) for x, y in ring) + " Z"
            body.append('<path d="%s" fill="%s" stroke="%s" stroke-width="%s"%s%s/>' % (
                d, (face or "none"), (edge or "none"), ("1.6" if kind == "assiette" else "0.8"), dash, op))
    # flèche nord
    body.append('<g transform="translate(%d,24)"><path d="M0,-12 6,6 0,2 -6,6 Z" fill="#1F2A24"/>'
                '<text x="-4" y="20" font-size="11" fill="#1F2A24">N</text></g>' % (w - 26))
    # DOCS-DA-1 (V11) — font-family Inter héritée par tout le SVG (la flèche nord et tout <text>) :
    # plus de repli Verdana dans l'Étude de faisabilité.
    return ('<div class="ef-fig"><svg viewBox="0 0 %d %d" width="100%%" '
            'font-family="Inter, sans-serif">%s</svg></div>'
            % (w, h, "".join(body)))


def _legende(kinds: list[str]) -> str:
    labels = {
        "parcelle": "Parcelles", "assiette": "Assiette", "zone": "Zone d'implantation",
        "batiment_emprise": "Bâtiment proposé", "place": "Places", "allee": "Allée",
        "acces": "Accès", "espace_libre": "Espaces libres", "voie": "Limite classée voie",
        "ppr_rouge": "PPR rouge (retirée)", "ppr_bleue": "PPR bleue (signalée)",
        "module": "Modules logements", "noyau": "Noyau",
        # ETUDE-V6-4 (item 9) — niveau −1.
        "sous_sol_emprise": "Emprise enterrée", "place_ss": "Places (−1)",
        "allee_ss": "Allée (−1)", "rampe": "Rampe d'accès",
    }
    out = []
    for k in kinds:
        if k not in labels:
            continue
        face, edge = _COUL.get(k, (None, "#6B7280"))
        bg = face or "#FFFFFF"
        out.append('<span><i style="background:%s;border:1px solid %s"></i>%s</span>'
                   % (bg, edge or "#6B7280", esc(labels[k])))
    return '<div class="ef-leg">' + "".join(out) + "</div>"


# ── citation d'une règle ──────────────────────────────────────────────────────────────────────
def _cite(ligne: dict) -> str:
    art = ligne.get("article")
    pg = ligne.get("page_pdf")
    if not art and pg is None:
        return ""
    bits = []
    if art:
        bits.append(f"art. {esc(_art_label(art))}")
    if pg is not None:
        bits.append(f"p. {esc(str(pg))}")
    return f'<span class="cite">PLU · {" · ".join(bits)}</span>'


def _art_label(art) -> str:
    """DOCS-1 (décision Vic) — « art. Uh.6 », jamais « art. Article Uh.6 » : l'article calibré stocke
    parfois le mot « Article » en préfixe ; on ne le redouble pas après « art. »."""
    return re.sub(r"^(?:article|art\.?)\s+", "", str(art or "").strip(), flags=re.I)


def _fr_iso(s) -> str:
    """DOCS-1 (décision Vic) — un seul format de date : toute date ISO (AAAA-MM-JJ) imprimée au client
    passe en jj/mm/aaaa (un millésime figé peut porter une date ISO)."""
    return re.sub(r"\b(19|20)\d{2}-(\d{2})-(\d{2})\b",
                  lambda m: f"{m.group(3)}/{m.group(2)}/{m.group(0)[:4]}", str(s or ""))


def _cit_propre(s) -> str:
    """DOCS-1 (décision Vic) — la citation du règlement (bâtie en amont « PLU art. Article Uh.9 … »)
    ne redouble pas « Article » après « art. », et porte ses dates en jj/mm/aaaa."""
    return _fr_iso(re.sub(r"(art\.\s+)[Aa]rticle\s+", r"\1", str(s or "")))


#: DOCS-1 (décision Vic) — un seul format de décimale : la virgule, jamais le point. On impose le format
#: À LA SORTIE du document (le MÊME motif que le banc détecte : « \d.\d » SUIVI d'une unité m/€/%/m²),
#: si bien qu'on ne touche QUE ce que le banc refuserait — jamais un « 2.5mm » de CSS ni un data-uri.
_RX_DEC_SORTIE = re.compile(r"\b(\d+)\.(\d+)([   ]*(?:m²|m|€|%))\b")


def _virgule_sortie(html: str) -> str:
    return _RX_DEC_SORTIE.sub(lambda m: f"{m.group(1)},{m.group(2)}{m.group(3)}", html)


def _num_de_regle(regle: str) -> Optional[str]:
    """Premier nombre (avec unité m²) d'une chaîne de contrôle « ≤ 1222 m² (70 % …) » → « 1 222 »."""
    m = re.search(r"([\d\s]+)\s*m²", regle or "")
    if not m:
        return None
    return _grp(int(m.group(1).replace(" ", "")))


# ════════════════════════════════════════════════════════════════════════════════════════════
#   LES PAGES
# ════════════════════════════════════════════════════════════════════════════════════════════
_WARN = ("Pré-faisabilité automatisée : scénarios indicatifs d'implantation établis à partir des "
         "règles publiées du PLU et des données publiques. Ce document n'est ni une étude "
         "d'architecte, ni une preuve de conformité, ni un dossier de permis.")


def _p1_synthese(payload: dict, retenu: dict, numero: str, genere_le: str) -> str:
    e = payload["entrees"]
    t = payload["terrain"]
    refs = _refs_parcelles(payload)
    scn = payload.get("scenarios") or []
    # ETUDE-V6-6 (item 9) — le document décrit L'ÉTUDE DU CLIENT : SON programme d'abord (type en toutes
    # lettres, N logements demandés, niveaux, places, mode de stationnement), le maximum du terrain ENSUITE.
    type_lbl = _type_projet_label(e.get("type_projet"))
    demande = (payload.get("programme_saisi") or {}).get("demande")
    confr = payload.get("confrontation") or {}
    dep = payload.get("depassement")
    n_dem = confr.get("demande_logements") if confr else (sum(demande.values()) if isinstance(demande, dict) else None)
    tenus = (n_dem if confr.get("tient") else (dep.get("total_tiennent") if dep else None)) if confr else None
    kmax = (payload.get("capacite_maximale") or {}).get("logements")
    niv_lbl = retenu.get("niveaux_label") or ""
    places = retenu.get("stationnement", {}).get("places")
    # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — la couverture lit SES trois nombres (logements, niveaux, places)
    # dans LA MÊME variante que le plan principal (`retenu`), PAR CONSTRUCTION : plus de « 6 logements en R+3 »
    # qui mélangeait le maximum (kmax) et les niveaux du plan retenu. On affiche le logement DU PLAN retenu.
    _ret_log = (retenu.get("resume") or {}).get("logements") or kmax
    # EXPORTS-FIX-3 LOT 3 (#5a/#5b, relecture) — garde-fou d'honnêteté : si le plancher dépasse la fiche
    # ou si le barème de stationnement n'est pas servi, le verdict affiché n'est JAMAIS « exploitable ».
    # ETUDE-AUDIT-FIX-1 LOT 1 — réserves = celles POSÉES sur la variante par la source unique
    # (identiques à l'écran) ; repli sur un calcul direct si le payload n'est pas annoté.
    _gardes = retenu.get("reserves")
    if _gardes is None:
        _gardes = _gardes_honnete(payload, retenu)
    _stat_nv = _bareme_stationnement_absent(payload)   # CAPACITE-1 (B4) — barème non servi
    statio_lbl = _stationnement_label(retenu, e)
    if n_dem is not None:
        txt = (f"Votre projet — {type_lbl} : {n_dem} logements demandés"
               + (f" ({_mix_str(demande)})" if _mix_str(demande) else "")
               + f", stationnement {statio_lbl}.")
        if confr.get("tient"):
            # CAPACITE-1 (B4) — pas de « (0 places) » quand le barème n'est pas servi : on le dit non vérifié.
            _pl = (" (stationnement non vérifié)" if _stat_nv
                   else f" ({places} places)" if places is not None else "")
            txt += (f" Ils tiennent sur ce terrain" + (f" en {niv_lbl}" if niv_lbl else "") + _pl + ".")
        elif dep:
            txt += (f" Dépassement : au mieux {dep['total_tiennent']} des {dep['total_demande']} "
                    "logements demandés tiennent sur ce terrain.")
        # ETUDE-REPRISE-4 (étape 9) — « on peut faire plus », même phrase qu'à l'écran (source unique serveur).
        if payload.get("potentiel"):
            txt += " " + payload["potentiel"]
        _ret = (retenu.get("programme") or {}).get("logements_retires_stationnement") or 0
        if _ret:
            txt += (f" {_ret} logement{'s' if _ret > 1 else ''} retiré{'s' if _ret > 1 else ''} au dernier niveau : "
                    "le stationnement dessiné ne le" + ("s" if _ret > 1 else "") + " sert pas.")
        vclass = "verdict" if confr.get("tient") else "verdict warn"
    elif kmax and _gardes:
        # CAPACITE-1 (B4) — statut « À vérifier » (un garde-fou est tombé : plancher > fiche, ou barème
        # de stationnement non servi). Le bandeau NE MET PAS en avant « meilleure capacité trouvée : N
        # logements » comme un acquis : il la donne « au mieux, à vérifier » et reste en ton d'alerte —
        # le lecteur ne doit pas retenir ce nombre comme sûr (faute HT0538 : « 10 logements » asséné).
        txt = (f"{type_lbl.capitalize()} — capacité à vérifier : au mieux ~{_ret_log} logements"
               + (f" en {niv_lbl}" if niv_lbl else "") + f", stationnement {statio_lbl}."
               + " À confirmer avant de retenir ce programme (voir « À vérifier » ci-dessous).")
        vclass = "verdict warn"
    else:
        # ETUDE-FIABLE-1 (LOT C1) — programme proposé par LABUSE : la MEILLEURE CAPACITÉ TROUVÉE fait foi.
        txt = (f"{type_lbl.capitalize()} — meilleure capacité trouvée : {_ret_log} logements"
               + (f" en {niv_lbl}" if niv_lbl else "") + f", stationnement {statio_lbl}.") if kmax else (
            payload.get("message") or "Aucun scénario exploitable sur ce terrain selon nos hypothèses.")
        vclass = "verdict" if kmax else "verdict warn"
    # ETUDE-FIABLE-1 (LOT C1) — la meilleure capacité trouvée, EN SECOND (jamais « maximum réglementaire » :
    # c'est le meilleur candidat de la recherche déterministe sous ces hypothèses, pas un plafond du PLU).
    if kmax is not None and n_dem is not None:
        txt += f" Meilleure capacité trouvée avec ces hypothèses : {kmax} logements."
    # CAPACITE-1 (LOT C/D) — LA règle unique « surface à retenir » (même fonction que le Dossier,
    # Comparatif, pré-dossier) : la PLUS PETITE des deux (estimation rapide vs esquisse d'implantation).
    # L'esquisse est toujours « à vérifier », jamais « exploitable ».
    _gf = payload.get("_garde_fiche") or {}
    _sar = surface_scenario(payload, retenu if kmax else None)
    # D4 — l'écart EXPLIQUÉ avec les MÊMES chiffres que le Dossier (occupation supposée = le « 45 % »
    # du facteur B1) et une emprise RÉELLEMENT MESURÉE (emprise dessinée ÷ zone d'implantation), jamais
    # deux pourcentages recalculés depuis la surface de plancher.
    _zone_impl = t.get("zone_implantation_m2")
    _emp_dessinee = retenu.get("emprise_sol_m2")
    _occ_sup = _gf.get("occupation_supposee_pct")
    _occ_des = (round(100.0 * _emp_dessinee / _zone_impl)
                if (_emp_dessinee and _zone_impl) else None)
    _gap_phrase = ""
    if _occ_sup is not None and _occ_des is not None:
        _gap_phrase = (f"Écart avec l'estimation rapide : elle suppose {_occ_sup} % d'occupation du gabarit "
                       f"(comme le Dossier) ; l'esquisse dessine {round(_emp_dessinee)} m² d'emprise sur "
                       f"{round(_zone_impl)} m² de zone d'implantation, soit {_occ_des} % mesurés")
        _gap_phrase += (" ; le stationnement n'est pas déduit (règle existante, non ingérée par LABUSE)."
                        if _stat_nv else " ; stationnement non garanti (barème par logement).")
    cc = retenu["controles_compte"]
    # tuiles de synthèse (chaque nombre vient du payload : contrôles, règles, programme, terrain)
    emp = next((c for c in retenu["controles"] if c["nom"] == "Emprise au sol"), None)
    emp_m2 = _num_de_regle(emp["regle"]) if emp else None
    haut = next((l for l in payload["regles"]["lignes"] if "égout" in (l.get("nom") or "")
                 or "hauteur" in (l.get("nom") or "").lower()), None)
    aides = retenu["programme"].get("logements_aides_imposes")
    # ETUDE-AUDIT-FIX-1 (relecture pt5) — en social, pas de compteur « aidés imposés » : « 100 % aidé ».
    if retenu["programme"].get("mixite_satisfaite_social"):
        aides_txt, aides_label = "100 % aidé", "Mixité sociale"
    else:
        aides_txt = (str(aides) if retenu["programme"].get("mixite_applicable") and aides is not None
                     else "sans objet")
        aides_label = "Logements aidés imposés"
    places_imp = retenu["stationnement"].get("places_imposees")
    tiles = [
        (_m2(t.get("contenance_totale_m2")), "Contenance cadastrale"),
        ((emp_m2 + " m²") if emp_m2 else "—", "Emprise au sol max"),
        ((f"{_dec(haut['valeur'])} {esc(str(haut.get('unite') or 'm'))}") if haut and haut.get("valeur") is not None else "—",
         # DOCS-COHERENCE-1 (F9) — « Hauteur à l'égout », jamais « Hauteur (hauteur à l'égout) ».
         esc((haut['nom'][:1].upper() + haut['nom'][1:]) if haut and haut.get('nom') else "Hauteur")),
        (aides_txt, aides_label),
        (str(places_imp) if places_imp is not None else "—", "Places imposées"),
        (str(cc.get("a_confirmer", 0)), "Contrôles à confirmer"),
        (str(cc["non_effectue"]), "Contrôles non effectués"),
    ]
    tiles_html = "".join('<div class="tile"><div class="v">%s</div><div class="l">%s</div></div>'
                         % (v, l) for v, l in tiles)
    # ETUDE-V6-6 (item 9) — tableau sans « scénario A/B/C » ni « retenu » : VOTRE PROJET (le programme étudié)
    # en premier, le MAXIMUM DU TERRAIN ensuite. Deux lignes lisibles par le client.
    cmax = payload.get("capacite_maximale") or {}
    # EXPORTS-FIX-3 LOT 3 (#5a/#5b) — statut AFFICHÉ rétrogradé à « À vérifier » dès qu'un garde-fou tombe.
    # ETUDE-STATIONNEMENT-FIX-3 (LOT 1 #3) — le statut affiché est celui du CALCUL COURANT : le VERDICT GLOBAL
    # du scénario (`verdict`, qui déclasse « Exploitable » dès qu'un contrôle À CONFIRMER bloquant tombe), et
    # non le `statut_etude` (aveugle aux À confirmer). Les 3 témoins passent de « Exploitable » à « À compléter ».
    # ETUDE-AUDIT-FIX-1 LOT 1 — le verdict AFFICHÉ est celui POSÉ sur la variante par la source unique
    # (identique à l'écran) ; repli sur le calcul partagé si le payload n'est pas annoté.
    _statut_aff = retenu.get("verdict_affiche")
    stc = retenu.get("verdict_classe")
    if not _statut_aff:
        from ..implantation import verdict_etude as _ve
        _statut_aff, stc, _gardes = _ve.verdict_affiche(payload, retenu)
    # CAPACITE-1 (B4) — colonne « Places » : quand le barème n'est pas servi, « 0 » ment (ce n'est pas
    # « 0 place exigée » mais NON calculé) → « stationnement non vérifié », partout dans le tableau (`_stat_nv`).
    def _places_cell(v) -> str:
        return "stationnement non vérifié" if _stat_nv else (esc(str(v)) if v is not None else "—")
    rows = [
        f'<tr class="retenu"><td><b>Votre projet</b></td>'
        f'<td>{esc(str(retenu.get("forme", "")).replace("_", " "))}</td>'
        f'<td class="num">{retenu["resume"]["logements"]}</td>'
        f'<td class="num">{esc(retenu.get("niveaux_label", ""))}</td>'
        f'<td class="num">{_places_cell(retenu["resume"].get("places"))}</td>'
        f'<td><span class="st {stc}">{esc(_statut_aff)}</span></td></tr>']
    if cmax.get("logements") is not None:
        rows.append(
            f'<tr><td>Meilleure capacité trouvée</td>'
            f'<td>{esc(str(cmax.get("forme", "")).replace("_", " "))}</td>'
            f'<td class="num">{cmax["logements"]}</td>'
            f'<td class="num">{esc(cmax.get("niveaux_label", ""))}</td>'
            f'<td class="num">{_places_cell(cmax.get("places"))}</td>'
            f'<td><span class="st">indépendant de la demande</span></td></tr>')
    scn_table = (
        '<table class="ef-scn"><tr><th>&nbsp;</th><th>Forme</th><th class="num">Logements</th>'
        '<th class="num">Niveaux</th><th class="num">Places</th>'
        '<th>Étude</th></tr>' + "".join(rows) + "</table>")
    # CHASSE-DOCS-FIX-1 (vérif #2) — caveat d'ouverture AU (« ouverture sous conditions »), comme la
    # fiche §4 et Comparer : jamais une capacité servie nue sur une zone AU conditionnée.
    _au = payload.get("au_ouverture") if isinstance(payload, dict) else None
    _au_html = (f'<p class="note"><b>Zone à urbaniser (AU)</b> — {esc(_au.get("statut") or "")}. '
                f'{esc(_au.get("motif") or "")}</p>' if _au else '')
    return (
        '<div class="cover">'
        # ETUDE-V6-8 (item 2) — le n° reste en casse d'origine (`.kicker` met en majuscules : on le neutralise
        # sur le numéro) pour qu'il n'existe qu'UN SEUL motif « EF-… » dans tout le PDF, égal à celui de l'écran.
        + entete_marque("Étude de faisabilité")
        + f'<p class="idu">Document n° {esc(numero)}</p>'
        f'<h1>Étude de faisabilité — {esc(t.get("commune") or e.get("commune") or "")} · '
        f'parcelles {esc(_refs_parcelles(payload))}</h1>'
        f'<p class="idu">{_m2(t.get("contenance_totale_m2"))} · zone {esc(e.get("zone") or "")} · '
        f'{esc(_type_projet_label(e.get("type_projet")))} · stationnement {esc(_stationnement_label(retenu, e))}</p>'
        + _enveloppe_estimee(payload.get("enveloppe"), retenu["resume"]["logements"])
        # ETUDE-FIABLE-1 (LOT C2) — parcelle bâtie : « Terrain supposé libéré », à côté du résultat.
        + ('<p class="note"><b>Terrain supposé libéré</b> — la parcelle porte du bâti existant, supposé démoli pour cette étude.</p>'
           if payload.get("terrain_suppose_libere") else '')
        # ETUDE-AUDIT-FIX-1 LOT 5 (défaut 7) — périmètre explicite : l'étude porte sur le LOGEMENT ; un
        # éventuel commerce n'est pas étudié. MÊME phrase qu'à l'écran.
        + ('<p class="note"><b>Périmètre de l\'étude : logement.</b> Un éventuel commerce (en rez-de-chaussée '
           'par exemple) n\'est pas étudié — ses surfaces, son stationnement et ses accès propres sont à '
           'vérifier séparément.</p>')
        + _au_html
        + f'<div class="{vclass}">{esc(txt)}</div>'
        # CAPACITE-1 (LOT C) — la « surface à retenir » (règle unique) + l'écart chiffré expliqué (C3).
        + f'<div class="verdict"><b>{esc(_sar["phrase"])}</b></div>'
        + (f'<p class="note">{esc(_gap_phrase)}</p>' if _gap_phrase else '')
        # ETUDE-V6-4 (items 10/11/13) — LA phrase « ce qui limite », identique au bandeau de l'écran
        # (champ serveur unique). Absente si rien ne limite (terrain sans contrainte dominante).
        + (f'<p class="note"><b>Ce qui limite :</b> {esc(payload.get("facteur_limitant") or "")}.</p>'
           if payload.get("facteur_limitant") else '')
        # ETUDE-V6-4 (item 10) — en sous-sol, pourquoi la hauteur plafonne (même phrase qu'à l'écran).
        + (f'<p class="note">{esc(payload.get("facteur_limitant_detail") or "")}</p>'
           if payload.get("facteur_limitant_detail") else '')
        # ETUDE-FIABLE-1 (LOT B5) — état de la recherche, MÊME texte qu'à l'écran : rien si complète,
        # « Recherche partielle · N logements dessinés » si le garde-fou temps a coupé, « non aboutie » sinon.
        + (f'<p class="note warn-note"><b>{"Recherche partielle" if (payload.get("recherche") or {}).get("etat") == "partielle" else "Recherche non aboutie"}</b> — '
           f'{esc((payload.get("recherche") or {}).get("note") or "")}</p>'
           if (payload.get("recherche") or {}).get("etat") in ("partielle", "non_aboutie") else '')
        + '<div class="ef-status">'
        f'<div><b>Contrôles automatisés de votre projet</b>'
        f'{cc["reussi"]} réussis · {cc["echoue"]} échoués · {cc.get("a_confirmer", 0)} à confirmer · '
        f'{cc["non_effectue"]} non effectués</div>'
        f'<div><b>Statut de l\'étude</b>{esc(_statut_aff)} — '
        'à faire confirmer par un architecte</div></div>'
        # EXPORTS-FIX-3 LOT 3 (#5a/#5b) — garde-fou d'honnêteté : raisons AFFICHÉES pour lesquelles ce
        # document n'est pas « exploitable » en l'état (plancher au-delà de la fiche, barème manquant).
        + (('<div class="aside warn"><b>À vérifier avant de retenir ce programme</b><ul>'
            + "".join(f'<li>{esc(r)}</li>' for r in _gardes) + '</ul></div>') if _gardes else '')
        + scn_table
        + '<p class="note">« Votre projet » = le programme que vous avez étudié ; « meilleure capacité trouvée » = '
          'le meilleur programme que la recherche a trouvé avec ces hypothèses, indépendant de votre demande. Ce document n\'affirme aucune '
          'conformité réglementaire.</p>'
        + f'<div class="ef-synth">{tiles_html}</div>'
        + f'<div class="aside rose">{esc(_WARN)}</div>'
        '</div>')


def _p2_terrain(payload: dict, retenu: dict) -> str:
    t = payload["terrain"]
    prows = []
    for p in t.get("parcelles", []):
        prows.append(f'<tr><td class="k">{esc(p.get("numero") or p.get("idu", ""))}</td>'
                     f'<td>{_m2(p.get("contenance_m2"))}</td>'
                     f'<td class="n"><span class="chip s">Sourcé</span></td></tr>')
    prows.append(f'<tr><td class="k"><strong>Assiette fusionnée</strong></td>'
                 f'<td><strong>{_m2(t.get("contenance_totale_m2"))}</strong></td><td class="n"></td></tr>')
    # terrain (pente, limites, accès)
    trows = []
    # DOCS-COHERENCE-1 (A4) — UNE seule pente dans les documents : celle de la fiche (RGE ALTI,
    # parcel_terrain), format « 9,7° (17 %) », identique au Dossier et au Gabarit. La pente LiDAR du
    # profil ne sert QUE le moteur (hauteur sur terrain en pente) — elle ne s'affiche plus ici.
    pente_deg = t.get("pente_fiche_deg")
    if pente_deg is not None:
        from ..pente_fmt import pente_courte
        trows.append(f'<tr><td class="k">Pente</td><td>{esc(pente_courte(float(pente_deg)))}</td>'
                     f'<td class="n"><span class="chip s">RGE ALTI</span></td></tr>')
    note = t.get("note_limites")
    if note:
        trows.append(f'<tr><td class="k">Limites</td><td>{esc(str(note))}</td>'
                     f'<td class="n"><span class="chip s">BD TOPO · cadastre</span></td></tr>')
    # ETUDE-REPRISE-4 (étape 11) — aucune voie classée : ce que cela ferme (même phrase qu'à l'écran).
    if t.get("voie_non_classee"):
        trows.append(f'<tr><td class="k">Sans voie classée</td><td>{esc(str(t["voie_non_classee"]))}</td>'
                     f'<td class="n"><span class="chip d">Dérivé</span></td></tr>')
    acces = retenu.get("stationnement", {}).get("acces")
    if acces:
        # DOCS-COHERENCE-1 (F9) — ne pas redoubler « à confirmer » si la note le dit déjà.
        _anote = (acces.get("note") or "possible").strip()
        _aconf = "" if _anote.lower().endswith("à confirmer") else " — à confirmer"
        trows.append(f'<tr><td class="k">Accès véhicule</td>'
                     f'<td>{esc(_anote)}{_aconf}</td>'
                     f'<td class="n"><span class="chip d">Dérivé</span></td></tr>')
    fig = _svg_plan(retenu["geojson"], ["parcelle", "assiette", "voie"], h=380)
    _npar = len(t.get("parcelles", []))   # DOCS-COHERENCE-1 (F9) — accord en nombre, jamais « parcelle(s) »
    verdict = (f'{_npar} parcelle{"s" if _npar > 1 else ""}, {_m2(t.get("contenance_totale_m2"))} au '
               f'cadastre' + (f" ; {esc(str(note))}" if note else "") + ".")
    return (
        '<section><h2>1. Le terrain</h2>'
        f'<div class="verdict">{verdict}</div>'
        + fig + _legende(["parcelle", "assiette", "voie"])
        + '<table class="kv"><tr><th>Parcelle</th><th>Contenance</th><th class="n">Nature</th></tr>'
        + "".join(prows) + "</table>"
        + ('<table class="kv"><tr><th>Terrain</th><th>Valeur</th><th class="n">Nature</th></tr>'
           + "".join(trows) + "</table>" if trows else "")
        + '</section>')


def _p3_regles(payload: dict, retenu: dict) -> str:
    r = payload["regles"]
    rows = []
    for l in r.get("lignes", []):
        # ETUDE-V6-8b (bug 2) — on NE rend PAS la règle de stationnement « nue » (barème sans valeur unique →
        # « — ») : une seule ligne de stationnement est rendue plus bas, avec son barème.
        if "stationn" in (l.get("nom") or "").lower():
            continue
        val = l.get("valeur")
        unite = l.get("unite") or ""
        # Relecture du 30/11/2026 — une valeur en mètres garde ses décimales (3,5 m) ; seules les surfaces
        # (m²) sont arrondies à l'entier.
        vtxt = (f"{_grp(val) if unite == 'm²' else _dec(val)} {esc(str(unite))}"
                if isinstance(val, (int, float)) and not isinstance(val, bool)
                else (esc(str(val)) if val is not None else "—"))
        if l.get("seuil_m2") is not None:
            vtxt += f" · seuil {_m2(l['seuil_m2'])}"
        nat = "Sourcé" if l.get("validee") else "Non validée"
        chip = "s" if l.get("validee") else "d"
        rows.append(f'<tr><td class="k">{esc(l.get("nom") or "")}{_cite(l)}</td>'
                    f'<td>{vtxt}</td><td class="n"><span class="chip {chip}">{nat}</span></td></tr>')
    # ETUDE-V6-8 (item 3) — la règle de STATIONNEMENT est RENSEIGNÉE dans le tableau des règles (pas
    # seulement dans la section dédiée) : article + barème court du PLU, servis par le payload.
    _g = (payload.get("stationnement_regimes") or {}).get("general") or {}
    if _g.get("article") or _g.get("regle_courte") or _g.get("ratio_par_logement") is not None:
        _srp = _g.get("ratio_par_logement")
        _sreg = _g.get("regle_courte") or (f"{_dec(_srp)} place{'s' if (_srp or 0) >= 2 else ''} / logement"
                                           if _srp is not None else "barème par typologie")
        _sart = f" · art. {esc(_art_label(_g['article']))}" if _g.get("article") else ""
        rows.append(f'<tr><td class="k">Stationnement{_sart}</td><td>{esc(_sreg)}</td>'
                    f'<td class="n"><span class="chip s">Sourcé</span></td></tr>')
    # contraintes cartographiées (lignes absentes quand la contrainte ne touche pas le terrain)
    t = payload["terrain"]
    ct = t.get("contraintes") or {}
    crows = []
    if ct.get("ppr_rouge"):
        crows.append(f'<tr><td class="k">PPR zone rouge</td><td>{_m2(t.get("ppr_rouge_m2"))}</td>'
                     f'<td>retirée de l\'implantation (hypothèse prudente ; prescriptions à lire)</td></tr>')
    if ct.get("ppr_bleue"):
        crows.append(f'<tr><td class="k">PPR zone bleue</td><td>{_m2(t.get("ppr_bleue_m2"))}</td>'
                     f'<td>signalée, non interprétée ; si elle touche l\'implantation, « à compléter »</td></tr>')
    for k, lib in (("emplacement_reserve", "Emplacement réservé"), ("ebc", "EBC"),
                   ("sup", "Servitude d'utilité publique"), ("servitude", "Servitude")):
        if ct.get(k):
            crows.append(f'<tr><td class="k">{esc(lib)}</td><td>présente</td>'
                         f'<td>retirée seulement si elle interdit de construire ; sinon signalée</td></tr>')
    # DOCS-COHERENCE-1 (A5) — les contraintes SIGNALÉES par la fiche/Dossier §5 (aléas, DPU, Parc
    # national…) que le moteur d'implantation ne modélise pas : listées « signalée, non interprétée ».
    # Plus jamais « aucune contrainte » quand le Dossier en relève une.
    # EXPORTS-FIX-4 (§4) — au RENDU (le moteur et ses révisions enregistrées ne sont pas touchés) :
    # vocabulaire client et une mention par contrainte.
    import re as _re4
    from ..faits_parcelle import dedup_contraintes as _dedup4
    from ..implantation.decision import libelle_signalement

    def _client4(x: str) -> str:
        x = libelle_signalement(x)
        return _re4.sub(r"^catégorie (\d)$", r"Classement sonore des voies — catégorie \1 (isolement acoustique renforcé)", x.strip())
    for lib in _dedup4([_client4(x) for x in (t.get("contraintes_signalees") or [])]):
        # DOCS-1 (décision Vic) — PPR listé UNE SEULE FOIS : la zone rouge/bleue a déjà sa ligne dédiée
        # ci-dessus (ppr_rouge/ppr_bleue) ; on ne la re-liste pas parmi les contraintes signalées.
        # EXPORTS-FIX-3 LOT 3 (#5c) — garde ciblé : seules les lignes QUI DÉSIGNENT le PPR (préfixe) sont
        # écartées. Une contrainte qui ne fait que MENTIONNER le PPR en complément (zone inondable TRI,
        # « …complète le PPR ») n'est pas une ligne PPR et doit rester affichée.
        if str(lib).strip().upper().startswith("PPR"):
            continue
        # CAPACITE-1 (B3) — UNE SEULE FORMULE : si la contrainte est « non vérifié » (DPU non ingéré
        # pour la commune, comme le Dossier §5 le dit — cf. miroir `_dpu_ligne`), la colonne « Sur le
        # terrain » dit AUSSI « non vérifié ». Elle ne peut pas afficher « signalée » (détectée) pendant
        # que le libellé dit l'inverse (faute DPU HT0538 : colonne « signalée » vs libellé « non vérifié »).
        _l = str(lib)
        if "non vérifié" in _l.lower() or "non ingéré" in _l.lower():
            tete, _, reste = _l.partition(" — ")
            raison = reste.replace("(non vérifié)", "").strip(" —").strip()
            trait = ("non vérifié" + (f" — {esc(raison)}" if raison else "")
                     + " ; à vérifier (voir le Dossier §4)")
            crows.append(f'<tr><td class="k">{esc(tete.strip())}</td><td>non vérifié</td>'
                         f'<td>{trait}</td></tr>')
        else:
            crows.append(f'<tr><td class="k">{esc(_l)}</td><td>signalée</td>'
                         f'<td>signalée, non interprétée (voir le Dossier §4)</td></tr>')
    contraintes = ("<h3>Contraintes cartographiées et signalées</h3>"
                   '<table class="kv"><tr><th>Contrainte</th><th>Sur le terrain</th>'
                   '<th>Traitement</th></tr>' + "".join(crows) + "</table>"
                   + '<p class="note">Ligne absente quand la contrainte ne touche pas le terrain.</p>'
                   ) if crows else '<p class="note">Aucune contrainte cartographiée ni signalée ne touche le terrain.</p>'
    return (
        '<section><h2>2. Règles et contraintes</h2>'
        f'<div class="verdict">Zone {esc(r.get("zone") or "")} du PLU. Chaque valeur est citée ; '
        'une règle non validée reste « non effectuée », jamais tenue pour acquise.</div>'
        '<table class="kv"><tr><th>Règle</th><th>Valeur</th><th class="n">Nature</th></tr>'
        + "".join(rows) + "</table>" + contraintes + '</section>')


def _p4_enveloppe(payload: dict, retenu: dict) -> str:
    t = payload["terrain"]
    emp = next((c for c in retenu["controles"] if c["nom"] == "Emprise au sol"), None)
    fig = _svg_plan(retenu["geojson"], ["parcelle", "assiette", "ppr_rouge", "ppr_bleue", "zone", "voie"], h=380)
    # DOCS-COHERENCE-1 (A3, arbitrage) — UN SEUL calcul de la zone : celui du Gabarit. L'Étude LIT sa
    # valeur (« terrain libéré » X, « bâti existant déduit » Y) ; repli sur la zone du moteur
    # d'implantation (assiette multi-parcelles, sans référence Gabarit unique).
    _zgl = t.get("zone_gabarit_libere_m2")
    _zgd = t.get("zone_gabarit_bati_deduit_m2")
    _zone_aff = _zgl if _zgl is not None else t.get("zone_implantation_m2")
    rows = [
        # ETUDE-REPRISE-1 (parcours 6) — part constructible nommée comme telle, contenance cadastrale à côté.
        (f'<tr><td class="k">Terrain constructible (U/AU)</td><td>{_m2(t.get("contenance_totale_m2"))} sur '
         f'{_m2((t.get("contenance_totale_m2") or 0) + (t.get("aire_hors_zone_m2") or 0))} au cadastre</td>'
         if (t.get("aire_hors_zone_m2") or 0) > 0.5 else
         f'<tr><td class="k">Terrain (contenance)</td><td>{_m2(t.get("contenance_totale_m2"))}</td>')
        + '<td class="n"><span class="chip s">Sourcé</span></td></tr>',
    ]
    if _zgl is not None:
        rows.append(f'<tr><td class="k">Zone d\'implantation, terrain libéré</td><td>{_m2(_zgl)}</td>'
                    f'<td class="n"><span class="chip s">Gabarit</span></td></tr>')
        if _zgd is not None:
            rows.append(f'<tr><td class="k">Zone d\'implantation, bâti existant déduit</td><td>{_m2(_zgd)}</td>'
                        f'<td class="n"><span class="chip s">Gabarit</span></td></tr>')
    else:
        rows.append(f'<tr><td class="k">Zone d\'implantation réglementaire</td><td>{_m2(t.get("zone_implantation_m2"))}</td>'
                    f'<td class="n"><span class="chip d">Dérivé</span></td></tr>')
    if t.get("ppr_rouge_m2"):
        rows.append(f'<tr><td class="k">Retiré par PPR rouge</td><td>{_m2(t.get("ppr_rouge_m2"))}</td>'
                    f'<td class="n"><span class="chip s">Sourcé</span></td></tr>')
    if emp:
        rows.append(f'<tr><td class="k">Plafond d\'emprise</td><td>{esc(emp["regle"])}</td>'
                    f'<td class="n"><span class="chip d">Dérivé</span></td></tr>')
    # DOCS-COHERENCE-1 (F1) — hypothèse de départ écrite : sur un terrain LIBÉRÉ, le bâti existant est
    # supposé démoli. (Le plan le dessine en pointillé gris « existant, supposé démoli ».)
    _bn, _be = t.get("bati_existant_nombre"), t.get("bati_existant_emprise_m2")
    _mode = (payload.get("entrees") or {}).get("terrain")
    demoli = ""
    if _mode == "libere" and _be:
        _plur = (_bn or 0) > 1
        _quoi = (f"les {_bn} bâtiments existants" if _plur else
                 (f"le bâtiment existant" if _bn else "le bâti existant"))
        demoli = (f'<div class="note">Étude sur <b>terrain libéré</b> : {_quoi} ({_m2(_be)} au sol) '
                  f'{"sont supposés démolis" if _plur else "est supposé démoli"}.</div>')
    return (
        '<section><h2>3. Enveloppe constructible</h2>'
        f'<div class="verdict">Zone d\'implantation, terrain libéré de {_m2(_zone_aff)} après reculs '
        'et contraintes. Ce plafond n\'est pas ce qu\'on peut construire : c\'est le scénario (plan masse) '
        'qui le dit.</div>'
        + demoli
        + fig + _legende(["parcelle", "assiette", "zone", "ppr_rouge", "ppr_bleue", "voie"])
        + '<table class="kv"><tr><th>Surface</th><th>Valeur</th><th class="n">Nature</th></tr>'
        + "".join(rows) + "</table></section>")


def _p5_plan_masse(payload: dict, retenu: dict, *, titre: str = None) -> str:
    sc = retenu
    forme = str(sc.get("forme", "")).replace("_", " ")
    kinds = ["parcelle", "assiette", "zone", "espace_libre", "allee", "acces", "place",
             "batiment_emprise", "voie"]
    fig = _svg_plan(sc["geojson"], kinds, h=420)
    sm = sc.get("surfaces_mesurees_m2") or {}
    # CHIRURGICAL-FIX-1 (LOT H pt8) — l'espace libre mesuré prend le NOM de la règle qu'il satisfait
    # (perméable ≠ pleine terre) : AM0838/UE L'Étang-Salé impose « 25 % perméable », pas de la pleine
    # terre. Le libellé ne conflue plus les deux notions (« Pleine terre (espace libre perméable) »).
    _el_nature = None
    try:
        from ..faisabilite.zonage import resolve_zone
        _zr = resolve_zone(payload.get("zone"), payload.get("commune"))
        _el_nature = getattr(_zr, "pleine_terre_nature", None) if _zr else None
    except Exception:  # noqa: BLE001 — libellé par défaut, jamais bloquant pour l'Étude
        _el_nature = None
    from ..faisabilite.zonage import libelle_espaces_libres
    _el_lib = f"{libelle_espaces_libres(_el_nature)} (espace libre)"
    rows = [
        f'<tr><td class="k">Emprise des bâtiments</td><td>{_m2(sc.get("emprise_sol_m2"))}</td>'
        f'<td class="n"><span class="chip e">Estimé</span></td></tr>',
        f'<tr><td class="k">Places dessinées</td><td>{sc["stationnement"]["places"]}</td>'
        f'<td class="n"><span class="chip e">Estimé</span></td></tr>',
        # DOC-ETUDE-029 — le libellé dit ce que la valeur EST : la part d'espace libre qui satisfait la
        # règle de la zone (perméable / pleine terre…), pas le total des espaces libres.
        f'<tr><td class="k">{_el_lib}</td><td>{_m2(sc.get("pleine_terre_m2"))}</td>'
        f'<td class="n"><span class="chip d">Dérivé</span></td></tr>',
    ]
    acces = sc["stationnement"].get("acces")
    if acces:
        rows.append(f'<tr><td class="k">Accès</td><td>{esc(acces.get("note") or "sur la voie")}</td>'
                    f'<td class="n"><span class="chip d">Dérivé</span></td></tr>')
    h2 = titre or "4. Plan masse de votre projet"   # ETUDE-V6-6 (item 9) — plus de « scénario A/retenu »
    # ETUDE-V6-4 (items 9/11) — en sous-sol, les places ne sont PAS aériennes : on le dit, et on ajoute le
    # plan du niveau −1 dessiné sur la vraie géométrie (emprise enterrée, allée, places, rampe).
    st = sc.get("stationnement") or {}
    sous_sol = (st.get("mode") == "sous_sol")
    lieu_places = "au sous-sol (niveau −1)" if sous_sol else "aériennes"
    return (
        f'<section><h2>{esc(h2)}</h2>'
        f'<div class="verdict">{esc(forme).capitalize()} en {esc(sc.get("niveaux_label", ""))} : '
        f'{sc["resume"]["logements"]} logements, {st.get("places")} places {lieu_places}.</div>'
        + _combles_ligne(sc)
        + _secours_ligne(sc)
        + fig + _legende(["batiment_emprise", "place", "allee", "espace_libre", "acces", "zone"])
        # ETUDE-REPRISE-1 (parcours 11) — le tableau et sa note restent ensemble (plus de page portant une
        # seule ligne orpheline).
        + '<div style="break-inside:avoid;page-break-inside:avoid">'
        + '<table class="kv"><tr><th>Élément</th><th>Valeur</th><th class="n">Nature</th></tr>'
        + "".join(rows) + "</table>"
        + '<p class="note">Chaque nombre de ce tableau compte les objets dessinés sur le plan. '
          'Plan établi à partir de la géométrie de la parcelle.</p></div>'
        + (_sous_sol_plan(sc) if sous_sol else '')
        + '</section>')


def _fc_niveau(fc: dict, niveau: int) -> dict:
    """Sous-FeatureCollection pour UN niveau de sous-sol : l'assiette/voie (cadre) + les objets enterrés
    (emprise/allée/places/rampe) tagués `niveau`. Permet un plan PAR niveau (−1 et −2 ne se chevauchent pas)."""
    objets = {"sous_sol_emprise", "allee_ss", "place_ss", "rampe"}
    feats = []
    for f in (fc.get("features") or []):
        p = f.get("properties") or {}
        k = p.get("kind")
        if k in ("assiette", "voie"):
            feats.append(f)
        elif k in objets and p.get("niveau") == niveau:
            feats.append(f)
    return {"type": "FeatureCollection", "features": feats}


def _sous_sol_plan(sc: dict) -> str:
    """ETUDE-V6-4 (item 9) / V6-5 — UN plan PAR niveau de sous-sol choisi (−1, et −2 si 2 niveaux), DESSINÉ
    sur la vraie géométrie (contour de l'emprise, allée, places, rampe). Identique à l'écran. La capacité est
    bornée aux niveaux CHOISIS — jamais un 2ᵉ niveau supposé."""
    st = sc.get("stationnement") or {}
    par_niv = st.get("places_sous_sol_par_niveau") or 0
    niveaux = st.get("niveaux_sous_sol") or 1
    n1 = st.get("places_niveau_moins1") or 0
    n2 = st.get("places_niveau_moins2") or 0
    kinds = ["assiette", "sous_sol_emprise", "allee_ss", "place_ss", "rampe", "voie"]
    blocs = [
        f'<h3>Stationnement en sous-sol — {niveaux} niveau{"x" if niveaux > 1 else ""} '
        f'({par_niv} places / niveau)</h3>',
        f'<div class="verdict">{int(st.get("places_sous_sol") or 0)} places au total · emprise enterrée '
        f'{_m2(st.get("emprise_sous_sol_m2"))} (≤ emprise réglementaire) · rampe {_m2(st.get("rampe_m2"))}. '
        'Plan de principe dessiné sur la géométrie réelle.</div>',
        f'<h4>Niveau −1 — {n1} places</h4>',
        _svg_plan(_fc_niveau(sc["geojson"], -1), kinds, h=320),
    ]
    if niveaux >= 2 and n2 > 0:
        blocs += [f'<h4>Niveau −2 — {n2} places</h4>',
                  _svg_plan(_fc_niveau(sc["geojson"], -2), kinds, h=320)]
    blocs.append(_legende(["sous_sol_emprise", "place_ss", "allee_ss", "rampe"]))
    return "".join(blocs)


def _p_planche(payload: dict, retenu: dict) -> str:
    """La PLANCHE plan masse « façon archi » — le MÊME SVG que l'écran (servi dans le payload par
    `service.etudier_payload`), sur une page paysage pleine. Rien n'est redessiné ici."""
    # EXPORTS-DA-FIX-1 (décision 6) — vert de la palette du gabarit sur la planche.
    # PAS de svg_lisible : cartouche, légende et tableau de surfaces ont des largeurs fixes, agrandir leurs
    # textes les fait se chevaucher (mesuré). Textes sous 7 pt : écart résiduel, planche à redessiner.
    svg = retenu.get("planche_svg") or ""
    svg = svg.replace("#15803D", "#146B47").replace("#15803d", "#146B47")   # vert de la palette du gabarit
    if not svg:
        return ""
    # pas de <h2> ici : la planche porte SON cartouche (titre) ; un en-tête en plus débordait la page
    # paysage et laissait une page d'orphelin. On garde juste le dessin pleine page + une note discrète.
    return ('<section class="ef-planche-page"><div class="ef-planche">' + svg + '</div>'
            '<p class="note">Planche — plan masse « façon architecte », dessinée depuis la géométrie du '
            "scénario (contexte : cadastre et bâti voisins BD TOPO, voies nommées, TN LiDAR aux angles). "
            "Esquisse indicative — pas une étude d'architecte.</p></section>")


def _p6_distribution(payload: dict, retenu: dict) -> str:
    sc = retenu
    types = sorted({k for d in sc["distribution_niveaux"] for k in (d.get("par_type") or {})})
    thead = "".join(f'<th class="num">{esc(x)}</th>' for x in types)
    rows = []
    tot = {x: 0 for x in types}
    for d in sorted(sc["distribution_niveaux"], key=lambda d: -int(d.get("niveau", 0))):
        pt = d.get("par_type") or {}
        for x in types:
            tot[x] += int(pt.get(x, 0))
        cells = "".join(f'<td class="num">{int(pt.get(x, 0))}</td>' for x in types)
        niv = int(d.get("niveau", 0))
        lab = "Combles" if d.get("combles") else ("RDC" if niv == 0 else f"R+{niv}")   # étape 7 (REPRISE-3)
        rows.append(f'<tr><td class="k">{lab}</td>{cells}<td class="num">{_grp(d.get("sdp_m2"))}</td></tr>')
    totcells = "".join(f'<td class="num">{tot[x]}</td>' for x in types)
    rows.append(f'<tr><td class="k"><strong>Total</strong></td>{totcells}'
                f'<td class="num"><strong>{_grp(sc["resume"]["sdp_m2"])}</strong></td></tr>')
    # COUPE DE PRINCIPE — le MÊME SVG que l'écran (servi dans le payload par service.etudier_payload),
    # dessiné depuis la géométrie (TN LiDAR, limites, bâtiment en coupe + niveaux, hauteurs). Repli : une
    # note seule si le dessin a échoué (jamais l'ancien schéma en dur, qui n'était pas tiré de la donnée).
    # EXPORTS-DA-FIX-1 — PAS de svg_lisible ici : le cartouche et la légende de la coupe ont une largeur fixe,
    # agrandir leurs textes les tronque (mesuré). Textes sous 7 pt : écart résiduel, la figure est à redessiner.
    coupe_svg = retenu.get("coupe_svg") or ""
    # ETUDE-V6-7 (item 5) — la note dit le MODE RÉEL (jamais « aérien » en sous-sol).
    _mode_ss = (retenu.get("stationnement", {}).get("mode") == "sous_sol")
    _statio_note = "le stationnement au niveau −1 (sous-sol)" if _mode_ss else "le stationnement aérien au sol"
    coupe = (
        ('<div class="ef-fig">' + coupe_svg + '</div>') if coupe_svg else ''
    ) + ('<p class="note">Coupe de principe : le volume bâti sous la règle de hauteur, le terrain '
         f'naturel (LiDAR), {_statio_note}. Esquisse indicative, pas une étude '
         "d'architecte.</p>")
    return (
        '<section><h2>5. Distribution et coupe</h2>'
        f'<div class="verdict">{esc(sc.get("niveaux_label", ""))} : la répartition des logements par '
        'niveau, chaque module dessiné = un logement compté.</div>'
        + _combles_ligne(sc)
        + f'<table class="kv"><tr><th>Niveau</th>{thead}<th class="num">SDP du scénario</th></tr>'
        + "".join(rows) + "</table>" + coupe + "</section>")


def _secours_ligne(sc: dict) -> str:
    """ETUDE-FORMES-4 (point 2) — 3e famille : accès des secours à vérifier (même texte que l'écran)."""
    t = (sc or {}).get("a_verifier_secours")
    return f'<p class="note">{esc(t)}</p>' if t else ""


def _combles_ligne(sc: dict) -> str:
    """ETUDE-FORMES-3 (point 2) — « dont N logements en combles », article et page, volume égout → faîtage :
    MÊME texte que l'écran (payload `combles`, source unique). Rien sans combles."""
    c = (sc or {}).get("combles") or {}
    return f'<p class="note">{esc(c["texte"])}</p>' if c.get("texte") else ""


def _p7_capacite(payload: dict, retenu: dict) -> str:
    sc = retenu
    prog = sc["programme"]
    pt = prog.get("par_type") or {}
    shab = prog.get("shab_par_type_m2") or {}
    surf = payload["hypotheses"].get("surfaces") or {}
    # ETUDE-V6-4 (item 11) — montrer la varangue, comme à l'écran (30/56/70/80 + varangues).
    varg = payload["hypotheses"].get("varangues") or {}
    # ETUDE-STATIONNEMENT-FIX-9 (point 3) — près d'une borne de barème, la surface montre ses décimales.
    _bornes = (((payload.get("stationnement_regimes") or {}).get("general") or {}).get("bornes_surface_m2")) or []
    prows = []
    for x in sorted(pt):
        vcell = f'{m2_borne_fr(surf.get(x), _bornes)}' + (f' <span style="color:#6b7280;font-size:var(--fs-xs)">dont {_m2(varg.get(x))} varangue</span>' if varg.get(x) else '')
        prows.append(f'<tr><td class="k">{esc(x)}</td><td class="num">{int(pt[x])}</td>'
                     f'<td class="num">{vcell}</td><td class="num">{_m2(shab.get(x))}</td>'
                     f'<td class="n"><span class="chip e">Estimé</span></td></tr>')
    # ETUDE-AUDIT-FIX-1 (relecture pt5) — en social, mixité satisfaite par nature : « 100 % aidé », pas un
    # sous-quota « dont X aidés ».
    if prog.get("mixite_satisfaite_social"):
        prows.append('<tr><td class="k">Dont logements aidés</td>'
                     f'<td class="num">{int(sum(pt.values()))}</td>'
                     '<td class="num" colspan="2">programme 100 % aidé (mixité satisfaite par nature)</td>'
                     '<td class="n"><span class="chip s">Sourcé</span></td></tr>')
    elif prog.get("mixite_applicable") and prog.get("logements_aides_imposes") is not None:
        prows.append(f'<tr><td class="k">Dont logements aidés</td>'
                     f'<td class="num">{int(prog["logements_aides_imposes"])}</td>'
                     f'<td class="num" colspan="2">quota PLU appliqué au programme</td>'
                     f'<td class="n"><span class="chip s">Sourcé</span></td></tr>')
    # ETUDE-V6-7 (item 2) — SURFACE TENUE (Σ logements dessinés × surface) : la même valeur qu'à l'écran.
    if prog.get("surface_tenue_m2") is not None:
        prows.append(f'<tr><td class="k"><b>Surface tenue (programme dessiné)</b></td>'
                     f'<td class="num">{int(sum(pt.values()))}</td>'
                     f'<td class="num" colspan="2"><b>{_m2(prog["surface_tenue_m2"])}</b></td>'
                     f'<td class="n"><span class="chip e">Estimé</span></td></tr>')
    # ETUDE-V6-4 (item 12) — phrase « Projet saisi par le client » corrigée (une seule fois, claire).
    prog_src = ("Programme saisi par le client (ses lignes T1–T4)." if payload["entrees"].get("programme_mode") == "saisi"
                else "Répartition proposée par le moteur pour l'objectif choisi.")
    # ETUDE-V6-7 (suite) — si le plan dévie du prorata exact pour tenir dans les places du −1 : même phrase qu'à l'écran.
    if payload["entrees"].get("programme_maximum"):
        prog_src = payload["entrees"]["programme_maximum"]
    if prog.get("commande"):
        prog_src += " La surface habitable du bilan exclut les espaces couverts sans logement."
    if sc.get("prorata_note"):
        prog_src += " " + str(sc["prorata_note"])
    # contrôles 4 états
    crows = []
    for c in sc["controles"]:
        res = c["resultat"]
        rc = "ok" if res == "Réussi" else "ko" if res == "Échoué" else "ne"
        # ETUDE-STATIONNEMENT-FIX-4 (LOT 3) — chaque contrôle CITE sa règle, y compris « À confirmer » et
        # « Échoué » (prospect Ud3.5, haie + voie piétonne, pente de toiture) : le lecteur voit la règle non
        # vérifiée, pas seulement les règles réussies (avant, la citation n'apparaissait que sur « Réussi »).
        cite = f'<span class="cite">{esc(_cit_propre(c["citation"]))}</span>' if c.get("citation") else ""
        crows.append(f'<tr><td class="k">{esc(c["nom"])}{cite}</td><td>{esc(c["regle"])}</td>'
                     f'<td>{esc(c["mesure"])}</td>'
                     f'<td class="n"><span class="res {rc}">{esc(res)}</span></td></tr>')
    return (
        '<section><h2>6. Capacité et contrôles</h2>'
        f'<div class="verdict">Votre projet : {sc["controles_compte"]["reussi"]} contrôles '
        f'réussis, {sc["controles_compte"]["echoue"]} échoués, {sc["controles_compte"]["non_effectue"]} '
        'non effectués. Ce n\'est pas une validation réglementaire.</div>'
        '<table class="kv"><tr><th>Programme</th><th class="num">Nombre</th><th class="num">Surface moy.</th>'
        '<th class="num">SHAB estimée</th><th class="n">Nature</th></tr>' + "".join(prows) + "</table>"
        + f'<p class="note">{esc(prog_src)}</p>'
        + '<table class="kv"><tr><th>Contrôle</th><th>Règle</th><th>Scénario</th><th class="n">Résultat</th>'
          '</tr>' + "".join(crows) + "</table>"
        + '<p class="note">Un contrôle « Échoué » retire le scénario des « Exploitable ». '
          '« Non effectué » ne vaut jamais « Réussi ».</p></section>')


def _p8_hypotheses(payload: dict, retenu: dict, numero: str) -> str:
    h = payload["hypotheses"]
    surf = h.get("surfaces") or {}
    surf_txt = " / ".join(f"{_grp(surf[k])}" for k in sorted(surf)) + " m²" if surf else "—"
    pl = h.get("place_m") or []
    place_txt = (f"{_dec(pl[0])} × {_dec(pl[1])} m · allée {_dec(h.get('allee_largeur_m'))} m"
                 if len(pl) == 2 else "—")
    hrows = [
        ("Profondeur de bâtiment", f"{_grp(h.get('profondeur_m'))} m", "logements traversants, coursive extérieure"),
        ("Surface moyenne par type", surf_txt, "modifiable"),
        # Relecture du 30/11/2026 — le coefficient porte sur le MODULE DE LOGEMENT ; le rapport mesuré habitable /
        # plancher (coursives, noyaux et escaliers compris au plancher) est dit à côté, avec ses deux surfaces.
        # ETUDE-REPRISE-7 — deux décimales et l'origine : 1 / 1,15 lu au Bilan (« 0,9 » arrondissait 0,8696).
        ("Plancher → habitable (module de logement)",
         (str(h["coef_plancher_habitable_arrondi"]).replace(".", ",")
          + (f" (= 1 / {h['coef_plancher_bilan']}, coefficient du Bilan)".replace(".", ",")
             if h.get("coef_plancher_bilan") else ""))
         if isinstance(h.get("coef_plancher_habitable_arrondi"), (int, float))
         else _dec(h.get("coef_plancher_habitable")),
         "murs, gaines et cloisons du logement hors habitable"),
        *([("Habitable / plancher mesuré",
            str(_rat).replace(".", ",") + f" ({_grp(_shab)} m² habitables / {_grp(_sdp)} m² de plancher)",
            "coursives, noyaux et escaliers comptés au plancher, hors habitable")]
          if (_rat := (retenu.get("programme") or {}).get("ratio_shab_sdp")) is not None
          and (_shab := (retenu.get("programme") or {}).get("shab_estimee_m2")) is not None
          and (_sdp := (retenu.get("resume") or {}).get("sdp_m2")) is not None else []),
        ("Place · allée", place_txt, "dimensions usuelles"),
        # ETUDE-REPRISE-2 (étape 3) — hauteur d'étage et toiture : hypothèses modifiables, dites telles quelles.
        ("Hauteur d'étage courant", f"{_dec(h.get('hauteur_etage_m'))} m",
         # ETUDE-REPRISE-7 — échappée UNE fois, au rendu du tableau (`esc(c)`) : plus de « l&#x27;égout ».
         h.get("hauteur_note") or "hypothèse modifiable"),
        ("Toiture", esc(h.get("toiture_libelle") or "—"), "hypothèse modifiable"),
        # ETUDE-V6-7 (item 5) — le MODE RÉEL seulement (jamais « aérien » dans une étude en sous-sol).
        ("Stationnement", _stationnement_label(retenu, payload["entrees"]),
         "places au sol" if (retenu.get("stationnement", {}).get("mode") != "sous_sol") else "places au niveau −1"),
    ]
    hrows_html = "".join(f'<tr><td class="k">{esc(a)}</td><td>{b}</td><td>{esc(c)}</td></tr>'
                         for a, b, c in hrows)
    confier = [
        ("Distance entre constructions · locaux vélos et déchets", "règles non modélisées"),
        ("Prescriptions PPR bleue · servitudes signalées", "signalées, non interprétées"),
        ("Accès véhicule", "limite classée voie ; visibilité et autorisation non vérifiées"),
        ("Sol, réseaux, arbres, vues, voisinage", "aucune donnée publique fiable à la parcelle"),
        ("Conception (plans, façades)", "métier de l'architecte"),
        # Décision du 30/11/2026 (lecture A) — balcons, saillies et débords de toiture ne sont pas dessinés :
        # reculs et prospects sont mesurés au nu des murs. ETUDE-REPRISE-4 (étape 9) — la VARANGUE comprise dans
        # la surface du logement est désormais dessinée DANS le volume (hors plancher clos), donc dans les reculs.
        ("Balcons en saillie, débords de toiture",
         "non modélisés : reculs et prospects mesurés au nu des murs ; leur saillie dans les marges de recul "
         "est à vérifier au règlement (les varangues comprises dans la surface des logements sont dessinées "
         "dans le volume, hors surface de plancher)"),
    ]
    conf_html = "".join(f'<tr><td class="k">{esc(a)}</td><td>{esc(b)}</td></tr>' for a, b in confier)
    m = payload["moteur"]
    sources = [
        (f"PLU — zone {esc(payload['regles'].get('zone') or '')}", "règlement, zonage, prescriptions publiés"),
        ("Cadastre DGFiP · PPR, servitudes (GPU, Géorisques)", "données publiques"),
        ("LiDAR HD IGN · BD TOPO", "terrain naturel, limites"),
        # ETUDE-V6-4 (item 12) — plus de nom technique (livrable IMPLANTATION-2, version conventions).
        ("Moteur d'implantation LABUSE",
         f"hypothèses « {esc(m.get('etiquette') or 'Estimé')} », modifiables dans l'outil"),   # EXPORTS-FIX-4 (§4) — plus de hash de version
    ]
    src_html = "".join(f'<tr><td class="k">{esc(a)}</td><td>{esc(b)}</td></tr>' for a, b in sources)
    return (
        '<section><h2>7. Hypothèses, limites, sources</h2>'
        '<div class="verdict neutral">Ce que l\'étude suppose, ce qu\'elle ne sait pas, d\'où viennent '
        'les chiffres.</div>'
        '<h3>Hypothèses (toutes « Estimé », modifiables dans l\'outil)</h3>'
        '<table class="kv"><tr><th>Hypothèse</th><th>Valeur</th><th>Convention</th></tr>'
        + hrows_html + "</table>"
        '<h3>À faire confirmer par l\'architecte</h3>'
        '<table class="kv"><tr><th>Point</th><th>Pourquoi</th></tr>' + conf_html + "</table>"
        '<h3>Sources</h3><table class="kv"><tr><th>Source</th><th>Nature</th></tr>' + src_html + "</table>"
        f'<p class="note">Entrées, configuration, version du moteur et des règles archivées avec le '
        f'document n° {esc(numero)} : le scénario se rejoue à l\'identique.</p></section>')


def _annexe_reglement(payload: dict) -> str:
    """ETUDE-V6-4 (item 3) — annexe « extraits du règlement » : pour chaque règle, l'extrait VERBATIM
    (texte cité), l'article, la page et le millésime, avec le lien vers le document PLU officiel — les
    mêmes éléments que « Lire l'article » à l'écran. Rien d'affiché qui ne soit dans le payload."""
    r = payload["regles"]
    lignes = [l for l in r.get("lignes", []) if l.get("citation")]
    if not lignes:
        return ""
    mill = r.get("millesime")
    doc_url = r.get("source_url")
    blocs = []
    for l in lignes:
        art = l.get("article")
        pg = l.get("page_pdf")
        ref = " · ".join(x for x in (
            f"art. {esc(_art_label(art))}" if art else None,
            f"p. {esc(str(pg))}" if pg is not None else None,
            f"millésime {esc(_fr_iso(l.get('millesime') or mill))}" if (l.get("millesime") or mill) else None,
        ) if x)
        blocs.append(
            f'<div class="art"><div class="art-ref">{esc(l.get("nom") or "")}{(" — " + ref) if ref else ""}</div>'
            f'<div class="art-cit">« {esc(l.get("citation"))} »</div></div>')
    lien = (f'<p class="note">Document PLU officiel : <span class="url">{esc(doc_url)}</span></p>'
            if doc_url else '<p class="note">Document PLU officiel non disponible en lien direct.</p>')
    return (
        '<div class="pb"></div>'
        '<section><h2>Annexe — extraits du règlement</h2>'
        f'<div class="verdict">PLU de {esc(r.get("commune") or "")} · zone {esc(r.get("zone") or "")}'
        f'{(" · millésime " + esc(_fr_iso(mill))) if mill else ""}. Chaque règle appliquée est citée mot pour mot.</div>'
        + "".join(blocs) + lien + '</section>')


def _annexe(payload: dict, retenu: dict) -> str:
    """Les autres scénarios (hors retenu) : un plan masse par scénario, en annexe."""
    autres = [s for s in (payload.get("scenarios") or []) if s["ref"] != retenu["ref"]]
    if not autres:
        return ""
    out = ['<div class="pb"></div>']
    for s in autres:
        # ETUDE-V6-6 (item 9) — « autre implantation possible » (forme · niveaux), jamais « scénario A ».
        forme = str(s.get("forme", "")).replace("_", " ")
        out.append(_p5_plan_masse(payload, s,
                   titre=f"Annexe — autre implantation possible ({forme} · {s.get('niveaux_label', '')})"))
    return "".join(out)


# ════════════════════════════════════════════════════════════════════════════════════════════
# n° de document : source UNIQUE dans implantation.planche (partagée planche + PDF).
from labuse.implantation.planche import numero_etude   # noqa: E402,F401


def _p1_aucune(payload: dict, numero: str) -> str:
    """ETUDE-AUDIT-FIX-1 (relecture) — page de synthèse quand AUCUNE implantation crédible n'a été trouvée.
    On ne « se replie » plus sur « 1 logement en R+0 » : le document dit honnêtement « Aucune implantation
    trouvée avec ces hypothèses » (nombre de candidats examinés + contrainte dominante, dans le message
    serveur), statut « À compléter », SANS aucune capacité. Les règles du PLU restent données ensuite
    (contexte utile). MÊME message qu'à l'écran — source unique `payload["message"]`."""
    e = payload["entrees"]
    t = payload["terrain"]
    type_lbl = _type_projet_label(e.get("type_projet"))
    demande = (payload.get("programme_saisi") or {}).get("demande")
    _dem_str = _mix_str(demande) if isinstance(demande, dict) else ""
    rech = payload.get("recherche") or {}
    tiles = [
        (_m2(t.get("contenance_totale_m2")), "Contenance cadastrale"),
        (_m2(t.get("zone_implantation_m2")), "Zone d'implantation (après reculs)"),
        (str(rech.get("candidats_examines") or 0), "Candidats examinés"),
    ]
    tiles_html = "".join('<div class="tile"><div class="v">%s</div><div class="l">%s</div></div>'
                         % (v, l) for v, l in tiles)
    _dem_line = ((f'<p class="note">Programme demandé : {esc(type_lbl)}'
                  + (f' — {esc(_dem_str)}' if _dem_str else '') + '.</p>') if demande else '')
    if e.get("programme_maximum"):
        _dem_line = f'<p class="note">{esc(e["programme_maximum"])}</p>'
    return (
        '<div class="cover">'
        + entete_marque("Étude de faisabilité")
        + f'<p class="idu">Document n° {esc(numero)}</p>'
        f'<h1>Étude de faisabilité — {esc(t.get("commune") or e.get("commune") or "")} · '
        f'parcelles {esc(_refs_parcelles(payload))}</h1>'
        f'<p class="idu">{_m2(t.get("contenance_totale_m2"))} · zone {esc(e.get("zone") or "")} · '
        f'{esc(type_lbl)} · stationnement {esc(_stationnement_label({}, e))}</p>'
        + ('<p class="note"><b>Terrain supposé libéré</b> — la parcelle porte du bâti existant, supposé démoli pour cette étude.</p>'
           if payload.get("terrain_suppose_libere") else '')
        + ('<p class="note"><b>Périmètre de l\'étude : logement.</b> Un éventuel commerce (en rez-de-chaussée '
           'par exemple) n\'est pas étudié — ses surfaces, son stationnement et ses accès propres sont à '
           'vérifier séparément.</p>')
        + f'<div class="verdict warn"><b>{esc(payload.get("message") or "Aucune implantation trouvée avec ces hypothèses.")}</b></div>'
        + _dem_line + _enveloppe_estimee(payload.get("enveloppe"), None)
        + '<div class="ef-status"><div><b>Statut de l\'étude</b>À compléter — aucune implantation n\'a pu '
          'être dessinée sous ces hypothèses ; une étude d\'architecte est recommandée.</div></div>'
        + f'<div class="ef-synth">{tiles_html}</div>'
        + f'<div class="aside rose">{esc(_WARN)}</div>'
        '</div>')


def rendu_etude(payload: dict, *, genere_le: str, scenario_ref: Optional[str] = None) -> dict:
    """payload (/modules/etude) → {html, numero, retenu_ref}. HTML prêt pour `rendu.render_pdf`.
    Lève ValueError si aucun scénario (le document n'a rien à montrer)."""
    # ETUDE-AUDIT-FIX-1 (relecture) — aucune implantation crédible (le seul candidat « faisable » était
    # dégénéré) : on NE lève PAS, on rend un document HONNÊTE (message « Aucune implantation trouvée avec ces
    # hypothèses » + statut « À compléter », jamais de capacité) suivi des règles du PLU. MÊME verdict qu'à
    # l'écran (le payload ne porte ni scénario ni capacité).
    if payload.get("aucune_implantation"):
        numero = _numero_document(payload)
        refs = _refs_parcelles(payload)
        cart = Cartouche(
            doc_title=f"LABUSE — Étude de faisabilité · {payload['terrain'].get('commune') or ''}",
            doc_ref=f"{refs} · {numero}", doc_foot=FOOT_LIGNE)
        corps = (f"<style>{_STYLE}</style>" + _p1_aucune(payload, numero)
                 + _p3_regles(payload, None) + _annexe_reglement(payload))
        html = _jargon_client(_virgule_sortie(page_html("Étude de faisabilité", cart, corps)))
        return {"html": html, "numero": numero, "retenu_ref": None}
    retenu = scenario_retenu(payload, scenario_ref)
    if retenu is None:
        # ETUDE-STATIONNEMENT-FIX-6 (point 1, option A) — aérien SANS plan mais variante SOUS-SOL disponible :
        # on rend l'Étude SUR cette variante (la solution qui tient, avec ses chiffres et ses contrôles) ; le
        # message/bandeau dit clairement que le stationnement aérien ne passe pas sous ces hypothèses.
        retenu = payload.get("repli_sous_sol")
    if retenu is None:
        raise ValueError(payload.get("message") or "aucun scénario : l'étude ne peut pas être rendue")
    # DOCS-1 (décision Vic) — le PLAFOND D'EMPRISE AFFICHÉ = la valeur de la fiche (CES × CONTENANCE de
    # l'acte), un fait = une valeur partout (fiche, Dossier, Gabarit, Étude). Le moteur d'implantation
    # garde sa base géométrique interne (surface DESSINÉE, contrôle du plan masse, FAISA-REGLES-1) ; on
    # n'aligne QUE le nombre imprimé, à sa source unique — ici, avant toute page.
    _terr = payload.get("terrain") or {}
    # Le plafond CANONIQUE est celui du Gabarit (collecté dans le payload) ; à défaut, CES × contenance.
    _plaf_gab = _terr.get("gabarit_emprise_plafond_m2")
    _conten = _terr.get("contenance_totale_m2")
    for _c in retenu.get("controles") or []:
        if _c.get("nom") == "Emprise au sol" and _c.get("regle"):
            _mr = re.search(r"(\d+(?:[.,]\d+)?)\s*%", _c["regle"])
            _plaf = None
            if _plaf_gab is not None:
                _plaf = round(float(_plaf_gab))
            elif _conten and _mr:
                _plaf = round(float(_conten) * float(_mr.group(1).replace(",", ".")) / 100)
            if _plaf is not None:
                _c["regle"] = re.sub(r"≤?\s*[\d\s  ]+\s*m²", f"≤ {_plaf} m²", _c["regle"], count=1)
    idus = payload["entrees"].get("idus") or []
    # ETUDE-V6-6 (item 10) — numéro de document UNIQUE par étude, dérivé du study_id (EF-<8>), identique à
    # l'écran et au cartouche ; deux études différentes = deux numéros (plus de n° daté).
    numero = _numero_document(payload)
    refs = _refs_parcelles(payload)
    cart = Cartouche(
        doc_title=f"LABUSE — Étude de faisabilité · {payload['terrain'].get('commune') or ''}",
        doc_ref=f"{refs} · {numero}",
        # DOCS-1 (décision Vic) — pied RACCOURCI (l'IDU, le type et le « généré le » sont déjà en tête) :
        # le numéro de page tient sur une ligne.
        doc_foot=FOOT_LIGNE)
    # ETUDE-STATIONNEMENT-FIX-6 (point 1, option A) — bandeau clair quand on rend le REPLI sous-sol (l'aérien
    # ne tient pas) : le document DIT que le stationnement aérien ne passe pas, puis montre la variante sous-sol.
    _est_repli = payload.get("repli_sous_sol") is not None and retenu is payload.get("repli_sous_sol")
    _banniere = ""
    if _est_repli:
        _banniere = ('<div style="border:1.5px solid #b45309;background:#fff7ed;padding:8pt 10pt;'
                     'border-radius:3pt;margin:0 0 10pt 0;color:#7c2d12;">'
                     '<b>Aucun plan en stationnement aérien sous ces hypothèses.</b> '
                     + esc(payload.get("message") or "")
                     + ' La variante ci-dessous est en <b>stationnement sous-sol</b> — la solution qui tient.</div>')
    corps = (
        f"<style>{_STYLE}</style>"
        + _banniere
        + _p1_synthese(payload, retenu, numero, genere_le)
        + _p2_terrain(payload, retenu)
        + _p3_regles(payload, retenu)
        + _stationnement_3lignes(payload, retenu)
        + _p4_enveloppe(payload, retenu)
        + _p5_plan_masse(payload, retenu)
        + _p_planche(payload, retenu)
        + _p6_distribution(payload, retenu)
        + _p7_capacite(payload, retenu)
        + _p8_hypotheses(payload, retenu, numero)
        + _annexe_reglement(payload))
    # ETUDE-V6-8 (item 1) — plus d'annexe « autre implantation possible » : le document ne porte QU'UNE
    # implantation, celle du programme du client.
    # DOCS-1 (décision Vic) — un seul format de décimale imposé à la sortie : virgule, jamais le point.
    html = _jargon_client(_virgule_sortie(page_html("Étude de faisabilité", cart, corps)))
    return {"html": html, "numero": numero, "retenu_ref": retenu["ref"]}


def rendu_lotissement(payload: dict, *, genere_le: str) -> dict:
    """ETUDE-V6 (Lot E) — PDF du LOTISSEMENT depuis le MÊME payload que l'écran (même study_id, mêmes
    chiffres : verrou `nombres_hors_payload`). Tableau des lots, voirie, pleine terre (contrôle), bilan
    surfacique CLOS, stationnement, raccordements, régime. Ne rend que des nombres du payload."""
    def fr(x):
        return "—" if x is None else (f"{x:,.0f}".replace(",", " ") if abs(x) >= 1000 else
                                      (f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}".replace(".", ",")))
    lot = payload["lotissement"]
    idus = payload["entrees"].get("idus") or []
    numero = _numero_document(payload)
    tl, pt, b, st = lot["tableau_lots"], lot["pleine_terre"], lot["bilan_surfacique"], lot["stationnement"]
    commune, zone = lot.get("commune") or "", lot.get("zone") or ""
    cart = Cartouche(
        doc_title=f"LABUSE — Lotissement · {commune}",
        doc_ref=f"{idus[0][8:] if idus else ''} · {numero}",
        doc_foot=FOOT_LIGNE)
    # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 6) — le tableau PDF porte le NUMÉRO du polygone du plan (tl["lots"]),
    # jamais une surface triée réaffectée à un autre numéro. Repli sur surfaces_m2 (déjà en ordre de polygone).
    _rows_lots = tl.get("lots") or [{"numero": i, "surface_m2": s}
                                     for i, s in enumerate(tl["surfaces_m2"], 1)]
    lignes = "".join(f"<tr><td>Lot {l['numero']}</td><td class='n'>{fr(l['surface_m2'])} m²</td></tr>"
                     for l in _rows_lots)
    racc = "".join(f"<tr><td>{r['reseau']}</td><td class='n'>{'non vérifié' if r['distance_m'] is None else fr(r['distance_m'])+' m'}</td></tr>"
                   for r in lot["raccordements"])
    # ETUDE-V6-6 (item 1) — article de règle servie ou « règle non servie » ; (item 2) — raison si 0 lot.
    pt_art = esc(pt["article"]) if pt.get("article") else "règle non servie (hypothèse)"
    st_art = esc(st["article"]) if st.get("article") else "hypothèse (barème non servi)"
    perimetre_html = (f"<p>Périmètre résidentiel avant découpe · {fr(lot['residentiel_avant_decoupe_m2'])} m²"
                      f"　 /　Contour étudié · {fr(lot['assiette_m2'])} m²</p>"
                      if lot.get("residentiel_avant_decoupe_m2") is not None else "")
    cible_html = (f"<p>Lots atteignant la cible : {tl['nombre_atteignant_cible']} sur {tl['nombre']}</p>"
                  if tl["nombre"] and "nombre_atteignant_cible" in tl else "")
    raison_html = ""
    if tl["nombre"] == 0 and lot.get("raison"):
        raison_html = (f"<div class='aside rose'><b>{esc(lot.get('verdict') or 'Aucun lot dessinable')}.</b> {esc(lot['raison'])}"
                       + (f" <b>Ce qui le permettrait :</b> {esc(lot['remede'])}" if lot.get("remede") else "")
                       + "</div>")
    corps = (
        f"<style>{_STYLE}</style>"
        f"<section class='page'><h1>Lotissement — {commune} · zone {zone}</h1>"
        f"<p>{esc(numero)} · {esc(', '.join(idus))} · {esc(payload.get('verdict') or '')}</p>"
        f"<p class='sub'>Division foncière indicative (pré-faisabilité). {lot['note']}</p>"
        + "".join(f"<p>{esc(m)}</p>" for m in lot.get("mentions_zonage", []))
        + raison_html + perimetre_html
        + f"<div class='kpis'><div class='kpi'><b>{fr(tl['nombre'])}</b><span>lots</span></div>"
        f"<div class='kpi'><b>{fr(tl['surface_moyenne_m2'])} m²</b><span>surface moyenne</span></div>"
        f"<div class='kpi'><b>{fr(lot['voirie_m2'])} m²</b><span>voirie · {lot['voirie_config']}</span></div></div>"
        f"<h2>Pleine terre — {pt['resultat']}</h2>"
        f"<p>{fr(pt['estimee_m2'])} m² (jardins privatifs {fr(pt['jardins_privatifs_m2'])} + communs "
        f"{fr(pt['communs_m2'])}) pour {fr(pt['exigee_m2'])} m² exigés ({fr(pt['exigee_pct'])} % · {pt_art}).</p>"
        f"<h2>Stationnement</h2><p>{fr(st['total_lots'])} places ({fr(st['par_lot'])}/lot · {st_art}) "
        f"+ {fr(st['visiteurs_estimes'])} visiteurs (estimé).</p>"
        f"<h2>Bilan surfacique {'(clos)' if b['clos'] else '(à ajuster)'}</h2>"
        f"<table class='t'><tr><td>Lots</td><td class='n'>{fr(b['lots_m2'])} m²</td></tr>"
        f"<tr><td>Voirie</td><td class='n'>{fr(b['voirie_m2'])} m²</td></tr>"
        f"<tr><td>Espaces communs</td><td class='n'>{fr(b['communs_m2'])} m²</td></tr>"
        f"<tr><td>PPR rouge (retiré)</td><td class='n'>{fr(b['ppr_rouge_m2'])} m²</td></tr>"
        f"<tr><td>Hors zone (A/N, marges)</td><td class='n'>{fr(b['hors_zone_m2'])} m²</td></tr>"
        f"<tr class='tot'><td>Total = assiette</td><td class='n'>{fr(b['somme_m2'])} m² (écart {fr(b['ecart_m2'])})</td></tr></table>"
        f"<h2>Raccordements</h2><table class='t'>{racc}</table>"
        f"<p class='note'>{lot['min_lot_plu']['note']}</p>"
        f"<p class='note'>{lot['regime_procedural']}</p></section>"
        f"<section class='page'><h2>Tableau des lots · cible indicative {fr(lot.get('lot_cible_m2'))} m²</h2>{cible_html}<table class='t'>{lignes}</table></section>")
    html = page_html("Lotissement", cart, corps)
    return {"html": html, "numero": numero, "retenu_ref": "lotissement"}


def rendu_hors_perimetre(payload: dict, *, genere_le: str) -> dict:
    """FIX-FINAL-1 (régression NU-E-055 / NU-D-001) — PDF de REFUS « hors périmètre » : une parcelle au
    RNU (aucune zone PLU opposable) ou en zone non constructible (A/N dominante) n'a pas de programme à
    chiffrer. Au lieu d'un 500 (ou d'un 400 muet), le document DIT le refus, comme l'écran : verdict +
    motif + éventuelles contraintes signalées. Aucun chiffre inventé (seules les contraintes du payload,
    déjà texte, apparaissent). Même cartouche que l'étude normale."""
    ent = payload.get("entrees") or {}
    idus = ent.get("idus") or []
    commune = (payload.get("terrain") or {}).get("commune") or ent.get("commune") or ""
    zone = ent.get("zone") or (payload.get("regles") or {}).get("zone") or ""
    numero = _numero_document(payload)
    verdict = payload.get("verdict") or "Étude hors périmètre"
    message = payload.get("message") or "Cette parcelle est hors du périmètre chiffrable de l'étude."
    cart = Cartouche(
        doc_title=f"LABUSE — Étude de faisabilité · {commune}",
        doc_ref=f"{idus[0][8:] if idus else ''} · {numero}",
        doc_foot=FOOT_LIGNE)
    # contraintes signalées (texte du payload) — « signalées, non interprétées », comme l'étude normale.
    t = payload.get("terrain") or {}
    # EXPORTS-FIX-4 (§4) — même nettoyage au rendu que l'étude normale (vocabulaire client, une mention).
    import re as _re4
    from ..faits_parcelle import dedup_contraintes as _dedup4
    from ..implantation.decision import libelle_signalement
    _cl = [_re4.sub(r"^catégorie (\d)$", r"Classement sonore des voies — catégorie \1 (isolement acoustique renforcé)",
                    libelle_signalement(x).strip()) for x in (t.get("contraintes_signalees") or [])]
    crows = "".join(f"<li>{esc(lib)}</li>" for lib in _dedup4(_cl))
    contr_html = (f"<h2>Contraintes signalées</h2><ul>{crows}</ul>"
                  "<p class='note'>Signalées depuis les sources cartographiques ; non interprétées ici "
                  "(l'étude ne chiffre pas de programme sur cette parcelle).</p>") if crows else ""
    zone_html = f" · zone {esc(zone)}" if zone else ""
    revision = payload.get("revision_id")
    avap = payload.get("secteurs_avap")
    lecture = ""
    if avap:
        lecture = "".join(f"<p>{esc(ligne)}</p>" for ligne in avap["lignes"])
        lecture += f"<p class='note'>{esc(avap['precisions'])}</p>"
        lecture += "<p>PLU Uavap.6 à 13, p. 28-29 · AVAP du 26 octobre 2013, p. 56-65.</p>"
    if avap and avap.get("capacites"):
        def nombre(x):
            return str(x).replace(".", ",")
        from .etude_enveloppe import fourchette, hypotheses
        lignes = []
        for l in avap["capacites"]:
            if l.get("enveloppe"):
                resume = fourchette(l["enveloppe"], l["logements"], detail=False)
                lignes.append(resume.replace("<p>", "<p><b>"+esc(l["secteur"])+"</b> · ", 1))
            if l["logements"] is None:
                lignes.append(f"<p>{esc(l['secteur'])} · {esc(l['motif'])}</p>")
                continue
            lignes.append(
                f"<p><b>{esc(l['secteur'])} · {l['logements']} logements · {nombre(l['surface_m2'])} m² de clos estimé"
                f" · {l['places']} places</b><br>Égout {nombre(l['egout_m'])} / {nombre(l['he'])} m · "
                f"Sommet {nombre(l['sommet_m'])} / {nombre(l['h'])} m<br>{esc(l['detail'])}</p>")
        cote = "non mesuré" if avap["voie_m"] is None else nombre(avap["voie_m"]) + " m"
        alerte = " · alignement à confirmer" if avap.get("voie_supposee") else ""
        lecture = (f"<p>Point bas de la voie {cote}{alerte} · {esc(avap.get('source_relief') or '')}</p>"
                   + hypotheses(next((l["enveloppe"] for l in avap["capacites"]
                                      if "prudent" in l.get("enveloppe",{})), None))
                   + "".join(lignes) + f"<p class='note'>{esc(avap['precisions'])}</p>")
    titre = "Capacité selon le secteur" if avap and avap.get("capacites") else (
        "Capacité non chiffrée" if payload.get("motif_hors_perimetre") == "regles_non_validees" else "Étude hors périmètre")
    ref_etude = f"<p class='note'>Révision {esc(revision)}</p>" if revision else ""
    corps = (
        f"<style>{_STYLE}</style>"
        f"<section class='page'><h1>{titre} — {esc(commune)}{zone_html}</h1>"
        f"<div class='verdict warn'>{esc(verdict)}</div>"
        f"<p>{esc(message)}</p>"
        + (lecture if avap else "<p class='note'>Aucun programme n'est chiffré : les règles nommées ci-dessus existent au "
           "règlement de la zone mais ne sont pas encore validées dans LABUSE (lecture article par article non "
           "faite). Ce n'est ni un refus d'urbanisme, ni une affirmation d'inconstructibilité.</p>"
           if payload.get("motif_hors_perimetre") == "regles_non_validees" else
           f"<p class='note'>{esc(note_hors_perimetre(payload.get('motif_hors_perimetre'), message))}</p>")
        + ref_etude + contr_html
        + "</section>")
    html = _jargon_client(page_html("Étude de faisabilité — hors périmètre", cart, corps))
    return {"html": html, "numero": numero, "retenu_ref": "hors_perimetre"}


def note_hors_perimetre(code, message) -> str:
    """Relecture du 30/11/2026 — la note d'un refus dit SON motif. « Absence de règle de constructibilité » est
    réservé aux cas où il n'y a pas de règle (RNU, zone non chiffrable) ; un terrain trop exigu, une zone
    fermée, un habitat interdit… ont une règle : on cite le motif, partagé avec la fiche et le Dossier."""
    if code == "terrain_trop_grand":   # ETUDE-FORMES-4 — limite de l'outil, pas un motif de la fiche ni du Dossier
        return ("Aucun programme n'est chiffré : c'est une limite de l'étude automatique de LABUSE, pas un refus "
                "d'urbanisme ni une affirmation d'inconstructibilité. Une étude d'architecte peut chiffrer ce terrain.")
    if code in ("rnu", "zone_non_constructible") or not message:
        return ("Aucun programme n'est chiffré : il n'existe pas de règle de constructibilité opposable permettant "
                "de dimensionner une capacité sur cette parcelle. Ce n'est ni un refus d'urbanisme, ni une "
                "affirmation d'inconstructibilité — c'est l'absence de base réglementaire chiffrable. Le détail "
                "s'apprécie auprès du service instructeur.")
    return (f"Aucun programme n'est chiffré : {str(message).rstrip('. ')}. Ce motif est celui de la fiche et du "
            "Dossier (même verdict). Ce n'est pas un refus d'urbanisme ; le détail s'apprécie auprès du service "
            "instructeur.")


# ── verrou « toute ligne du PDF est une ligne de l'outil » ────────────────────────────────────
#: un nombre = groupes de 3 chiffres séparés par une espace de MILLIERS (« 1 746 »), OU un entier/décimal.
#: Ne franchit pas une espace ordinaire autre qu'un groupe de 3 → deux cellules adjacentes (« AW 99 »
#: puis « 501 ») ne fusionnent pas (les balises sont remplacées par des sauts de ligne avant lecture).
_RE_NB = re.compile(r"\d{1,3}(?:[\s\u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def _canon(tok: str) -> str:
    """Forme canonique d'un nombre : espaces retirées, décimale en point, zéros/point final élagués.
    « 1 746 »→« 1746 » · « 2,5 »→« 2.5 » · « 500,0 »→« 500 » · « 0,80 »→« 0.8 »."""
    s = re.sub(r"[\s\u00a0\u202f]", "", tok)
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _nombres(texte: str) -> list[str]:
    return [c for m in _RE_NB.findall(texte) if (c := _canon(m))]


def _texte_sans_balises(html_str: str) -> str:
    import html as _h
    s = re.sub(r"<style.*?</style>", "\n", html_str, flags=re.S)
    s = re.sub(r"<svg.*?</svg>", "\n", s, flags=re.S)         # le SVG est un dessin, pas une ligne
    s = re.sub(r"<[^>]+>", "\n", s)                           # saut de ligne = coupe les runs de chiffres
    return _h.unescape(s)                                     # &#x27; → ' (l'entité n'est pas un nombre)


def _ancres(obj, out: set) -> None:
    """Ancres numériques du payload : CHAQUE nombre servi, sous sa forme exacte ET arrondie (le document
    arrondit les m² à l'entier, comme l'écran et la maquette) ; et les nombres NICHÉS dans les chaînes
    servies (les contrôles portent « ≤ 1222 m² (70 % …) », « R+2 ≈ 9 m »…)."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        f = float(obj)
        out.add(_canon(repr(obj)))
        out.add(_canon(str(int(round(f)))))     # m² arrondi affiché
        out.add(_canon(f"{f:.1f}"))              # 1 décimale (pente, ratios)
    elif isinstance(obj, str):
        out.update(_nombres(obj))                # nombres dans les chaînes de contrôle/règle
    elif isinstance(obj, dict):
        for v in obj.values():
            _ancres(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _ancres(v, out)


def nombres_hors_payload(payload: dict, html: str, *, genere_le: str = "") -> list[str]:
    """Liste des nombres IMPRIMÉS (hors SVG, hors structure) absents du payload servi. Doit être vide :
    c'est le verrou « toute ligne du PDF est une ligne de l'outil » (extension V5d/V5f)."""
    ancres: set = set()
    _ancres(payload, ancres)
    # DOCS-COHERENCE-1 (A4) — la pente du terrain est imprimée « X° (Y %) » par pente_courte ; le « % »
    # est une CONVERSION DÉTERMINISTE du degré servi (terrain.pente_fiche_deg), ancrée au même titre que lui.
    _pf = (payload.get("terrain") or {}).get("pente_fiche_deg")
    if isinstance(_pf, (int, float)) and not isinstance(_pf, bool):
        from ..pente_fmt import pente_pct
        ancres.add(_canon(str(pente_pct(float(_pf)))))
    # jetons de structure tolérés : pagination 1..9, date du jour, n° de document, codes EPSG, année.
    struct = {str(i) for i in range(0, 10)}                       # pagination + petits indices de texte
    struct |= set(_nombres(genere_le)) | set(_nombres(numero_etude(payload["entrees"].get("idus") or [], genere_le)))
    struct |= set(_nombres(_numero_document(payload)))   # n° de document EF-<8> (chiffres tolérés)
    struct |= set(_nombres(_commit_build() or ""))       # tampon « version <commit> » (structurel, pas un fait)
    struct |= {"2975", "4326"}                                     # CRS cités dans le payload moteur de toute façon
    for p in payload["terrain"].get("parcelles", []):             # refs cadastrales (AW 99…)
        struct |= set(_nombres(p.get("numero") or ""))
        struct |= set(_nombres((p.get("idu") or "")))
    manquants = []
    for n in _nombres(_texte_sans_balises(html)):
        if n in ancres or n in struct:
            continue
        # un entier contenu dans une ancre (p.ex. « 12 » dans « 1222 ») n'est pas une fuite s'il figure
        # tel quel ailleurs ; on exige l'égalité stricte, donc on ne fait PAS de sous-chaîne.
        manquants.append(n)
    return manquants
