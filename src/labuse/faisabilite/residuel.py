"""Potentiel résiduel (Lot B) — « cette parcelle est bâtie à N % de son potentiel ».

Croise deux choses qui existaient séparément :
  - le BÂTI EXISTANT (BD TOPO, via bati.py) : emprise au sol réellement construite ;
  - la CAPACITÉ MAX (faisabilité) : emprise constructible et SDP maximales.

Métriques :
  - `taux_emprise` = emprise bâtie / emprise constructible max  → RÉEL (aucune hypothèse
    de hauteur) ; sert au filtre « sous-densité ».
  - `sdp_existante` = emprise bâtie × niveaux du bâti existant. Les niveaux viennent de BD
    TOPO (`nombre_d_etages`/`hauteur`) QUAND ils sont ingérés ; sinon hypothèse PLACEHOLDER
    `niveaux_bati_existant_defaut` (prudente) → la SDP résiduelle est alors une ESTIMATION,
    signalée comme telle.
  - `sdp_residuelle` = max(0, SDP max − SDP existante) ; `pct_potentiel` = part déjà bâtie.

Lecture seule, isolée : ne touche ni la cascade ni le scoring.
"""
from __future__ import annotations

import json as _json

from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import bati as bati_mod
from .db import parcel_faisabilite
from .engine import Hypotheses


# DONNEES-FIX-1 lot C — hauteur d'étage de référence pour dériver les niveaux depuis l'ÉGOUT mesuré.
# CALIBRÉE : sur 229 615 bâtiments portant un nb d'étages BD TOPO renseigné, `max(1, round(égout/3,0))`
# reproduit le nb d'étages à 75,7 % exact et 98,3 % à ±1 niveau (voir DONNEES-FIX-1.md). 3,0 m est la
# hauteur d'étage standard, déjà utilisée par le repli BD TOPO (hauteur/3).
ETAGE_REF_M = 3.0


def _niveaux_existants(session: Session, parcel_id: int, defaut: float) -> tuple[float, bool, str]:
    """Niveaux du bâti existant. Renvoie (niveaux, reel, source) — `source` ∈ {'lidar','bdtopo','sans'},
    `reel=False` uniquement pour le placeholder ('sans').

    DONNEES-FIX-1 lot C — priorité à l'ÉGOUT LiDAR MESURÉ : `niveaux = max(1, round(égout / 3,0 m))`.
    L'égout (bord de toit), PAS le faîtage : le faîtage inclut le volume de toiture, qui n'est pas un
    niveau habitable → le compter surestimerait l'existant. À défaut de LiDAR (~8 % micro-bâti), le
    chemin BD TOPO actuel est inchangé (étages puis hauteur/3), puis le placeholder prudent."""
    # 1) ÉGOUT LiDAR mesuré (point unique batiment_hauteur_lidar, joint par idu). Table absente
    #    (base sans ingestion LiDAR) → repli BD TOPO, jamais une erreur.
    try:
        egout = session.execute(text(
            # CHASSE-INVARIANTS-FIX-2 (1) — même borne unique : un égout ≤ 0 ou > plafond ⇒ NULL, le
            # calcul de surélévation ne l'utilise pas (repli BD TOPO, comme une mesure absente).
            "SELECT labuse_hauteur_lidar_m(l.egout_m) FROM batiment_hauteur_lidar l JOIN parcels p ON p.idu = l.idu "
            "WHERE p.id = :pid"), {"pid": parcel_id}).scalar()
    except Exception:  # noqa: BLE001 — table/colonnes absentes → repli BD TOPO
        try:
            session.rollback()
        except Exception:  # noqa: BLE001 — session mock/close
            pass
        egout = None
    if egout is not None and float(egout) > 0:
        return max(1.0, float(round(float(egout) / ETAGE_REF_M))), True, "lidar"
    # 2) BD TOPO déclaré (chemin actuel) — nombre d'étages, puis hauteur / 3.
    row = session.execute(text(
        """SELECT max((b.attrs->>'nombre_d_etages')::int)            AS etages,
                  max(NULLIF(b.attrs->>'hauteur','')::float)         AS hauteur
           FROM spatial_layers b JOIN parcels p ON p.id = :pid
           WHERE b.kind='batiment' AND ST_Intersects(b.geom_2975, p.geom_2975)"""),
        {"pid": parcel_id}).first()
    if row and row.etages:
        return float(row.etages), True, "bdtopo"
    if row and row.hauteur:
        return max(1.0, round(float(row.hauteur) / ETAGE_REF_M)), True, "bdtopo"
    return float(defaut), False, "sans"


def _emprise_revelee(session: Session, parcel_id: int) -> float | None:
    """M32 — emprise bâtie RÉVÉLÉE par CoSIA (`max(emprise_cosia_m2)`), là où BD TOPO la rate. POINT
    UNIQUE de cette lecture (isolée pour être stubbable en test, comme `_niveaux_existants`)."""
    rev = session.execute(text(
        "SELECT max(emprise_cosia_m2) FROM parcel_bati_revele WHERE parcel_id = :p"),
        {"p": parcel_id}).scalar()
    return float(rev) if rev is not None else None


# SCORING-6 lot A — emprise bâtie SUR LA PORTION U/AU du contour cadastral. La capacité max
# (`sdp_max`) est clippée sur la seule portion U/AU quand la zone dominante est A/N à cheval
# (parcel_faisabilite, assiette_clippee) ; le bâti RETRANCHÉ doit l'être sur LA MÊME portion,
# sinon on soustrait le bâti debout sur la portion A/N inconstructible d'un plafond calculé sur
# la seule portion U/AU → résiduel faussement nul sur toute parcelle A/N bâtie (le tout-ou-rien
# déguisé, cause du run 4 ≡ run 3). Union U/AU lue de la MÊME source que la cascade.
_BATI_ASSIETTE = text("""
WITH p AS (SELECT commune, geom_2975 AS g FROM parcels WHERE id = :pid),
uau AS (SELECT ST_Union(ST_MakeValid(z.geom_2975)) AS u
        FROM spatial_layers z, p
        WHERE z.kind = :zkind AND z.commune = p.commune
          AND labuse_zone_famille(z.subtype) = ANY(:uau_fams) AND ST_Intersects(z.geom_2975, p.g)),
assiette AS (SELECT CASE WHEN uau.u IS NULL THEN p.g
                         ELSE ST_Intersection(p.g, uau.u) END AS a
             FROM p LEFT JOIN uau ON TRUE)
-- SOURCES-FIX-4 lot A — ST_Union AVANT ST_Area (même règle que bati.emprise_bati_bdtopo_m2) : un
-- bâtiment présent deux fois (ingestion par rectangle de deux communes) comptait double
-- (97408000AB0327 : 207 m² servis pour 104 m² réels).
SELECT COALESCE(ST_Area(ST_Union(ST_Intersection(ST_MakeValid(b.geom_2975), a.a))), 0.0)
FROM spatial_layers b, assiette a
WHERE b.kind = 'batiment' AND ST_Intersects(b.geom_2975, a.a)
""")


def _emprise_batie_assiette(session: Session, parcel_id: int) -> float:
    """Emprise bâtie (m²) sur la SEULE portion U/AU du contour cadastral — pour rester cohérent
    avec la capacité max clippée sur cette même portion (assiette_clippee). Isolée/stubbable
    comme `_niveaux_existants`/`_emprise_revelee`. Union U/AU lue de cascade_rules (zonage_plu_gpu)."""
    from .db import _layer_params
    zonage = _layer_params("zonage_plu_gpu")
    v = session.execute(_BATI_ASSIETTE, {
        "pid": parcel_id,
        "zkind": zonage.get("spatial_kind", "plu_gpu_zone"),
        "uau_fams": list(zonage.get("positive_prefixes", ["U", "AU"])),
    }).scalar()
    return float(v or 0.0)


def _cause_indisponible(session: Session, parcel_id: int, f=None) -> tuple[str, int | None]:
    """M125 — cause STRUCTURÉE d'un résiduel non disponible + la valeur de SDP à écrire
    Une surface non calculable reste inconnue. La cause porte la zone concernée.
    Utilise les mêmes résolveurs que le moteur de faisabilité."""
    if f is not None:
        code = f.cause or "capacite_nulle"
        zone = (f.zone or "").strip()
        # `zone_transition` est émis à l'UNIQUE branche « constructible_neuf=False » du moteur
        # (engine.fini, zone A/N/AU fermée) — le nom historique est trompeur : on écrit la
        # famille lisible « zone non constructible » + le code de zone réel (nuance fiche/M127).
        if code == "zone_transition":
            return (f"zone_non_constructible:{zone}" if zone else "zone_non_constructible"), 0
        if code == "habitat_interdit":
            return (f"habitat_interdit:{zone}" if zone else "habitat_interdit"), 0
        # Une règle de capacité non validée laisse la surface inconnue.
        if code == "regle_plu_non_validee":
            return (f"regle_plu_non_validee:{zone}" if zone else "regle_plu_non_validee"), None
        return code, 0          # terrain_exigu / redhibitoire / hauteur_indispo / capacite_nulle
    # parcel_faisabilite → None : distinguer « aucune zone » (hors PLU) d'une zone sans règle.
    from .db import parcel_context
    from .zonage import resolve_zone
    ctx = parcel_context(session, parcel_id)
    if ctx is None or not ctx.zone:
        return "hors_plu", None                      # réellement inconnaissable — dit, jamais muet
    if resolve_zone(ctx.zone, ctx.commune) is None:
        return f"zone_non_resolue:{ctx.zone}", 0     # C2 (A/N hors YAML calibré) — sans droits neufs
    return "indetermine", None                       # inattendu : on ne devine pas, NULL + cause


def compute_residuel(session: Session, parcel_id: int,
                     faisa: tuple | None = None) -> dict:
    """Bloc « potentiel résiduel » d'une parcelle. `faisa` = (ctx, Faisabilite) déjà calculé
    (réutilisé par la fiche pour ne pas relancer le moteur). `disponible=False` quand la
    parcelle n'est pas constructible ou que le bâti n'est pas mesurable — M125 : chaque
    indisponible porte alors sa CAUSE structurée + la SDP à écrire (0 vrai / NULL inconnu).

    RESIDUEL-1 (décision Vic 08/11/2026) — UN SEUL CHEMIN : la capacité est TOUJOURS calculée sur
    l'assiette clippée (portion U/AU − contraintes certaines, PPR rouge découpé). L'ancien flag
    `assiette_clippee` (False pour le batch, True pour la fiche) a disparu : le run de nuit et la
    fiche lisent désormais la MÊME faisabilité → même verdict, même SDP, même emprise."""
    if not bati_mod.layer_available(session):
        return {"disponible": False, "raison": "Couche bâtiments (BD TOPO) non ingérée.",
                "cause": "bati_non_ingere", "sdp_ecrite": None}
    res = faisa or parcel_faisabilite(session, parcel_id)
    if res is None:
        cause, sdp = _cause_indisponible(session, parcel_id)
        return {"disponible": False, "raison": "Zone hors PLU outillé — capacité non calculable.",
                "cause": cause, "sdp_ecrite": sdp}
    ctx, f = res
    if not f.constructible:
        cause, sdp = _cause_indisponible(session, parcel_id, f=f)
        return {"disponible": False, "raison": "Parcelle non constructible — pas de potentiel résiduel.",
                "cause": cause, "sdp_ecrite": sdp}

    fr = f.fourchette
    # MOTEUR-VERITE-FIX-3 LOT 3 — « capacité à vérifier » N'EST PAS un zéro : une faisabilité
    # constructible SANS clé `surface_plancher_m2` (SDP ∅ — AC2 site protégé, plafond d'habitat
    # A/N, hauteur propre non chiffrable, littoral prospectif) dit « le chiffre ne peut pas être
    # établi », jamais « capacité nulle ». SDP écrite NULL + cause d'IGNORANCE (le gate et le
    # score servent « Analyse incomplète », pas « rien à bâtir »). Témoins AS0256, CY1293.
    if "surface_plancher_m2" not in fr:
        return {"disponible": False,
                "raison": "Capacité à vérifier — aucune capacité chiffrée sans instruction "
                          "(le résiduel reste inconnu, pas nul).",
                "cause": "capacite_a_verifier", "sdp_ecrite": None}
    emprise_max = float(fr.get("emprise_constructible_m2") or 0.0)
    sdp_max = float(fr.get("surface_plancher_m2") or 0.0)
    if emprise_max <= 0 or sdp_max <= 0:
        return {"disponible": False, "raison": "Capacité max nulle — résiduel non défini.",
                "cause": "capacite_nulle", "sdp_ecrite": 0}

    hyp = Hypotheses.charger(getattr(ctx, "commune", None))   # M-N P1-13 : hypothèses de la commune
    surface = float(ctx.surface_m2 or 0.0)
    # SCORING-6 lot A — sur une parcelle A/N à cheval clippée, le bâti retranché se mesure sur LA
    # MÊME portion U/AU que la capacité (sinon on soustrait le bâti de la portion A/N d'un plafond
    # U/AU → résiduel toujours 0). RESIDUEL-1 — toujours clippé ; une parcelle mono-zone (parts
    # vides → _pct_constructible None) garde le bâti du contour entier + révélé CoSIA.
    from .db import _pct_constructible
    pct_c = _pct_constructible(ctx)   # RESIDUEL-1 — clip inconditionnel (chemin unique)
    if pct_c is not None and 0 < pct_c < 100:
        emprise_batie = _emprise_batie_assiette(session, parcel_id)   # bâti sur la portion U/AU
    else:
        # FICHE-20-FIX-1 A7 — l'emprise bâtie est MESURÉE (empreinte BD TOPO clippée, m²), plus le ratio
        # (mesuré sur l'aire du PLAN) multiplié par la CONTENANCE : AV0342 172 m² et non 172/626×653 = 179.
        emprise_batie = float(bati_mod.emprise_bati_bdtopo_m2(session, parcel_id) or 0.0)
        # Bâti RÉVÉLÉ (M32) : CoSIA voit l'emprise que BD TOPO rate. On retient la mesure la plus
        # grande pour que ces parcelles cessent de s'afficher « terrain nu ». Ces parcelles sont
        # déjà déclassées (declasse_bati_revele) → le résiduel ne les fait pas entrer en tête ; ce
        # correctif est un affichage de fiche (résiduel = cache isolé du scoring, cf. en-tête).
        rev = _emprise_revelee(session, parcel_id)
        if rev and rev > emprise_batie:
            emprise_batie = rev

    # DONNEES-FIX-1 lot C — niveaux depuis l'ÉGOUT LiDAR mesuré (repli BD TOPO), + coefficient de
    # plancher (emprise-toit BD TOPO → emprise de plancher, même convention que `surface_plancher_m2`).
    niveaux_exist, niveaux_reels, hauteur_source = _niveaux_existants(
        session, parcel_id, hyp.niveaux_bati_existant_defaut)
    sdp_existante = emprise_batie * niveaux_exist * hyp.coef_sdp_existante
    sdp_residuelle = max(0.0, sdp_max - sdp_existante)

    # COHERENCE-FIX-1 (lot B) — PLUS DE PLAFOND 999, PLUS DE 0-POUR-ABSENCE. L'ancien
    # `min(999, …) if … else 0.0` servait un « 999 % » (plafond technique lu comme un vrai
    # pourcentage — 2 304 parcelles) et un « 0 % consommé » quand le dénominateur manquait
    # (un zéro à la place d'une absence). La valeur est désormais servie TELLE QUELLE ;
    # au-delà de 300 % les LECTEURS affichent « > 300 % » (seuil produit, cf. rapport) —
    # jamais le moteur qui ment. Dénominateur manquant → None (la garde emprise_max/sdp_max
    # > 0 plus haut rend ce cas théorique — on le dit au lieu de servir 0).
    taux_emprise = (100.0 * emprise_batie / emprise_max) if emprise_max else None
    pct_potentiel = (100.0 * sdp_existante / sdp_max) if sdp_max else None
    seuil = float(hyp.sous_densite_seuil_pct)
    # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-13) — sous_densite et taux_emprise_pct lisent la MÊME valeur
    # ARRONDIE (celle servie). L'ancien `taux_emprise < seuil` sur le flottant (39,6 %) contredisait
    # la colonne arrondie à 40 % : « 40 % + sous-densité » au bord. Un seul nombre, un seul verdict.
    taux_emprise_arrondi = round(taux_emprise) if taux_emprise is not None else None
    sous_densite = (taux_emprise_arrondi < seuil) if taux_emprise_arrondi is not None else None

    # CHASSE-FIX-1 (C06) — le moteur lit parcel_au_statut et POSE LE DRAPEAU « capacité
    # différée » (zone AU à ouverture bloquée) : la SDP est calculée (doctrine « différée,
    # pas exclue », décision Vic) mais aucun lecteur ne la présente comme disponible. Le
    # drapeau n'est PAS stocké au run (un mot un sens : la vérité vit dans parcel_au_statut,
    # relue au service) — il voyage dans le payload du calcul live.
    from .au_differe import statut_differe
    _au_differe = statut_differe(session, parcel_id=parcel_id)

    return {
        "disponible": True,
        "capacite_differee": _au_differe is not None,
        "capacite_differee_detail": _au_differe,
        "taux_emprise_pct": taux_emprise_arrondi,
        "pct_potentiel": round(pct_potentiel) if pct_potentiel is not None else None,
        "sous_densite": sous_densite,
        "sous_densite_seuil_pct": round(seuil),
        "emprise_batie_m2": round(emprise_batie),
        "emprise_constructible_m2": round(emprise_max),
        "sdp_max_m2": round(sdp_max),
        "sdp_existante_m2": round(sdp_existante),
        "sdp_residuelle_m2": round(sdp_residuelle),
        # ALGO-FIX-1 (avis Astra passe-3 §5) — valeurs NON ARRONDIES, pour que le barème et la bande
        # soient calculés en précision complète (l'arrondi n'intervient qu'à l'affichage). Les
        # champs arrondis ci-dessus restent servis à l'identique (aucun impact run).
        "sdp_max_m2_precis": float(sdp_max),
        "sdp_existante_m2_precis": float(sdp_existante),
        "sdp_residuelle_m2_precis": float(sdp_residuelle),
        # CHASSE-CALCULS-FIX-1 Lot 3 (E-B1) — la surface (contenance) SUR LAQUELLE ce résiduel est
        # calculé, écrite au run pour être servie À CÔTÉ de la SDP (jamais une surface vive discordante).
        "surface_terrain_m2": round(surface),
        "niveaux_max": fr.get("niveaux_max"),
        # RETOURS-28 (Comparatif, pt 11) — combles aménageables (faîtage ≫ égout) : affichage « R+N + combles ».
        "combles": bool(fr.get("combles")),
        "niveaux_existants": round(niveaux_exist, 1),
        "niveaux_reels": niveaux_reels,
        # DONNEES-FIX-1 lot C — d'où viennent les niveaux existants : 'lidar' (égout mesuré),
        # 'bdtopo' (étages/hauteur déclarés), 'sans' (placeholder prudent). Écrit au run.
        "hauteur_source": hauteur_source,
        "coef_sdp_existante": hyp.coef_sdp_existante,
        # Résumé prudent (le taux d'emprise est réel ; la SDP résiduelle est estimée si la
        # hauteur du bâti n'est pas connue → on le dit).
        "libelle": _libelle(taux_emprise, sdp_residuelle, niveaux_reels),
        "estimation_sdp": not niveaux_reels,
        # Traçabilité capacité : calibré (YAML PLU communal) vs estimation générique.
        "calibree": f.calibree,
        # PLU-CALIBRAGE-5 — une parcelle qui PORTE une exception non modélisée (règle du PLU non
        # déduite, cf. regles_non_modelisees) a une capacité moins certaine : badge « Estimé », jamais
        # « Sourcé », même en zone calibrée. La valeur SDP n'est pas approximée pour autant.
        "capacite_estimee": (not f.calibree) or bool(getattr(ctx, "regles_non_modelisees", None)),
        # GEOMETRIE-1 lot B — provenance de l'assiette : 'gabarit' (zone d'implantation,
        # reculs par côté + PPR rouge découpé) / 'residuel_legacy' (parcelle non servie).
        "assiette_source": fr.get("assiette_source"),
        # DONNEES-FIX-1 point 4 — exceptions PLU présentes sur la zone qu'on ne modélise PAS : la
        # parcelle les porte (« règle non modélisée », avec article/page) au lieu de les approximer.
        "regles_non_modelisees": list(getattr(ctx, "regles_non_modelisees", []) or []),
    }


# M135 — l'écriture cible un RUN versionné (parcel_residuel_runs, clé run_seq+parcel_id),
# jamais la table servie (devenue une VUE). Le run est désigné à l'appel.
_UPSERT = text(
    """INSERT INTO parcel_residuel_runs
         (run_seq, parcel_id, taux_emprise_pct, pct_potentiel, sous_densite, sdp_residuelle_m2,
          capacite_estimee, cause, assiette_source, hauteur_source, regles_non_modelisees,
          surface_terrain_m2, sdp_max_m2, sdp_existante_m2, d_net_m2, computed_at)
       VALUES (:rs, :p, :t, :pp, :sd, :sr, :ce, :cz, :asrc, :hsrc, :rnm, :sfc,
               :cmax, :eex, :dnet, now())
       ON CONFLICT (run_seq, parcel_id) DO UPDATE SET
         taux_emprise_pct=EXCLUDED.taux_emprise_pct, pct_potentiel=EXCLUDED.pct_potentiel,
         sous_densite=EXCLUDED.sous_densite, sdp_residuelle_m2=EXCLUDED.sdp_residuelle_m2,
         capacite_estimee=EXCLUDED.capacite_estimee, cause=EXCLUDED.cause,
         assiette_source=EXCLUDED.assiette_source, hauteur_source=EXCLUDED.hauteur_source,
         regles_non_modelisees=EXCLUDED.regles_non_modelisees,
         surface_terrain_m2=EXCLUDED.surface_terrain_m2,
         sdp_max_m2=EXCLUDED.sdp_max_m2, sdp_existante_m2=EXCLUDED.sdp_existante_m2,
         d_net_m2=EXCLUDED.d_net_m2,
         computed_at=now()""")


def compute_residuel_batch(session: Session, parcel_ids: list[int], run_seq: int,
                           log=None) -> dict:
    """Calcule et CACHE le résiduel dans le RUN `run_seq` (parcel_residuel_runs) pour alimenter
    le filtre carte ET le dataset M127.

    RESIDUEL-1 — le batch calcule sur l'assiette CLIPPÉE, le MÊME chemin que la fiche en ligne
    (`compute_residuel` n'a plus de variante non clippée). Un run neuf ne ferme donc plus en
    « rédhibitoire » une parcelle que la zone rouge d'un PPR ne touche que partiellement : elle
    reçoit la capacité de sa partie hors rouge, comme l'Étude de faisabilité.

    M135 — GARDE-FOU B.4 : écrire dans le run SERVI est une ERREUR (`ServedRunWriteError`), pas un
    warning. `compute_residuel()` (la LOGIQUE) reste byte-identique ; seul le chemin d'écriture
    change (run désigné à l'appel, jamais le servi).

    M125 (arbitrage Vic, Option 1) — le batch écrit TOUTES les parcelles, la vérité de chacune :
      · disponible → valeurs pleines, cause NULL (les lecteurs VIVANTS ne lisent que celles-ci) ;
      · non disponible → cause structurée + sdp 0 (vraie valeur : zone/enveloppe sans droits)
        ou NULL (hors_plu — réellement inconnaissable) ; taux/pct/sous_densite = NULL (sans objet
        hors constructible — le doute ne classe pas) ;
      · exception → COMPTÉE et LOGGÉE, jamais avalée (une exception muette = un manquant sans
        cause, même famille de défaut). Elle n'écrit rien (on ne devine pas une cause).
    Renvoie {"calcules", "causes": {cause: n}, "erreurs", "erreurs_detail": [(pid, msg)…]}."""
    from .residuel_runs import assert_writable
    assert_writable(session, run_seq)   # ERREUR (pas warning) si run_seq == run servi
    res = {"calcules": 0, "causes": {}, "erreurs": 0, "erreurs_detail": []}
    for pid in parcel_ids:
        try:
            r = compute_residuel(session, pid)
        except Exception as exc:  # noqa: BLE001 - une parcelle ne casse pas le lot, mais SE DIT
            res["erreurs"] += 1
            if len(res["erreurs_detail"]) < 20:
                res["erreurs_detail"].append((pid, f"{type(exc).__name__}: {exc}"))
            if log:
                log(f"  ⚠ résiduel parcel_id={pid} : {type(exc).__name__}: {exc}")
            continue
        if r.get("disponible"):
            rnm = r.get("regles_non_modelisees") or []
            # RESIDUEL-2 — scénario reconstruction : C_rebuild (sdp_max), E (sdp_existante) et le gain
            # SIGNÉ D_net = C − E (négatif quand la démolition perd de la SDP). Déjà calculés ici,
            # désormais persistés pour servir la reconstruction île entière.
            _cmax = r.get("sdp_max_m2")
            _eex = r.get("sdp_existante_m2")
            _dnet = (int(_cmax) - int(_eex)) if (_cmax is not None and _eex is not None) else None
            session.execute(_UPSERT, {
                "rs": run_seq, "p": pid, "t": r["taux_emprise_pct"], "pp": r["pct_potentiel"],
                "sd": r["sous_densite"], "sr": r["sdp_residuelle_m2"],
                "ce": r["capacite_estimee"], "cz": None, "asrc": r.get("assiette_source"),
                "hsrc": r.get("hauteur_source"),
                "rnm": (_json.dumps(rnm, ensure_ascii=False) if rnm else None),
                "sfc": r.get("surface_terrain_m2"),
                "cmax": _cmax, "eex": _eex, "dnet": _dnet})
            res["calcules"] += 1
            continue
        cause = r.get("cause") or "indetermine"
        if cause == "bati_non_ingere":     # panne d'environnement, pas un état de parcelle
            res["causes"][cause] = res["causes"].get(cause, 0) + 1
            continue
        session.execute(_UPSERT, {"rs": run_seq, "p": pid, "t": None, "pp": None, "sd": None,
                                  "sr": r.get("sdp_ecrite"), "ce": None, "cz": cause,
                                  "asrc": None, "hsrc": None, "rnm": None,
                                  "sfc": r.get("surface_terrain_m2"),
                                  "cmax": None, "eex": None, "dnet": None})
        res["causes"][cause] = res["causes"].get(cause, 0) + 1
    session.flush()
    return res


def compare_residuel_servi(session: Session, parcel_ids: list[int]) -> list[dict]:
    """M135 — READ-ONLY : compare le calcul FRAIS de `compute_residuel()` au run SERVI
    (vue `parcel_residuel`). Renvoie les écarts [{parcel_id, servi, frais}]. N'écrit RIEN —
    remplace l'ancien rapiéçage in-place de l'audit (la machine à mosaïque, lot 05/08).
    Un écart déclenche la règle de dette §1 (recalcul mesuré, run neuf)."""
    ecarts = []
    for pid in parcel_ids:
        try:
            d = compute_residuel(session, pid)
        except Exception:  # noqa: BLE001 - une parcelle ne casse pas la comparaison
            continue
        frais = d.get("sdp_residuelle_m2") if d.get("disponible") else d.get("sdp_ecrite")
        servi = session.execute(
            text("SELECT sdp_residuelle_m2 FROM parcel_residuel WHERE parcel_id=:p"),
            {"p": pid}).scalar()
        if frais != servi:
            ecarts.append({"parcel_id": pid, "servi": servi, "frais": frais})
    return ecarts


#: COHERENCE-FIX-1 (lot B) — seuil d'AFFICHAGE partagé (fiche, Comparer, Dossier, Copilote —
#: miroir front : format.ts PCT_CONSOMME_SEUIL) : au-delà, le chiffre exact n'apporte rien.
SEUIL_PCT_AFFICHAGE = 100   # FICHE-20-FIX-1 C14 — jamais plus de 100 % affiché


def fmt_pct_consomme(pct: float | int | None) -> str | None:
    """La PARTIE NOMBRE affichée d'un % de densité consommée : exacte jusqu'à 300, « > 300 »
    au-delà, None si absente (l'appelant écrit l'absence — jamais un 0)."""
    if pct is None:
        return None
    return "> 100" if float(pct) > SEUIL_PCT_AFFICHAGE else str(round(float(pct)))


# CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — le TAUX D'OCCUPATION DU GABARIT (emprise bâtie ÷ emprise
# constructible) reste calculé TEL QUEL en base : du bâti antérieur à la règle dépasse réellement
# le plafond d'emprise actuel (c'est une vérité, pas un bug de division). Mais AUCUN lecteur n'affiche
# jamais un pourcentage brut au-delà de 100 % — une SEULE fonction de rendu (miroir TS `fmtTauxEmprise`
# dans format.ts) que lisent fiche, Comparatif, Dossier, carte, filtres et Copilote.
# EXPORTS-FIX-3 LOT 3g — ce taux est l'OCCUPATION DU GABARIT (emprise bâtie ÷ emprise CONSTRUCTIBLE
# après reculs), PAS le taux d'emprise au sol ÷ terrain. RÉVISION (revue) : au-delà de 100 %, ne pas
# dire « occupe TOUTE l'emprise » — c'est trop absolu (le Gabarit peut laisser quelques m² ; ex. DK0208
# ~13 m²) et ce n'est pas l'emprise qui est le verrou mais les DROITS À BÂTIR : la surface de plancher
# autorisée est déjà consommée par le bâti existant. On nomme donc la vraie saturation (SDP/densité).
TAUX_EMPRISE_SATURE = ("Saturé : la surface de plancher autorisée est déjà consommée par le bâti "
                       "existant")


def fmt_taux_emprise(taux: float | int | None) -> str | None:
    """Rendu UNIQUE du taux d'occupation du gabarit : None si absent, le message « Saturé … »
    au-delà de 100 % (jamais un % brut, si grand soit-il), sinon « X % ». On compare la valeur
    ARRONDIE (celle servie) : ce qui s'arrondit à 100 reste « 100 % », 101+ devient « Saturé »."""
    if taux is None:
        return None
    arrondi = round(float(taux))
    return TAUX_EMPRISE_SATURE if arrondi > 100 else f"{arrondi} %"


def _libelle(taux: float | None, sdp_res: float, niveaux_reels: bool) -> str:
    # M36 Lot C (Q1, arbitrage Vic) : au-delà de 100 % on ne plafonne PAS et on ne déduit
    # RIEN (pas d'« antériorité probable ») — libellé factuel seul.
    # COHERENCE-FIX-1 (lot B) : taux None (dénominateur manquant) → on le DIT, jamais « 0 % ».
    if taux is None:
        etat = "taux d'emprise non calculable (emprise constructible inconnue)"
    elif taux > 100:
        # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) : au-delà de 100 %, jamais un % brut — le message
        # « Saturé … » unique (fmt_taux_emprise), le même que la fiche/Comparatif/carte/Copilote.
        etat = TAUX_EMPRISE_SATURE
    elif taux < 2:
        etat = "terrain nu — potentiel quasi intégral"
    else:
        etat = f"bâtie à ~{round(taux)} % de l'emprise constructible"
    suffix = "" if niveaux_reels else " (SDP résiduelle estimée — hauteur du bâti non ingérée)"
    return f"{etat} · SDP résiduelle ~{round(sdp_res)} m²{suffix}"
