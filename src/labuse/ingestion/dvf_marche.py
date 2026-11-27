"""LOT 1 (data-gap) — variables DVF par parcelle + médianes €/m² par secteur.

ÉTEND `dvf_mutations_parcelle` (géo-DVF 974 niveau parcelle, millésimes 2021-2025 — les
2014-2020 sont retirés de la distribution officielle, fenêtre glissante DGFiP ; le flag
« mutation > 20 ans » est donc INCALCULABLE, consigné au rapport). AUCUN scoring ici :
la dormance/vendabilité est déjà scorée par le Score V (famille D) — ce lot livre du
MARCHÉ (input direct de la future calculette de charge foncière).

Livrables :
 1. Vue `v_parcel_dvf_last` — par parcelle : dernière mutation (date, nature, valeur,
    prix/m² bâti, prix/m² terrain). ⚠ Caveat DVF standard : `valeur_fonciere` porte sur la
    MUTATION ENTIÈRE (toutes parcelles/lots confondus) — pour une mutation multi-parcelles,
    le prix/m² « de la parcelle » est celui de l'ENSEMBLE ; `multi_parcelles` l'expose.
 2. Table `dvf_secteur_medianes` — par SECTEUR CADASTRAL (insee+000+section, 10 car.) ×
    type de bien (maison / appartement / terrain / autre) : n ventes, médiane valeur,
    médiane €/m² (m² bâti pour maison/appartement, m² terrain pour terrain).
    Agrégation au grain MUTATION (une vente multi-lignes = 1 observation), mutation
    attribuée à chaque secteur qu'elle touche. Recalcul idempotent (TRUNCATE + INSERT).
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session



def ensure_dvf_views(engine) -> None:
    """Vue par parcelle — dernière mutation observée (fenêtre 2021-2025).

    CHASSE-FIX-1 (C02) — le €/m² se calcule sur la MUTATION ENTIÈRE, jamais « valeur totale
    ÷ surfaces d'UNE parcelle » (41 % des parcelles sont en mutation multi-parcelles : le
    ratio était faux par construction). Dénominateurs :
      · bâti  = somme des lignes DÉDUPLIQUÉES (id_parcelle, type_local, surface) sur TOUTES
        les parcelles de la mutation (les répétitions par nature_culture gonflaient ~9 %) ;
      · terrain = somme des terrains par parcelle (max par parcelle : la ligne répète le
        terrain de SA parcelle), sur toutes les parcelles de la mutation.
    `n_parcelles` est servi pour que les lecteurs écrivent « vente groupée (N parcelles) »."""
    with engine.begin() as c:
        c.execute(text(
            """
            CREATE OR REPLACE VIEW v_parcel_dvf_last AS
            WITH lignes_dedup AS (           -- 1 ligne par local réel (répétitions nature_culture ôtées)
              SELECT DISTINCT id_mutation, id_parcelle, type_local,
                     COALESCE(surface_reelle_bati,0) AS bati_l
              FROM dvf_mutations_parcelle
            ),
            bati_mutation AS (
              SELECT id_mutation, sum(bati_l) AS bati_m2 FROM lignes_dedup GROUP BY id_mutation
            ),
            terrain_parcelle AS (            -- le terrain est répété ligne à ligne : max PAR parcelle
              SELECT id_mutation, id_parcelle, max(COALESCE(surface_terrain,0)) AS terr_p
              FROM dvf_mutations_parcelle GROUP BY id_mutation, id_parcelle
            ),
            mutation_tot AS (
              SELECT id_mutation, count(*) AS n_parcelles, sum(terr_p) AS terrain_m2
              FROM terrain_parcelle GROUP BY id_mutation
            ),
            par_mutation AS (
              SELECT d.id_parcelle, d.id_mutation, d.date_mutation,
                     max(d.nature_mutation)                AS nature,
                     max(d.valeur_fonciere)                AS valeur,
                     max(bm.bati_m2)                       AS bati_m2,
                     max(mt.terrain_m2)                    AS terrain_m2,
                     max(mt.n_parcelles)                   AS n_parcelles,
                     max(mt.n_parcelles) > 1               AS multi_parcelles
              FROM dvf_mutations_parcelle d
              JOIN mutation_tot mt USING (id_mutation)
              LEFT JOIN bati_mutation bm USING (id_mutation)
              GROUP BY d.id_parcelle, d.id_mutation, d.date_mutation
            ),
            derniere AS (
              SELECT DISTINCT ON (id_parcelle) *
              FROM par_mutation ORDER BY id_parcelle, date_mutation DESC
            )
            SELECT id_parcelle AS idu, date_mutation, nature, valeur, multi_parcelles,
                   CASE WHEN bati_m2   > 0 THEN round(valeur / bati_m2)   END AS prix_m2_bati,
                   CASE WHEN terrain_m2 > 0 THEN round(valeur / terrain_m2) END AS prix_m2_terrain,
                   n_parcelles
            FROM derniere
            """))


DDL_MEDIANES = text(
    """
    CREATE TABLE IF NOT EXISTS dvf_secteur_medianes (
      secteur          varchar(10) NOT NULL,   -- insee + '000' + section (préfixe IDU)
      type_bien        varchar(16) NOT NULL,   -- maison | appartement | terrain | autre
      n_ventes         integer     NOT NULL,
      mediane_valeur   integer,
      mediane_prix_m2  integer,                -- €/m² bâti (maison/appart) ou terrain (terrain)
      fenetre          text        NOT NULL,
      computed_at      timestamptz NOT NULL DEFAULT now(),
      -- MARCHE-UNIQUE-1 (NU-E-032) — le MILLÉSIME DVF (max date de mutation) sur lequel le cache a été
      -- bâti : il lie le cache à la donnée source. `computed_at` dit QUAND on a calculé ; `millesime_dvf`
      -- dit SUR QUOI. Un cache dont `millesime_dvf` ≠ max(date_mutation) courant est PÉRIMÉ (vérifiable
      -- par `caches_marche_perimes`), même si `computed_at` est récent.
      millesime_dvf    date,
      PRIMARY KEY (secteur, type_bien)
    )""")


def compute_medianes_secteur(session: Session) -> dict:
    """Médianes €/m² par secteur × type de bien — grain MUTATION, ventes seules, idempotent.

    INJECTION-SOLIDE-2 — passe par `remplacer_servie` : le calcul écrit dans une STAGING, est contrôlé
    (non vide : si la source DVF a été vidée, on REFUSE et on garde l'ancienne table) puis échangé
    ATOMIQUEMENT. Plus de `TRUNCATE dvf_secteur_medianes` à vif (fenêtre où un lecteur voit une table
    vide). Table sans géométrie ; unicité (secteur, type_bien)."""
    from . import injection_sure

    def preparer(conn):
        conn.execute(DDL_MEDIANES)
        # NU-E-032 — migration douce d'une table préexistante (prod) sans la colonne millésime.
        conn.execute(text("ALTER TABLE dvf_secteur_medianes ADD COLUMN IF NOT EXISTS millesime_dvf date"))

    def charger(conn, staging):
        fenetre = conn.execute(text(
            "SELECT to_char(min(date_mutation), 'YYYY') || '–' || "
            "to_char(max(date_mutation), 'DD/MM/YYYY') FROM dvf_mutations_parcelle"
        )).scalar_one()
        # BÂTI (maison / appartement) + « autre », par secteur cadastral. Le TERRAIN est désormais
        # produit SÉPARÉMENT par la qualification unique (2ᵉ INSERT ci-dessous) — ici on EXCLUT donc
        # type_bien='terrain' (sa règle inline « bati=0 » laissait passer le local déclaré sans surface
        # et les actes multi-communes ; cf. FIX-4 LOT 1). Un acte terrain-candidat non qualifié (local
        # déclaré) ne tombe pas dans « autre » : il n'est pas priçable, il n'alimente aucune médiane.
        conn.execute(text(
        f"""
        INSERT INTO "{staging}"
          (secteur, type_bien, n_ventes, mediane_valeur, mediane_prix_m2, fenetre, millesime_dvf)
        WITH mutations AS (            -- 1 vente = 1 observation (toutes lignes agrégées)
          -- M101 B2 (arbitrage Vic) : « Vente terrain à bâtir » (995 actes) ENTRE dans la médiane
          -- TERRAIN — un acte qui se déclare terrain à bâtir EST une vente de terrain nu ; l'exclure
          -- jetait la donnée la plus qualifiée (écart mesuré ≤ +11 %/commune, AUDIT_M101 §B2). Les
          -- VTB portant du bâti (34/995) n'entrent NULLE PART (leur bâti n'est pas arbitré). VEFA /
          -- Échange / Adjudication / Expropriation restent EXCLUES (neuf → profil neuf_vefa dédié ;
          -- le reste = hors marché de gré à gré) : rien d'autre n'entre sans arbitrage.
          SELECT id_mutation,
                 max(valeur_fonciere)                 AS valeur,
                 sum(COALESCE(surface_reelle_bati,0)) AS bati_m2,
                 sum(terrain_par_parcelle)            AS terrain_m2,
                 bool_or(type_local = 'Maison')       AS a_maison,
                 bool_or(type_local = 'Appartement')  AS a_appart,
                 bool_or(nature_mutation = 'Vente terrain à bâtir') AS vtb
          FROM (SELECT id_mutation, valeur_fonciere, surface_reelle_bati, type_local, nature_mutation,
                       max(COALESCE(surface_terrain,0)) OVER (PARTITION BY id_mutation, id_parcelle)
                         / greatest(count(*) OVER (PARTITION BY id_mutation, id_parcelle), 1)
                         AS terrain_par_parcelle
                FROM dvf_mutations_parcelle
                WHERE nature_mutation IN ('Vente', 'Vente terrain à bâtir')) x
          GROUP BY id_mutation
        ),
        typees AS (
          SELECT id_mutation, valeur,
                 CASE WHEN a_maison THEN 'maison'
                      WHEN a_appart THEN 'appartement'
                      WHEN bati_m2 = 0 AND terrain_m2 > 0 THEN 'terrain'
                      ELSE 'autre' END AS type_bien,
                 CASE WHEN a_maison OR a_appart
                        THEN CASE WHEN bati_m2 > 0 THEN valeur / bati_m2 END
                      WHEN bati_m2 = 0 AND terrain_m2 > 0 THEN valeur / terrain_m2
                      END AS prix_m2
          FROM mutations WHERE valeur IS NOT NULL AND valeur > 1000   -- ventes à 1 € symbolique écartées
            AND (NOT vtb OR bati_m2 = 0)   -- M101 B2 : la VTB = terrain nu SEULEMENT, jamais le bâti
        ),
        secteurs AS (                   -- la mutation compte dans chaque secteur touché
          SELECT DISTINCT substring(d.id_parcelle FROM 1 FOR 10) AS secteur, t.*
          FROM typees t JOIN dvf_mutations_parcelle d ON d.id_mutation = t.id_mutation
          WHERE t.type_bien <> 'terrain'      -- FIX-4 LOT 1 : le terrain vient du CTE unique (2ᵉ INSERT)
        )
        -- FIX-7 LOT 1 — l'effectif `n_ventes` des MAISONS / APPARTEMENTS compte les ventes DANS les
        -- bornes (celles qui fondent la médiane €/m²), pas le total des actes (AT/AB : 7 utilisées sur 8
        -- → sous le seuil de 8). Même règle que le terrain (FIX-6) et la VEFA. `mediane_valeur` suit la
        -- même population. ('autre' n'a pas de médiane €/m² → n_ventes 0, médianes NULL : non diffusé.)
        SELECT secteur, type_bien,
               count(*) FILTER (WHERE prix_m2 IS NOT NULL AND prix_m2 BETWEEN 50 AND 20000),
               percentile_cont(0.5) WITHIN GROUP (ORDER BY valeur)
                 FILTER (WHERE prix_m2 IS NOT NULL AND prix_m2 BETWEEN 50 AND 20000)::int,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY prix_m2)
                 FILTER (WHERE prix_m2 IS NOT NULL AND prix_m2 BETWEEN 50 AND 20000)::int,
               :fenetre,
               (SELECT max(date_mutation) FROM dvf_mutations_parcelle)   -- NU-E-032 : millésime source
        FROM secteurs GROUP BY secteur, type_bien
        """), {"fenetre": fenetre})
        # TERRAIN NU par secteur — FIX-4 LOT 1 : MÊME qualification unique que tous les lecteurs du
        # terrain nu (`ACTE_TERRAIN_NU_CTE` : bâti=0, aucun local déclaré, une seule commune, surface =
        # somme des subdivisions distinctes). L'acte compte dans CHAQUE secteur cadastral qu'il touche
        # (`sect`). Lu par la fiche §8 / le Comparatif (`dvf_parcelle.secteur`) → plus de prix de section
        # admettant le local du témoin (2023-1315722, section IZ). Même borne/millésime que ci-dessus.
        from ..marche_dvf_commune import ACTE_TERRAIN_NU_CTE
        conn.execute(text(
        f"""
        INSERT INTO "{staging}"
          (secteur, type_bien, n_ventes, mediane_valeur, mediane_prix_m2, fenetre, millesime_dvf)
        WITH {ACTE_TERRAIN_NU_CTE},
        sect AS (SELECT DISTINCT substring(dm.id_parcelle FROM 1 FOR 10) AS secteur, dm.id_mutation
                 FROM dvf_mutations_parcelle dm
                 WHERE dm.nature_mutation IN ('Vente', 'Vente terrain à bâtir'))
        -- FIX-6 LOT 1 — l'EFFECTIF `n_ventes` (et `mediane_valeur`) ne comptent QUE les ventes qui
        -- entrent dans la médiane €/m² (ratio DANS les bornes [50 ; 20 000]), comme `mediane_prix_m2`.
        -- Avant : `count(*)` comptait TOUS les actes de la section → effectif faux (IZ 18 au lieu de 14)
        -- et seuil de diffusion franchi à tort (Comparer servait un prix fondé sur 1 vente, CD = 133/13).
        -- Le seuil appliqué par Comparer (api/app.py) porte sur ce `n_ventes` → désormais correct.
        SELECT s.secteur, 'terrain',
               count(*) FILTER (WHERE a.val / NULLIF(a.terr_tot, 0) BETWEEN 50 AND 20000),
               percentile_cont(0.5) WITHIN GROUP (ORDER BY a.val)
                 FILTER (WHERE a.val / NULLIF(a.terr_tot, 0) BETWEEN 50 AND 20000)::int,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY a.val / NULLIF(a.terr_tot, 0))
                 FILTER (WHERE a.val / NULLIF(a.terr_tot, 0) BETWEEN 50 AND 20000)::int,
               :fenetre,
               (SELECT max(date_mutation) FROM dvf_mutations_parcelle)
        FROM sect s JOIN acte_nu a USING (id_mutation)
        WHERE a.val > 1000 AND a.terr_tot > 0
        GROUP BY s.secteur
        """), {"fenetre": fenetre})

    injection_sure.remplacer_servie(
        session, table="dvf_secteur_medianes", preparer=preparer, charger_staging=charger,
        a_geometrie=False, dedup_cols=["secteur", "type_bien"], couverture_974_min=0,
        delta_max_pct=90.0, alerter=injection_sure.alerte_injection(
            "dvf_secteur_medianes", "DVF — médianes secteur"))
    session.flush()
    row = session.execute(text(
        "SELECT count(*), count(DISTINCT secteur), sum(n_ventes) FROM dvf_secteur_medianes")).one()
    return {"lignes": row[0], "secteurs": row[1], "ventes": int(row[2] or 0)}


NEUF_VEFA_FENETRE_ANS = 5   # RETOURS-11F M2 — fenêtre élargie 36→60 mois (mesuré 04/09/2026 : sur 36 mois
# 988 mutations VEFA dont 309 (31 %) à prix calculable ; à 60 mois 2 393 mutations dont 1 280 (53 %) — la
# fenêtre à 5 ans QUADRUPLE presque l'effectif exploitable et stabilise la médiane, sans inventer de prix
# (le €/m² reste la grandeur ; €/logement mélangerait les typologies). Au-delà de 60 mois le gain est
# marginal (120 mois : 1 502, +17 % seulement). La couverture pleine île reste impossible — 14/24 communes
# ont < 8 ventes VEFA même sur 5 ans : c'est l'état RÉEL du marché, pas un trou de données (hachure honnête).

VEFA_NATURE_SQL = "nature_mutation = 'Vente en l''état futur d''achèvement'"
# VEFA-1 (lots d'habitation) — le dénominateur d'un €/m² de LOGEMENT neuf ne somme QUE les lots
# d'habitation (appartement/maison). Le commercial/industriel et les dépendances (parking, cave)
# n'ont pas de prix habitable : les inclure diluait le €/m² d'une mutation mixte (mesuré : mutation
# 2022-1639750, 1 appart 104 m² + 2 locaux 314 m² → 1 508 €/m² au lieu de 6 061 €/m² habitable).
VEFA_LOTS_HABITATION = ("Appartement", "Maison")
# Fragment SQL de la liste des lots d'habitation (source unique VEFA_LOTS_HABITATION) : "'Appartement','Maison'".
VEFA_LOTS_HABITATION_SQL = ", ".join(f"'{t}'" for t in VEFA_LOTS_HABITATION)


def vefa_fenetre_predicat(col: str = "date_mutation") -> str:
    """VEFA-1 — LE prédicat de fenêtre VEFA, ANCRÉ sur la dernière vente VEFA observée (jamais now()).
    Le millésime géo-DVF est FIGÉ (2021-2025, fenêtre glissante DGFiP figée au dépôt) ; un `now() -
    5 ans` érodait silencieusement le vieux bord de la fenêtre à mesure que l'horloge avançait (au
    05/10/2026 il jetait déjà 336 mutations de janv.-sept. 2021, −14 % de volume brut, pour rien).
    On ancre donc sur max(date_mutation) des VEFA — exactement le principe que detail_commune applique
    déjà à son pivot 12 mois (« calé sur la DERNIÈRE VENTE observée, pas sur l'horloge système »).
    Fiche = table = carte lisent CE prédicat : une seule fenêtre, un seul endroit."""
    return (f"{col} >= ((SELECT max(date_mutation) FROM dvf_mutations_parcelle WHERE {VEFA_NATURE_SQL}) "
            f"- interval '{NEUF_VEFA_FENETRE_ANS} years')")


def neuf_vefa_commune(session: Session, insee: str) -> dict:
    """M101 B2 (arbitrage Vic) — le NEUF que l'ACTE déclare : médiane €/m² bâti des ventes
    « Vente en l'état futur d'achèvement » de la COMMUNE, fenêtre `NEUF_VEFA_FENETRE_ANS` (= 5 ans ;
    FIX-FINAL-1/NU-E-037 : la docstring disait « 3 ans » là où le code en applique 5). Jamais une inférence
    (DVF ne porte aucune année de construction — AUDIT_M101 §B1.2) ; le complément non-VEFA ne
    s'appelle JAMAIS « ancien ». Grain commune : la VEFA n'atteint le seuil que dans 11/24
    communes (§B1.3) — l'absence est un état normal du profil, dite, pas un trou. Le SEUIL
    d'effectif est appliqué par marche_service (config dvf_profils.yaml, un critère un endroit).
    Renvoie {n, mediane_prix_m2_bati|None, fenetre_ans}."""
    # RETOURS-11 C3 (diagnostic mesuré) — ~44 % des mutations VEFA ne portent AUCUNE surface d'habitation
    # (surface_reelle_bati NULL sur toutes leurs lignes, et dvf_mutation_detail sans Carrez : VEFA-1 a
    # vérifié que la Carrez ne récupère que ~6 cas) : à l'acte VEFA le bâti n'existe pas encore. Ces
    # mutations SANS surface restent EXCLUES du €/m² (prix non calculable, jamais inventé), mais comptées
    # dans le VOLUME réel (`n_total`) : la hachure honnête dit « peu de ventes » SEULEMENT quand le volume
    # est vraiment faible, pas quand seule la surface manque.
    #
    # VEFA-1 — deux correctifs à la source (voir docs/audit-2026-10/VEFA-1/VEFA-1.md) :
    #   · fenêtre ANCRÉE sur la dernière vente (vefa_fenetre_predicat), plus de now() glissant qui jetait
    #     ~336 mutations de 2021 sur un millésime pourtant figé 2021-2025 ;
    #   · dénominateur = surfaces des LOTS D'HABITATION seuls (VEFA_LOTS_HABITATION) — le commercial et
    #     les dépendances (parking) ne diluent plus le €/m² d'une mutation mixte, et une mutation
    #     multi-lots se calcule bien en valeur / SOMME des surfaces habitables (jamais / un seul lot,
    #     jamais éliminée).
    # OUTIL-COMMUNES-FIX-1 (à corriger 4) — SURFACES RÉPÉTÉES. `dvf_mutations_parcelle` répète chaque lot
    # bâti par nature_culture : un `sum(surface_reelle_bati)` groupé par mutation comptait le même lot
    # plusieurs fois (acte 2024-1190924 : 130 m² sur AM0318 sur deux lignes de cultures → 716 au lieu de 403).
    #
    # OUTIL-COMMUNES-FIX-2 #4 — DES LOTS DISTINCTS DE MÊME SURFACE NE SONT PAS DES DOUBLONS. Un `DISTINCT
    # (mutation, parcelle, type_local, surface)` écrasait deux lots réels identiques (acte 2021-1678474 :
    # lots 44, 65 ET 65 m² sur AS0305 → 109 au lieu de 174, d'où 7 018 au lieu de 4 397 €/m²). DVF ne porte
    # pas le numéro de lot ici, MAIS répète chaque lot une fois PAR nature_culture de la parcelle : la
    # surface bâtie réelle d'une (parcelle, type) = `sum(surfaces) / nombre de cultures distinctes`. Cela
    # dédoublonne la répétition par culture SANS fusionner deux lots de même surface (NULL compté comme une
    # culture via COALESCE). Médiane Saint-Denis 4 886 → 4 878, Saint-Pierre 4 952 → 4 931, Le Tampon 4 853 → 4 785.
    row = session.execute(text(f"""
        WITH perloc AS (
          SELECT id_mutation, id_parcelle, type_local, max(valeur_fonciere) AS valeur,
                 sum(COALESCE(surface_reelle_bati,0))::numeric
                   / greatest(count(DISTINCT COALESCE(nature_culture, '∅')), 1) AS bati_loc
          FROM dvf_mutations_parcelle
          WHERE code_commune = :insee
            AND {VEFA_NATURE_SQL}
            AND {vefa_fenetre_predicat()}
          GROUP BY id_mutation, id_parcelle, type_local),
        mut AS (
          SELECT id_mutation, max(valeur) AS valeur,
                 sum(bati_loc) FILTER (WHERE type_local IN ({VEFA_LOTS_HABITATION_SQL})) AS bati
          FROM perloc GROUP BY id_mutation)
        SELECT count(*) AS n_total,
               count(*) FILTER (WHERE bati > 0 AND valeur > 1000
                                AND valeur/bati BETWEEN 50 AND 20000) AS n,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY valeur/bati)
                 FILTER (WHERE bati > 0 AND valeur > 1000
                         AND valeur/bati BETWEEN 50 AND 20000) AS med
        FROM mut"""), {"insee": insee}).one()
    n_total, n = int(row[0] or 0), int(row[1] or 0)
    return {"n": n, "n_total": n_total,
            "mediane_prix_m2_bati": round(float(row[2])) if row[2] is not None else None,
            "fenetre_ans": NEUF_VEFA_FENETRE_ANS}
