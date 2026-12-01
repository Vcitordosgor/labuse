"""Bloc « 2. Zonage et règles d'urbanisme ». Verdict déterministe (famille de zone), règles
calibrées, destinations + verrou CDAC, dispositifs (ER/EBC/DPU/PEB), drapeau « prescriptions non
vérifiables » (Q12). Références nettoyées des notes internes (jamais un mot interdit imprimé)."""
from __future__ import annotations

import re as _re_mod
_re_note = _re_mod.compile(r" \((?!p\. ?\d)")

import re

from ..lignes import a, pied, val
from ..rendu import aside, chip_span, esc, ligne_kv, note, section, table_kv
from ..verdicts import rendu_verdict, verdict_zonage

IDS = ("zone_plu_famille", "reglement_plu_bloc", "er_emplacement_reserve", "ebc_classe",
       "dpu_perimetre", "peb_zone")


def _ref_courte(ref: str) -> str:
    """Garde « Art. X, p.Y » et coupe les notes éditoriales internes (« : … », « (… corrigée…) »)
    pour ne jamais imprimer un mot interdit (« page corrigée », « reglt »…)."""
    if not ref:
        return ""
    # EXPORTS-FIX-4 (E14) — on coupe la note « (PLU, calibrage validé) », pas « (p. 33) » d'un renvoi d'annexe.
    r = _re_note.split(str(ref).split(" : ")[0])[0].strip()
    return r


def _chip_regle(etat: str, has_ref: bool = False) -> str:
    # RECETTE-11 D4 — « non réglementé » (etat 'absent') AVEC un article cité (« pleine terre — non
    # réglementé, Art. Um.13 ») est un fait SOURCÉ du PLU (« il n'est pas fixé de règle », art. X),
    # jamais une estimation. Sans référence, l'absence reste « estimé » (lecture incertaine).
    if etat in ("chiffre", "texte") or (etat == "absent" and has_ref):
        return chip_span("s", "sourcé")
    return chip_span("e", "estimé")


def _regles(z: dict) -> str:
    lignes = []
    for r in z.get("regles_valeurs") or []:
        valeur = r.get("valeur")
        if valeur in (None, ""):
            continue
        # EXPORTS-FIX-4 (F11) — « non réglementé » sans article = règle non trouvée : même libellé
        # que le Comparatif (« Règle non renseignée »), lecture unique `faits_parcelle.texte_regle`.
        if (r.get("etat") or "") == "absent" and not r.get("reference"):
            valeur = "Règle non renseignée"
        # DOCS-1 — décimale à la virgule : une valeur calibrée figée (« 4.5 m à l'égout ») garde le
        # point ; on le passe à la virgule UNIQUEMENT entre deux chiffres (« Art. Uh.10 », « p.73 » intacts).
        valeur = re.sub(r"(?<=\d)\.(?=\d)", ",", str(valeur))
        ref = _ref_courte(r.get("reference"))
        v = esc(valeur) + (f' <span class="note" style="display:inline">{esc(ref)}</span>' if ref else "")
        # EXPORTS-FIX-4 — « Règle non renseignée » n'est ni sourcée ni estimée : aucune étiquette.
        _chip = "" if valeur == "Règle non renseignée" else _chip_regle(r.get("etat") or "", bool(ref))
        lignes.append(ligne_kv(r.get("libelle") or r.get("cle") or "Règle", v, _chip))
    if not lignes:
        return ""
    entete = '<tr><th>Règle</th><th>Valeur retenue</th><th></th></tr>'
    return "<h3>Ce que le règlement fixe ici</h3>" + table_kv(lignes, entete)


#: EXPORTS-FIX-3 LOT 3 (#2) — en zone A/N, « Logement » sous conditions ne doit JAMAIS s'afficher seul :
#: il laisserait croire qu'on peut y construire un logement. Le texte exact de la règle n'étant pas servi,
#: on le qualifie prudemment (extension d'un logement EXISTANT seulement).
_LOGEMENT_AN = ("Logement : extension d'un logement existant seulement, sous conditions — "
                "voir le règlement de la zone")


def _destinations(z: dict, zone_fam: str | None = None) -> str:
    d = z.get("destinations") or {}
    fam = str(zone_fam or "").upper()
    lignes = []
    if d.get("autorisees"):
        lignes.append(ligne_kv("Autorisées", esc(" · ".join(d["autorisees"])), chip_span("s", "sourcé")))
    if d.get("sous_conditions"):
        _sc = list(d["sous_conditions"])
        if fam in ("A", "N"):
            _sc = [_LOGEMENT_AN if str(i).strip().lower().startswith("logement") else i for i in _sc]
        lignes.append(ligne_kv("Sous conditions", esc(" · ".join(_sc)), chip_span("s", "sourcé")))
    if d.get("interdites"):
        lignes.append(ligne_kv("Interdites", esc(" · ".join(d["interdites"])), chip_span("s", "sourcé")))
    cdac = d.get("commerce_cdac") or {}
    if cdac.get("seuil_m2"):
        lignes.append(ligne_kv("Surface commerciale",
                               esc(f"Au-delà de {cdac['seuil_m2']} m² de surface de vente : "
                                   "autorisation d'exploitation commerciale (CDAC)"), chip_span("s", "sourcé")))
    return ("<h3>Ce que le règlement autorise ici</h3>" + table_kv(lignes)) if lignes else ""


def _dispositifs(valeurs) -> str:
    lignes = []
    if a(valeurs, "er_emplacement_reserve"):
        lignes.append(ligne_kv("Emplacement réservé", esc(str(val(valeurs, "er_emplacement_reserve"))), chip_span("s", "sourcé")))
    if a(valeurs, "ebc_classe"):
        lignes.append(ligne_kv("Espace boisé classé", esc(str(val(valeurs, "ebc_classe"))), chip_span("s", "sourcé")))
    if a(valeurs, "dpu_perimetre"):
        d = val(valeurs, "dpu_perimetre")
        lib = d.get("libelle") or d.get("statut") if isinstance(d, dict) else str(d)
        lignes.append(ligne_kv("Droit de préemption urbain",
                               esc(f"La parcelle est dans un périmètre de préemption — {lib}"), chip_span("s", "sourcé")))
    if a(valeurs, "peb_zone"):
        d = val(valeurs, "peb_zone")
        z = d.get("zone") if isinstance(d, dict) else d
        lignes.append(ligne_kv("Plan d'exposition au bruit", esc(f"Zone {z}"), chip_span("s", "sourcé")))
    return ("<h3>Prescriptions et servitudes</h3>" + table_kv(lignes)) if lignes else ""


def rendu(valeurs) -> str:
    z = val(valeurs, "reglement_plu_bloc") or {}
    corps = (rendu_verdict(verdict_zonage(valeurs)) + _regles(z)
             + _destinations(z, val(valeurs, "zone_plu_famille")) + _dispositifs(valeurs))
    if not corps.strip():
        return ""      # ni zone ni règle servie → section omise (aucun ◌)
    # drapeau Q12 — prescriptions non vérifiables sur la commune
    if isinstance(z, dict) and z.get("_prescriptions_verifiables") is False:
        motif = z.get("_prescriptions_motif") or "aucun document de prescriptions publié pour cette commune"
        corps += aside(f"<strong>Prescriptions non vérifiables sur cette commune</strong> — {esc(motif)}. "
                       "Un emplacement réservé ou une servitude peut exister sans être publié : "
                       "à vérifier en mairie.", "rose")
    if z.get("idurba"):
        corps += note(f"Règlement complet : {z['idurba']} sur le Géoportail de l'urbanisme. "
                      "Les valeurs ci-dessus sont une aide à la lecture ; le règlement fait foi.")
    corps += pied(valeurs, IDS)
    return section("2. Zonage et règles d'urbanisme", corps)
