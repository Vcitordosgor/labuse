"""RADAR-HTML (Lot 1) — INGESTION d'une page HTML déposée par Vic.

Chemin d'entrée UNIQUE du Radar (remplace capture d'écran + agent vision). Enchaîne :
  parseur `html_next.analyser` (échec bruyant) → cohérence (Lot 2) → rattachement (Lot 3) →
  upsert IDEMPOTENT par list_id (MAJ + historisation des baisses de prix) → archivage du fichier.

Doctrine §2 : aucun réseau. `first_publication_date` fait foi (nouveauté / « repéré le ») ; `index_date`
ne sert QU'À constater une republication (Lot 5) — elle ne crée jamais d'annonce.

RADAR-DEPOT-2 — trois structures (cf. html_next) convergent ici, chaque enregistrement porte sa
PROVENANCE (`json_riche` / `dom_degrade`). RÈGLE DE FUSION (mandat D1) : le RICHE l'emporte toujours ;
le DÉGRADÉ ne fait que COMBLER les trous d'un bien riche déjà acquis — un passage en variante B n'efface
JAMAIS une donnée riche. La page d'annonce (D2) enrichit en plus des FAITS DÉCLARÉS (zone PLU, drapeaux).
"""
from __future__ import annotations

import hashlib
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import coherence, html_next, portails  # RADAR-2 (Lot 2) — plus de rattachement auto à l'ingestion
from .intake import resoudre_commune
from .tables import (EV_A_QUALIFIER, EV_BAISSE_PRIX, EV_DEPOT_HTML, EV_HAUSSE_PRIX, EV_NOUVELLE, depots_dir,
                     depots_dir_writable, enregistrer_fraicheur, journaliser)


class DepotStockageError(RuntimeError):
    """RADAR-RECETTE-1 D4 — l'archivage du dépôt a échoué à l'ÉCRITURE DISQUE. Le message NOMME le
    chemin fautif (jamais « réseau ou serveur ») : un échec d'écriture se cherche sur le disque."""

# colonnes de pige_faits alimentées depuis un enregistrement aplati (clé faits ← clé rec).
_FAITS_MAP = {
    "prix": "prix", "type_bien": "type", "pieces": "pieces", "surface_hab": "surface_hab",
    "surface_terrain": "surface_terrain", "dpe_classe": "dpe_classe", "ges_classe": "dpe_ges",
    "particulier_pro": "owner_type", "annee_construction": "annee_construction",
    "etat_bien": "etat_bien", "taxe_fonciere": "taxe_fonciere", "prix_m2": "prix_m2",
    "chauffage": "chauffage", "owner_siren": "owner_siren",
}


def _archiver(html: str, nom_fichier: str | None) -> tuple[str, str]:
    """Écrit le HTML DÉPOSÉ dans le répertoire privé d'archivage (content-addressed par hash — un même
    fichier n'est pas dupliqué sur disque). Retourne (chemin, hash). Ne sert jamais le web."""
    h = hashlib.sha256(html.encode("utf-8")).hexdigest()
    d = depots_dir()
    d.mkdir(parents=True, exist_ok=True)
    chemin = d / f"{h}.html"
    if not chemin.exists():
        chemin.write_text(html, encoding="utf-8")
    return str(chemin), h


def _badge_baisse(db: Session, bien_id: int, rec: dict, commune: str) -> None:
    """RADAR-AUTO-1 (Lot A) — le badge « Baisse de prix » affiché par le portail (parsé mais jusqu'ici
    JETÉ, cf. RADAR-AUDIT-1) est conservé comme ÉVÉNEMENT. C'est un INDICE daté (jamais un historique
    de prix : sur une annonce dégradée on n'a pas l'ancien prix). Dédup par bien + jour : un même badge
    revu chaque soir ne crée qu'un événement par jour."""
    if not rec.get("baisse_badge"):
        return
    from ..tz import today_reunion
    journaliser(db, EV_BAISSE_PRIX, f"Baisse de prix (badge portail) — bien #{bien_id} ({commune})",
                detail="badge « Baisse de prix » affiché sur l'annonce (indice daté, pas d'ancien prix connu)",
                lien=rec.get("url"), dedup=f"pige:baisse-badge:{bien_id}:{today_reunion().isoformat()}")


SEUIL_VARIATION_PRIX = 0.01   # RADAR-AUTO-1 (Lot C) — variation < 1 % = bruit d'arrondi, pas un signal


def _maj_prix(db: Session, bien_id: int, ancien, nouveau) -> None:
    """Historise un CHANGEMENT de prix (pige_prix_historique) ; au-delà de ±1 % (SEUIL_VARIATION_PRIX),
    journalise EV_BAISSE_PRIX (le plus actionnable) OU EV_HAUSSE_PRIX. RADAR-AUTO-1 (Lot C) : la hausse
    est désormais un événement à part entière, et une micro-variation sous le seuil reste historisée
    (traçabilité) mais NE déclenche PAS d'événement (anti-bruit)."""
    if ancien is None or nouveau is None or nouveau == ancien:
        return
    # SOURCES-FIX-4 §3.5 — idempotent dans la journée : la même variation déjà historisée aujourd'hui
    # n'est pas réinsérée (62 lignes identiques en local, 217 en prod, dont 16-17 par bien le 06/10/2026).
    n = db.execute(text(
        "INSERT INTO pige_prix_historique (bien_id, ancien_prix, nouveau_prix) "
        "SELECT :b, :a, :n WHERE NOT EXISTS (SELECT 1 FROM pige_prix_historique "
        "  WHERE bien_id = :b AND date_constat = current_date AND ancien_prix = :a AND nouveau_prix = :n)"),
        {"b": bien_id, "a": ancien, "n": nouveau}).rowcount
    if not n:
        return
    if ancien <= 0 or abs(nouveau - ancien) / ancien < SEUIL_VARIATION_PRIX:
        return
    if nouveau < ancien:
        journaliser(db, EV_BAISSE_PRIX, f"Baisse de prix — bien #{bien_id}",
                    detail=f"{ancien} € → {nouveau} €", dedup=f"pige:baisse:{bien_id}:{nouveau}")
    else:
        journaliser(db, EV_HAUSSE_PRIX, f"Hausse de prix — bien #{bien_id}",
                    detail=f"{ancien} € → {nouveau} €", dedup=f"pige:hausse:{bien_id}:{nouveau}")


# ── RADAR-FIX-1 (1) — « MÊME BIEN, NOUVEAU NUMÉRO » ────────────────────────────────────────────────
# Deux annonces sont le MÊME bien physique — donc le nouveau numéro (list_id) rejoint le bien existant au
# lieu de créer un doublon — si :
#   A. même commune ∧ même type ∧ surface pertinente à ±2 % ∧ prix à ±3 % ; OU
#   B. même position de QUARTIER (source 'city' + même district) ∧ même surface EXACTE (prix libre : une
#      re-publication à prix changé garde son identité).
# La règle est écrite UNE fois (`_est_meme_bien`) et servie à l'ingestion ET au rejeu sur base.
TOL_PRIX_FUSION = 0.03        # ±3 % sur le prix (règle A)
TOL_SURFACE_FUSION = 0.02     # ±2 % sur la surface pertinente (règle A)


def _surface_pertinente(type_bien, surface_hab, surface_terrain):
    """La surface qui identifie le bien : terrain pour un terrain, habitable sinon (à défaut, la seule
    renseignée) — même choix que `veille._surface_pertinente`."""
    if type_bien == "terrain":
        return surface_terrain
    return surface_hab if surface_hab is not None else surface_terrain


def _f(x):
    """Coercition sûre en float (les surfaces sortent en Decimal, le prix en int)."""
    return None if x is None else float(x)


def _est_meme_bien(cand: dict, *, type_bien, prix, surface_hab, surface_terrain, source_position,
                   district, exact_only: bool = False) -> bool:
    """`cand` (bien existant : type_bien, prix, surface_hab, surface_terrain, source_position, district)
    est-il le MÊME bien physique que l'annonce décrite ? La commune est déjà garantie identique par
    l'appelant. Il faut TOUJOURS le même type et une surface pertinente des DEUX côtés.

    La règle du mandat (surface ±2 %, prix ±3 % ; ou quartier + surface exacte) est HARDENÉE contre le
    sur-dédoublonnage des petits copropriétés — deux F2 de ~53 m² à ~150 k€ dans des quartiers différents
    ne sont PAS le même bien (mesuré : 3 faux positifs sur la base). Donc :
      · valeurs EXACTES (prix ET surface) → même bien, où qu'il soit (signal le plus fort) ;
      · sinon, la TOLÉRANCE ±2 %/±3 % n'est accordée QUE si le QUARTIER corrobore (même `district`) ;
      · règle B du mandat : même quartier (position 'city' + même district) ∧ surface EXACTE (prix libre).
    Une position 'city' de leboncoin est fortement bruitée (points d'un même bien à plusieurs km) — on ne
    s'appuie donc PAS sur la distance lat/lng, mais sur le libellé de quartier.

    RADAR-4 (E-040) — `exact_only` : ne retenir QUE l'identité exacte (prix ET surface), le signal le plus
    fort et sans faux positif mesuré. C'est le dédoublonnage servi AVANT la garde provenance/à-qualifier :
    deux annonces du même bien sur deux portails (ou une annonce à qualifier) ne font qu'un bien."""
    if type_bien is None or cand.get("type_bien") != type_bien:
        return False
    surf = _f(_surface_pertinente(type_bien, surface_hab, surface_terrain))
    csurf = _f(_surface_pertinente(cand.get("type_bien"), cand.get("surface_hab"), cand.get("surface_terrain")))
    if surf is None or csurf is None:
        return False                                   # sans surface des deux côtés, on n'identifie rien
    prix, cprix = _f(prix), _f(cand.get("prix"))
    dist = (district or "").strip()
    cdist = (cand.get("district") or "").strip()
    meme_quartier = bool(dist) and dist == cdist
    exact_surf = surf == csurf
    exact_prix = prix is not None and cprix is not None and prix == cprix
    # valeurs exactes → même bien (position non requise) : seul critère quand `exact_only`.
    if exact_surf and exact_prix:
        return True
    if exact_only:
        return False
    # tolérance ±2 %/±3 % — SEULEMENT si le quartier corrobore (garde anti-faux-positif)
    if (meme_quartier and prix is not None and cprix and csurf
            and abs(csurf - surf) <= TOL_SURFACE_FUSION * csurf
            and abs(cprix - prix) <= TOL_PRIX_FUSION * cprix):
        return True
    # règle B — même quartier (position 'city') ∧ surface EXACTE, le prix a pu changer
    if source_position == "city" and cand.get("source_position") == "city" and meme_quartier and exact_surf:
        return True
    return False


def bien_meme_physique(db: Session, commune: str, rec: dict, *, exact_only: bool = False) -> int | None:
    """Cherche dans la commune un bien existant qui EST le même bien physique que `rec` (cf.
    `_est_meme_bien`). Retourne le bien le plus ANCIEN (date de 1ʳᵉ publication), ou None. Corpus Radar
    petit → filtrage en Python, une seule implémentation de la règle. `exact_only` (RADAR-4, E-040) =
    identité exacte prix+surface seulement (dédoublonnage inter-portails / à-qualifier)."""
    cands = db.execute(text(
        "SELECT b.bien_id, b.type_bien, b.source_position, b.district, f.prix, f.surface_hab, "
        "       f.surface_terrain "
        "FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id "
        "WHERE b.commune = :c "
        "ORDER BY b.date_premiere_saisie ASC NULLS LAST, b.bien_id ASC"), {"c": commune}).mappings().all()
    for cand in cands:
        if _est_meme_bien(dict(cand), type_bien=rec.get("type"), prix=rec.get("prix"),
                          surface_hab=rec.get("surface_hab"), surface_terrain=rec.get("surface_terrain"),
                          source_position=rec.get("source_position"), district=rec.get("district"),
                          exact_only=exact_only):
            return cand["bien_id"]
    return None


def _absorber(db: Session, survivant: int, absorbe: int) -> None:
    """Fusionne le bien `absorbe` dans `survivant` (le plus ancien) : ses NUMÉROS, prix, captures, clics
    et intérêts d'agence le rejoignent ; les trous de faits sont comblés ; si l'absorbé a été VU plus
    récemment, sa face vivante (statut, dates de re-vue, position, rattachement non-humain) et son prix
    courant l'emportent (prix précédent conservé dans l'historique). Le survivant garde toujours sa date
    de 1ʳᵉ publication. Puis l'absorbé est supprimé (ses faits partent en cascade)."""
    for tbl in ("pige_annonces", "pige_prix_historique", "pige_captures", "pige_clics",
                "pige_interets_agence"):
        db.execute(text(f"UPDATE {tbl} SET bien_id = :s WHERE bien_id = :a"), {"s": survivant, "a": absorbe})
    surv = db.execute(text(
        "SELECT b.statut, b.last_seen_at, b.rattachement_humain, f.prix "
        "FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id WHERE b.bien_id = :b"),
        {"b": survivant}).mappings().first()
    lose = db.execute(text(
        "SELECT b.statut, b.last_seen_at, b.date_derniere_confirmation, b.source_position, b.lat, b.lng, "
        "       b.zipcode, b.district, b.idu, b.rattachement_niveau, b.rattachement_confiance, "
        "       b.rattachement_etat, b.rattachement_pistes, b.rattachement_criteres, f.prix "
        "FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id WHERE b.bien_id = :b"),
        {"b": absorbe}).mappings().first()
    # combler les trous de faits du survivant avec les valeurs de l'absorbé (jamais écraser une valeur).
    champs = list(_FAITS_MAP)
    db.execute(text(
        f"UPDATE pige_faits s SET {', '.join(f'{c} = COALESCE(s.{c}, l.{c})' for c in champs)} "
        f"FROM pige_faits l WHERE s.bien_id = :s AND l.bien_id = :a"), {"s": survivant, "a": absorbe})
    # l'absorbé a-t-il été vu plus récemment ? Alors sa face vivante fait foi (le survivant garde sa date
    # de 1ʳᵉ publication, mais pas un statut/prix périmé).
    def _seen(r):
        return r.get("last_seen_at") or r.get("date_derniere_confirmation")
    if lose and surv and _seen(lose) is not None and (_seen(surv) is None or _seen(lose) > _seen(surv)):
        if (surv.get("prix") is not None and lose.get("prix") is not None
                and surv["prix"] != lose["prix"]):
            _maj_prix(db, survivant, surv["prix"], lose["prix"])  # prix précédent conservé (historique)
        db.execute(text(
            "UPDATE pige_biens SET statut = :st, last_seen_at = :ls, "
            " date_derniere_confirmation = COALESCE(:ddc, date_derniere_confirmation), "
            " source_position = COALESCE(:sp, source_position), lat = COALESCE(:lat, lat), "
            " lng = COALESCE(:lng, lng), zipcode = COALESCE(:zip, zipcode), "
            " district = COALESCE(:dist, district) WHERE bien_id = :b"),
            {"st": lose["statut"], "ls": lose["last_seen_at"], "ddc": lose["date_derniere_confirmation"],
             "sp": lose["source_position"], "lat": lose["lat"], "lng": lose["lng"],
             "zip": lose["zipcode"], "dist": lose["district"], "b": survivant})
        if not surv.get("rattachement_humain"):
            db.execute(text(
                "UPDATE pige_biens SET idu = :idu, rattachement_niveau = :niv, "
                " rattachement_confiance = :conf, rattachement_etat = :etat, "
                " rattachement_pistes = CAST(:pistes AS jsonb), "
                " rattachement_criteres = CAST(:crit AS jsonb) WHERE bien_id = :b"),
                {"idu": lose["idu"], "niv": lose["rattachement_niveau"], "conf": lose["rattachement_confiance"],
                 "etat": lose["rattachement_etat"],
                 "pistes": json.dumps(lose["rattachement_pistes"] or []),
                 "crit": json.dumps(lose["rattachement_criteres"] or []), "b": survivant})
    db.execute(text("DELETE FROM pige_biens WHERE bien_id = :a"), {"a": absorbe})


def fusionner_doublons_existants(db: Session, *, dry_run: bool = False) -> dict:
    """Rejoue la règle « même bien, nouveau numéro » sur TOUTE la base : les biens qui sont le même bien
    physique sont fusionnés (le plus ancien survit). Retourne {groupes, biens_fusionnes, paires}. En
    dry-run : calcule et rend le plan, n'écrit rien."""
    biens = db.execute(text(
        "SELECT b.bien_id, b.commune, b.type_bien, b.source_position, b.district, "
        "       f.prix, f.surface_hab, f.surface_terrain "
        "FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id "
        "ORDER BY b.date_premiere_saisie ASC NULLS LAST, b.bien_id ASC")).mappings().all()
    survivants: list[dict] = []
    paires: list[tuple[int, int]] = []
    for b in biens:
        bd = dict(b)
        match = next((s for s in survivants if s["commune"] == bd["commune"] and _est_meme_bien(
            s, type_bien=bd["type_bien"], prix=bd["prix"], surface_hab=bd["surface_hab"],
            surface_terrain=bd["surface_terrain"], source_position=bd["source_position"],
            district=bd["district"])), None)
        if match:
            paires.append((match["bien_id"], bd["bien_id"]))
        else:
            survivants.append(bd)
    if not dry_run:
        for survivant, absorbe in paires:
            _absorber(db, survivant, absorbe)
        db.commit()
    return {"groupes": len({s for s, _ in paires}), "biens_fusionnes": len(paires), "paires": paires}


def _ecrire_faits(db: Session, bien_id: int, rec: dict, *, insert: bool, combler: bool = False) -> None:
    # RADAR-RECETTE-1 D1a/D1b — `a_verifier` (champs IA « à vérifier », concept du chemin VISION) reste
    # NULL pour le chemin HTML : la donnée est structurée, aucun champ n'est incertain, et un champ
    # ABSENT n'est pas « à vérifier » (il se dit via `etiquettes`, il ne disqualifie pas). L'INCOHÉRENCE
    # (elle) part dans `a_qualifier` / `a_qualifier_motifs` (écrit par `_ecrire_bien`). Ne plus remplir
    # a_verifier pour tout le monde : c'était l'« initialisation qui remplit la colonne » (69/69 faux).
    incoming = {c: rec.get(src) for c, src in _FAITS_MAP.items()}
    champs = list(_FAITS_MAP)
    # RADAR-DEPOT-2 D1 — mode COMBLER (dégradé sur un bien déjà RICHE) : on ne remplit QUE les trous, on
    # ne descend jamais une valeur riche. La provenance reste `json_riche` (non touchée), le déclaratif
    # aussi. Hors combler, on écrase (riche fait foi ; dégradé neuf est écrit tel quel).
    if combler:
        existing = db.execute(text(
            f"SELECT {', '.join(champs)}, source_brute FROM pige_faits WHERE bien_id = :b"),
            {"b": bien_id}).mappings().first() or {}
        cols = {c: (existing[c] if existing.get(c) is not None else incoming[c]) for c in champs}
    else:
        cols = incoming
    etiquettes = {c: ("source" if cols[c] not in (None, "") else "absent") for c in champs}
    # provenance : posée par le riche et le dégradé-neuf ; JAMAIS abaissée en combler (on garde le riche).
    prov = None if combler else rec.get("provenance")
    # déclaratif (D2, page d'annonce seule) : posé quand présent, jamais effacé par un dépôt sans lui.
    decl = rec.get("declaratif")
    params = {**cols, "b": bien_id, "et": json.dumps(etiquettes),
              "brut": json.dumps(rec.get("brut") or {}), "prov": prov,
              "decl": json.dumps(decl) if decl is not None else None}
    if insert:
        colnames = ", ".join(champs)
        placeholders = ", ".join(f":{c}" for c in champs)
        db.execute(text(
            f"INSERT INTO pige_faits (bien_id, {colnames}, fraicheur_source, etiquettes, source_brute, "
            f" a_verifier, provenance, declaratif, valide_at) VALUES (:b, {placeholders}, 'publication', "
            f" CAST(:et AS jsonb), CAST(:brut AS jsonb), NULL, :prov, CAST(:decl AS jsonb), now())"), params)
    else:
        sets = ", ".join(f"{c} = :{c}" for c in champs)
        # source_brute & provenance en COALESCE quand combler (jamais écrasés par le dégradé) ; sinon posés.
        brut_sql = "COALESCE(source_brute, CAST(:brut AS jsonb))" if combler else "CAST(:brut AS jsonb)"
        prov_sql = "provenance" if combler else ":prov"
        db.execute(text(
            f"UPDATE pige_faits SET {sets}, etiquettes = CAST(:et AS jsonb), "
            f" source_brute = {brut_sql}, provenance = {prov_sql}, a_verifier = NULL, "
            f" declaratif = COALESCE(CAST(:decl AS jsonb), declaratif), "
            f" updated_at = now() WHERE bien_id = :b"), params)


def _ecrire_bien(db: Session, bien_id: int, rec: dict, ratt: dict, motifs: list[str]) -> None:
    """Met à jour la face BIEN. Position + à-qualifier : toujours. RATTACHEMENT : seulement si le
    client ne l'a PAS déjà tranché à la main (rattachement_humain) — son choix fait foi (Lot 2), une
    republication ne l'écrase jamais."""
    db.execute(text(
        """UPDATE pige_biens SET type_bien = :t, est_copro = :copro,
             source_position = :srcpos, lat = :lat, lng = :lng, zipcode = :zip, district = :district,
             a_qualifier = :aq, a_qualifier_motifs = CAST(:motifs AS jsonb)
           WHERE bien_id = :b"""),
        {"b": bien_id, "t": rec.get("type"), "copro": rec.get("type") == "appartement",
         "srcpos": rec.get("source_position"), "lat": rec.get("lat"), "lng": rec.get("lng"),
         "zip": rec.get("zipcode"), "district": (rec.get("district") or None),
         "aq": bool(motifs), "motifs": json.dumps(motifs)})
    db.execute(text(
        """UPDATE pige_biens SET idu = :idu, rattachement_niveau = :niv, rattachement_confiance = :conf,
             rattachement_etat = :etat, rattachement_pistes = CAST(:pistes AS jsonb),
             rattachement_criteres = CAST(:crit AS jsonb)
           WHERE bien_id = :b AND rattachement_humain = false"""),
        {"b": bien_id, "idu": ratt.get("idu"), "niv": ratt.get("niveau"), "conf": ratt.get("confiance"),
         "etat": ratt.get("etat"), "pistes": json.dumps(ratt.get("pistes") or []),
         "crit": json.dumps(ratt.get("criteres") or [])})


def _rattacher(db: Session, rec: dict, motifs: list[str]) -> dict:
    """RADAR-2 / RADAR-4 — le RATTACHEMENT AUTOMATIQUE est RETIRÉ, pour toutes les sources (décision Vic :
    trop peu d'annonces rattachables). L'ingestion ne rattache plus AUCUNE annonce à une parcelle : toute
    annonce entre `non_rattachee`. Le seul rattachement possible est le geste ADMIN « C'est cette parcelle »
    (rattachement_humain=true), que `_ecrire_bien` ne touche jamais (son UPDATE est gardé
    `rattachement_humain = false`). Il n'y a plus ni cascade de matching, ni calcul de pistes, ni rayon."""
    return {"etat": "non_rattachee", "niveau": "absent", "idu": None, "confiance": None,
            "pistes": [], "criteres": [], "motif": "rattachement automatique retiré (RADAR-4) — rattachement manuel en admin"}


def _confirmer_bien_existant(db: Session, bien_id: int, rec: dict, commune: str, list_id,
                             *, annonce_nouvelle: bool = False) -> None:
    """Re-vue PLEINE d'un bien existant (même list_id qu'avant, OU nouveau numéro d'un bien déjà connu) :
    cohérence, baisse/hausse de prix (prix précédent conservé), faits, face bien, confirmation. Le bien
    GARDE son statut (jamais retiree/vendue → active) et sa date de 1ʳᵉ publication (jamais réécrite)."""
    motifs = coherence.evaluer(rec, db)
    ratt = _rattacher(db, rec, motifs)
    # SOURCES-FIX-4 §3.5 — prix précédent : celui de CETTE annonce quand elle est déjà connue. Plusieurs
    # annonces (lots d'une même résidence, règle B) peuvent être rattachées au même bien : comparer au prix
    # du bien, réécrit par l'annonce voisine, fabriquait une fausse baisse/hausse à chaque passage (biens
    # 299/300 : 129 000 ↔ 235 000 et 246 000 ↔ 450 000, 33 fois en 4 min). Une annonce NOUVELLEMENT
    # rattachée (republication sous un nouveau numéro) se compare toujours au prix du bien.
    propre = None if annonce_nouvelle else db.execute(
        text("SELECT prix_vu FROM pige_annonces WHERE list_id = :l"), {"l": list_id}).scalar()
    ancien = propre if propre is not None else db.execute(
        text("SELECT prix FROM pige_faits WHERE bien_id = :b"), {"b": bien_id}).scalar()
    _maj_prix(db, bien_id, ancien, rec.get("prix"))
    # dates portail en COALESCE : un dépôt DÉGRADÉ (valeurs NULL) ne nulle jamais des dates riches acquises.
    db.execute(text(
        "UPDATE pige_annonces SET index_date = COALESCE(CAST(:idx AS timestamptz), index_date), "
        " expiration_date = COALESCE(CAST(:exp AS timestamptz), expiration_date), "
        " statut_portail = COALESCE(:sp, statut_portail), prix_vu = COALESCE(:p, prix_vu), "
        " date_saisie = now() WHERE list_id = :l"),
        {"idx": rec.get("index_date"), "exp": rec.get("expiration_date"),
         "sp": rec.get("statut_portail"), "p": rec.get("prix"), "l": list_id})
    _ecrire_faits(db, bien_id, rec, insert=False)
    _ecrire_bien(db, bien_id, rec, ratt, motifs)
    # republication = confirmation « toujours en vente » : repousse a_reverifier, statut redevient active
    # (jamais retiree/vendue — celles-ci ne se déduisent pas d'une republication).
    db.execute(text(
        "UPDATE pige_biens SET date_derniere_confirmation = now(), last_seen_at = now(), "
        " statut = CASE WHEN statut IN ('a_reverifier','en_vente_longue') THEN 'active' ELSE statut END "
        "WHERE bien_id = :b AND statut NOT IN ('retiree','vendue','retiree_sans_vente')"), {"b": bien_id})
    _badge_baisse(db, bien_id, rec, commune)


def _ingester_annonce(db: Session, rec: dict) -> str:
    """Upsert d'UNE annonce. Retourne 'nouvelle' | 'maj' | 'fusion' | 'hors_perimetre'. La dédup se fait
    d'abord par list_id (idempotence) ; à défaut, par bien PHYSIQUE (RADAR-FIX-1 : même bien, nouveau
    numéro) — sinon seulement, création."""
    resolu = resoudre_commune(rec.get("commune"))
    if not resolu:
        return "hors_perimetre"                     # hors des 24 communes → rien en base
    commune, _insee = resolu
    rec = {**rec, "commune": commune}               # nom officiel pour matcher parcels.commune
    degrade = rec.get("provenance") == html_next.PROV_DEGRADE
    list_id = rec.get("list_id")

    existing = db.execute(text(
        "SELECT a.bien_id, f.provenance FROM pige_annonces a JOIN pige_faits f ON f.bien_id = a.bien_id "
        "WHERE a.list_id = :l LIMIT 1"), {"l": list_id}).mappings().first()

    if existing is None:
        motifs = coherence.evaluer(rec, db)
        # RADAR-4 (E-040) — DÉDOUBLONNAGE EXACT, AVANT la garde À-QUALIFIER : deux annonces RICHES du MÊME
        # bien physique (commune ∧ type ∧ surface EXACTE ∧ prix EXACT) ne font qu'UN bien — y compris le
        # même bien sur DEUX portails (Leboncoin ↔ Bien'ici) ou une annonce À QUALIFIER (champs
        # contradictoires). L'ancien garde `not degrade and not motifs` laissait filer ces vrais doublons
        # (constat E-040, biens #284/#332). On garde l'exclusion DÉGRADÉ : la variante B (vignettes DOM) a
        # des faits trop pauvres pour une identité exacte fiable — elle reste isolée (chacune son bien).
        # RADAR-FIX-1 (1) — fusion TOLÉRANTE (±2 %/±3 % + quartier) : en plus réservée aux annonces COHÉRENTES.
        meme = None
        if not degrade:
            meme = bien_meme_physique(db, commune, rec, exact_only=True)
            if meme is None and not motifs:
                meme = bien_meme_physique(db, commune, rec)
        if meme is not None:
            db.execute(text(
                "INSERT INTO pige_annonces (bien_id, portail, url_sortante, list_id, "
                " first_publication_date, index_date, expiration_date, statut_portail) "
                "VALUES (:b, :p, :u, :l, CAST(:fpd AS timestamptz), CAST(:idx AS timestamptz), "
                " CAST(:exp AS timestamptz), :sp)"),
                {"b": meme, "p": portails.slug_pour_url(rec.get("url") or ""),
                 "u": rec.get("url"), "l": list_id, "fpd": rec.get("first_publication_date"),
                 "idx": rec.get("index_date"), "exp": rec.get("expiration_date"),
                 "sp": rec.get("statut_portail")})
            _confirmer_bien_existant(db, meme, rec, commune, list_id, annonce_nouvelle=True)
            return "fusion"
        ratt = _rattacher(db, rec, motifs)
        bien_id = db.execute(text(
            "INSERT INTO pige_biens (commune, statut, date_publication, last_seen_at) VALUES (:c, 'active', "
            " CAST(:fpd AS timestamptz)::date, now()) RETURNING bien_id"),
            {"c": commune, "fpd": rec.get("first_publication_date")}).scalar()
        db.execute(text(
            "INSERT INTO pige_annonces (bien_id, portail, url_sortante, list_id, "
            " first_publication_date, index_date, expiration_date, statut_portail) "
            "VALUES (:b, :p, :u, :l, CAST(:fpd AS timestamptz), CAST(:idx AS timestamptz), "
            " CAST(:exp AS timestamptz), :sp)"),
            {"b": bien_id, "p": portails.slug_pour_url(rec.get("url") or ""),
             "u": rec.get("url"), "l": list_id, "fpd": rec.get("first_publication_date"),
             "idx": rec.get("index_date"), "exp": rec.get("expiration_date"),
             "sp": rec.get("statut_portail")})
        db.execute(text("UPDATE pige_annonces SET prix_vu = :p WHERE list_id = :l"),
                   {"p": rec.get("prix"), "l": list_id})
        _ecrire_faits(db, bien_id, rec, insert=True)
        _ecrire_bien(db, bien_id, rec, ratt, motifs)
        if not motifs:
            journaliser(db, EV_NOUVELLE, f"Nouveau bien Radar — {commune}",
                        detail=f"bien #{bien_id} ({rec.get('type') or '?'}"
                               + (", dégradé" if degrade else "") + ")",
                        idu=ratt.get("idu"), lien=rec.get("url"), dedup=f"pige:nouvelle:{bien_id}")
        else:
            journaliser(db, EV_A_QUALIFIER, f"Annonce à qualifier — {commune}",
                        detail="; ".join(motifs)[:400], lien=rec.get("url"),
                        dedup=f"pige:aq:{list_id}")
        _badge_baisse(db, bien_id, rec, commune)
        return "nouvelle"

    # ── MISE À JOUR ──
    bien_id = existing["bien_id"]
    # RADAR-DEPOT-2 D1 — COMBLER : un dépôt DÉGRADÉ sur un bien déjà RICHE ne remplit que les trous et
    # n'efface RIEN (ni faits riches, ni position, ni rattachement, ni prix). Un passage en B est une
    # simple re-vue : on repousse la date de dernière vue, on ne rejoue ni le prix ni la cascade.
    combler = degrade and existing["provenance"] == html_next.PROV_RICHE
    if combler:
        _ecrire_faits(db, bien_id, rec, insert=False, combler=True)
        db.execute(text("UPDATE pige_annonces SET date_saisie = now() WHERE list_id = :l"), {"l": list_id})
        db.execute(text(
            "UPDATE pige_biens SET date_derniere_confirmation = now(), last_seen_at = now(), "
            " statut = CASE WHEN statut IN ('a_reverifier','en_vente_longue') THEN 'active' ELSE statut END "
            "WHERE bien_id = :b AND statut NOT IN ('retiree','vendue','retiree_sans_vente')"), {"b": bien_id})
        _badge_baisse(db, bien_id, rec, commune)
        return "maj"

    # riche-sur-tout, ou dégradé-sur-dégradé : mise à jour pleine (Lot 5 : republication = CONFIRMATION).
    # ENRICHISSEMENT B→A : un dépôt RICHE sur un bien dégradé remplit tout et le fait passer riche
    # (`_ecrire_faits` pose provenance=json_riche), et rejoue la cascade (il a désormais une position).
    _confirmer_bien_existant(db, bien_id, rec, commune, list_id)
    return "maj"


def ingester(db: Session, html: str, nom_fichier: str | None = None, *, archiver: bool = True) -> dict:
    """Ingestion complète d'un dépôt HTML. Reconnaît variante A (searchData), variante B (vignettes DOM,
    dégradé) et page d'annonce (D2, enrichissement). Lève html_next.NextDataError si aucune structure
    n'est reconnue (échec bruyant NOMMANT les trois chemins — jamais un « 0 annonce » silencieux).
    Retourne un compte-rendu (dont la PROVENANCE et le mode de dépôt)."""
    resultat = html_next.analyser(html)               # ← échoue BRUYAMMENT si structure absente/changée
    records = resultat["records"]
    provenance = resultat["provenance"]
    mode = resultat["mode"]
    # RADAR-RECETTE-1 D4 — vérifier l'accès EN ÉCRITURE du répertoire d'archivage AVANT toute écriture
    # base (comme le chemin captures stocke avant la base) : un échec disque se dit AVEC le chemin, et
    # rien n'entre en base. `depots_dir_writable()` ne lève jamais et NOMME le chemin.
    if archiver:
        ok, detail = depots_dir_writable()
        if not ok:
            raise DepotStockageError(detail)
    chemin, h = _archiver(html, nom_fichier) if archiver else ("(non archivé)", "")

    compte = {"nouvelle": 0, "maj": 0, "hors_perimetre": 0}
    etats: dict[str, int] = {}
    nb_aq = 0
    for rec in records:
        res = _ingester_annonce(db, rec)
        compte[res] = compte.get(res, 0) + 1

    # relecture des états réels en base pour le compte-rendu (source de vérité = ce qui est écrit).
    list_ids = [r.get("list_id") for r in records]
    rows = db.execute(text(
        "SELECT b.rattachement_etat, count(*) n, sum(CASE WHEN b.a_qualifier THEN 1 ELSE 0 END) aq "
        "FROM pige_biens b JOIN pige_annonces a ON a.bien_id = b.bien_id "
        "WHERE a.list_id = ANY(:ids) GROUP BY b.rattachement_etat"),
        {"ids": list_ids}).mappings().all()
    for r in rows:
        etats[r["rattachement_etat"] or "non_rattachee"] = r["n"]
        nb_aq += int(r["aq"] or 0)
    degrade_lbl = "dégradée (variante B)" if provenance == html_next.PROV_DEGRADE else \
        ("page d'annonce" if mode == "annonce" else "riche (variante A)")

    # RADAR-FIX-1 (1) — une FUSION (nouveau numéro d'un bien déjà connu) n'est PAS un bien neuf : elle
    # compte comme une MAJ pour le dépôt (nb_nouvelles ne compte que les vrais biens neufs), et est
    # exposée à part pour l'écran d'ingestion.
    nb_fusion = compte.get("fusion", 0)
    # ORF-09 (FIX-ORFEVRE-1) — IDEMPOTENCE RÉELLE du dépôt (état constaté : 19 lignes pige_depots
    # pour le MÊME hash). Un fichier (hash sha256) = UNE ligne de dépôt, tenue par l'index unique
    # `uq_pige_depots_hash` + ON CONFLICT DO NOTHING ; un re-dépôt reste une CONFIRMATION des annonces
    # (last_seen, dédup list_id — contrat Lot 5), mais ne fabrique plus ni 2ᵉ ligne de dépôt ni 2ᵉ
    # événement de journal le même jour (dédup event_log `pige:depot:<hash>` + jour, tenue en base).
    depot_id = db.execute(text(
        "INSERT INTO pige_depots (nom_fichier, hash, chemin_archive, nb_annonces, nb_nouvelles, "
        " nb_maj, nb_a_qualifier) VALUES (:nf, :h, :c, :na, :nn, :nm, :aq) "
        "ON CONFLICT (hash) WHERE hash <> '' DO NOTHING RETURNING id"),
        {"nf": nom_fichier, "h": h, "c": chemin, "na": len(records),
         "nn": compte["nouvelle"], "nm": compte["maj"] + nb_fusion, "aq": nb_aq}).scalar()
    deja_depose = depot_id is None and bool(h)
    if deja_depose:   # re-dépôt : on rend l'id du dépôt EXISTANT (confirmation, pas un dépôt neuf)
        depot_id = db.execute(text("SELECT id FROM pige_depots WHERE hash = :h ORDER BY id LIMIT 1"),
                              {"h": h}).scalar()
    enregistrer_fraicheur(db)
    journaliser(db, EV_DEPOT_HTML, f"Dépôt Radar HTML — {len(records)} annonces [{degrade_lbl}]",
                detail=f"{compte['nouvelle']} nouvelles, {compte['maj']} MAJ"
                       + (f", {nb_fusion} numéro(s) rattaché(s) à un bien connu" if nb_fusion else "")
                       + f", {nb_aq} à qualifier"
                       + (f", {compte['hors_perimetre']} hors périmètre" if compte["hors_perimetre"] else ""),
                dedup=f"pige:depot:{h[:16]}")
    db.commit()
    return {"depot_id": depot_id, "deja_depose": deja_depose, "nb_annonces": len(records),
            "nb_nouvelles": compte["nouvelle"], "nb_maj": compte["maj"] + nb_fusion,
            "nb_fusion": nb_fusion,
            "nb_hors_perimetre": compte["hors_perimetre"], "nb_a_qualifier": nb_aq,
            "etats": etats, "archive": chemin, "provenance": provenance, "mode": mode}
