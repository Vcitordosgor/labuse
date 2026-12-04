"""EXPORTS-REBRANCHEMENT-1 lot 1 — LE ROBINET FICHE : id du registre → valeur du payload
`/parcels/{idu}` (la MÊME fiche que l'écran). Remplace l'ancienne `collecte.py` : il n'existe
plus de collecte « parallèle » propre aux documents — la LISTE de ce qu'un document affiche
vient des déclarations (`declarations/fiche/`), et chaque valeur vient d'ICI, au même robinet
que l'écran. Un id sans extracteur n'est pas rendu (listé par le builder comme non câblé) ;
un extracteur qui rend None = donnée absente → le document dit la phrase d'absence DÉCLARÉE.

Règles : les extracteurs lisent la FICHE (payload), jamais la base — sauf `n_permis_proximite`
(même moteur `nearby_permits` que l'écran, compte live 500 m/24 mois). `None`/''/[]/{} = absent.
"""
from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Callable
from weakref import WeakKeyDictionary

from ..registre.valeur import Valeur, valeurs_pour

log = logging.getLogger("labuse.exports.robinet_fiche")

EXTRACTEURS: dict[str, Callable[[Any, str, dict], Any]] = {}

#: ORF-19 (FIX-ORFEVRE-1) — COMPTEUR des extracteurs qui PLANTENT : avant, un bug de code devenait
#: indistinguable d'une vraie absence dans le DOCUMENT CLIENT (phrase d'absence déclarée, zéro trace).
#: Le best-effort reste (jamais un 500 sur un PDF), mais chaque échec est LOGGÉ (warning, avec l'id et
#: la parcelle) et COMPTÉ ici — lisible par les sondes/tests ({id extracteur: nb d'échecs du process}).
ECHECS_EXTRACTEURS: Counter = Counter()


def extracteur(*ids: str):
    def deco(fn: Callable[[Any, str, dict], Any]):
        for cid in ids:
            EXTRACTEURS[cid] = fn
        return fn
    return deco


def collecte(db, idu: str, ids: list[str], *, fiche: dict | None = None) -> dict[str, Valeur]:
    """{id → Valeur} pour les ids demandés qui ont un extracteur et une valeur servie.
    Même contrat que l'ancienne collecte (Financier/Apporteur la consomment aussi)."""
    f = fiche or {}
    brut: dict[str, Any] = {}
    for cid in ids:
        fn = EXTRACTEURS.get(cid)
        if fn is None:
            continue
        try:
            val = fn(db, idu, f)
        except Exception as exc:  # noqa: BLE001 — un extracteur qui échoue OMET sa donnée, jamais un 500
            # ORF-19 — mais l'échec est VU : log + compteur (un extracteur planté n'est pas une absence).
            ECHECS_EXTRACTEURS[cid] += 1
            log.warning("extracteur %s en échec sur %s (%s: %s) — rendu « donnée absente » dans le "
                        "document", cid, idu, type(exc).__name__, exc)
            val = None
        if val is not None:
            brut[cid] = val
    return valeurs_pour(db, brut)


def _nz(v):
    """None / '' / [] / {} → None (donnée non servie) ; sinon la valeur."""
    return v if v not in (None, "", [], {}) else None


# ══ Identité ═══════════════════════════════════════════════════════════════════════════════

#: cadre du schéma 2D / de la vue 3D au §Potentiel du Dossier (theme.css .gabarit-plan), en points.
_CADRE_GABARIT_PT = (252.0, 130.4)


@extracteur("surface_parcelle_m2")
def _c_surface(db, idu, f):
    # CONTENANCE-1 (Lot B) : surface de TERRAIN (contenance si présente, sinon dessin). Repli sur
    # surface_m2 pour une base/payload sans la colonne contenance.
    s = f.get("surface_terrain_m2")
    if s is None:
        s = f.get("surface_m2")
    return round(float(s)) if s is not None else None


@extracteur("surface_source")
def _c_surface_source(db, idu, f):
    # CHASSE-DONNEES-FIX-1 (Lot 1) — « cadastre » (contenance de l'acte) ou « plan » (dessin, repli) :
    # la couverture du Dossier n'étiquette « contenance » QUE si c'est réellement la contenance.
    return _nz(f.get("surface_source"))


@extracteur("surface_incertaine")
def _c_surface_incertaine(db, idu, f):
    return bool(f.get("surface_incertaine"))


@extracteur("adresse_ban")
def _c_adresse(db, idu, f):
    return _nz(f.get("adresse"))


@extracteur("type_proprietaire")
def _c_proprietaire(db, idu, f):
    from ..proprietaire_type import libelle_proprietaire
    pm = f.get("proprietaire_moral")
    if not isinstance(pm, dict):
        return None
    # CORRECTION-1 — titulaire DGFiP non propriétaire (gérant, emphytéote…) : même phrase que l'écran.
    if pm.get("est_proprietaire") is False:
        return (f"Propriétaire non identifié ({pm['role_titulaire']})" if pm.get("role_titulaire")
                else "Propriétaire non identifié")
    denom, siren = pm.get("denomination"), pm.get("siren")
    # DOCS-COHERENCE-1 (A1) — libellé client UNIQUE du registre : « SUCCESSION … » → « Succession — … »,
    # « INDIVISAIRES … » / « CONSORTS … » → « Indivision — … » (ni l'une ni l'autre n'est une « Personne
    # morale ») ; un pseudo-SIREN (préfixe « U… », ≠ identité juridique) ne s'affiche jamais en SIREN réel.
    if not denom:
        return "Personne morale"
    return libelle_proprietaire(denom, siren)


@extracteur("proprietaire_timeline_liste")
def _c_prop_histo(db, idu, f):
    h = f.get("proprietaire_historique") or {}
    return _nz(h.get("millesimes"))


@extracteur("pente_deg")
def _c_pente(db, idu, f):
    return _nz((f.get("terrain") or {}).get("pente_moy_deg"))


@extracteur("exposition_versant")
def _c_exposition(db, idu, f):
    # DOC-ESTIMER-009 / NU-3-J — UNE SEULE exposition dans tout le produit : `exposition_parcelle`
    # (MNT RGE ALTI + gdaldem), la MÊME que la tuile « Exposition » de l'écran (endpoint
    # /parcels/{idu}/exposition) et que l'outil « Estimer » (`parcel_exposition`). On ne lit PLUS le
    # calcul d'azimut 4-points d'`enrichment` servi dans le payload (`terrain.exposition_versant`), qui
    # divergeait sur 3/5 cas. Repli sur le payload seulement si le calcul live échoue (jamais « — » faux).
    val = None
    try:
        from sqlalchemy import text as _text
        from ..faisabilite.exposition import exposition_parcelle
        pid = db.execute(_text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        res = exposition_parcelle(db, pid) if pid else None
        val = (res or {}).get("orientation")
    except Exception:  # noqa: BLE001 — un calcul paresseux ne fait jamais échouer un document
        val = None
    if not val:
        t = f.get("terrain") or {}
        val = t.get("exposition") or t.get("exposition_versant")
    return _nz(val)


@extracteur("prix_achat_historique_eur")
def _c_prix_achat(db, idu, f):
    # dernière mutation DVF SUR la parcelle (souvent absente : parcelle jamais mutée seule).
    m = (f.get("dvf_parcelle") or {}).get("derniere_mutation")
    if not (isinstance(m, dict) and m.get("valeur")):
        return None
    # EXPORTS-FIX-4 (Lot 4) — le prix au m² de cette vente, À CÔTÉ du prix du terrain nu du secteur (même
    # lecture unique que §8, `faits_parcelle.prix_terrain_nu_section`) : une vente mono-parcelle seulement
    # (une mutation multi-parcelles n'a pas de prix au m² de CETTE parcelle).
    out = dict(m)
    try:
        surf = f.get("surface_terrain_m2") or f.get("contenance_m2")
        if surf and not m.get("multi_parcelles"):
            out["prix_m2_parcelle"] = round(float(m["valeur"]) / float(surf))
            from ..faits_parcelle import prix_terrain_nu_section
            sec = prix_terrain_nu_section(db, idu) or {}
            if sec.get("prix_m2") is not None:
                out["prix_m2_secteur"] = round(float(sec["prix_m2"]))
                out["n_secteur"] = sec.get("n")
    except Exception:  # noqa: BLE001 — complément, jamais bloquant
        getattr(db, "rollback", lambda: None)()
    return out


@extracteur("coproprietes_liste")
def _c_copro(db, idu, f):
    # CHIRURGICAL-FIX-1 (LOT H pt5) — le Dossier n'affirme « Bâti en copropriété » que pour une copro
    # SUR la parcelle (rattachement cadastre/géocode). Les copros « proche_20m » sont des voisines
    # (BW2635 au 2 rue d'Allemagne listait les 4 et 6) : elles vivent dans la fiche « à proximité »,
    # pas dans l'identité du bien.
    sur_parcelle = [c for c in (f.get("coproprietes") or []) if c.get("rattachement") != "proche_20m"]
    return _nz(sur_parcelle)


@extracteur("filiation_parcelle")
def _c_filiation(db, idu, f):
    return _nz(f.get("filiation"))


@extracteur("historique_permis_liste")
def _c_permis_parcelle(db, idu, f):
    # DONNEES-5 — MÊME SOURCE que l'écran : la fiche React (HistoriqueSiteBlock) et le producteur
    # déclaré (app.py:_historique_site) lisent f.historique_site.permis (permis rattachés à l'IDU,
    # sitadel_permits.idu_codes ? idu). Le Dossier lisait f.depots.parcelle (autre chemin) → listes
    # divergentes. Aligné pour que le Dossier montre EXACTEMENT les permis de l'écran.
    h = f.get("historique_site") or {}
    return _nz(h.get("permis") if isinstance(h, dict) else None)


# ══ Urbanisme ══════════════════════════════════════════════════════════════════════════════

def _famille_zone(code: str) -> str | None:
    """U1a → U · AUx → AU · Nh → N · A → A."""
    from ..faisabilite.zone_norm import famille_normalisee
    c = famille_normalisee(code)
    if c.startswith("AU"):
        return "AU"
    if c[:1] in ("U", "A", "N"):
        return c[:1]
    return None


@extracteur("zone_plu_famille")
def _c_zone_fam(db, idu, f):
    zones = (f.get("reglement_plu") or {}).get("zones") or []
    return _famille_zone(zones[0].get("zone")) if zones else None


@extracteur("reglement_plu_bloc")
def _c_reglement(db, idu, f):
    zones = (f.get("reglement_plu") or {}).get("zones") or []
    if not zones:
        return None
    z = dict(zones[0])   # y porter le drapeau Q12 (prescriptions non vérifiables sur la commune)
    z["_prescriptions_verifiables"] = f.get("prescriptions_verifiables", True)
    z["_prescriptions_motif"] = f.get("prescriptions_non_verifiables_motif")
    return z


def _prescription_sans_lecture(f) -> str | None:
    """FICHE-20-FIX-1 A3 — quand l'ER/EBC ne PEUT PAS être lu, on le dit, jamais « hors ER » :
    commune sans PLU (RNU) → sans objet ; prescriptions non publiées → non vérifiable."""
    if ((f.get("plu_fraicheur") or {}).get("statut") == "rnu"):
        return "Sans objet — commune sans PLU (règlement national d'urbanisme)."
    if f.get("prescriptions_verifiables") is False:
        return ("Non vérifiable — les prescriptions du PLU ne sont pas publiées pour cette commune "
                "(à vérifier en mairie).")
    return None


@extracteur("er_emplacement_reserve")
def _c_er(db, idu, f):
    return _nz((f.get("dispositifs") or {}).get("er")) or _prescription_sans_lecture(f)


@extracteur("ebc_classe")
def _c_ebc(db, idu, f):
    return _nz((f.get("dispositifs") or {}).get("ebc")) or _prescription_sans_lecture(f)


@extracteur("dpu_perimetre")
def _c_dpu(db, idu, f):
    d = (f.get("dispositifs") or {}).get("dpu")
    if isinstance(d, dict) and d.get("etat") == "servi":
        return d
    # EXPORTS-FIX-3 LOT 3 (#1) — « Hors périmètre publié » (texte d'absence) AFFIRME que le périmètre
    # DPU a été contrôlé et que la parcelle est dehors. C'est FAUX quand la commune n'a AUCUN périmètre
    # DPU ingéré : on sert alors un fait « non vérifié » (jamais « rien à signaler »). Présence testée
    # PAR COMMUNE (spatial_layers.commune = nom de commune), comme la garde cascade `kind_present_commune`.
    # COUVERTURE-24 lot 1 — la couverture est lue au REGISTRE (porté par la fiche) : un périmètre
    # RENFORCÉ seul ne prouve pas le périmètre simple (Le Tampon, Sainte-Marie).
    from .. import couverture as _cv
    if _cv.non_couvertes_fiche(f, "dpu") and not (f.get("couverture") or {}).get("rnu"):
        return {"etat": "non_ingere", "commune": f.get("commune")}
    return None


@extracteur("peb_zone")
def _c_peb(db, idu, f):
    d = (f.get("dispositifs") or {}).get("peb")
    if not isinstance(d, dict):
        return None
    return d if d.get("zone") and d.get("zone") != "hors" else None


@extracteur("dispositifs_parcelle")
def _c_dispositifs_sup(db, idu, f):
    # ER/EBC/DPU/PEB ont chacun leur ligne déclarée : cette ligne sert le RESTE du droit des
    # sols — les servitudes d'utilité publique (SUP) par catégorie.
    return _nz((f.get("dispositifs") or {}).get("sup"))


@extracteur("statut_plu")
def _c_plu_fraicheur(db, idu, f):
    v = f.get("plu_fraicheur")
    if not isinstance(v, dict):
        return _nz(v)
    # EXPORTS-FIX-1 C1 — « approuvé le 2025-12-17 » est en fait la date de PUBLICATION au Géoportail
    # de l'urbanisme ; la VRAIE date d'approbation du PLU (et sa dernière évolution) vient de Sudocuh
    # (approbation_opp / prescription_proc). Lecture seule, best-effort.
    # EXPORTS-FIX-1-BIS point 5 — la « dernière évolution » ne peut être qu'une date d'APPROBATION,
    # jamais une prescription (date de lancement d'une modification). Sudocuh (cette table) ne porte
    # que l'approbation du DU opposable (`approbation_opp`) et une prescription en cours
    # (`prescription_proc`) : il n'y a PAS de date d'approbation d'évolution distincte → on ne sert
    # aucune « évolution » (la ligne ne s'imprimera pas). `executoire_du_vigueur` sert si un jour il
    # porte l'exécutoire d'une modification approuvée.
    # FICHE-20-FIX-1 A2 — lecture UNIQUE (labuse.plu_dates), la même que la fiche écran.
    from .. import plu_dates
    _appro = plu_dates.approbation_plu(db, (idu or "")[:5])
    _exe = plu_dates.executoire_plu(db, (idu or "")[:5])
    v = {**v,
         "approbation_sudocuh": (_appro.isoformat() if _appro else None),
         # une évolution n'est servie que si son EXÉCUTOIRE diffère de l'approbation initiale.
         "evolution_sudocuh": (_exe.isoformat() if (_exe and _exe != _appro) else None)}
    return _nz(v)


# SOURCES-FIX-1 (A1/A2/A3) — les trois contraintes servies à la parcelle entrent au Dossier PDF
# (miroir), section Risques (EnR exclue, mesures compensatoires) et Urbanisme (SCOT).
@extracteur("enr_exclue_parcelle")
def _c_enr_exclue(db, idu, f):
    d = f.get("enr_exclue_toiture")
    if not isinstance(d, dict) or not d.get("disponible"):
        return None
    out = []
    for z in d.get("zones") or []:
        lib = z.get("libelle") or "Zone exclue"
        out.append(f"{lib} ({z['gestionnaire']})" if z.get("gestionnaire") else lib)
    return " · ".join(out) or None


@extracteur("mesures_compensatoires_parcelle")
def _c_mesures_comp(db, idu, f):
    d = f.get("mesures_compensatoires")
    if not isinstance(d, dict) or not d.get("disponible"):
        return None
    out = []
    for m in d.get("mesures") or []:
        bits = [m.get("type_mesure") or "Mesure compensatoire"]
        if m.get("projet"):
            bits.append(m["projet"])
        if m.get("date_decision"):
            bits.append(m["date_decision"])
        out.append(" — ".join(bits))
    return " · ".join(out) or None


@extracteur("scot_parcelle")
def _c_scot(db, idu, f):
    d = f.get("scot")
    if not isinstance(d, dict) or not d.get("disponible"):
        return None
    bits = [d.get("nom") or "SCOT"]
    statut = (d.get("statut") or "").strip().lower()
    date = d.get("date_approbation")
    # DOC-DOSSIER-045 — « approuvé le {date} » SEULEMENT si le statut l'est. Un SCOT « en projet »
    # porte une date prévisionnelle, pas une approbation : l'afficher « approuvé » est une fausse
    # opposabilité. On lit `statut` (approuvé / en projet) au lieu de le supposer depuis la date.
    if statut.startswith("approuv"):
        bits.append(f"approuvé le {date}" if date else "approuvé")
    elif statut:
        bits.append(f"{statut} (échéance prévue {date})" if date else statut)
    return " — ".join(bits)


@extracteur("sar_divergence")
def _c_sar(db, idu, f):
    ligne = next((l for l in (f.get("lines") or [])
                  if isinstance(l, dict) and l.get("layer") == "sar"
                  and l.get("result") not in (None, "PASS")), None)
    return ligne.get("detail") if ligne else None


@extracteur("mixite_clause")
def _c_mixite(db, idu, f):
    v = _nz(f.get("mixite_clause"))
    if v:
        return v
    # CHASSE-DOCS-FIX-1 (E-01) — zone à clause VALIDE (seuil/quota servis) mais sans programme saisi
    # (cas de la fiche) : le déclenchement dépend du programme. On le DIT, au lieu de laisser la phrase
    # d'absence affirmer « seuils de la zone non renseignés » alors qu'ils le sont (contradiction).
    if _mixite_valide(f):
        return "déclenchement selon le programme (aucun programme saisi)"
    return None


def _mixite_valide(f):
    """Clause de mixité de la zone dominante, UNIQUEMENT si validée (même source que l'écran :
    `reglement_plu.mixite`, posée par `_reglement_plu_block`). None sinon."""
    mx = (f.get("reglement_plu") or {}).get("mixite")
    return mx if isinstance(mx, dict) and mx.get("statut") == "valide" else None


@extracteur("mixite_seuil_m2")
def _c_mixite_seuil(db, idu, f):
    # PLU-CALIBRAGE-9 — seuil de SDP (m²) déclenchant la clause, LU du règlement calibré de la zone.
    # None si la zone n'a pas de clause validée OU si son seuil est exprimé en logements (Saint-Denis).
    mx = _mixite_valide(f)
    return _nz(mx.get("seuil_m2")) if mx else None


@extracteur("mixite_quota_pct")
def _c_mixite_quota(db, idu, f):
    # PLU-CALIBRAGE-9 — quota de logements aidés imposé au-delà du seuil, LU du règlement calibré.
    mx = _mixite_valide(f)
    return _nz(mx.get("quota_pct")) if mx else None


@extracteur("rtaa_exigences")
def _c_rtaa(db, idu, f):
    return _nz(f.get("rtaa_exigences"))


# ══ Bâti / Terrain ═════════════════════════════════════════════════════════════════════════

@extracteur("emprise_batie_m2")
def _c_emprise(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("emprise_batie_m2"))


@extracteur("hauteur_bati_m")
def _c_hauteur(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("hauteur_bati_m"))


@extracteur("n_batiments")
def _c_nbat(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("nb_batiments"))


@extracteur("surface_libre_sol_m2")
def _c_libre(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("surface_libre_m2"))


@extracteur("cosia_detecte_m2")
def _c_cosia(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("cosia_detecte_m2"))


@extracteur("part_artificialisee_pct")
def _c_artif(db, idu, f):
    # DONNEES-3 — clés RÉELLES du bloc le_bien.ocsge (bati.py) : `part_artif_pct` (et non
    # `artif_pct`, qui renvoyait toujours None → la ligne OCS GE tombait « hors couverture » au
    # Dossier alors que la fiche React, elle, lit la bonne clé et l'affiche).
    o = (f.get("le_bien") or {}).get("ocsge") or {}
    if not (isinstance(o, dict) and o.get("part_artif_pct") is not None):
        return None
    return {"pct": o["part_artif_pct"], "millesime": o.get("millesime")}   # FICHE-20-FIX-1 C13


@extracteur("usage_sol_dominant")
def _c_usage_sol(db, idu, f):
    # DONNEES-3 — clé RÉELLE `us_dominant` (et non `usage_libelle`/`usage`, absentes du payload).
    o = (f.get("le_bien") or {}).get("ocsge") or {}
    return _nz(o.get("us_dominant") if isinstance(o, dict) else None)


# DONNEES-2 — les 3 parts CoSIA de couverture du sol (§2 Terrain, miroir Dossier), lues du bloc
# le_bien.cosia_couverture bâti par bati.py:_cosia_couverture.
def _cosia_cov(f):
    cc = (f.get("le_bien") or {}).get("cosia_couverture") or {}
    return cc if isinstance(cc, dict) else {}


@extracteur("part_impermeabilisee_cosia_pct")
def _c_cosia_imper(db, idu, f):
    c = _cosia_cov(f)
    if c.get("part_impermeabilisee_pct") is None:
        return None
    return {"pct": c["part_impermeabilisee_pct"], "millesime": c.get("millesime")}   # FICHE-20-FIX-1 C13


@extracteur("part_vegetalisee_cosia_pct")
def _c_cosia_veg(db, idu, f):
    return _nz(_cosia_cov(f).get("part_vegetalisee_boisee_pct"))


@extracteur("part_sol_nu_cosia_pct")
def _c_cosia_sol_nu(db, idu, f):
    return _nz(_cosia_cov(f).get("part_sol_nu_pct"))


@extracteur("pente_toit_deg")
def _c_pente_toit(db, idu, f):
    # DONNEES-4 — clé RÉELLE `pente_mediane_deg` (et non `pente_deg`, absente du payload toit) : la
    # fiche React lit le_bien.toit.pente_mediane_deg (extracteur muet trouvé par l'oracle indépendant).
    t = (f.get("le_bien") or {}).get("toit") or {}
    return _nz(t.get("pente_mediane_deg") if isinstance(t, dict) else None)


@extracteur("nature_toit")
def _c_nature_toit(db, idu, f):
    # DONNEES-4 — clé RÉELLE `libelle` (et non `forme_libelle`/`forme`, absentes du payload toit) : la
    # fiche React lit le_bien.toit.libelle (extracteur muet trouvé par l'oracle indépendant).
    t = (f.get("le_bien") or {}).get("toit") or {}
    return _nz((t.get("libelle") or t.get("libelle_court")) if isinstance(t, dict) else None)


@extracteur("dpe_connu")
def _c_dpe(db, idu, f):
    return _nz(f.get("dpe_connu"))


@extracteur("rnb_batiments_liste")
def _c_rnb(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("rnb"))


@extracteur("ban_plus_adresses_bati")
def _c_ban_plus(db, idu, f):
    v = (f.get("le_bien") or {}).get("adresses_bati")
    if isinstance(v, dict):
        return _nz(v.get("liens"))
    if isinstance(v, list):
        return len(v) or None
    return _nz(v)


@extracteur("piscine_m2")
def _c_piscine(db, idu, f):
    lb = f.get("le_bien") or {}
    return _nz(lb.get("piscine_m2") or (f.get("piscine") or {}).get("surface_m2")
               if isinstance(f.get("piscine"), dict) or lb.get("piscine_m2") else None)


# ══ Potentiel ══════════════════════════════════════════════════════════════════════════════

@extracteur("potentiel_verdict")
def _c_potentiel(db, idu, f):
    pt = f.get("potentiel_transformation")
    # CAPACITE-1 (LOT C) — « surface à retenir » (RÈGLE UNIQUE) injectée DANS le verdict du potentiel,
    # sans nouvelle donnée de registre : estimation rapide (table rase LIVE) vs scénario d'implantation
    # PERSISTÉ (Étude). Le §3 du Dossier et l'Étude lisent la même règle → un seul chiffre par parcelle.
    if isinstance(pt, dict) and not pt.get("cause"):
        from ..faisabilite.surface_retenue import estimation_rapide_m2, surface_a_retenir
        from .etude_faisabilite import scenario_etude_persiste
        est = estimation_rapide_m2(db, idu)
        scn = scenario_etude_persiste(db, idu)
        # CHIRURGICAL-FIX-1 (LOT E) — parcelle BÂTIE (l'estimation/esquisse = terrain libéré/démolition,
        # à distinguer de la SDP « bâti conservé ») et COPROPRIÉTÉ (démolition peu réaliste), lus sur la
        # fiche servie (aucune nouvelle donnée de registre).
        lb = f.get("le_bien") or {}
        bati = bool((lb.get("nb_batiments") or 0) or (lb.get("emprise_batie_m2") or 0))
        # CHIRURGICAL-FIX-1 (LOT I 3a) — « démolition peu réaliste en copropriété » ne vaut que si la
        # parcelle EST en copropriété : on ne compte QUE les copros SUR la parcelle (rattachement
        # cadastre/géocode), pas les voisines « proche_20m ». BW2635 (au 2 rue d'Allemagne) n'a que les
        # copros des 4 et 6 en voisinage → plus de « peu réaliste en copropriété ». `score_v2.copro`
        # n'est pas fiable (il était vrai sur ces voisines), on ne s'y fie plus.
        copro = any(c.get("rattachement") != "proche_20m" for c in (f.get("coproprietes") or []))
        if est not in (None, "") or scn is not None:
            pt = {**pt, "surface_a_retenir": surface_a_retenir(est, scn, bati=bati, copropriete=copro)}
    if isinstance(pt, dict) and not pt.get("cause"):
        # EXPORTS-FIX-5 LOT 2 — RÉSERVE D'OUVERTURE AU : le Dossier lit le MÊME verdict de capacité que le
        # Bilan et le Comparatif (`garde_fou_bilan`, source unique) — même texte, même plancher. Plus de
        # « terrain nu constructible — 7 394 m² » quand le Bilan dit « capacité à vérifier, ouverture
        # conditionnée à une opération d'aménagement d'ensemble » (banc EXPORTS-BANC-30, AS1394/IB0059/AL1751).
        try:
            from ..bilan.reperes import garde_fou_bilan
            with db.begin_nested():
                _g = garde_fou_bilan(db, idu)
            if _g.get("reserves_au"):
                pt = {**pt, "capacite": {"a_verifier": True, "lecture": _g["lecture_capacite"],
                                         "seule": not _g["pas_constructible_seule"]}}
        except Exception:  # noqa: BLE001 — garde indisponible : le verdict reste celui du moteur
            pass
    _pab = f.get("potentiel_a_batir") or {}
    if (isinstance(pt, dict) and not pt.get("cause") and _pab.get("fermeture_au")
            and _pab.get("constructible") is False and str(_pab.get("libelle") or "").startswith("Capacité non calculée")):
        # EXPORTS-FIX-5 (preuve, banc de 30 nouvelles) — ZONE À URBANISER FERMÉE (AUst…) : la fiche
        # (`potentiel_batir`), le Comparatif, le Bilan et le pré-dossier disent « capacité non calculée — zone à
        # urbaniser fermée » (décision FIX-9). Le Dossier lisait le potentiel « différé » (≈ 1 883 m² après
        # ouverture, La Possession AN0446) : il lit désormais LE même verdict, sans plancher.
        pt = {**pt, "capacite": {"a_verifier": True, "lecture": _pab["libelle"], "seule": True, "ferme": True}}
    if isinstance(pt, dict):
        # EXPORTS-FIX-4 (F4/B2/E9) — parcelle NON BÂTIE (lecture unique `etat_bati`) : aucun chiffre ni
        # libellé « bâti conservé » ; le seul plancher mis en avant est la surface à retenir.
        from ..faits_parcelle import etat_bati
        pt = {**pt, "parcelle_nue": etat_bati(f) == "nu"}
        # EXPORTS-FIX-4 (E5) — une BANDE ÉTROITE de type voirie/délaissé (ligne de cascade
        # `emprise_lineaire`) est l'information principale : on la porte jusqu'au verdict du Dossier.
        _bl = next((l for l in (f.get("lines") or []) if isinstance(l, dict)
                    and l.get("layer") == "emprise_lineaire" and l.get("result") in ("HARD_EXCLUDE", "SOFT_FLAG")), None)
        if _bl:
            pt = {**pt, "bande_etroite": _bl.get("detail") or ""}
    return _nz(pt)


@extracteur("sdp_residuelle_m2")
def _c_sdp(db, idu, f):
    p = f.get("potentiel_transformation") or {}
    v = p.get("sdp_residuelle_m2")
    return round(float(v)) if v is not None else None


@extracteur("potentiel_a_batir")
def _c_potentiel_a_batir(db, idu, f):
    """CLASSEMENT-USAGE-1 — le « potentiel à bâtir » (SDP restante / zone ouverte-fermée /
    constructibilité / rien à bâtir), lu par le Copilote depuis le bloc SERVI (règle unique
    `potentiel_batir`) : il dit « rien à bâtir » / « zone fermée » sans jamais inventer de SDP."""
    return _nz(f.get("potentiel_a_batir"))


#: mémo par session de la fourchette de capacité (une faisabilité par parcelle / document).
_CAP_MEMO: "WeakKeyDictionary" = WeakKeyDictionary()


def _fourchette_logements(db, idu: str) -> tuple[int, int] | None:
    """A-05-1 → LOGEMENTS-SOURCE-UNIQUE — SEUL lecteur sanctionné des champs logements de
    l'ancien calcul de capacité (`fourchette.logements_au_sol`), et UNIQUEMENT comme PRÉSENCE :
    aucun document n'imprime plus ces nombres (le Dossier imprime le renvoi « voir l'Étude de
    faisabilité », cf. miroir ; la fiche React fait pareil). On rejoue le MÊME moteur que l'écran
    (parcel_faisabilite). None si la fiche ne considère aucune capacité (non constructible ou
    capacité nulle — même garde que constructibilite.tsx). Mémoïsé par session."""
    if db is None or not idu:
        return None
    per = _CAP_MEMO.get(db)
    if per is None:
        per = {}
        _CAP_MEMO[db] = per
    if idu in per:
        return per[idu]
    out: tuple[int, int] | None = None
    try:
        from sqlalchemy import text as _text
        from ..faisabilite.db import parcel_faisabilite
        pid = db.execute(_text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        if pid is not None:
            fz = parcel_faisabilite(db, pid)
            if fz is not None:
                _ctx, fa = fz
                fr = fa.fourchette or {}
                au_sol = fr.get("logements_au_sol")
                # Même garde que la fiche React : constructible + borne haute > 0.
                if fa.constructible and isinstance(au_sol, (list, tuple)) and len(au_sol) == 2:
                    lo = int(au_sol[0] or 0)
                    hi = int(au_sol[1] or 0)
                    if hi > 0:
                        out = (lo, hi)
    except Exception:  # noqa: BLE001 — une capacité non résolue OMET la donnée (jamais un 500)
        out = None
    per[idu] = out
    return out


@extracteur("capacite_logements")
def _c_capacite(db, idu, f):
    # A-05-1 → IMPLANTATION-3 → LOGEMENTS-SOURCE-UNIQUE — la donnée ne porte PLUS de nombre :
    # le Dossier imprime le RENVOI « voir l'Étude de faisabilité » (miroir) quand une capacité
    # existe, « non chiffrée » sinon. On ne sert plus {min, max} (aucun lecteur ne doit pouvoir
    # réimprimer la fourchette de l'ancien calcul) — seule la PRÉSENCE est extraite.
    from ..capacite_max import RENVOI_ETUDE
    fl = _fourchette_logements(db, idu)
    if fl is None:
        return None
    return {"renvoi": RENVOI_ETUDE, "texte": RENVOI_ETUDE}


@extracteur("surface_plancher_m2")
def _c_plancher(db, idu, f):
    # DOCS-COHERENCE-1 (A9) — la SDP maximale réglementaire (terrain libéré) vit sous `calcul.sdp_max_m2`
    # (même valeur que le Comparatif et le pré-dossier) ; le haut de `potentiel_transformation` ne la
    # portait pas → le §10 du Dossier l'omettait. On lit la clé réellement servie, en repli.
    p = f.get("potentiel_transformation") or {}
    v = p.get("surface_plancher_m2")
    if v is None:
        v = (p.get("calcul") or {}).get("sdp_max_m2")
    return _nz(v)


@extracteur("surface_vendable_m2")
def _c_vendable(db, idu, f):
    p = f.get("potentiel_transformation") or {}
    return _nz(p.get("surface_vendable_m2"))


@extracteur("marge_surelevation_m")
def _c_marge_surel(db, idu, f):
    # RECETTE-7 (E1)/RECETTE-10 (T1) — la marge n'est servie que quand la base la rend comparable
    # (faîtage BD TOPO, ou LiDAR HD mesuré : la contrainte la plus serrée est déjà appariée).
    p = f.get("potentiel_transformation") or {}
    base = str(p.get("hauteur_base") or "")
    if base.startswith("faîtage") or "mesuré (LiDAR HD)" in base:
        return p.get("hauteur_marge_m")
    return None


# ══ Risques ════════════════════════════════════════════════════════════════════════════════

@extracteur("aleas_parcelle_liste")
def _c_aleas(db, idu, f):
    bloc = f.get("aleas") or {}
    liste = bloc.get("liste")
    # CHIRURGICAL-FIX-1 (LOT J pt3f) — on porte les plans de prévention de la commune qui NE COUVRENT PAS
    # la parcelle sur le premier aléa PPR, pour que le Dossier les cite à part (« existe dans la commune,
    # ne couvre pas la parcelle ») sans les confondre avec le plan qui couvre réellement.
    autres = bloc.get("ppr_commune_autres")
    if liste and autres:
        marque = False
        out = []
        for x in liste:
            if not marque and str(x.get("nature") or "").startswith("PPR"):
                out.append({**x, "ppr_commune_autres": autres})
                marque = True
            else:
                out.append(x)
        liste = out
    return _nz(liste)


@extracteur("contraintes_parcelle_liste")
def _c_contraintes_parcelle(db, idu, f):
    # CHIRURGICAL-FIX-1 (LOT H pt2) — LA MÊME liste d'alertes que la fiche §Risques-et-environnement et
    # le Comparatif : TOUTES les lignes SOFT_FLAG / HARD_EXCLUDE (aléas, zone humide, inondation TRI,
    # bruit, SUP…), hors bassin versant (contexte, pas une alerte). L'Apporteur, pièce qui circule
    # seule, lit ce champ pour ne masquer aucune alerte (zone humide AD0887, inondation extrême BW2635).
    # Hors ALERTE : contexte de marché (VEFA), motifs de SCORING (déclassement, bâti, SDP résiduelle)
    # et bassin versant (hydrographie) — ce ne sont pas des « contraintes qui gênent le projet ».
    _hors_alerte = {"bassin_versant", "vefa_neuf", "declassement", "bati", "residuel_socle"}
    from ..faits_parcelle import texte_ligne_cascade  # EXPORTS-FIX-5 LOT 3 — une pente par parcelle
    out = [{"libelle": (texte_ligne_cascade(l, f) if l.get("layer") == "pente"
                        else l.get("libelle") or l.get("detail") or ""), "nature": l.get("layer")}
           for l in (f.get("lines") or [])
           if isinstance(l, dict) and l.get("result") in ("HARD_EXCLUDE", "SOFT_FLAG")
           and l.get("layer") not in _hors_alerte]
    return _nz(out)


@extracteur("n_vigilances")
def _c_vigilances(db, idu, f):
    # PPR-UNIQUE-1 (A-011) — compteur de risques UNIQUE, défini EXACTEMENT comme la tuile d'en-tête
    # et le badge §5 côté React (RisquesSection) : lignes de l'onglet 'risques' en vigilance
    # (SOFT/HARD), BASSIN VERSANT exclu (contexte hydrographique, pas une vigilance). La tuile
    # « Risques » de la garde du Dossier lit CE chiffre → tuile == section == PDF, un seul compteur.
    # EXPORTS-FIX-4 (F3) — la ligne du Dossier dit LE compte de la fiche : catégories de Pièges et
    # risques (pastille « N contraintes relevées »), plus un compte de lignes de cascade.
    from ..faits_parcelle import n_categories_contraintes
    n = n_categories_contraintes(db, idu)
    if n is None:
        n = sum(1 for l in (f.get("lines") or [])
                if isinstance(l, dict) and l.get("onglet") == "risques"
                and l.get("layer") != "bassin_versant"
                and l.get("result") in ("SOFT_FLAG", "HARD_EXCLUDE"))
    return n or None


@extracteur("sis_classe")
def _c_sis(db, idu, f):
    v = (f.get("sols") or {}).get("sis_classe")
    return v if v and v != "hors" else None


@extracteur("casias_statut")
def _c_casias(db, idu, f):
    v = (f.get("sols") or {}).get("casias_statut")
    if not v or v == "hors":
        return None
    # EXPORTS-DA-FIX-1 (décision 9) — le code interne (« sur_place ») n'est jamais imprimé : son libellé client.
    return _LIBELLE_CASIAS.get(v, v.replace("_", " "))


_LIBELLE_CASIAS = {"sur_place": "site recensé sur la parcelle",
                   "proche_100m": "site recensé à moins de 100 m"}


@extracteur("endiguement_zone_protegee")
def _c_endiguement(db, idu, f):
    ligne = next((l for l in (f.get("lines") or [])
                  if isinstance(l, dict) and l.get("layer") == "endiguement"
                  and l.get("result") not in (None, "PASS")), None)
    return ligne.get("detail") if ligne else None


@extracteur("tri_zone_inondable")
def _c_tri(db, idu, f):
    # EXPORTS-FIX-3 LOT 3 (#e/#6) — un risque présent sur la fiche (zone inondable TRI, directive
    # inondation) figure dans le Dossier : il passe par la cascade (`fiche.lines`, layer='tri_zone'),
    # pas par aleas.liste — le Dossier l'OMETTAIT (HT0538 : inondation extrême 100 %).
    ligne = next((l for l in (f.get("lines") or [])
                  if isinstance(l, dict) and l.get("layer") == "tri_zone"
                  and l.get("result") not in (None, "PASS")), None)
    return ligne.get("detail") if ligne else None


# ══ Réseaux / desserte ═════════════════════════════════════════════════════════════════════

@extracteur("viabilisation_verdict")
def _c_viab(db, idu, f):
    return _nz(f.get("viabilisation"))


@extracteur("distance_arret_m")
def _c_arret(db, idu, f):
    return _nz(f.get("proximites"))     # dict {arret, axe, pole, tcsp} — le rendeur dit la desserte


@extracteur("tcsp_stationnement_allege")
def _c_tcsp(db, idu, f):
    t = (f.get("proximites") or {}).get("tcsp")
    return t if isinstance(t, dict) and (t.get("sous_800m") or t.get("distance_m")) else None


@extracteur("part_logements_egout_pct")
def _c_anc(db, idu, f):
    return _nz(f.get("anc"))            # dict {statut, libelle, phrase, …}


@extracteur("fibre_parcelle")
def _c_fibre(db, idu, f):
    fi = f.get("fibre")
    return fi if isinstance(fi, dict) and fi.get("etat") else None


@extracteur("prod_spec_kwh_kwc")
def _c_solaire(db, idu, f):
    # DOCS-DA-1 (inventaire-dossier-1) — le Dossier imprimait « Productible solaire : non calculé »
    # À TORT : la fiche détient la valeur dans `viabilisation.solaire.prod_kwh_kwc` (le MÊME lecteur
    # que l'écran, qui en tire « Ensoleillement très favorable »). On lit cette source en priorité.
    # DOCS-DA-1 (V10) — on sert AUSSI le qualificatif (« très favorable ») de la MÊME lecture que la
    # fiche (`viabilisation.solaire.qualite`) → « 1 548 kWh/kWc — très favorable ».
    sol = (f.get("viabilisation") or {}).get("solaire")
    if isinstance(sol, dict):
        v = _nz(sol.get("prod_kwh_kwc") or sol.get("prod_spec_kwh_kwc") or sol.get("productible_kwh_kwc"))
        if v is not None:
            return {"kwh": v, "qualite": sol.get("qualite")}
    a = f.get("aper")
    if isinstance(a, dict):
        v = _nz(a.get("prod_spec_kwh_kwc") or a.get("productible_kwh_kwc"))
        if v is not None:
            return {"kwh": v, "qualite": None}
    return None


# ══ Fiscalité ══════════════════════════════════════════════════════════════════════════════

@extracteur("perimetres_dispositifs_liste")
def _c_fiscal(db, idu, f):
    return _nz(f.get("territoire_fiscal"))


@extracteur("taxe_amenagement_estimee_eur")
def _c_taxe(db, idu, f):
    return _nz(f.get("taxe_amenagement"))


@extracteur("tfpb_taux_pct")
def _c_tfpb(db, idu, f):
    fi = f.get("fiscalite") or {}
    return fi if isinstance(fi, dict) and fi.get("tfpb_commune_pct") is not None else None


# ══ Marché ═════════════════════════════════════════════════════════════════════════════════

@extracteur("prix_sortie_bati_eur_m2")
def _c_prix_ancien(db, idu, f):
    # la distribution du secteur (médiane + points retenus/écartés) — le rendeur en tire le nuage.
    pa = f.get("prix_ancien") or {}
    if pa.get("median") is None:
        return None
    # G-010 / NU-G-004 — sur un bien NU (aucun bâti), le « prix ancien médian » bâti n'est PAS le prix
    # du bien : on ne le met pas en tête d'un dossier de terrain nu (le prix du terrain tient ce rôle,
    # via `prix_terrain_secteur_eur_m2`), comme « Estimer un bien » qui refuse d'estimer un terrain nu au bâti.
    # EXPORTS-FIX-5 LOT 4 — état du bâti par la lecture UNIQUE `etat_bati` (le_bien) : `etat_bien` vaut
    # « non_mesure » sur un terrain nu dont l'emprise n'a pas été calculée → le prix de l'ancien passait.
    from ..faits_parcelle import etat_bati
    if etat_bati(f) == "nu":
        return None
    return pa


@extracteur("prix_terrain_secteur_eur_m2")
def _c_terrain(db, idu, f):
    # DOCS-COHERENCE-1 (recette Vic) — UNE source pour le prix du terrain (médiane DVF du secteur
    # cadastral), avec LE seuil d'échantillon (SEUIL_N) : au-dessus → la médiane + ses ventes ; en
    # dessous → marqueur « insuffisant » QUI SE DIT (« — (N ventes, échantillon insuffisant) »), jamais
    # une absence muette NI un prix nu. Même règle, même seuil et même source que le Comparatif.
    from ..dvf_mediane import SEUIL_N
    sec = ((f.get("dvf_parcelle") or {}).get("secteur")) or []
    terr = [s for s in sec if "terrain" in (s.get("type_bien") or "").lower() and s.get("mediane_prix_m2")]
    if not terr:
        return None
    best = max(terr, key=lambda s: s.get("n_ventes") or 0)
    n = int(best.get("n_ventes") or 0)
    if n >= SEUIL_N:
        return {"prix_m2": best["mediane_prix_m2"], "n": n,
                "perimetre": best.get("perimetre"), "fenetre": best.get("fenetre")}
    return {"insuffisant": True, "n": n}


@extracteur("ventes_retenues_n")
def _c_retenues(db, idu, f):
    n = (f.get("prix_ancien") or {}).get("n")
    return {"n": n, "non_couvert": False} if n is not None else None


@extracteur("ventes_ecartees_n")
def _c_ecartees(db, idu, f):
    pa = f.get("prix_ancien") or {}
    n = pa.get("n_exclus")
    return {"n": n, "non_couvert": False} if n is not None else None


@extracteur("dvf_parcelle_liste")
def _c_dvf_secteur(db, idu, f):
    return _nz((f.get("dvf_parcelle") or {}).get("secteur"))


@extracteur("prix_neuf_vefa_acte_eur_m2")
def _c_vefa(db, idu, f):
    # EXPORTS-FIX-4 (F8) — UN seul « neuf » dans les documents : le prix de sortie neuf SERVI
    # (`resolve_prix_neuf_marche`, celui des bilans du Comparatif et de l'Assemblage, et de la fiche —
    # décision EXPORTS-1 Q3). L'ancien profil VEFA « commune » (4 768 €/m² à Saint-Paul) côtoyait le
    # prix de sortie (4 730 €/m²) : deux « neuf » pour un même fait. Le profil VEFA reste lu par le
    # scoring et l'outil VEFA, jamais imprimé ici.
    try:
        from sqlalchemy import text as _text
        from ..ingestion.dvf_prix_neuf import resolve_prix_neuf_marche
        pid = db.execute(_text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        if not pid:
            return None
        prix, niveau, n, _motif = resolve_prix_neuf_marche(db, pid)
    except Exception:  # noqa: BLE001 — table/moteur absent (base de test) : ligne omise, jamais un 500
        getattr(db, "rollback", lambda: None)()
        return None
    if prix is None:
        return None
    return {"prix_m2": round(prix), "n": n, "niveau": niveau}


@extracteur("radar_annonces_liste")
def _c_radar(db, idu, f):
    return _nz(f.get("radar_annonces"))


@extracteur("ventes_100m_n")
def _c_ventes_100m(db, idu, f):
    v = f.get("voisinage_proche") or {}
    return v if v.get("ventes_dvf") is not None else None


@extracteur("voisinage_100m_liste")
def _c_voisinage(db, idu, f):
    return _nz(f.get("voisinage_proche"))


# ══ Quartier ═══════════════════════════════════════════════════════════════════════════════

@extracteur("iris_quartier")
def _c_iris(db, idu, f):
    iq = f.get("iris_quartier")
    return iq if isinstance(iq, dict) and iq.get("habitants") is not None else None


@extracteur("equipements_proximite_liste")
def _c_equip(db, idu, f):
    return _nz((f.get("proximites_equipements") or {}).get("items"))


@extracteur("n_permis_proximite")
def _c_permis(db, idu, f):
    # RECETTE-12 D1 — permis autorisés dans un RAYON de 500 m / 24 mois (même moteur que l'écran :
    # nearby_permits). Seul extracteur qui lit la base (compte live, non porté par le payload).
    from sqlalchemy import text
    from ..ingestion.permits import nearby_permits
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    if pid is None:
        return None
    dyn = (nearby_permits(db, pid, radius_m=500, fenetre_mois=24) or {}).get("dynamique") or {}
    n = dyn.get("permis_recents")
    if n is None:
        return None
    # OUTIL-PERMIS-FIX-6 (Point 3) — on RESTITUE le zéro (0/0, jamais masqué : « aucun permis » ≠ donnée
    # indisponible) ET le total de logements DÉCLARÉS, avec la réserve sur les permis sans nombre de logements.
    # OUTIL-PERMIS-FIX-7 (Point 3) — `n` exclut déjà les ANNULÉS (nearby_permits) ; on porte leur nombre
    # pour le DIRE à part (« dont N annulé(s), non comptés »).
    return {"n": n, "logements": dyn.get("logements_recents"),
            "sans_logements": dyn.get("permis_sans_logements"),
            "annules": dyn.get("permis_annules"),
            "non_couvert": False, "rayon_m": 500, "fenetre_mois": 24}


# ══ Score / en-tête ════════════════════════════════════════════════════════════════════════

@extracteur("tier_opportunite")
def _c_tier(db, idu, f):
    sv = f.get("score_v2") or {}
    return _nz(sv.get("label"))          # le LIBELLÉ humain, jamais le code (verrou libellés)


@extracteur("rang_tier")
def _c_rang(db, idu, f):
    sv = f.get("score_v2") or {}
    if sv.get("rang") is None:
        return None
    return {"rang": sv.get("rang"), "total": sv.get("rang_total")}


# ══ Gabarit réglementaire (§10 Potentiel) ════════════════════════════════════════════════
# Le gabarit n'est pas porté par le payload fiche (outil séparé /outils/gabarit/{idu}). Comme
# `n_permis_proximite`, ces extracteurs lisent la BASE et appellent le MÊME moteur que l'écran
# (build_gabarit_input + compute_gabarit) → écran = Dossier. Mémoïsé par session (WeakKeyDictionary)
# pour ne construire le gabarit qu'UNE fois par document (≈ une douzaine de requêtes PostGIS).
_GAB_MEMO: "WeakKeyDictionary" = WeakKeyDictionary()
_CMP_MEMO: "WeakKeyDictionary" = WeakKeyDictionary()   # DOCS-DA-1 — comparables Estimer, par (db, idu)


def _gabarit(db, idu: str) -> dict:
    per = _GAB_MEMO.get(db)
    if per is None:
        per = {}
        _GAB_MEMO[db] = per
    if idu in per:
        return per[idu]
    out: dict = {"served": False, "motif": None}
    try:
        from ..gabarit.builder import build_gabarit_input
        from ..gabarit.engine import compute_gabarit
        from ..gabarit.plan_svg import gabarit_svg, gabarit_svg_3d
        from .rendu import svg_lisible
        build = build_gabarit_input(db, idu)
        if build is None:
            per[idu] = out
            return out
        if build.blocking:
            out["motif"] = build.blocking[0]
            per[idu] = out
            return out
        res = compute_gabarit(build.input)
        # EXPORTS-FIX-1 F5 — le bâti EXISTANT (fait contextuel BD TOPO, GABARIT-6 P4) n'est peuplé que
        # par l'endpoint outil ; on l'attache ici aussi pour que le schéma du Dossier le montre (comme
        # l'outil), plutôt qu'une parcelle nue. Best-effort : jamais un bloqueur du document.
        try:
            from ..api.gabarit import _bati_existant
            if res.status == "ok" and res.batiExistantGeoJSON is None:
                res.batiExistantGeoJSON = _bati_existant(db, idu)
            # RECETTE-OUTILS-3 (S7/S10) — MÊME déduction/découpe que l'app : la zone d'implantation du
            # document (chiffre + schéma) déduit le bâti, le bâti est découpé au contour. Chiffre = app.
            from ..gabarit.builder import deduire_bati_de_zone, rescale_zone_contenance
            rescale_zone_contenance(db, idu, res)   # U4 — aire AVANT = contenance (comme l'endpoint)
            deduire_bati_de_zone(res)
            from ..gabarit.builder import renseigner_emprise_projet
            renseigner_emprise_projet(res)
        except Exception:  # noqa: BLE001
            pass
        if res.status != "ok":
            errs = res.validationErrors or ([res.message] if res.message else [])
            out["motif"] = errs[0] if errs else None
            per[idu] = out
            return out
        cov = res.coverage
        # RECETTE-OUTILS-2 (R17) — MÊME logique que l'outil (Gabarit.tsx) : si une règle PPR est NON
        # intégrée, la famille « risques » n'est PAS « pleinement vérifiée ». Sinon le PDF écrivait
        # « Vérifié : … risques » tout en listant « PPR — analyse » dans les règles non intégrées (le
        # bloc rend nonIntegratedRules tel quel) → lecture contradictoire. On distingue les zones
        # d'exclusion (géométriques, intégrées) de l'analyse du règlement PPR (non intégrée, ci-dessous).
        ppr_non_integre = any(
            ("PPR" in (r.label or "")) or ("PPR" in (getattr(getattr(r, "source", None), "document", "") or ""))
            for r in (res.nonIntegratedRules or []))
        fam = [nom for ok, nom in ((cov and cov.reculs, "reculs"), (cov and cov.emprise, "emprise"),
                                   (cov and cov.hauteur, "hauteur"),
                                   (cov and cov.risques and not ppr_non_integre, "risques")) if ok]
        # EXPORTS-FIX-1 A8 — plus de « 4 familles vérifiées sur 4 … non intégrée(s) » (jargon QA) :
        # on dit en clair ce qui est vérifié et ce qui n'est pas modélisé.
        txt = ("Vérifié : " + ", ".join(fam)) if fam else "Aucune règle vérifiée"
        # FIX-FINAL-1 (NU-D-027) — majorité de la parcelle en zone d'exclusion : le gabarit tient sur une
        # portion résiduelle. Le moteur a déjà retiré « risques » de `fam` (coverage.risques=False) ; on
        # DIT en clair pourquoi, au lieu de laisser croire « risques intégrés ✓ ».
        _pe = getattr(res, "partExcluePct", None)
        if _pe is not None and _pe > 50:
            txt += (f" · Parcelle majoritairement inconstructible — {int(_pe)} % en zone d'exclusion "
                    "(PPR zone rouge et autres interdictions) ; gabarit sur la portion restante")
        if ppr_non_integre:
            txt += " · Aléas : zones d'exclusion intégrées — analyse du règlement PPR non intégrée"
        # Les AUTRES règles non modélisées restent nommées. PPR est déjà dit par la clause « Aléas »
        # ci-dessus (quand concerné) → on ne le redouble pas ici.
        non_int = [r.label for r in (res.nonIntegratedRules or []) if r.label and r.id != "PPR"]
        if non_int:
            txt += " · non modélisé : " + ", ".join(non_int)
        # DOCS-COHERENCE-1 (A7) — hauteur UNIFORME « 9 m au faîtage · 6 m à l'égout » PARTOUT, et le
        # Gabarit dit laquelle il EXTRUDE (hauteurBase). Les deux hauteurs sont servies par le moteur.
        def _hm(x):
            return None if x is None else (f"{int(x)}" if float(x) == int(x) else f"{x:g}".replace(".", ","))
        if res.hauteurStatus == "not_integrated":
            hauteur = "Non chiffrée (prospect)"
        elif getattr(res, "hauteurEstimee", False) and res.hauteurReglementaireM is not None:
            # RECETTE-PROD-1 (A7) — hauteur issue de la table graphique par secteur : valeur servie,
            # étiquetée « Estimé » dans le PDF (jamais présentée comme la valeur validée du règlement).
            hauteur = f"{_hm(res.hauteurReglementaireM)} m à l'égout · Estimé (table graphique par secteur)"
        else:
            parts = []
            if res.hauteurReglementaireM is not None:
                base = {"egout": " à l’égout", "faitage": " au faîtage"}.get(res.hauteurBase, "")
                parts.append(f"{_hm(res.hauteurReglementaireM)} m{base}")
            if res.hauteurEgoutM is not None and res.hauteurBase != "egout":
                parts.append(f"{_hm(res.hauteurEgoutM)} m à l'égout")
            extrude = "faîtage" if res.hauteurBase == "faitage" else "égout"
            hauteur = " · ".join(parts) + (f" (le gabarit extrude le {extrude})" if parts and res.hauteurBase in ("egout", "faitage") else "")
        out.update(served=True, zone_m2=res.zoneImplantationM2, couverture=txt,
                   bati_deduit_m2=res.batiDeduitM2,   # S7 — emprise bâti retranchée (None si aucune)
                   # A3 — « terrain libéré » (X, avant déduction du bâti) = zone + bâti retranché.
                   # FICHE-20-FIX-2 (2) — aire avant déduction SERVIE (le bâti déduit est désormais mesuré)
                   zone_libere_m2=(res.zoneAvantDeductionM2 if res.zoneAvantDeductionM2 is not None
                                   else (res.zoneImplantationM2 or 0) + (res.batiDeduitM2 or 0)),
                   plafond=("Non réglementé" if res.plafondEmpriseStatus == "absent" else res.plafondEmpriseM2),
                   hauteur=hauteur,
                   # EXPORTS-DA-FIX-1 (décision 6) — textes du schéma ≥ 7,875 pt dans le cadre du §Potentiel
                   # (49 % de la largeur × 46 mm : theme.css .gabarit-plan).
                   svg=svg_lisible(gabarit_svg(res), boite_pt=_CADRE_GABARIT_PT),
                   svg3d=svg_lisible(gabarit_svg_3d(res), boite_pt=_CADRE_GABARIT_PT))   # DOCS-DA-1 — vue 3D à côté du schéma 2D (§Potentiel)
    except Exception:  # noqa: BLE001 — jamais un 500 sur un document ; la donnée est simplement omise
        pass
    per[idu] = out
    return out


@extracteur("gabarit_implantation_m2")
def _c_gab_zone(db, idu, f):
    g = _gabarit(db, idu)
    return g.get("zone_m2") if g["served"] else None


@extracteur("gabarit_bati_deduit_m2")
def _c_gab_bati_deduit(db, idu, f):
    # RECETTE-OUTILS-3 (S7) — emprise du bâti existant retranchée de la zone d'implantation (None si 0).
    g = _gabarit(db, idu)
    return g.get("bati_deduit_m2") if g["served"] else None


@extracteur("gabarit_zone_libere_m2")
def _c_gab_zone_libere(db, idu, f):
    # DOCS-COHERENCE-1 (A3) — zone d'implantation « terrain libéré » (X, avant déduction du bâti).
    g = _gabarit(db, idu)
    return g.get("zone_libere_m2") if g["served"] else None


@extracteur("gabarit_emprise_plafond_m2")
def _c_gab_plafond(db, idu, f):
    g = _gabarit(db, idu)
    return g.get("plafond") if g["served"] else None


@extracteur("gabarit_hauteur_m")
def _c_gab_hauteur(db, idu, f):
    g = _gabarit(db, idu)
    return g.get("hauteur") if g["served"] else None


@extracteur("gabarit_couverture_verdict")
def _c_gab_couverture(db, idu, f):
    g = _gabarit(db, idu)
    return g.get("couverture") if g["served"] else None


@extracteur("gabarit_motif_blocage")
def _c_gab_motif(db, idu, f):
    return _nz(_gabarit(db, idu).get("motif"))


@extracteur("gabarit_plan_2d")
def _c_gab_plan(db, idu, f):
    g = _gabarit(db, idu)
    return _nz(g.get("svg")) if g["served"] else None


# ══ DOCS-DA-1 — les faits de l'inventaire, chacun lu au MÊME robinet que la fiche ═════════════
# Les extracteurs lisent le payload (`f`) — la MÊME fiche que l'écran ; comparables et vue 3D passent
# par les moteurs PARTAGÉS avec Estimer / le Gabarit (un seul lecteur → une seule valeur, banc vert).

@extracteur("pente_max_deg")
def _c_pente_max(db, idu, f):
    return _nz((f.get("terrain") or {}).get("pente_max_deg"))


@extracteur("terrassement_alerte")
def _c_terrassement(db, idu, f):
    # alerte terrassement quand la pente est forte (flag unique du moteur terrain) — sinon absent.
    return "Terrassement lourd probable (forte pente)" if (f.get("terrain") or {}).get("flag_terrassement_lourd") else None


@extracteur("hauteur_egout_mesuree_m")
def _c_hauteur_egout(db, idu, f):
    return _nz((f.get("le_bien") or {}).get("hauteur_egout_m"))


@extracteur("acquereurs_pro_voisins")
def _c_acquereurs_pro(db, idu, f):
    v = f.get("pm_voisines") or {}
    return v if v.get("acquereurs") else None


@extracteur("permis_section_36m")
def _c_permis_section(db, idu, f):
    sec = (f.get("depots") or {}).get("secteur") or {}
    return sec if sec.get("count") else None


@extracteur("dvf_fourchette")
def _c_dvf_fourchette(db, idu, f):
    pa = f.get("prix_ancien") or {}
    if pa.get("q1") is None or pa.get("q3") is None:
        return None
    return {k: pa.get(k) for k in ("min", "q1", "median", "q3", "max")}


@extracteur("dvf_tendance")
def _c_dvf_tendance(db, idu, f):
    # TENDANCE DVF : UN SEUL lecteur — `prix_ancien` (le même que le Flash et le secteur). Si la tendance
    # n'est pas servie là, on ne l'invente pas (rien).
    pa = f.get("prix_ancien") or {}
    return {"tendance": pa.get("tendance"), "pct": pa.get("tendance_pct")} if pa.get("tendance") else None


@extracteur("comparables_proches")
def _c_comparables(db, idu, f):
    # LES 8 COMPARABLES, « comme Estimer » : le MÊME point de données que le document Estimer
    # (`rapport_parcelle` → estimation.comparables). Mémoïsé par (db, idu).
    per = _CMP_MEMO.get(db)
    if per is None:
        per = {}; _CMP_MEMO[db] = per
    if idu in per:
        return per[idu]
    out = None
    try:
        from ..pige.api import rapport_parcelle
        rap = rapport_parcelle(db, idu, f)
        comps = ((rap or {}).get("estimation") or {}).get("comparables")
        # CHIRURGICAL-FIX-1 (LOT F, E11) — la table des comparables doit montrer la MÊME population que
        # le chiffre de tête du §8 (le médian servi, `prix_ancien`, qui est du BÂTI) : on ne liste pas
        # des ventes de TERRAIN sous une médiane de bâti (cas d'un terrain nu, où ESTIMER-3 compare à des
        # ventes de terrain). On retient les comparables dont le type correspond à la famille du médian ;
        # si aucun ne correspond (bien nu), pas de table (le repère « Terrain nu — secteur » reste au §8).
        pa_type = str((f.get("prix_ancien") or {}).get("type_prix") or "").lower()
        if comps and pa_type:
            median_bati = any(k in pa_type for k in ("maison", "appartement", "mixte", "bâti", "bati"))

            def _est_terrain(c):
                return "terrain" in str(c.get("type") or "").lower()
            comps = [c for c in comps if (_est_terrain(c) != median_bati)]
        out = comps[:8] if comps else None
    except Exception as exc:  # noqa: BLE001 — best-effort, jamais un bloqueur du Dossier
        log.warning("comparables (Estimer) non servis (%s) : %s", idu, exc)
    per[idu] = out
    return out


@extracteur("loyer_oll_eur_m2")
def _c_oll(db, idu, f):
    o = f.get("loyers_oll") or {}
    return o if o.get("loyer_median_eur_m2") is not None else None


@extracteur("filosofi_200m")
def _c_filosofi(db, idu, f):
    fi = (f.get("marche_secteur") or {}).get("filosofi_200m") or {}
    return fi if fi.get("nivvie_moyen_eur") else None


@extracteur("gestionnaires_reseaux")
def _c_gestionnaires(db, idu, f):
    g = f.get("gestionnaires") or {}
    return g if (g.get("eau") or g.get("assainissement") or g.get("electricite")) else None


@extracteur("ligne_bus_contact")
def _c_bus_contact(db, idu, f):
    t = (f.get("proximites") or {}).get("transport_ligne") or {}
    return t if t.get("distance_m") is not None else None


@extracteur("taux_amenagement_departemental_pct")
def _c_taux_dep_ta(db, idu, f):
    ta = f.get("taxe_amenagement") or {}
    return _nz(ta.get("taux_departemental_pct")) if ta.get("taux_departemental_confirme") else None


@extracteur("densite_saturation")
def _c_saturation(db, idu, f):
    pt = f.get("potentiel_transformation") or {}
    return {"consomme": pt.get("pct_consomme"), "residuel": pt.get("pct_residuel")} \
        if pt.get("pct_consomme") is not None else None


@extracteur("niveaux_max")
def _c_niveaux_max(db, idu, f):
    return _nz(((f.get("potentiel_transformation") or {}).get("calcul") or {}).get("niveaux_max"))


@extracteur("catnat_arretes")
def _c_catnat(db, idu, f):
    # arrêtés CatNat SEULEMENT si le compte de la commune est COMPLET (≥ référence GASPAR 06/09 —
    # la troncature de septembre réparée). Sous la référence → on n'affiche pas un total tronqué.
    cn = f.get("catnat") or {}
    total = cn.get("total")
    if not total or not cn.get("arretes"):
        return None
    try:
        from ..filtres.sources import CATNAT_REFERENCE
        ref = CATNAT_REFERENCE.get(idu[:5])
        if ref is not None and total < ref:
            return None   # compte tronqué — on ne l'imprime pas
    except Exception:  # noqa: BLE001 — référence illisible : on reste prudent et on affiche ce qui est servi
        pass
    return cn


@extracteur("gabarit_plan_3d")
def _c_gab_plan_3d(db, idu, f):
    """La vue 3D (SVG) ; à défaut, EXPORTS-DA-FIX-1 (décision 7) — {"raison": …} : la phrase qui dit
    pourquoi elle n'est pas dessinée, à la place du vide (aucun calcul : les motifs déjà servis)."""
    g = _gabarit(db, idu)
    if g.get("served") and _nz(g.get("svg3d")):
        return g["svg3d"]
    if g.get("served"):
        return {"raison": "le règlement ne fixe pas ici de hauteur chiffrée (hauteur limitée par le "
                          "prospect) : il n'y a pas de volume à élever"}
    motif = g.get("motif") or ((f or {}).get("potentiel_a_batir") or {}).get("motif")
    return {"raison": "gabarit non calculable sur cette parcelle" + (f" — {motif}" if motif else "")}


# ══ Sources (section de clôture, hors miroir) ═════════════════════════════════════════════

@extracteur("run_label_servi")
def _c_sources(db, idu, f):
    return _nz(f.get("data_sources"))   # liste {nom, fournisseur, millesime, categorie}
