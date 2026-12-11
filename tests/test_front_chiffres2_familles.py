"""FRONT-CHIFFRES-2 — gardes par famille (une valeur, un seul point de vérité).

Chaque famille remontée/déclarée pose ici son garde : le front ne code plus le chiffre, le back
le sert depuis la source unique. Grep de code (sans framework JS), sur le modèle de
test_front_chiffres_orphelins.py. Une régression (retour du littéral au front) fait échouer.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def test_f04_bornes_hors_marche_source_unique():
    """F04 — les bornes de vraisemblance « hors marché » (20000/8000/12000 €/m²) vivent dans UNE
    seule source, faisabilite/engine.py. DOCS-1 : le questionnaire/garde du Financier (qui servait
    `hors_marche_bornes` au front) a disparu avec le document ; la source unique du moteur demeure."""
    from labuse.faisabilite.engine import (
        MAX_COUT_CONSTRUCTION_M2, MAX_PRIX_BAILLEUR_M2, MAX_PRIX_SORTIE_M2)
    assert (MAX_PRIX_SORTIE_M2, MAX_COUT_CONSTRUCTION_M2, MAX_PRIX_BAILLEUR_M2) == (20_000.0, 8_000.0, 12_000.0)


def test_f14_radar_badges_nouveau_et_vente_longue_servis():
    """F14 — les badges « Nouveau » (< 2 j) et « En vente longue » (> 90 j) ne sont plus décidés au
    front : `nouveau` est servi à plat (seuil back SEUIL_NOUVEAU_J) et « en vente longue » se lit sur
    le `statut` du cycle back (SEUIL_VENTE_LONGUE_J) — un seul point de vérité, base Réunion."""
    from labuse.pige.cycle import SEUIL_NOUVEAU_J, SEUIL_VENTE_LONGUE_J
    assert (SEUIL_NOUVEAU_J, SEUIL_VENTE_LONGUE_J) == (2, 90)

    # le back sert `nouveau` à plat, avec le seuil interpolé (pas de littéral détaché)
    from labuse.pige import client
    assert "AS nouveau" in client._SELECT and f"- {SEUIL_NOUVEAU_J}) AS nouveau" in client._SELECT
    src_client = (ROOT / "src/labuse/pige/client.py").read_text(encoding="utf-8")
    assert '"nouveau": bool(r.get("nouveau"))' in src_client

    # le front LIT les décisions servies, ne recalcule plus j<2 / j>90
    re_ = (SRC / "components/radar/RadarEcran.tsx").read_text(encoding="utf-8")
    assert "const nouveau = b.nouveau" in re_
    assert "b.statut === 'en_vente_longue'" in re_
    assert "j < 2" not in re_ and "j > 90" not in re_, "seuil de badge recalculé au front (F14)"


def test_f31_blocb_zan_horizon_sans_defaut_fabrique():
    """F31 — la ligne ZAN ne fabrique plus un horizon d'épuisement de 99 ans quand il est absent
    (`?? 99`) : un horizon ABSENT est neutre (ton mint), jamais faussement « > 5 ans » via un 99
    inventé. OUT-COMMUNE-019 : le palier de COULEUR suit désormais le `statut` SERVI par l'API
    (« tension forte » ≤ 5 ans), plus un seuil `horizon < 5` re-dérivé au front (qui ne collait pas
    au ≤ 5 de l'API) — une seule source de palier."""
    bb = (SRC / "components/outils/blocB.tsx").read_text(encoding="utf-8")
    assert "?? 99" not in bb, "défaut 99 fabriqué revenu (F31)"
    assert "c.statut === 'tension forte'" in bb, "palier de couleur non aligné sur le statut API (OUT-COMMUNE-019)"
    assert "horizon != null && horizon < 5" not in bb, "seuil horizon re-dérivé au front revenu (doit lire le statut API)"


def test_f25_radar_corpus_jeune_servi():
    """F25 — le bandeau « corpus jeune » n'est plus décidé au front (`corpus_total < 40`) : le back
    sert le flag `corpus_jeune` (seuil SEUIL_CORPUS_JEUNE), le front le lit."""
    from labuse.pige.marche import SEUIL_CORPUS_JEUNE
    assert SEUIL_CORPUS_JEUNE == 40
    src = (ROOT / "src/labuse/pige/marche.py").read_text(encoding="utf-8")
    assert '"corpus_jeune": corpus_total < SEUIL_CORPUS_JEUNE' in src
    rm = (SRC / "components/outils/RadarMarche.tsx").read_text(encoding="utf-8")
    assert "const jeune = data.corpus_jeune" in rm
    assert "corpus_total < 40" not in rm, "seuil corpus recalculé au front (F25)"


def test_f01a_constructibilite_zone_servie_par_la_cascade():
    """F01a (réglementaire) — le verdict de constructibilité NEUVE n'est plus dérivé par regex front
    sur le libellé de zone : il vient de la CASCADE (moteur zone_servie, famille via
    labuse_zone_famille sur le subtype GPU), servi dans reglement_plu (zone_famille + constructible_neuf).
    Même valeur que le Pré-dossier et la garde SDP résiduelle — une seule vérité."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert "from ..faisabilite.zone_servie import zone_dominante" in app
    assert '"constructible_neuf"' in app and '"zone_famille"' in app

    # front : lit constructible_neuf, plus de regex de zone pour le verdict
    fiche = (SRC / "components/fiche/Fiche.tsx").read_text(encoding="utf-8")
    constr = (SRC / "components/fiche/constructibilite.tsx").read_text(encoding="utf-8")
    for f in (fiche, constr):
        assert "constructible_neuf === false" in f
        assert "/^(A(?!U)|N)/i.test(reglesZone)" not in f, "regex de zone (verdict) revenue au front"
    assert "/^(A|N)/i.test(reglesZone)" not in fiche, "regex bugguée /^(A|N)/ (AU flaggé) revenue"
    assert "zoneFamille === 'A'" in fiche and "zoneFamille === 'N'" in fiche  # libellés agricole/naturelle servis


def test_f21_a_cheval_servi():
    """F21 — le drapeau « à cheval » (aucune zone ≥ SEUIL_A_CHEVAL_PCT) vient de la cascade
    (reglement_plu.a_cheval), plus du seuil 0,9 recalculé au front sur les parts."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"a_cheval"' in app and "_zs.a_cheval" in app
    blocks = (SRC / "components/fiche/blocks.tsx").read_text(encoding="utf-8")
    assert "rp.a_cheval ??" in blocks


def test_f13_f29_paliers_da_servis():
    """F13/F29 — la pastille (Projets) et le badge (Outils) ne codent plus la correspondance
    palier→couleur : le back sert, par palier, le jeton DA + le ton + le libellé (source unique
    scoring/tiers_client, endpoint /vocabulaire/paliers). À la bascule q_v15 (bandes A/B/C/D), seul
    le back change ; pastille et badge suivent, une seule source."""
    from labuse.scoring.tiers_client import DOMAINE_PALIERS, PALIER_DA, paliers_da
    # chaque palier du domaine porte un jeton + un ton
    for code in DOMAINE_PALIERS:
        assert code in PALIER_DA and PALIER_DA[code]["jeton"] and PALIER_DA[code]["ton"]
    m = paliers_da()
    assert m["a_suivre"]["ton"] == "ambre" and m["sans_signal"]["ton"] == "neutre"
    assert m["a_suivre"]["chip"] == "À suivre"
    # l'endpoint existe
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '@app.get("/vocabulaire/paliers")' in app

    # F29 : le badge lit le ton servi, plus de correspondance hex→ton (tonDeCouleur supprimée)
    tb = (SRC / "components/outils/TierBadge.tsx").read_text(encoding="utf-8")
    assert "usePaliersDA" in tb and "servi?.ton" in tb
    assert "tonDeCouleur" not in tb, "correspondance hex→ton codée revenue au front (F29)"
    # F13 : la pastille lit le jeton servi, plus de TIER_DOT en dur
    pk = (SRC / "components/projets/ProjetKanban.tsx").read_text(encoding="utf-8")
    assert "palierDe(tier, paliers)" in pk
    assert "TIER_DOT" not in pk, "correspondance tier→couleur codée revenue au front (F13)"


def test_f10_marche_par_type_seuil_au_back():
    """F10 — le seuil de suffisance (n<5 → « — ») des médianes locales par type est appliqué au
    BACK (mon_secteur.SEUIL_N ; medianes_par_type renvoie None sous le seuil). Le front lit les
    médianes déjà filtrées, plus de `n >= 5` recalculé, et le terrain nu utilise la méthode
    canonique `_terrain_section` (par_type.terrain_nu)."""
    from labuse.api import mon_secteur
    assert mon_secteur.SEUIL_N == 8   # CHASSE-FIX-1 (C25) : seuil de référence unifié (yaml mediane_generique)
    m = (SRC / "components/fiche/marche.tsx").read_text(encoding="utf-8")
    assert "ms?.par_type?.terrain_nu ?? null" in m
    assert "n >= 5" not in m and "n_ventes >= 5" not in m, "seuil de suffisance recalculé au front (F10)"
    assert "const lm =" not in m


def test_f26_scoring_fraction_seuil_bas_servi():
    """F26 (décision Vic) — le seuil bas « sous 1/d → peu probable » n'est plus codé « 1/50 » dans
    le texte du front : il est servi depuis config/scoring_client.yaml (fraction_client
    seuil_bas_denominateur, endpoint /vocabulaire/scoring-fraction). Le VERDICT (fraction ou « — »)
    reste calculé UNE fois au serveur (fraction_humaine) → cohérent fiche/filtres/Dossier/Copilote,
    et suit une bascule de bandes (config)."""
    from labuse.scoring.fraction_client import seuil_bas_denominateur
    assert seuil_bas_denominateur() == 50
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '@app.get("/vocabulaire/scoring-fraction")' in app
    sv = (SRC / "components/outils/ScoringV2.tsx").read_text(encoding="utf-8")
    assert "getScoringFraction" in sv and "dPeuProbable" in sv
    assert "1/50" not in sv, "seuil « 1/50 » codé en dur revenu au front (F26)"
    # les DEUX autres surfaces affichées (fiche/filtres tooltip + modal scoring) suivent le config
    strings = (SRC / "lib/strings.ts").read_text(encoding="utf-8")
    assert "lunettes: (d = 50) =>" in strings and "corps: (d = 50, paliers" in strings
    assert "Sous 1/50," not in strings, "« 1/50 » affiché codé en dur dans strings.ts (F26)"
    # ECRANS-NOV-1 / RETOURS-19 (pt 9, décision Vic) — dans la liste brute, le tri factuel est le seul
    # bouton « Trier par surface » (sans « i ») : l'infobulle des « deux lunettes » a été RETIRÉE (sans
    # objet en mode factuel). ResultsSection ne consomme donc plus le seuil servi et ne doit coder
    # « 1/50 » nulle part. La règle « jamais 1/50 codé en dur » reste portée par les surfaces qui
    # l'affichent encore (ScoringV2 + strings.ts lunettes/corps + LeftPanel), lues depuis la config.
    rs = (SRC / "components/panel/ResultsSection.tsx").read_text(encoding="utf-8")
    assert "CLIENT.tri.lunettes" not in rs, "l'infobulle « deux lunettes » retirée en RETOURS-19 est revenue (F26)"
    assert "1/50" not in rs, "seuil « 1/50 » codé en dur dans ResultsSection (F26)"
    lp = (SRC / "components/panel/LeftPanel.tsx").read_text(encoding="utf-8")
    assert "CLIENT.algo.corps(sf?.seuil_bas_denominateur" in lp


def test_f01b_pente_bande_servie():
    """F01b — la bande de pente (plat/modérée/forte/très forte) n'est plus classée au front par des
    seuils 5/15/30° : le back sert `terrain.pente_bande` (fonction _pente_bande, vocabulaire cartes.gouv)."""
    from labuse.api.app import _pente_bande
    assert (_pente_bande(3), _pente_bande(8), _pente_bande(20), _pente_bande(40), _pente_bande(None)) == \
        ("plat", "modérée", "forte", "très forte", None)
    # FAISA-REGLES-1 (A-006) — la bande tient compte de la pente MAXIMALE : une falaise (max ≥ 30°) n'est
    # jamais « modérée » ; le terrassement lourd remonte au moins à « forte ». Jamais sous la moyenne.
    assert _pente_bande(14.9, 43.9, True) == "très forte"   # EY0173 : moy « modérée » mais pan à 43,9°
    assert _pente_bande(10.0, 31.0, False) == "forte"       # un pan ≥ 30° → au moins « forte »
    assert _pente_bande(3.0, 4.0, False) == "plat"          # terrain plat reste plat
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"pente_bande": _pente_bande(' in app and 'terrain.get("pente_max_deg")' in app
    fiche = (SRC / "components/fiche/Fiche.tsx").read_text(encoding="utf-8")
    assert "f.terrain?.pente_bande ?? undefined" in fiche
    assert "pente < 15" not in fiche and "penteDeg < 15" not in fiche, "bande de pente reclassée au front (F01b)"


def test_f27_succession_depot_muet_servi():
    """F27 — le signal « dépôt de comptes muet ≥ 3 ans → société en sommeil » n'est plus décidé au
    front (`depuis_ans >= 3`) : le back sert le flag `muet` à plat (seuil SEUIL_DEPOT_MUET_ANS)."""
    from labuse.api.modules import SEUIL_DEPOT_MUET_ANS
    assert SEUIL_DEPOT_MUET_ANS == 3
    src = (ROOT / "src/labuse/api/modules.py").read_text(encoding="utf-8")
    assert '"muet": depuis is not None and depuis >= SEUIL_DEPOT_MUET_ANS' in src
    su = (SRC / "components/outils/Successions.tsx").read_text(encoding="utf-8")
    assert "it.depot_comptes?.muet ?? false" in su
    assert "depuis_ans >= 3" not in su, "seuil sommeil recalculé au front (F27)"


def test_f32_permis_note_incoherence_servie():
    """F32 — la note d'incohérence dépôt/autorisation (seuil 1 mois) n'est plus calculée au front
    (lib/permis.ts supprimé) : le back la sert (miroir.permis_incoherence_note, source unique) dans
    /modules/permis ET l'historique_site (autour). Front lit `note_incoherence`."""
    from labuse.exports.miroir import permis_incoherence_note
    assert "modificatif" in permis_incoherence_note("2024-06-01", "2024-01-01")  # gap > 1 mois
    assert permis_incoherence_note("2024-01-10", "2024-01-01") == "dates incohérentes chez le producteur"
    for mod in ("api/modules.py", "api/site_voisinage.py"):
        assert '"note_incoherence": ' in (ROOT / "src/labuse" / mod).read_text(encoding="utf-8")
    assert not (SRC / "lib/permis.ts").exists(), "lib/permis.ts (fonction front dupliquée) doit être supprimé (F32)"
    for comp in ("components/outils/ModulePanel.tsx", "components/fiche/autour.tsx"):
        t = (SRC / comp).read_text(encoding="utf-8")
        assert "note_incoherence" in t and "permisIncoherenceNote" not in t


def test_f18_crm_relance_echeance_servie():
    """F18 — l'échéance de relance CRM (due aujourd'hui / échue) n'est plus décidée au fuseau du
    NAVIGATEUR : le back sert `relance_echeance` sur le jour Réunion (tz.today_reunion). Même verdict
    pour tous les clients."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"relance_echeance"' in app and "_today_reunion()" in app
    assert "from ..tz import today_reunion" in app
    k = (SRC / "components/crm/Kanban.tsx").read_text(encoding="utf-8")
    assert "e.relance_echeance" in k
    assert "toLocaleDateString('en-CA')" not in k and "todayISO" not in k, "échéance recalculée au fuseau navigateur (F18)"


def test_f28_taxe_zone_agricole_servie():
    """F28 — l'exonération « locaux agricoles » (zone A, hors AU) n'est plus décidée par une regex
    `/^A(?!U)/` sur le libellé : le prefill taxe sert la FAMILLE de zone (`zone_famille`), le front
    teste `=== 'A'` (même notion que la fiche §PLU, cf. F01a). OUTILS-REFONTE-1 (9c, correction) — les
    exonérations vivent dans le bloc « Options » replié ; le test reste valable."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"zone_famille": row["zone_fam"]' in app
    ta = (SRC / "components/outils/TaxeAmenagement.tsx").read_text(encoding="utf-8")
    assert "prefill.data?.zone_famille === 'A'" in ta
    assert "/^A(?!U)/i.test" not in ta, "regex de zone (exonération) revenue au front (F28)"


def test_f23_viabilisation_da_servie():
    """F23 — le badge de viabilisation (mot court + ton) n'est plus mappé au front (VIAB_MOT
    band→libellé/ton) : le back sert `mot`+`ton` (viabilisation.py BANDE_DA, source unique)."""
    from labuse.faisabilite.viabilisation import BANDE_DA, build_indicateur
    assert set(BANDE_DA) == {"confirmee", "probable", "incertaine", "lourde"}
    r = build_indicateur({"c100": 10, "zone_fam": "U", "voie10": True, "bati10": True, "bati30": True})
    assert r["mot"] and r["ton"]
    rx = (SRC / "components/fiche/reseaux.tsx").read_text(encoding="utf-8")
    assert "f.viabilisation.mot" in rx and "f.viabilisation.ton" in rx
    assert "const VIAB_MOT" not in rx, "table band→DA codée revenue au front (F23)"


def test_f12_monsecteur_sens_ecart_servi():
    """F12 — le MOT « sous » / « au-dessus » de la comparaison secteur↔commune n'est plus dérivé du
    signe au front : le back sert `ecart_commune.sens`. (La couleur, elle, reste présentation.)"""
    src = (ROOT / "src/labuse/api/mon_secteur.py").read_text(encoding="utf-8")
    assert '"sens": (None if not ep else "sous" if ep < 0 else "au_dessus")' in src
    ms = (SRC / "components/outils/MonSecteur.tsx").read_text(encoding="utf-8")
    assert "sb.ecart_commune.sens === 'sous'" in ms
    assert "ecart_commune.ecart_pct < 0 ? 'sous'" not in ms, "mot sous/au-dessus dérivé du signe au front (F12)"


def test_f02_charge_couvre_marche_servi():
    """F02 — le verdict « la charge couvre / est sous le prix du marché » n'est plus décidé au front
    (comparaison des deux €/m²) : le back sert `charge_couvre_marche`. (Le reste de F02 —
    couleurs ER≥50 %/PEB, signes, `<= 0` inhérents, step d'input — est présentation.)"""
    src = (ROOT / "src/labuse/api/modules.py").read_text(encoding="utf-8")
    assert '"charge_couvre_marche"' in src
    c = (SRC / "components/fiche/constructibilite.tsx").read_text(encoding="utf-8")
    assert "d.charge_couvre_marche" in c
    assert "Number(cf.par_m2_terrain) >= Number(d.terrain_zone_eur_m2)" not in c, "verdict charge/marché recalculé au front (F02)"


def test_f03_permis_coupure_et_sommeil_servis():
    """F03 — deux décisions du ModulePanel remontées au back (aucune valeur affichée ne change) :
    (1) la coupure « récent » (fenêtre de 24 mois ancrée sur la fin du flux Sitadel) est SERVIE
        (`coupure_recent`) au lieu d'être reconstruite au front ;
    (2) le verdict « société en sommeil » lit le flag servi `muet` (SEUIL_DEPOT_MUET_ANS, F27) au
        lieu de comparer `depuis_ans` à un seuil codé au front.
    Les sélecteurs de fenêtre (options/défauts) restent des contrôles de filtre (présentation)."""
    mods = (ROOT / "src/labuse/api/modules.py").read_text(encoding="utf-8")
    assert '"coupure_recent"' in mods and "interval '24 months'" in mods
    assert '"muet"' in mods and "SEUIL_DEPOT_MUET_ANS" in mods
    mp = (SRC / "components/outils/ModulePanel.tsx").read_text(encoding="utf-8")
    # (1) OUTIL-PERMIS-FIX-1 (LOT 1) — le front consomme l'ÉTAT DE CYCLE servi par le back (`etat_cycle`,
    # dérivé de la coupure 24 mois servie), il ne le reconstruit plus.
    assert "etat_cycle" in mp
    assert "minus24m" not in mp, "fenêtre de 24 mois reconstruite au front (F03)"
    # (2) SCAN-FIX-1 (bloquant 5) — le verdict « société en sommeil » est RETIRÉ : le front n'affiche plus
    # d'interprétation (ni via `dc.muet`, ni via un seuil recodé), mais le FAIT DATÉ (dernier dépôt publié).
    assert "dc.muet" not in mp, "le verdict « sommeil » (dc.muet) doit être retiré du front (SCAN-FIX-1)"
    assert "dc.parution" in mp, "le front doit servir le fait daté du dernier dépôt (publié le…)"
    assert "dc.depuis_ans >= 3" not in mp, "seuil de sommeil recodé au front (F03)"
def test_f01e_risque_synthese_servie():
    """F01e — la SYNTHÈSE du niveau de risque des aléas (« rédhibitoire »/« fort ») n'est plus
    dérivée au front en inspectant les niveaux : le back la décide (`_aleas_block` → `synthese`,
    moteur qui ordonne la sévérité) et la section des aléas lit `f.aleas?.synthese`. (Le repli
    « vigilance(s) »/« rien à signaler », lui, reste un décompte inhérent = présentation.)"""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"synthese": synthese' in app
    fi = (SRC / "components/fiche/risques.tsx").read_text(encoding="utf-8")
    assert "f.aleas?.synthese === 'redhibitoire'" in fi and "f.aleas?.synthese === 'fort'" in fi
    assert ".test(a.niveau" not in fi, "niveau d'aléa réinspecté au front pour la synthèse (F01e)"


def test_f46_valeur_secteur_servie():
    """F46 (P2) — la « Valeur au prix du secteur » (contenance × médiane terrain du secteur) n'est plus
    un produit calculé au front : le back la sert (`dvf_parcelle.valeur_terrain_secteur_eur`, même
    arithmétique exacte), source unique alignée sur le « prix probable » back (score_e). Le front lit,
    ne multiplie plus — valeur affichée inchangée (vérifié sur témoins). Reste de F46 = présentation."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"valeur_terrain_secteur_eur": valeur_terrain_secteur_eur' in app
    m = (SRC / "components/fiche/marche.tsx").read_text(encoding="utf-8")
    assert "f.dvf_parcelle?.valeur_terrain_secteur_eur != null" in m
    assert "f.dvf_parcelle.valeur_terrain_secteur_eur" in m
    assert "f.surface_m2 * dvfSecteur.mediane_prix_m2" not in m, "valeur au m² recalculée au front (F46)"


def test_f57_f50_pct_portion_zone_servie():
    """F57 + F50 (P2) — le « % à cheval » (portion de parcelle dans la zone dominante) vivait à DEUX
    sites front (GabaritLine + panneau Gabarit) qui le recalculaient à l'identique : divergence
    possible si l'un changeait. Calculé UNE fois au service et servi `pctPortionZone` ; les deux front
    le lisent, sans recalcul.
    CHASSE-DOCS-FIX-1 (vérif #3) — la SOURCE UNIQUE est désormais le ZONAGE `zone_dominante`
    (`pct_constructible`), la MÊME que la fiche §PLU / Comparer / Copilote — plus un recalcul géométrique
    sur le dessin (qui divergeait du Dossier : « Ud 45,6 % » vs « 43 % »)."""
    contract = (ROOT / "src/labuse/gabarit/contract.py").read_text(encoding="utf-8")
    assert "pctPortionZone" in contract
    # FAISA-REGLES-1 (D-025/026) — le calcul à-cheval (pct_constructible + surfaceNote) vit dans UN helper
    # PARTAGÉ `gabarit.builder.appliquer_note_a_cheval`, appelé par l'endpoint outil ET le builder PDF, pour
    # que l'écran et le PDF portent la MÊME note. Source UNIQUE = zonage (zone_dominante.pct_constructible).
    builder = (ROOT / "src/labuse/gabarit/builder.py").read_text(encoding="utf-8")
    assert "def appliquer_note_a_cheval" in builder
    assert "from ..faisabilite.zone_servie import zone_dominante" in builder
    assert "pct_constructible" in builder and "result.pctPortionZone = round(pct)" in builder
    gab = (ROOT / "src/labuse/api/gabarit.py").read_text(encoding="utf-8")
    assert "appliquer_note_a_cheval(db, idu, res)" in gab          # endpoint outil
    pdf_builder = (ROOT / "src/labuse/exports/builder.py").read_text(encoding="utf-8")
    assert "appliquer_note_a_cheval(db, idu, gr)" in pdf_builder    # builder PDF (écran == PDF)
    assert "round(res.surfaceParcelleM2 / _cad * 100)" not in gab, "pctPortionZone recalculé sur le dessin"
    gl = (SRC / "components/fiche/GabaritLine.tsx").read_text(encoding="utf-8")
    gp = (SRC / "components/outils/Gabarit.tsx").read_text(encoding="utf-8")
    # FICHES-V9 — la part de zone à-cheval (pctPortionZone) reste SERVIE et lue, jamais recalculée au front.
    # Le panneau Gabarit la lit (`res?.pctPortionZone`) ; la ligne fiche GabaritLine a été simplifiée à la
    # seule « zone d'implantation » et ne porte plus la part (donc ne peut plus diverger). On garde la
    # lecture servie sur le site survivant ET les gardes de NON-RECALCUL sur les deux fichiers.
    assert "res?.pctPortionZone" in gp
    assert "/ cadM2!) * 100" not in gl, "ratio à-cheval recalculé au front (F57)"
    assert "/ cadastreM2!) * 100" not in gp, "ratio à-cheval recalculé au front (F50)"


def test_f58_part_proprietaires_servie():
    """F58 (P2) — la « part de propriétaires » (100 × men_prop / men du carreau Filosofi) était
    recalculée au front ALORS que la MÊME formule vit au back (scoring, solaire.py) : notion à source
    unique. Servie `part_proprietaires_pct` sur le bloc filosofi_200m ; le front la lit. Valeur inchangée."""
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert '"part_proprietaires_pct": (round(100 * carreau["men_prop"] / carreau["men"])' in app
    m = (SRC / "components/fiche/MarcheSecteurBlock.tsx").read_text(encoding="utf-8")
    assert "f?.part_proprietaires_pct ?? null" in m
    assert "(100 * f.men_prop) / f.men" not in m, "part propriétaires recalculée au front (F58)"


def test_f96_proprio_millesimes_a_jour():
    """F96 (P3) — la couverture DGFiP affichée quand l'historique PM est absent était figée « 2019–2024 »
    (périmée) alors que la source unique back est 2019→2025 (_MILLESIME_SERVI=2025 + docstring endpoint +
    en-tête du module). Corrigée à 2019–2025 : VALEUR AFFICHÉE corrigée (cf. CHANGEMENTS.csv)."""
    from labuse.proprietaire_historique import _MILLESIME_SERVI_REPLI   # CI-1 : symbole renommé (_MILLESIME_SERVI → _MILLESIME_SERVI_REPLI)
    assert _MILLESIME_SERVI_REPLI == 2025
    p = (SRC / "components/fiche/ProprietaireHistorique.tsx").read_text(encoding="utf-8")
    assert "2019–2025" in p
    assert "2019–2024" not in p, "couverture DGFiP périmée au front (F96)"


def test_f113_mode_b_defaut_verrou_anti_derive():
    """F113 (P3) — MODE_B_DEFAUT (store front) est un MIROIR des défauts back du mode B ; s'il dérive, le
    bilan mode B affiché ≠ le bilan calculé. Verrou anti-dérive (comme le miroir tiers_client) : les 3
    valeurs front DOIVENT égaler les constantes back (travaux bilan.py, loyer/rendement défisc)."""
    from labuse.faisabilite.bilan import MODE_B_TRAVAUX_M2_DEFAUT
    from labuse.faisabilite.defisc import _config
    rendement_defaut = float((_config().get("rendement_cible") or {}).get("defaut_pct"))
    ua = (SRC / "store/useApp.ts").read_text(encoding="utf-8")
    assert f"travauxM2: {int(MODE_B_TRAVAUX_M2_DEFAUT)}" in ua      # 1500
    assert f"rendementPct: {int(rendement_defaut)}" in ua          # 6
    assert "loyerM2: 12.21" in ua                                  # = défisc valeur_eur_m2_mois / repli filtre
    app = (ROOT / "src/labuse/api/app.py").read_text(encoding="utf-8")
    assert "else 12.21" in app, "le repli loyer back a changé sans mettre à jour le miroir front (F113)"
