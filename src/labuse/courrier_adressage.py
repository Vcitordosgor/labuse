"""COURRIER-2 Lot 2 — résolution du DESTINATAIRE et de l'ADRESSE D'ENVOI d'un pli, par parcelle.

Règles d'adressage (décisions Vic 21/09) — AUCUNE substitution silencieuse, un blocage porte
toujours son motif :
  • PM : pli NOMINATIF à la raison sociale, au siège SIRENE quand il existe
    (« [Raison sociale] — au siège social déclaré » + adresse SIRENE) ; sinon « à l'occupant »
    sur bâti ; sinon bloqué.
  • PP : « À l'occupant » à l'adresse BAN de la parcelle, sur BÂTI seulement.
    Terrain nu → bloqué (« Parcelle non bâtie : aucun destinataire à l'adresse »).
  • Opposition (Lot 1) : une adresse OU une parcelle opposée bloque, motif « Opposition enregistrée ».

C'est la SOURCE UNIQUE de l'adressage : l'écran avant dépôt (front), la garde de dépôt et le PDF
(Lot 3) lisent tous ce résolveur — jamais deux logiques d'adresse.
"""
from __future__ import annotations

from sqlalchemy import text

from . import cadastre_disparue, courrier

MOTIF_NU = "Parcelle non bâtie : aucun destinataire à l'adresse"
MOTIF_SANS_ADRESSE = "Aucune adresse postale connue pour la parcelle"
MOTIF_PM_SANS_CANAL = "Aucune adresse : ni siège déclaré, ni parcelle bâtie adressée"
#: CORRECTION-5 — la société n'est pas dans le cache Recherche d'entreprises : son siège n'est pas
#: « non déclaré », il n'a pas été RELEVÉ (ex. Département de la Réunion, 229740014).
MOTIF_PM_SIEGE_NON_RELEVE = ("Aucune adresse : siège social non relevé (société absente du relevé "
                             "Recherche d'entreprises) et parcelle non bâtie adressée")
#: CORRECTION-5 — jamais de pli « au siège social déclaré » d'une société radiée ou d'un siège fermé.
MOTIF_SOCIETE_RADIEE = ("Société radiée{date}, siège fermé : écrire au liquidateur (annonce BODACC) "
                        "ou passer par le Service de la publicité foncière")
MOTIF_SIEGE_FERME = ("Siège social fermé{date} et nouveau siège inconnu : vérifier l'adresse de la "
                     "société (Recherche d'entreprises) ou passer par le Service de la publicité foncière")
MOTIF_INCONNUE = "Parcelle inconnue"
#: Décision C5-D2 (30/11/2026) — une PERSONNE PUBLIQUE (État, Région, Département, commune,
#: établissement public : règle unique `proprietaire_type.classify_dgfip`) ne reçoit pas de pli
#: « Votre parcelle », même quand son siège est relevé.
MOTIF_PERSONNE_PUBLIQUE = ("Personne publique : pas de courrier propriétaire — s'adresser au service "
                           "foncier de la collectivité ou de l'établissement")
# CORRECTION-1 — le fichier DGFiP ne porte qu'un titulaire NON propriétaire (gérant, syndic, emphytéote,
# preneur…) : aucun pli nominatif à ce titulaire ; le propriétaire s'identifie au SPF.
MOTIF_PROPRIO_NON_IDENTIFIE = ("Propriétaire non identifié : le fichier DGFiP ne porte qu'un titulaire "
                               "non propriétaire (gérant, emphytéote…) — demande au Service de la "
                               "publicité foncière")
MENTION_OCCUPANT = "pli à l'occupant, non nominatif"
MENTION_SIEGE = "au siège social déclaré"
# CHASSE-DOCS-FIX-1 (E-03) — personne morale CONNUE mais sans siège enrichi : on l'adresse à SON NOM,
# à l'adresse du bien (jamais « À l'occupant » — le Dossier la nomme, le courrier doit la nommer aussi).
MENTION_PM_BIEN = "au nom du propriétaire, à l'adresse du bien"

# OUTILS-S2 Lot B — code machine du blocage (le front bloque l'AJOUT sur un terrain sans occupant
# joignable — nu / sans adresse / sans canal / inconnue — et renvoie au Courrier SPF ; l'opposition
# reste traitée au dépôt, motif à part). None = pli résolu, adressable.
CODE_PAR_MOTIF = {
    MOTIF_NU: "nu",
    MOTIF_SANS_ADRESSE: "sans_adresse",
    MOTIF_PM_SANS_CANAL: "sans_canal",
    MOTIF_PM_SIEGE_NON_RELEVE: "sans_canal",
    MOTIF_INCONNUE: "inconnue",
    MOTIF_PROPRIO_NON_IDENTIFIE: "proprio_non_identifie",
    MOTIF_PERSONNE_PUBLIQUE: "personne_publique",
}


# OUTILS-LOT-4 (pt 5) — le pli nomme la personne morale AVEC sa forme juridique (« SARL MOUTOUSSAMY
# EMILE », pas « MOUTOUSSAMY EMILE » qui se lit comme une personne physique). On ne préfixe QUE les
# formes COMMERCIALES, où « FORME DÉNOMINATION » est le nom légal usuel ; les entités publiques /
# institutionnelles (COMMUNE DE…, DÉPARTEMENT…, SOCIÉTÉ IMMOBILIÈRE…) se nomment déjà en entier dans la
# dénomination — on ne leur colle pas leur code (« COM », « DEPT », « SEM »). Garde anti-doublon si la
# dénomination porte déjà la forme (« SCI DESTINO »).
_FORMES_COMMERCIALES = {
    "SARL", "SA", "SAS", "SASU", "EURL", "SCI", "SNC", "SCA", "SCEA", "EARL", "GFA",
    "SC", "SCM", "SICA", "GIE", "SLRL", "SELARL", "SELAS", "SCP", "SCOP",
}


def _nom_affiche(forme: str | None, denomination: str | None) -> str:
    """Nom du destinataire PM, préfixé de sa forme juridique quand elle est commerciale et absente."""
    nom = (denomination or "").strip()
    f = (forme or "").strip().upper()
    if not nom or f not in _FORMES_COMMERCIALES:
        return nom
    if nom.upper() == f or nom.upper().startswith(f + " "):
        return nom          # déjà préfixée (« SCI DESTINO ») → pas de doublon
    return f"{f} {nom}"


def _est_personne_physique(payload) -> bool:
    """Catégorie juridique INSEE 1000 = entrepreneur individuel (personne physique).

    Traité comme un particulier (jamais nominatif). Lu dans `nature_juridique` du payload SIRENE."""
    if not isinstance(payload, dict):
        return False
    return str(payload.get("nature_juridique") or "").strip() == "1000"


def _siege_adresse(payload) -> str | None:
    """Adresse du siège social depuis le payload SIRENE (owner_enrichment). None si absente.

    Le champ `adresse` SIRENE est DÉJÀ dénormalisé (voie + CP + commune sur une ligne) — on le sert
    tel quel ; on ne reconstruit à partir des parts (CP/commune) que s'il est absent."""
    if not isinstance(payload, dict):
        return None
    s = payload.get("siege") or {}
    adr = (s.get("adresse") or "").strip()
    if adr:
        return adr
    parts = [str(s.get(k) or "").strip() for k in ("libelle_voie", "code_postal", "libelle_commune")]
    ligne = " ".join(p for p in parts if p)
    return ligne or None


def resoudre_destinataire(db, idu: str) -> dict:
    """Résout {destinataire, adresse_envoi, bien, type, mention, bloque, motif} pour une parcelle.

    `type` ∈ {'occupant', 'siege', None}. `bloque=True` ⇒ `motif` renseigné (jamais None) et
    `adresse_envoi` peut rester None. `bien` = {reference cadastrale, adresse BAN, commune}."""
    disparue = cadastre_disparue.info_disparue(db, idu)
    if disparue:
        return {"idu": idu, "bien": {"reference": idu, "adresse": None, "commune": disparue["commune"]},
                "type": None, "destinataire": None, "adresse_envoi": None, "mention": None,
                "bloque": True, "code": "disparue", "motif": cadastre_disparue.phrase_disparue(disparue)}
    row = db.execute(text("""
        SELECT p.idu, p.section, p.numero, p.commune, p.surface_m2,
               (fb.idu IS NOT NULL) AS batie
        FROM parcels p
        LEFT JOIN parcel_filtre_bati fb ON fb.idu = p.idu
        WHERE p.idu = :i"""), {"i": idu}).mappings().first()
    # CORRECTION-1 — le destinataire nominatif est le PROPRIÉTAIRE (point unique `proprietaire_servi`,
    # famille P/X/U/N/B/V). Un gérant, un syndic, un emphytéote ou un preneur n'est JAMAIS destinataire
    # d'un pli « Votre parcelle » : la parcelle se traite alors comme sans propriétaire PM connu.
    from .proprietaire_servi import STATUT_INCONNU, STATUT_NON_PROPRIETAIRE, proprietaire_parcelle
    _ps = proprietaire_parcelle(db, idu) if row else None
    _pm = None
    if _ps is not None:
        _pm = _ps["proprietaire_pm"] or (_ps["titulaire_principal"] if _ps["statut"] == STATUT_INCONNU else None)
    titulaire_non_proprio = bool(_ps and _ps["statut"] == STATUT_NON_PROPRIETAIRE)
    ban = courrier.adresse_ban_parcelle(db, idu)
    if not row:
        return _bloque({"idu": idu, "bien": {"reference": idu, "adresse": ban, "commune": None},
                        "type": None, "destinataire": None, "adresse_envoi": None,
                        "mention": None}, MOTIF_INCONNUE)
    # CHASSE-APP-FIX-2 (point 4 R) — référence dérivée de l'IDU (section + numéro 4 chiffres),
    # comme la fiche (« EY 0109 »), plus de section+numero bruts (« EY 109 », zéros de tête perdus).
    ref = (f"{idu[8:10]} {idu[10:14]}" if len(idu) >= 14
           else " ".join(x for x in (row["section"], row["numero"]) if x) or idu)
    bien = {"reference": ref, "adresse": ban, "commune": row["commune"]}
    base = {"idu": idu, "bien": bien, "type": None, "destinataire": None,
            "adresse_envoi": None, "mention": None, "bloque": True, "motif": None, "code": None}

    row = {**dict(row), "denomination": (_pm or {}).get("denomination"), "siren": (_pm or {}).get("siren"),
           "forme_juridique": (_pm or {}).get("forme_juridique")}
    est_pm = bool(row["denomination"])
    payload = None
    if est_pm and row["siren"]:
        payload = db.execute(text(
            "SELECT payload FROM owner_enrichment WHERE siren = :s ORDER BY fetched_at DESC LIMIT 1"),
            {"s": row["siren"]}).scalar()
    # OUTILS-P1-1 LOT3d (pt 2) — un ENTREPRENEUR INDIVIDUEL / personne physique (catégorie juridique
    # INSEE 1000) n'est PAS une personne morale : pli NON nominatif (« À l'occupant »), jamais son nom
    # ni son adresse déclarée — même inscrit au fichier des personnes morales du DGFiP. 0 cas mesuré
    # aujourd'hui (aucun propriétaire en 1000), garde défensive si un EI y apparaissait.
    if est_pm and _est_personne_physique(payload):
        est_pm = False
    if est_pm:
        # OUTILS-LOT-4 (pt 5) — nom AVEC forme juridique (« SARL MOUTOUSSAMY EMILE ») à l'écran ET sur le pli.
        nom_pm = _nom_affiche(row["forme_juridique"], row["denomination"])
        # Décision C5-D2 — personne publique : bloquée, motif « personne publique » (avant tout siège).
        from .proprietaire_type import classify_dgfip
        if classify_dgfip((_pm or {}).get("groupe"), row["forme_juridique"], row["denomination"])["public"]:
            return _bloque(base, MOTIF_PERSONNE_PUBLIQUE)
        # CORRECTION-5 — l'ÉTAT de la société (point unique `societe_etat`) AVANT d'adresser au siège.
        from .societe_etat import _jj, etat_depuis_payload
        _et = etat_depuis_payload(payload)
        if _et["etat"] == "cessee":
            d = _jj(_et["date_fermeture"])
            return {**base, "bloque": True, "code": "societe_radiee", "societe_etat": _et,
                    "motif": MOTIF_SOCIETE_RADIEE.format(date=f" le {d}" if d else "")}
        if _et["siege_ferme"]:
            d = _jj(_et["siege_date_fermeture"])
            return {**base, "bloque": True, "code": "siege_ferme", "societe_etat": _et,
                    "motif": MOTIF_SIEGE_FERME.format(date=f" le {d}" if d else "")}
        siege = _siege_adresse(payload) if payload else None
        if siege:
            res = {**base, "type": "siege", "destinataire": f"{nom_pm} — {MENTION_SIEGE}",
                   "adresse_envoi": siege, "mention": MENTION_SIEGE, "bloque": False}
        elif ban:
            # E-03 — PM connue sans siège enrichi : adressée à SON NOM, à l'adresse du bien (BAN),
            # jamais « À l'occupant » (la dénomination est connue et nommée par le Dossier).
            res = {**base, "type": "siege", "destinataire": nom_pm,
                   "adresse_envoi": ban, "mention": MENTION_PM_BIEN, "bloque": False}
        else:
            return _bloque(base, MOTIF_PM_SANS_CANAL if payload else MOTIF_PM_SIEGE_NON_RELEVE)
    else:
        if not row["batie"]:
            # CORRECTION-1 — titulaire DGFiP non propriétaire (gérant, emphytéote…) sur un terrain nu :
            # le motif le DIT (propriétaire à identifier par le Service de la publicité foncière).
            return _bloque(base, MOTIF_PROPRIO_NON_IDENTIFIE if titulaire_non_proprio else MOTIF_NU)
        if not ban:
            return _bloque(base, MOTIF_SANS_ADRESSE)
        res = {**base, "type": "occupant", "destinataire": "À l'occupant",
               "adresse_envoi": ban, "mention": MENTION_OCCUPANT, "bloque": False}

    # dernière garde : opposition (Lot 1) — sur l'IDU ou sur l'adresse d'envoi résolue.
    motif_opp = courrier.opposition_motif(
        db, idu=idu, adresse_norm=courrier.normaliser_adresse(res["adresse_envoi"]))
    if motif_opp:
        return {**res, "bloque": True, "motif": motif_opp, "code": "opposition"}
    return res


def _bloque(base: dict, motif: str) -> dict:
    """Marque un blocage avec son motif ET son code machine (CODE_PAR_MOTIF) — OUTILS-S2 Lot B."""
    return {**base, "bloque": True, "motif": motif, "code": CODE_PAR_MOTIF.get(motif)}


def resoudre_plusieurs(db, idus: list[str]) -> list[dict]:
    return [resoudre_destinataire(db, idu) for idu in idus]
