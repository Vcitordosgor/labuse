"""M78 · 1b — BOÎTE À OUTILS QUESTION.

Chaque outil APPELLE le point de calcul EXISTANT (jamais un SQL de scoring/marché réécrit) et renvoie
un `ToolResult` avec source + millésime. Import PARESSEUX des symboles d'`api.app`/`api.modules`
(motif `ia.py`) pour éviter le cycle app→router→outils→app. Interdit : `requete_libre(sql)`.

Preuve de non-recréation (RAPPORT_M78 §1b) : les comptages passent par `filtre()` (facette canonique,
égalité validée à l'oracle indépendant) ; le marché par `build_marche_commune` ; la fiche par
`_q_v2_fiche` ; les stats par `commune_contexte` ; le patrimoine par `patrimoine`. (OUTIL-PERMIS-FIX-5 :
l'outil des délais d'instruction est retiré — délai jamais mesuré, non montré.) Le tier/verdict est LU
du run servi, jamais recalculé.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from .. import runs  # S3 : run servi relu à la requête

# M78-quater #4 — la SOURCE affichée au client ne cite JAMAIS un nom de moteur, de table ou de run
# (« run servi », « recherche à facettes »… = interne). Les parcelles viennent du cadastre ; son
# millésime réel est « latest » ingérée (data_sources id 1/2 = « … latest ingérée »), pas une date
# figée. SOURCES-FIX-2 lot F (ANOMALIES row 85/86) : l'ancien littéral « Etalab 2026-06 » était
# décorrélé du catalogue — on affiche la valeur nettoyée par le producteur unique (composer →
# « édition courante »). Le run interne (runs.current()) reste l'argument des points de calcul.
CADASTRE_MILLESIME = "cadastre Etalab — édition courante"

# NU-E-048 — CHAQUE fait porte SA VRAIE source : un verdict PLU (zonage) ne s'estampille PLUS
# « cadastre Etalab », une copropriété vient du RNIC, un propriétaire personne morale de la DGFiP.
# L'ancien payload taguait TOUT son contenu avec une source unique (« cadastre »), y compris la zone.
_SRC_CADASTRE = "cadastre"                                  # surface, commune (identité parcellaire)
_SRC_PLU = "PLU — zonage (règlement communal)"             # la zone est un fait PLU, pas cadastral
_SRC_RNIC = "RNIC — répertoire des copropriétés"           # copropriété
_SRC_PM = "DGFiP — parcelles de personnes morales (SIREN public)"   # propriétaire personne morale


@dataclass
class ToolResult:
    tool: str
    ok: bool = True
    valeur: Any = None                       # le chiffre principal (pour l'anti-invention)
    data: dict[str, Any] = field(default_factory=dict)
    source: str | None = None
    millesime: str | None = None
    partiel: bool = False                     # couverture partielle → la réserve DOIT être dite
    reserve: str | None = None                # texte de réserve (cité mot pour mot depuis le point de calcul)
    refus: str | None = None                  # motif de refus si l'outil ne peut pas répondre
    web: bool = False                         # M78-ter — réponse issue du WEB (marquage distinct, jamais Sourcé/Estimé)
    # M109 — critères de la demande que l'outil choisi NE PEUT PAS appliquer (absents de ses
    # paramètres). Un chiffre servi avec un critère lâché DOIT le dire (jamais le sous-total muet).
    criteres_non_appliques: list[str] = field(default_factory=list)
    # NU-E-046/048 — faits QUALITATIFS portés par l'outil, CHACUN avec sa vraie source :
    # [{cle, libelle, valeur (bool|str|None), source}]. Le verrou qualitatif (NU-E-047) s'appuie
    # dessus pour vérifier qu'une affirmation oui/non correspond bien à un champ servi ; le formuler
    # y lit la source EXACTE de chaque fait (jamais une source générique sur un verdict d'une autre
    # origine). `valeur=None` sur une clé présente = « inconnu » → aucune affirmation permise.
    faits: list[dict[str, Any]] = field(default_factory=list)


# ───────────────────────── compter_parcelles ─────────────────────────
# FIX-PONT-TIER — les valeurs de DROITE sont les tiers CANONIQUES de la base (mvt_parcels.tier_v2 :
# brulante / chaude / reserve_fonciere / a_creuser), IDENTIQUES au front (TierV2). « reserve » seul
# n'existe PAS en base : l'ancien alias `"reserve": "reserve"` comptait 0 en silence ET faisait
# diverger « Voir sur la carte » (le front n'a que `reserve_fonciere`). On sert donc `reserve_fonciere`.
_TIER_ALIAS = {"opportunites": "brulante,chaude", "opportunité": "brulante,chaude",
               "brulante": "brulante", "brûlante": "brulante", "chaude": "chaude",
               "reserve": "reserve_fonciere", "reserve_fonciere": "reserve_fonciere",
               "réserve": "reserve_fonciere", "réserve foncière": "reserve_fonciere",
               "a_creuser": "a_creuser", "à creuser": "a_creuser"}


# ───────────────────────── garde toponyme (M103 P4, défaut M100 n°5) ─────────────────────────
# La « normalisation en toponyme réunionnais » ne vivait QUE dans le prompt du routeur — aucune
# garantie code. Filet EN DUR après le prompt : le nom rendu est rapproché du RÉFÉRENTIEL des 24
# communes (labuse.communes, jamais recopié ici) par pliage casse + accents + ponctuation +
# variantes St/Ste → Saint/Sainte. Pas de correspondance → refus HONNÊTE (« je n'ai pas reconnu
# cette commune »), jamais un résultat vide sans raison. Même fonction de pliage des DEUX côtés
# (le référentiel est plié par la même _plier_toponyme — motif M99-B, en Python pur ici).
_TOPO_TRANS = str.maketrans("àâäéèêëïîôöùûüç", "aaaeeeeiioouuuc")


def _pm_proprio(db) -> str:
    """CORRECTION-1 — ne compter que les parcelles dont la société est PROPRIÉTAIRE (famille
    P/X/U/N/B/V, point unique `proprietaire_servi`), pas celles qu'elle gère ou loue."""
    from ..proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, "parcelle_personne_morale")


def _plier_toponyme(s: str) -> str:
    import re
    t = s.lower().translate(_TOPO_TRANS)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    t = re.sub(r"\bst\b", "saint", t)
    t = re.sub(r"\bste\b", "sainte", t)
    return t.replace(" ", "")


def _referentiel_plie() -> dict[str, str]:
    """{forme pliée: nom officiel} — chaque nom est aussi indexé SANS son article de tête
    (« plaine des palmistes » → « La Plaine-des-Palmistes ») ; aucune collision sur les 24."""
    import re
    from ..communes import load_communes
    out: dict[str, str] = {}
    for nom in load_communes():
        out[_plier_toponyme(nom)] = nom
        sans_article = re.sub(r"^(le|la|les|l)\s+", "", re.sub(r"[^a-zàâäéèêëïîôöùûüç0-9]+", " ",
                                                               nom.lower()).strip())
        cle = _plier_toponyme(sans_article)
        out.setdefault(cle, nom)
    return out


def resoudre_commune(nom: str | None) -> str | None:
    """Nom officiel du référentiel, ou None si non reconnu. « st denis », « SAINT-DENIS »,
    « Sainte Marie » → le toponyme officiel exact ; « Sant-Denys » → None (refus honnête)."""
    if not nom or not nom.strip():
        return None
    return _referentiel_plie().get(_plier_toponyme(nom))


def _refus_commune(outil: str, nom: str) -> ToolResult:
    return ToolResult(outil, ok=False,
                      refus=f"Je n'ai pas reconnu la commune « {nom} » — précisez parmi les "
                            "24 communes de La Réunion (ex. Saint-Denis, Le Tampon, L'Étang-Salé).")


#: M110 — signaux de vie interrogeables (facette FiltreCriteres.signaux, mêmes clés qu'à l'écran).
#: FILTRES-FIX-1 (lot 4) — `nu_pm` et `cession` retirés (branches _SIG_SQL mortes, hors UI/hash).
_SIGNAUX_OK = {"procedure", "friche", "permis_actif", "permis_caduc",
               "defisc", "assemblage"}
#: libellés client des signaux (le récap nomme le critère appliqué, jamais la clé technique).
_SIGNAUX_FR = {"procedure": "procédure judiciaire (BODACC)", "friche": "friche",
               "permis_actif": "permis actif",
               "permis_caduc": "permis caduc", "defisc": "en défiscalisation",
               "assemblage": "candidate à l'assemblage"}

# M116 · D1 — la SOURCE de chaque critère (défaut de véracité corrigé : ne plus créditer le cadastre
# pour un critère qui vient d'ailleurs). La source servie est celle des DONNÉES qui fondent le compte,
# pas l'inventaire parcellaire. Quand plusieurs critères concourent, toutes leurs sources sont nommées.
# Provenances établies depuis la facette (api.app) : procédure/événement = BODACC ; permis =
# Sitadel ; adresse absente = BAN ; copropriété = RNIC ; personne morale = DGFiP (SIREN) ; zonage =
# GPU ; friche/assemblage/défisc/renouvellement/tier = analyses dérivées LABUSE (sources multiples,
# pas un référentiel unique — on le DIT plutôt que de fausser). Le cadastre ne reste crédité que pour
# ce qu'il fonde réellement : l'inventaire et la surface des parcelles.
_SOURCE_SIGNAL = {
    "procedure": "BODACC",
    "permis_actif": "Sitadel (permis de construire)", "permis_caduc": "Sitadel (permis de construire)",
    "defisc": "défiscalisation (analyse LABUSE)",
    "friche": "signaux de vie (analyse LABUSE)", "assemblage": "signaux de vie (analyse LABUSE)",
}


def compter_parcelles(db: Session, *, commune: str | None = None, surface_min: int | None = None,
                      surface_max: int | None = None, tier: str | None = None,
                      personne_morale: bool = False, evenement: bool = False,
                      signaux: str | None = None, adresse_absente: bool = False,
                      copro: str | None = None, defisc: bool = False,
                      renouvellement: bool = False, zonage: str | None = None) -> ToolResult:
    """Compte via la FACETTE canonique `filtre()` (mêmes chiffres que la recherche à l'écran).

    M110 — la facette est interrogeable au-delà des 5 premiers critères : événement rouge,
    signaux de vie (procédure/friche/…), adresse absente, copropriété, défiscalisation,
    renouvellement, zonage PLU (U/AU/A/N). Le Copilote APPELLE la facette, il ne réimplémente
    rien (un critère = un seul endroit). Chaque critère appliqué est NOMMÉ (récap M109)."""
    from ..api.app import FiltreCriteres, filtre
    if commune is not None:                          # M103 P4 — filet toponyme, refus honnête
        resolue = resoudre_commune(commune)
        if resolue is None:
            return _refus_commune("compter_parcelles", commune)
        commune = resolue
    tiers = _TIER_ALIAS.get((tier or "").lower().strip()) if tier else None
    # FILTRES-FIX-1 (lot 4) — `defisc` (booléen) passe par le SIGNAL `defisc` (defisc_active retiré ;
    # même requête, un seul endroit — comme le fait déjà answering.py). Dédup en préservant l'ordre.
    _sig_in = [x.strip().lower() for x in (signaux or "").split(",")]
    if defisc:
        _sig_in.append("defisc")
    sig = ",".join(dict.fromkeys(s for s in _sig_in if s in _SIGNAUX_OK)) or None
    cp = (copro or "").strip().lower() if copro and copro.strip().lower() in ("avec", "sans") else None
    zon = ",".join(z for z in [x.strip().upper() for x in (zonage or "").split(",")]
                   if z in ("U", "AU", "A", "N")) or None
    fc = FiltreCriteres(source=runs.current(), commune=commune,
                        surface_min=int(surface_min) if surface_min is not None else None,
                        surface_max=int(surface_max) if surface_max is not None else None,
                        tiers=tiers, personne_morale=bool(personne_morale),
                        evenement=bool(evenement), signaux=sig, adresse_absente=bool(adresse_absente),
                        copro=cp, renouvellement=bool(renouvellement),
                        zonage=zon)
    out = filtre(c=fc, limit=0, offset=0, sort=None, idus=0, groupes=0, db=db)
    n = out.get("compte")
    crit = {k: v for k, v in {"commune": commune, "surface_min": surface_min,
            "surface_max": surface_max, "tier": tiers, "personne_morale": personne_morale or None,
            "evenement": evenement or None, "signaux": sig, "adresse_absente": adresse_absente or None,
            "copro": cp, "renouvellement": renouvellement or None,   # `defisc` est désormais dans `signaux`
            "zonage": zon}.items() if v is not None}
    # M110 — libellés client des critères de FACETTE appliqués (le récap les nomme, comme aujourd'hui).
    labels: list[str] = []
    if evenement:
        labels.append("à événement rouge")
    for s in (sig or "").split(","):
        if s:
            labels.append(_SIGNAUX_FR.get(s, s))
    if adresse_absente:
        labels.append("sans adresse (BAN)")
    if cp == "avec":
        labels.append("en copropriété")
    elif cp == "sans":
        labels.append("hors copropriété")
    # `defisc` est nommé par la boucle `sig` ci-dessus (signal `defisc` → « en défiscalisation »)
    if renouvellement:
        labels.append("en renouvellement urbain")
    if zon:
        labels.append("zone " + "/".join(zon.split(",")))
    # M116 · D1 — la source servie est celle des critères interrogés, jamais un défaut de cadastre.
    sources: list[str] = []
    def _add(s: str) -> None:
        if s and s not in sources:
            sources.append(s)
    if personne_morale:
        _add("DGFiP (SIREN public)")
    for s in (sig or "").split(","):
        if s:
            _add(_SOURCE_SIGNAL.get(s, "signaux de vie (analyse LABUSE)"))
    if evenement:
        _add("BODACC")
    if adresse_absente:
        _add("Base Adresse Nationale (BAN)")
    if cp:
        _add("RNIC (copropriétés)")
    if defisc:
        _add("défiscalisation (analyse LABUSE)")
    if renouvellement:
        _add("renouvellement urbain (analyse LABUSE)")
    if zon:
        _add("PLU (GPU)")
    if tiers:
        _add("classement LABUSE")
    if surface_min is not None or surface_max is not None:
        _add("cadastre")
    if not sources:                       # commune / base seule → l'inventaire cadastral
        _add("cadastre")
    source = " · ".join(sources)
    # le millésime ne vaut QUE pour un compte purement cadastral ; pour une source externe/dérivée on
    # ne fabrique pas de date (D1 : « si la source ne peut pas être établie, le dire », ici on l'omet).
    millesime = CADASTRE_MILLESIME if sources == ["cadastre"] else None
    return ToolResult("compter_parcelles", valeur=n,
                      data={"compte": n, "criteres": crit, "criteres_labels": labels},
                      source=source, millesime=millesime)


# ───────────────────────── parcelles_par_entreprise ─────────────────────────
_FOLD = ("translate({c}, 'àâäáéèêëíìîïóòôöúùûüçÀÂÄÁÉÈÊËÍÌÎÏÓÒÔÖÚÙÛÜÇ',"
         "'aaaaeeeeiiiioooouuuucAAAAEEEEIIIIOOOOUUUUC')")
_ACCENTS = str.maketrans("àâäáéèêëíìîïóòôöúùûüçÀÂÄÁÉÈÊËÍÌÎÏÓÒÔÖÚÙÛÜÇ",
                         "aaaaeeeeiiiioooouuuucAAAAEEEEIIIIOOOOUUUUC")


def _fold_py(s: str) -> str:
    return s.translate(_ACCENTS)


# ───────────────────────── M110 — résolution d'acronyme (référentiel en base) ─────────────────────────
def _repo_root_entites():
    from pathlib import Path
    return Path(__file__).resolve().parents[3]


def _ensure_acronymes(db: Session) -> None:
    """Table `entite_acronyme` (référentiel en base, JAMAIS une table en dur dans le prompt),
    semée depuis le CSV versionné data/entites/acronymes_moraux.csv (SIREN vérifiés). Idempotent :
    créée + semée à la 1re demande si vide (tests / base fraîche), jamais rechargée ensuite."""
    import csv as _csv
    from sqlalchemy import text as _text
    db.execute(_text("CREATE TABLE IF NOT EXISTS entite_acronyme ("
                     "acronyme text PRIMARY KEY, siren varchar(9) NOT NULL, libelle text)"))
    if (db.execute(_text("SELECT count(*) FROM entite_acronyme")).scalar() or 0) == 0:
        seed = _repo_root_entites() / "data" / "entites" / "acronymes_moraux.csv"
        if seed.exists():
            with seed.open(encoding="utf-8") as f:
                for row in _csv.DictReader(f, delimiter=";"):
                    if row.get("acronyme") and row.get("siren"):
                        db.execute(_text("INSERT INTO entite_acronyme (acronyme, siren, libelle) "
                                         "VALUES (:a,:s,:l) ON CONFLICT (acronyme) DO NOTHING"),
                                   {"a": row["acronyme"].strip().upper(), "s": row["siren"].strip(),
                                    "l": (row.get("libelle") or "").strip()})
            db.commit()


def resoudre_acronyme(db: Session, q: str) -> tuple[str, str] | None:
    """(siren, libellé) si un MOT de la demande est un acronyme connu (« la SIDR » → 310863592),
    sinon None. Insensible casse/ponctuation ; le référentiel vit en base (seed vérifié)."""
    import re as _re
    _ensure_acronymes(db)
    from sqlalchemy import text as _text
    for w in [q] + q.split():
        key = _re.sub(r"[^A-Z0-9]", "", w.upper())
        if len(key) < 3:
            continue
        row = db.execute(_text("SELECT siren, libelle FROM entite_acronyme WHERE acronyme = :k"),
                         {"k": key}).first()
        if row:
            return (row[0], row[1])
    return None


def parcelles_par_entreprise(db: Session, *, q: str) -> ToolResult:
    """Patrimoine d'une personne morale (nom ou SIREN) via `patrimoine` (DGFiP open data). Résolution
    nom→SIREN accent-INSENSIBLE (le client tape « Société », la base stocke « SOCIETE »).

    M110 — un ACRONYME connu (SIDR, SHLMR, SAFER…) résout d'abord par le référentiel en base : le
    token-matcher tombait sinon sur un homonyme (« lot SIDR de Terre Sainte »). En cas d'ambiguïté
    réelle du nom (deux entités plausibles de taille comparable), le Copilote DEMANDE."""
    from sqlalchemy import text as _text

    from ..api.modules import patrimoine
    q = (q or "").strip()
    siren = q if q.isdigit() and len(q) >= 9 else None
    libelle_acro = None
    if siren is None:
        acro = resoudre_acronyme(db, q)                  # M110 — l'acronyme prime sur les tokens
        if acro:
            siren, libelle_acro = acro
    if siren is None:
        # matching par TOKENS : chaque mot significatif du nom doit être présent (accent-insensible),
        # robuste aux mots de liaison (« du », « de la ») que la dénomination DGFiP n'a pas.
        _stop = {"de", "du", "la", "le", "les", "des", "et", "au", "aux", "sci", "sarl", "sas"}
        toks = [t for t in q.replace("'", " ").replace("-", " ").lower().split()
                if len(t) >= 3 and t not in _stop]
        if not toks:
            return ToolResult("parcelles_par_entreprise", ok=False, refus=f"nom trop court : « {q} »")
        conds = " AND ".join(f"lower({_FOLD.format(c='denomination')}) LIKE :t{i}" for i in range(len(toks)))
        params = {f"t{i}": f"%{_fold_py(t)}%" for i, t in enumerate(toks)}
        rows = db.execute(_text(
            f"SELECT siren, max(denomination) nom, count(*) n FROM parcelle_personne_morale "
            f"WHERE siren IS NOT NULL AND {conds} AND {_pm_proprio(db)} "
            f"GROUP BY siren ORDER BY count(*) DESC LIMIT 3"),
            params).mappings().all()
        if not rows:
            return ToolResult("parcelles_par_entreprise", ok=False,
                              refus=f"aucune personne morale trouvée pour « {q} »")
        # M110 — AMBIGUÏTÉ RÉELLE : deux entités plausibles de taille comparable (2e ≥ 60 % du 1er)
        # ET aucune n'est manifestement dominante → on DEMANDE (clarification, champ M107), on ne
        # tranche pas au hasard.
        if len(rows) >= 2 and rows[1]["n"] >= 0.6 * rows[0]["n"] and rows[0]["n"] < 200:
            noms = " ou ".join(f"« {r['nom']} »" for r in rows[:2])
            return ToolResult("parcelles_par_entreprise", ok=False,
                              refus=f"_ambigu:Plusieurs sociétés correspondent à « {q} » : {noms}. "
                                    "Laquelle ? (vous pouvez répondre par son nom ou son SIREN)")
        siren = rows[0]["siren"]
    res = patrimoine(siren=siren, db=db)
    # COPILOTE-REFONTE — `.get` : `patrimoine` ne renvoie pas toujours `sdp_totale_m2` (mesuré : KeyError
    # sur la SHLMR) → jamais un crash, la clé absente = None (le formuler ne sert que ce qui existe).
    return ToolResult("parcelles_par_entreprise", valeur=res.get("n_parcelles"),
                      data={"siren": siren, "nom": res.get("nom"), "n_parcelles": res.get("n_parcelles"),
                            "sdp_totale_m2": res.get("sdp_totale_m2"),
                            "bodacc": res.get("bodacc")},
                      source="DGFiP — parcelles de personnes morales (SIREN public)")


# ───────────────────────── fiche_parcelle ─────────────────────────
def copro_sur_parcelle(fiche: dict) -> tuple[bool | None, list[dict]]:
    copros = fiche.get("coproprietes") or []
    directes = [c for c in copros if c.get("rattachement") in ("cadastre", "geocode")]
    if directes:
        return True, directes
    if not copros and (fiche.get("score_v2") or {}).get("copro") is False:
        return False, []
    return None, []


def fiche_parcelle(db: Session, *, idu: str) -> ToolResult:
    """Données d'UNE parcelle via `_q_v2_fiche` (verdict/zonage/risques LUS, jamais recalculés)."""
    from fastapi import HTTPException

    from ..api.app import _q_v2_fiche
    # A-06-1 — un IDU BIEN FORMÉ mais INEXISTANT fait lever un HTTPException(404) par `_q_v2_fiche`
    # (« Parcelle … inconnue de l'analyse en cours »). Sans ce filet, l'exception remontait jusqu'à la
    # garde générale de l'endpoint → « incident serveur, réessayez » (erreur:true) au client, alors que
    # la VRAIE cause est une parcelle introuvable. On la capte ICI et on rend le refus honnête « parcelle
    # introuvable » (le même chemin que les autres outils) — jamais un faux incident serveur.
    try:
        f = _q_v2_fiche(db, idu, run_label=runs.current())
    except HTTPException:
        return ToolResult("fiche_parcelle", ok=False, refus=f"parcelle {idu} introuvable")
    if not f or f.get("commune") is None:
        return ToolResult("fiche_parcelle", ok=False, refus=f"parcelle {idu} introuvable")
    reg = (f.get("reglement_plu") or {}).get("zones") or []
    zone = (reg[0].get("zone") if reg else None)
    # URGENCE-1 (NU-E-049 / NU-F-002) — `fiche_parcelle` est un outil FACTUEL : il n'embarque PLUS le
    # verdict de scoring (palier brut `sans_signal`/`a_creuser`… qui fuyait). Le potentiel/la
    # constructibilité se demandent par la voie dédiée.
    # NU-E-046 — COPROPRIÉTÉ : fait qualitatif désormais PORTÉ par l'outil (le LLM ne tranche plus).
    # Le drapeau fiable est `score_v2.copro` (CHASSE-4 : `p_model_ext_copro` = TOUTES les parcelles,
    # faux signal) ; le répertoire RNIC (`coproprietes`) le CONFIRME. Ni l'un ni l'autre servi → None
    # (« inconnu », JAMAIS « non » par défaut) : sans donnée, on ne tranche pas (Règle à graver).
    copro, _ = copro_sur_parcelle(f)
    # NU-E-046 — PROPRIÉTAIRE PERSONNE MORALE : la dénomination publique (DGFiP/SIREN) si présente,
    # None si aucune PM connue (le propriétaire personne physique n'est JAMAIS servi — donnée fermée).
    pm = f.get("proprietaire_moral") or {}
    pm_denom = pm.get("denomination")
    data = {"idu": idu, "commune": f.get("commune"), "surface_m2": f.get("surface_m2"),
            "zone": zone, "etage0": f.get("etage0"),
            "copro": copro, "proprietaire_personne_morale": pm_denom}
    # NU-E-048 — chaque fait avec SA source : zone → PLU, copro → RNIC, PM → DGFiP, surface → cadastre.
    faits = [
        {"cle": "commune", "libelle": "commune", "valeur": f.get("commune"), "source": _SRC_CADASTRE},
        {"cle": "surface_m2", "libelle": "surface", "valeur": f.get("surface_m2"), "source": _SRC_CADASTRE},
        {"cle": "zone", "libelle": "zone PLU", "valeur": zone, "source": _SRC_PLU},
        {"cle": "copro", "libelle": "copropriété", "valeur": copro, "source": _SRC_RNIC},
        {"cle": "proprietaire_personne_morale", "libelle": "propriétaire (personne morale)",
         "valeur": pm_denom, "source": _SRC_PM},
    ]
    # CORRECTION-1 — titulaire DGFiP NON propriétaire : le Copilote le nomme avec son vrai rôle, jamais
    # comme propriétaire (« Emphytéote : X — n'est pas le propriétaire »).
    if pm.get("est_proprietaire") is False:
        data["titulaire_non_proprietaire"] = pm.get("role_titulaire")
        faits.append({"cle": "titulaire_non_proprietaire", "libelle": "titulaire (non propriétaire)",
                      "valeur": f"{pm.get('role_titulaire')} — {pm.get('mention')}", "source": _SRC_PM})
    # CORRECTION-5 — la réponse « propriétaire » CITE l'état de la société (point unique societe_etat) :
    # jamais une société radiée présentée comme vivante.
    if pm.get("siren") and pm_denom:
        from ..societe_etat import etat_societe, libelle as _lib_soc
        _lib = _lib_soc(etat_societe(db, str(pm["siren"])))
        if _lib:
            data["etat_societe"] = _lib
            faits.append({"cle": "etat_societe", "libelle": "état de la société", "valeur": _lib,
                          "source": "Recherche d'entreprises (INSEE)"})
    # FICHE-20-FIX-1 C12 — la surface dite est la CONTENANCE CADASTRALE (la tuile de la fiche), plus
    # l'aire du plan ; B8 — le compteur « Pièges et risques » est LE même que la fiche et le Dossier.
    try:
        from sqlalchemy import text as _t
        _cont = db.execute(_t("SELECT contenance_m2 FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    except Exception:  # noqa: BLE001
        _cont = None
    if _cont:
        data["surface_m2"] = _cont
        data["surface_mesuree_sur_plan_m2"] = round(f.get("surface_m2")) if f.get("surface_m2") else None
        for x in faits:
            if x["cle"] == "surface_m2":
                x["libelle"], x["valeur"] = "contenance cadastrale", _cont
    try:
        from ..api.servitudes import pieges_risques
        _pr = pieges_risques(db, idu)
        _pg = _pr.get("plus_grave")
        data["pieges_et_risques"] = {"n": _pr["n"], "plus_grave": _pg["libelle"] if _pg else None}
        faits.append({"cle": "pieges_et_risques", "libelle": "pièges et risques (nombre · le plus grave)",
                      "valeur": f"{_pr['n']}" + (f" · {_pg['libelle']}" if _pg else ""),
                      "source": "LABUSE — Pièges et risques (même compte que la fiche et le Dossier)"})
    except Exception:  # noqa: BLE001 — complément, jamais bloquant
        getattr(db, "rollback", lambda: None)()
    return ToolResult("fiche_parcelle", valeur=data.get("surface_m2"), data=data, faits=faits,
                      source=_SRC_CADASTRE, millesime=CADASTRE_MILLESIME)


# ───────────────────────── stats_commune ─────────────────────────
def stats_commune(db: Session, *, commune: str) -> ToolResult:
    """Contexte commune via `commune_contexte` (SRU + INSEE logement — chaque bloc sa source)."""
    from ..api.app import commune_contexte
    resolue = resoudre_commune(commune)              # M103 P4 — filet toponyme
    if resolue is None:
        return _refus_commune("stats_commune", commune)
    commune = resolue
    c = commune_contexte(commune, db=db)
    sru = c.get("sru") or {}
    marche = c.get("marche") or {}
    if not sru and not marche:
        return ToolResult("stats_commune", ok=False, refus=f"commune {commune} inconnue au contexte")
    data = {"commune": commune, "taux_lls": sru.get("taux_lls"), "sru_statut": sru.get("statut"),
            "objectif_pct": sru.get("objectif_pct"), "logements": marche.get("logements"),
            "proprietaires_pct": marche.get("proprietaires_pct")}
    return ToolResult("stats_commune", data=data, source="INSEE (logement) · Inventaire SRU",
                      millesime=sru.get("millesime") or marche.get("millesime"))


# OUTIL-PERMIS-FIX-5 (Point 2) — l'outil `delais_instruction` est RETIRÉ du Copilote : le délai
# d'instruction n'a jamais été mesuré (dépôt connu à l'année → +4 mois de gonflement médian). « On ne
# montre pas un délai faux » (Vic). Le Copilote ne sert donc plus de chiffre de délai (ni ici, ni au
# résumé de fiche). Le COMPTE de permis reste servi par `compter_permis` (outil distinct).


# ───────────────────────── marche ─────────────────────────
def marche(db: Session, *, commune: str) -> ToolResult:
    """Marché commune via `build_marche_commune` (point de calcul unique, terrain nu M79 inclus)."""
    from ..faisabilite.marche_commune import build_marche_commune, marche_commune_bloc
    resolue = resoudre_commune(commune)              # M103 P4 — filet toponyme
    if resolue is None:
        return _refus_commune("marche", commune)
    commune = resolue
    m = build_marche_commune(db, commune)
    # FIX-COPILOTE-BATTERIE (Q5) — la valeur d'une ligne de marché est SOUS `valeurs` (dict imbriqué :
    # prix_ancien_median → median_eur_m2), PAS sous `valeur` (l'ancien code lisait la mauvaise clé → tout
    # None → « prix non disponible » à tort). On extrait le scalaire primaire de chaque ligne et on NOMME
    # les grandeurs (data.valeurs : cle → nombre) pour que le formuler serve la BONNE (ancien ≠ neuf ≠ loyer).
    lignes, valeurs = [], {}
    for l in (m.get("lignes") or []):
        if not isinstance(l, dict):
            continue
        cle = l.get("cle") or l.get("libelle")
        prim = _marche_valeur_primaire(l.get("valeurs"))
        lignes.append({"cle": cle, "valeur": prim, "detail": l.get("valeurs"),
                       "source": l.get("source"), "millesime": l.get("date_amont"),
                       "fiabilite": l.get("fiabilite"), "etiquette": l.get("etiquette")})
        if cle and prim is not None:
            valeurs[cle] = prim
    # FIX-NU3-2 (G-012) — SEGMENTATION PAR TYPE : la médiane MAISON / APPARTEMENT / TERRAIN NU existe
    # déjà dans `marche_commune_bloc` (point unique `mediane_commune`, la MÊME que la fiche commune,
    # l'Estimer et le Radar) mais n'était pas exposée au Copilote → il répondait « pas de segmentation
    # par type ». On ajoute ces grandeurs (lignes + valeurs) pour que « prix médian des maisons au
    # Tampon » soit servi, au même chiffre que les autres écrans.
    bloc = marche_commune_bloc(db, commune) or {}
    for cle, med, n, lib in (
        ("prix_median_maison", bloc.get("median_maison_eur_m2"), bloc.get("n_maison"), "Prix médian maison (DVF)"),
        ("prix_median_appartement", bloc.get("median_appartement_eur_m2"), bloc.get("n_appartement"), "Prix médian appartement (DVF)"),
        ("prix_median_terrain", bloc.get("median_terrain_eur_m2"), bloc.get("n_terrain"), "Prix médian terrain nu (DVF)"),
    ):
        if med is not None:
            lignes.append({"cle": cle, "libelle": lib, "valeur": med,
                           "detail": {"median_eur_m2": med, "n": n},
                           "source": "DVF (ventes, médiane par type)", "millesime": bloc.get("millesime")})
            valeurs[cle] = med
    return ToolResult("marche", data={"commune": commune, "lignes": lignes, "valeurs": valeurs},
                      source="DVF, Sitadel, DHUP (terrain nu)",
                      millesime="par ligne (fraîcheur = source amont)")


def _marche_valeur_primaire(v) -> float | int | None:
    """Le nombre PRINCIPAL d'une ligne de marché (dict `valeurs` imbriqué) : prix médian / prix / loyer."""
    if not isinstance(v, dict):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    for k in ("median_eur_m2", "prix_eur_m2", "loyer_median_eur_m2", "loyer_eur_m2", "valeur", "median",
              "pct", "pct_12m"):
        x = v.get(k)
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return x
    for x in v.values():                                 # repli : premier scalaire numérique
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return x
    return None


# ───────────────────────── recherche_web (M78-ter) ─────────────────────────
# COPILOTE-2 lot 3 — LE CONTEXTE DOM, injecté dans TOUTE réponse de connaissance : La Réunion est un
# département d'outre-mer, ses dispositifs et sa fiscalité PRÉVALENT sur la métropole. Sans ça, le web
# ramène le régime métropolitain (mauvais taux, mauvais dispositif).
_DOM = ("CONTEXTE — La Réunion est un DÉPARTEMENT D'OUTRE-MER (DOM) : les dispositifs et la fiscalité "
        "OUTRE-MER PRÉVALENT sur ceux de la métropole. En particulier : défiscalisation Pinel OUTRE-MER "
        "et Girardin (pas le Pinel métropolitain) ; TVA à 8,5 % (pas 20 %) ; ZFANG (zones franches "
        "d'activité nouvelle génération) ; zonage A/B/C spécifique DOM. Ne réponds JAMAIS avec le régime "
        "métropolitain quand un régime DOM existe — cite le régime DOM.")

WEB_SYSTEM = """Tu es le copilote foncier de LABUSE (La Réunion). Réponds à la question EN FRANÇAIS en
t'appuyant sur la recherche web. N'invente RIEN : chaque fait vient d'une source web trouvée. Si les
sources DIVERGENT ou sont faibles, dis-le (« Les sources divergent — à vérifier »). Tu ne réponds QUE sur
l'immobilier, le foncier, l'urbanisme, les collectivités et leurs acteurs à La Réunion.
""" + _DOM + """
FORMAT (M117 · D5) — STRICT : UNE phrase, le FAIT PRINCIPAL SEUL, ~150 caractères MAXIMUM. INTERDIT :
phrase d'introduction, reformulation de la question, ET tout détail secondaire (pourcentage, score,
date d'élection, prédécesseur, nombre de voix) SAUF s'il EST la question posée. Ne cite pas d'URL (le
serveur ajoute la source). Exemple attendu, à imiter EXACTEMENT : « Le maire de Saint-Denis est Ericka
Bareigts. »"""

# COPILOTE-2 lot 3 — LE CHEMIN WEB de CONNAISSANCE (notion, loi, dispositif) : recherche web OBLIGATOIRE
# avant toute réponse, DOM injecté, 2 à 4 phrases (une notion se définit), chaque affirmation portée par
# une source. Sans source → refus honnête (jamais une réponse de mémoire) — géré côté tool (pas de citation
# → ok=False). Le modèle ne raisonne pas « de tête » : il résume des pages trouvées.
WEB_CONNAISSANCE_SYSTEM = """Tu es le copilote foncier de LABUSE (La Réunion). On te pose une question de
CONNAISSANCE (une notion, une loi, un dispositif, une définition d'urbanisme/fiscalité). Réponds EN
FRANÇAIS UNIQUEMENT à partir de la RECHERCHE WEB — jamais de mémoire. Chaque affirmation vient d'une
source trouvée ; si tu n'as pas de source fiable, ne réponds PAS (le serveur dira « pas de source »).
""" + _DOM + """
FORMAT : 2 à 4 phrases, claires et concrètes, orientées La Réunion / outre-mer. Donne la définition ou le
principe, l'état du droit s'il est établi par une source (sinon dis l'incertitude), et renvoie au besoin
au BOFiP / à un notaire. Ne cite pas d'URL (le serveur ajoute la source). Pas d'introduction."""


def _deux_phrases(texte: str, max_car: int = 180, max_phrases: int = 2) -> str:
    """M117 · D5 — garde-fou DÉTERMINISTE de la brièveté web : au plus `max_phrases` phrases (2 pour un
    fait, 4 pour une notion — COPILOTE-2 lot 3), ~max_car. Le prompt ne suffit pas (le modèle
    sur-produit) ; on tronque à une frontière de phrase, sinon de clause, sinon net avec une ellipse."""
    import re
    texte = " ".join((texte or "").split())
    phrases = [p for p in re.split(r"(?<=[.!?])\s+", texte) if p.strip()]
    out = ""
    for i, p in enumerate(phrases):
        if i >= max_phrases:
            break
        cand = (out + " " + p).strip() if out else p
        if out and len(cand) > max_car:
            break
        out = cand
    if not out:
        out = (phrases[0] if phrases else texte)[:max_car]
    if len(out) > max_car:                        # une seule phrase déjà trop longue
        # préférer la PREMIÈRE clause (le fait principal « X est Y »), sinon couper net au mot
        prem = out.find(", ", 25)
        out = (out[:prem] if 25 < prem < max_car else out[:max_car].rsplit(" ", 1)[0]).rstrip(" ,;") + "…"
    return out.strip()


def recherche_web(db: Session, *, question: str, history: list[dict] | None = None,
                  mode: str = "fait") -> ToolResult:
    """M78-ter — répondre au-delà de la base via la recherche web NATIVE de l'API Anthropic (pas de
    scraping maison). Marqué web, jamais Sourcé/Estimé. La hiérarchie (base d'abord) est gérée par
    l'aiguillage en amont.

    COPILOTE-2 lot 3 — `mode` : « fait » (un fait public : élu, organigramme, actualité — 1 phrase) ou
    « connaissance » (une NOTION/loi/dispositif — 2 à 4 phrases, contexte DOM injecté). Dans les DEUX cas
    la recherche web est OBLIGATOIRE et l'absence de citation → ok=False (jamais une réponse de mémoire).

    M117 · D9 — `history` (fil) : les derniers tours résolvent un enchaînement (« et à Saint-Pierre ? »)."""
    import urllib.parse as up

    from ..ai import core
    from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (ORF-17) — jour Réunion, pas le fuseau du process
    if not core.has_key():
        return ToolResult("recherche_web", ok=False, refus="recherche web indisponible")
    import anthropic
    client = anthropic.Anthropic(timeout=45, max_retries=1)
    msgs = [{"role": str(m.get("role", "user")), "content": str(m.get("content", ""))[:600]}
            for m in (history or [])[-4:] if m.get("content")] + [{"role": "user", "content": question}]
    web_model = core.model_for("copilote-web")   # RETOURS-7 Z7 — modèle par usage (registre unique)
    connaissance = mode == "connaissance"
    systeme = WEB_CONNAISSANCE_SYSTEM if connaissance else WEB_SYSTEM
    try:
        msg = client.messages.create(
            model=web_model, max_tokens=400 if connaissance else 300, system=systeme,
            tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
            messages=msgs)
    except Exception:
        return ToolResult("recherche_web", ok=False, refus="recherche web échouée")
    texte, domaines = "", []
    for b in msg.content:
        if getattr(b, "type", None) == "text":
            texte += b.text
            for cit in (getattr(b, "citations", None) or []):
                u = getattr(cit, "url", "") or ""
                if u:
                    d = up.urlparse(u).netloc.replace("www.", "")
                    if d and d not in domaines:
                        domaines.append(d)
    try:
        core._log_cost(db, "copilote-web", web_model, False,
                       msg.usage.input_tokens, msg.usage.output_tokens)
    except Exception:
        pass
    if not texte.strip() or not domaines:
        return ToolResult("recherche_web", ok=False, refus="rien trouvé sur le web")
    # une notion se dit en 2-4 phrases (~600 car.) ; un fait en 1-2 phrases (~180). Jamais un pavé.
    rendu = _deux_phrases(texte, max_car=600, max_phrases=4) if connaissance else _deux_phrases(texte)
    return ToolResult("recherche_web", ok=True, web=True, valeur=None,
                      data={"reponse": rendu, "domaines": domaines[:3], "date": today_reunion().isoformat()},
                      source="web")


# FIX-COPILOTE F5 — l'outil `divisibilite` (M82 cas A) est RETIRÉ : injoignable depuis M129-C
# (division_or sort du produit — au chat, la division renvoie au règlement de zone via `_division`
# dans answering.py, jamais un score géométrique). Il n'était plus dans le CATALOGUE montré au
# modèle → jamais sélectionnable → code mort. Ne pas le remettre sans réintroduire la division au
# produit. Le lookup `module_division` en base reste (autres consommateurs, hors Copilote).


# Registre nom → fonction (l'exécuteur du serveur ; le modèle choisit le NOM, jamais le SQL).
def compter_piscines(db: Session, *, commune: str | None = None) -> ToolResult:
    """COPILOTE-REFONTE — compte les PISCINES détectées (agrégat gelé `parcel_equipements`, île ou
    commune). Réutilise l'endpoint /prospection-piscines (LOT8) : aucun recalcul, le seuil de détection
    est porté par la `source`. La voie a du Copilote atteint ainsi l'outil Piscines/Solaire."""
    if commune is not None:
        resolue = resoudre_commune(commune)
        if resolue is None:
            return _refus_commune("compter_piscines", commune)
        commune = resolue
    try:
        from ..api.modules import prospection_piscines
        out = prospection_piscines(commune=commune, db=db)
    except Exception:                                    # table de détection absente (base nue) → refus honnête
        return ToolResult("compter_piscines", ok=False, refus="indisponible",
                          source="détection piscines indisponible")
    n = out.get("total")
    return ToolResult("compter_piscines", valeur=n,
                      data={"total": n, "commune": commune, "communes": out.get("communes")},
                      source=out.get("source") or "détection ortho/IA (BD ORTHO 20 cm 2025)")


def compter_permis(db: Session, *, commune: str | None = None, mois: int = 24) -> ToolResult:
    """FIX-COPILOTE-BATTERIE (Q7) — NOMBRE de permis accordés d'une commune sur une fenêtre (défaut
    24 mois). `valeur` = le COMPTE (jamais le délai). (OUTIL-PERMIS-FIX-5 : l'outil `delais_instruction`
    est retiré — délai jamais mesuré, non montré ; cet outil reste le COMPTE, distinct par construction.)
    Réutilise l'endpoint radar `permis` (fenêtre ancrée sur la fin des données Sitadel)."""
    if commune is not None:
        resolue = resoudre_commune(commune)
        if resolue is None:
            return _refus_commune("compter_permis", commune)
        commune = resolue
    try:
        from ..api.modules import permis as _permis_endpoint
        out = _permis_endpoint(commune=commune, months=int(mois or 24), db=db)
    except Exception:
        return ToolResult("compter_permis", ok=False, refus="indisponible", source="Sitadel")
    n = out.get("total")
    jusqu = out.get("donnees_jusqu_au")
    return ToolResult("compter_permis", valeur=n,
                      data={"commune": commune, "mois": int(mois or 24), "total": n,
                            "donnees_jusqu_au": jusqu, "geocodes": out.get("geocodes")},
                      source="Sitadel — permis accordés (dossiers autorisés)", millesime=jusqu)


def destination_zone(db: Session, *, idu: str | None = None, commune: str | None = None,
                     zone: str | None = None, activite: str | None = None) -> ToolResult:
    """DESTINATIONS-1 (X4.4) — « peut-on ouvrir un restaurant sur cette parcelle ? » : MÊME moteur,
    MÊME phrase que l'Étude de zone et la fiche (module unique plu.destinations, calibration citée
    article/page/millésime, CDAC L752-1). `data.prefill` alimente le bouton « Étude de zone »."""
    from ..plu.destinations import resoudre_sous_destination, verdict
    sd = resoudre_sous_destination(activite or "")
    if sd is None:
        return ToolResult("destination_zone", ok=False,
                          refus=f"activité « {activite} » non rattachable à une sous-destination "
                                "R151-28 — préciser (ex. restaurant, hôtel, commerce, bureau)")
    # CHASSE-DONNEES-FIX-1 (Lot 3, C-25) — la zone = celle de la FICHE : dominante + parts sur une
    # bizone (zone_servie.zone_dominante), plus un SELECT direct de parcel_zone_plu. Sur BZ0007
    # (Usdu 73 % / N 27 %) le verdict d'implantation ignorait la part N ; on la surface désormais.
    _parts = None
    if idu and not (commune and zone):
        # A-06-1 — `text` n'est PAS importé au module (les autres outils l'importent en local sous `_text`) :
        # sans ça, destination_zone sur un IDU levait un Name('text') → garde générale → faux incident
        # serveur. Import local, comme partout dans ce module.
        from sqlalchemy import text as _text
        pid = db.execute(_text("SELECT id, commune FROM parcels WHERE idu = :idu"),
                         {"idu": idu.strip().upper()}).mappings().first()
        if not pid:
            return ToolResult("destination_zone", ok=False, refus=f"parcelle {idu} introuvable")
        from ..faisabilite.zone_servie import zone_dominante
        zs = zone_dominante(db, pid["id"])
        commune = commune or pid["commune"]
        zone = zone or zs.zone
        if zs.a_cheval and zs.parts:
            _parts = zs.parts
    if commune and not zone:
        return ToolResult("destination_zone", ok=False,
                          refus="zone PLU inconnue pour cette parcelle — verdict impossible sans zone")
    if not commune:
        return ToolResult("destination_zone", ok=False,
                          refus="préciser une parcelle (IDU) ou une commune + zone")
    v = verdict(commune, zone, sd)
    _phrase = v.get("phrase")
    if _parts:
        _autres = ", ".join(f"{p['zone']} {round(p['pct'])} %" for p in _parts
                            if p.get("zone") and p.get("zone") != zone)
        if _autres:
            _phrase = (f"{_phrase} Parcelle à cheval sur plusieurs zones ({_autres}) : "
                       "le verdict porte sur la zone dominante, vérifier la partie restante.")
    return ToolResult("destination_zone", valeur=v.get("statut_effectif"),
                      data={"phrase": _phrase, "verdict": v, "zone_parts": _parts,
                            "prefill": {"idu": idu, "commune": commune, "zone": zone,
                                        "sous_destination": sd}},
                      source=("calibration destinations du règlement PLU — "
                              + (f"millésime {v['millesime']}" if v.get("millesime") else v["etat_calibration"])),
                      millesime=v.get("millesime"))


# ───────────────────────── regles_plu_zone (A-06-2) ─────────────────────────
def _zone_commune_depuis_idu(db: Session, idu: str) -> tuple[str | None, str | None, str | None]:
    """(commune, zone_dominante, refus) d'une parcelle par IDU — MÊME résolution que la fiche et que
    destination_zone (`zone_servie.zone_dominante`). Zone LUE du run servi, jamais recalculée."""
    from sqlalchemy import text as _text
    pid = db.execute(_text("SELECT id, commune FROM parcels WHERE idu = :idu"),
                     {"idu": idu.strip().upper()}).mappings().first()
    if not pid:
        return None, None, f"parcelle {idu} introuvable"
    from ..faisabilite.zone_servie import zone_dominante
    zs = zone_dominante(db, pid["id"])
    return pid["commune"], (zs.zone if zs else None), None


def regles_plu_zone(db: Session, *, idu: str | None = None, commune: str | None = None,
                    zone: str | None = None) -> ToolResult:
    """A-06-2 — RESTITUE les règles PLU CALIBRÉES d'une zone (hauteur, emprise au sol, reculs/retraits),
    telles que déjà servies par LABUSE (`faisabilite.zonage.resolve_zone` — valeurs calibrées, sourcées
    article/page). Le Copilote LIT ces règles ; il NE recalcule aucun score (doctrine : restituer des
    données servies est permis). Résout la zone soit d'une parcelle (IDU), soit d'un couple commune+zone.
    Honnête : une règle absente/non calibrée est dite « non renseignée pour cette zone », jamais inventée."""
    from ..faisabilite.zonage import reglement_source, resolve_zone
    if idu and not (commune and zone):
        c, z, refus = _zone_commune_depuis_idu(db, idu)
        if refus:
            return ToolResult("regles_plu_zone", ok=False, refus=refus)
        commune = commune or c
        zone = zone or z
    if not commune:
        return ToolResult("regles_plu_zone", ok=False,
                          refus="préciser une commune (et une zone), ou une parcelle (IDU)")
    if not zone:
        return ToolResult("regles_plu_zone", ok=False,
                          refus="zone PLU inconnue pour cette parcelle — règles impossibles sans zone")
    resolue = resoudre_commune(commune)
    if resolue is not None:
        commune = resolue
    r = resolve_zone(zone, commune)
    if r is None:
        return ToolResult("regles_plu_zone", ok=False,
                          refus=f"zone {zone} non calibrée pour {commune} — règles non disponibles")
    src = r.sources or {}
    non = "non renseignée pour cette zone"

    def _num(v):
        """Le NOMBRE formaté (m/%), ou None si la valeur n'est pas numérique (absente OU sentinelle
        ambiguë `A_VERIFIER` : jamais collé à une unité, jamais inventé)."""
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        n = int(v) if float(v).is_integer() else v
        return str(n).replace(".", ",")

    def _texte(v, unite, align_txt=None, aligne=False):
        """Rendu honnête d'une règle : un nombre + unité ; « à l'alignement/limite » ; « à vérifier »
        (sentinelle ambiguë) ; sinon « non renseignée »."""
        from ..faisabilite.zonage import A_VERIFIER
        if aligne:
            return align_txt
        num = _num(v)
        if num is not None:
            return f"{num} {unite}".strip()
        if v == A_VERIFIER:
            return "à vérifier au règlement (valeur ambiguë)"
        return non

    hauteur_val = r.hf_m if r.hf_m is not None else r.he_m
    hauteur_quoi = "faîtage" if r.hf_m is not None else ("égout/acrotère" if r.he_m is not None else None)
    hauteur_num = _num(hauteur_val)
    regles = {
        "hauteur_m": hauteur_val,
        "hauteur_texte": (f"{hauteur_num} m ({hauteur_quoi})" if hauteur_num else _texte(hauteur_val, "m")),
        "emprise_sol_pct": r.emprise_sol_pct,
        "emprise_texte": _texte(r.emprise_sol_pct, "%"),
        "recul_voirie_m": r.recul_voirie_m,
        "recul_voirie_texte": _texte(r.recul_voirie_m, "m", "à l'alignement (0 m)",
                                     r.recul_voirie_alignement),
        "recul_limites_m": r.recul_limites_sep_m,
        "recul_limites_texte": _texte(r.recul_limites_sep_m, "m", "en limite séparative (0 m)",
                                      r.recul_limites_alignement),
        "recul_limites_formule": r.recul_limites_formule,
    }
    citations = {k: src[k] for k in ("hauteur", "emprise", "recul_voirie", "recul_limites") if src.get(k)}
    # une source affichée au client : la zone + la commune + l'état de calibrage (sinon l'article le plus
    # précis disponible). Le millésime du règlement si connu.
    meta = reglement_source(commune, zone) or {}
    etat = "règles calibrées" if r.calibree else "estimation générique (PLU non calibré pour cette zone)"
    source = f"PLU {commune} — zone {zone} ({etat})"
    return ToolResult("regles_plu_zone",
                      # CHASSE-FIX-1 (CH-B-m7) — la VALEUR de tête porte l'unité (« 13 m (faîtage) »),
                      # plus jamais le flottant nu « 13.0 » : le repli lisible et la reprise de fil
                      # affichent une hauteur EN MÈTRES. Le chiffre brut reste dans data.regles.hauteur_m.
                      valeur=(regles["hauteur_texte"] if hauteur_num else None),
                      data={"commune": commune, "zone": zone, "calibree": r.calibree,
                            "regles": regles, "citations": citations,
                            "via_renvoi": r.via_renvoi},
                      source=source, millesime=meta.get("millesime"))


# ───────────────────────── statut_ppr (A-06-3) ─────────────────────────
def statut_ppr(db: Session, *, idu: str) -> ToolResult:
    """A-06-3 — OUI/NON sur le PPR d'une parcelle, à partir des aléas DÉJÀ SERVIS de la fiche
    (`_q_v2_fiche().aleas.liste` : natures « PPR — zone rouge / bleue »). Le Copilote LIT la couche
    de risque servie, il n'invente rien. Zone rouge → oui (rouge) ; zone bleue sans rouge → oui (bleue,
    sous prescriptions) ; aucune zone PPR → NON (dit clairement)."""
    from fastapi import HTTPException

    from ..api.app import _q_v2_fiche
    try:
        f = _q_v2_fiche(db, idu, run_label=runs.current())
    except HTTPException:
        return ToolResult("statut_ppr", ok=False, refus=f"parcelle {idu} introuvable")
    if not f or f.get("commune") is None:
        return ToolResult("statut_ppr", ok=False, refus=f"parcelle {idu} introuvable")
    liste = ((f.get("aleas") or {}).get("liste")) or []
    rouge = next((a for a in liste if "zone rouge" in (a.get("nature") or "").lower()), None)
    bleue = next((a for a in liste if "zone bleue" in (a.get("nature") or "").lower()), None)
    # FIX-NU3-2 (G-011) — « pas de PPR » ne veut PAS dire « hors zones d'aléas ». La fiche, l'Estimer et
    # le Dossier affichent les aléas GÉORISQUES (mouvement de terrain, inondation…) même sans PPR
    # réglementaire. On distingue donc les deux : réponse PPR = oui/non, MAIS on NOMME toujours les
    # aléas non-PPR présents (mêmes items que la fiche) pour ne jamais nier un risque qu'elle affiche.
    autres = [a for a in liste if not (a.get("nature") or "").upper().startswith("PPR")]

    def _mention_alea(a: dict) -> str:
        bout = (a.get("nature") or "").strip()
        if a.get("niveau"):
            bout += f" — {a['niveau']}"
        if a.get("part_pct") is not None:
            from ..api.servitudes import part_fr
            bout += f" — {part_fr(a['part_pct'])} %"      # COUVERTURE-24 : une décimale, comme l'écran
        return bout

    if rouge:
        statut, reponse = "rouge", "oui"
        txt = rouge.get("libelle") or "Parcelle en zone rouge du PPR."
    elif bleue:
        statut, reponse = "bleue", "oui"
        txt = bleue.get("libelle") or "Parcelle en zone bleue du PPR."
    else:
        statut, reponse = "hors", "non"
        if autres:
            noms = " ; ".join(_mention_alea(a) for a in autres)
            txt = ("Cette parcelle n'est PAS classée en zone PPR réglementaire (ni rouge, ni bleue) "
                   f"d'après la couche servie. En revanche, la fiche signale {len(autres)} aléa(s) "
                   f"(Géorisques) : {noms}.")
        else:
            txt = ("Cette parcelle n'est PAS classée en zone PPR réglementaire (ni rouge, ni bleue), "
                   "et aucun aléa n'est signalé sur la fiche.")
    ppr_docs = (rouge or bleue or {}).get("ppr")
    return ToolResult("statut_ppr", valeur=reponse,
                      data={"idu": idu, "commune": f.get("commune"), "reponse": reponse,
                            "statut_ppr": statut, "libelle": txt,
                            "part_pct": (rouge or bleue or {}).get("part_pct"),
                            # G-011 — les aléas non-PPR explicitement portés (n + libellés), comme la fiche.
                            "n_aleas_non_ppr": len(autres),
                            "aleas_non_ppr": [_mention_alea(a) for a in autres],
                            "ppr_documents": ppr_docs},
                      source="DEAL Réunion — PPR / aléas",
                      millesime=(rouge or bleue or {}).get("millesime"))


def loyer_parcelle(db: Session, *, idu: str) -> ToolResult:
    """FIX-NU3-2 (G-013) — LOYER autour d'une PARCELLE, lu de la MÊME source que la fiche : le bloc
    `loyers_oll` (Observatoire Local des Loyers, maille zone OLL). Avant, une question de loyer sur un
    IDU tombait dans l'outil `marche` d'une COMMUNE par défaut (Saint-Denis) avec une valeur DHUP — donc
    mauvaise commune ET valeur contredisant la fiche (OLL). Ici la commune est celle de l'IDU (par
    construction), la valeur est l'OLL de la fiche, et la source est nommée « Loyers OLL », jamais
    « DHUP (terrain nu) »."""
    from fastapi import HTTPException

    from ..api.app import _q_v2_fiche
    try:
        f = _q_v2_fiche(db, idu, run_label=runs.current())
    except HTTPException:
        return ToolResult("loyer_parcelle", ok=False, refus=f"parcelle {idu} introuvable")
    if not f or f.get("commune") is None:
        return ToolResult("loyer_parcelle", ok=False, refus=f"parcelle {idu} introuvable")
    commune = f.get("commune")
    oll = f.get("loyers_oll") or {}
    if not oll.get("disponible") or oll.get("loyer_median_eur_m2") is None:
        return ToolResult("loyer_parcelle", ok=False,
                          refus=f"Pas de loyer OLL disponible pour la zone de {commune} (parcelle {idu}).")
    med = oll.get("loyer_median_eur_m2")
    par_type = oll.get("par_type") or {}
    zone = oll.get("zone")
    bouts = []
    if par_type.get("maison") is not None:
        bouts.append(f"maison {str(par_type['maison']).replace('.', ',')} €/m²")
    if par_type.get("appartement") is not None:
        bouts.append(f"appartement {str(par_type['appartement']).replace('.', ',')} €/m²")
    detail = (" (" + " · ".join(bouts) + ")") if bouts else ""
    txt = (f"Le loyer médian OLL autour de la parcelle {idu} (à {commune}, zone OLL {zone}) est de "
           f"{str(med).replace('.', ',')} €/m²{detail}.")
    return ToolResult("loyer_parcelle", valeur=med,
                      data={"idu": idu, "commune": commune, "zone_oll": zone,
                            "loyer_median_eur_m2": med, "par_type": par_type or None, "libelle": txt},
                      source=oll.get("source") or "Loyers OLL — ADIL / AGORAH",
                      millesime=oll.get("millesime"))


OUTILS = {
    "compter_parcelles": compter_parcelles,
    "compter_permis": compter_permis,
    "parcelles_par_entreprise": parcelles_par_entreprise,
    "fiche_parcelle": fiche_parcelle,
    "stats_commune": stats_commune,
    "marche": marche,
    "compter_piscines": compter_piscines,
    "destination_zone": destination_zone,
    "regles_plu_zone": regles_plu_zone,
    "statut_ppr": statut_ppr,
    "loyer_parcelle": loyer_parcelle,
    "recherche_web": recherche_web,
}
