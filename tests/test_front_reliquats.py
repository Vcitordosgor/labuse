"""RELIQUATS FRONT (PJ2 · PJ4 · PJ5 · PJ6 + UI O2/O3) — tests d'affichage (pattern test_front_m2 :
marqueurs dans le source servi, garde-fous de régression sans framework JS).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASKBAR = (ROOT / "frontend/src/components/fiche/AskBar.tsx").read_text(encoding="utf-8")
# RETOURS-11F4 — Fiche.tsx a été DÉCOUPÉE en modules par section (constructibilite/risques/marche/
# reseaux/autour + primitives). Les gardes « marqueur dans le source » lisent tout le dossier fiche
# pour rester valides quel que soit le module qui porte désormais le marqueur.
_FICHE_DIR = ROOT / "frontend/src/components/fiche"
FICHE = "\n".join(p.read_text(encoding="utf-8") for p in sorted(_FICHE_DIR.glob("*.tsx")))
# Libellés client centralisés depuis M12/M19 (« texte client centralisé ») → lib/strings.ts (CLIENT.*).
STRINGS = (ROOT / "frontend/src/lib/strings.ts").read_text(encoding="utf-8")


# ───────────────────────── R1 · PJ6 — le panneau IA ne cache plus la fiche ─────────────────────────

def test_r1_replie_par_defaut():
    # M19 : le repli est devenu CONTRÔLABLE (`useState(!!startOpen)`) — replié par défaut, la
    # carte IA (bas de pile) peut l'ouvrir ; l'affordance de réouverture reste présente.
    assert "useState(!!startOpen)" in ASKBAR and "data-askbar-open" in ASKBAR


def test_r1_lien_voir_fiche_present_avec_reponse():
    # CI-1 : le bouton « Voir l'entièreté de la fiche → » a été RETIRÉ (RECETTE-2 A13b, AskBar.tsx:180).
    # Garde-fou de sa SUPPRESSION ; la zone de réponse bornée reste couverte par
    # test_r1_regle_dure_reponse_bornee_nav_jamais_masquee (data-askbar-reponse + max-h).
    assert "data-askbar-voir-fiche" not in ASKBAR   # le marqueur du bouton a disparu (la phrase ne survit qu'en commentaire)


def test_r1_regle_dure_reponse_bornee_nav_jamais_masquee():
    # RÈGLE DURE : zone de réponse bornée + scroll interne → la nav des onglets ne sort jamais de l'écran
    assert "data-askbar-reponse" in ASKBAR
    assert "max-h-[36vh]" in ASKBAR and "overflow-y-auto" in ASKBAR


def test_r1_redeploiement_sans_perte():
    # replié : le bouton dit que la dernière réponse est gardée ; rouvrir = un clic, cache inchangé.
    # M12/M19 : le libellé « dernière réponse gardée » vit désormais dans lib/strings.ts (CLIENT.*),
    # AskBar le rend via `CLIENT.fiche.ia.gardee` — même texte servi, source unique.
    assert "dernière réponse gardée" in STRINGS
    assert "CLIENT.fiche.ia.gardee" in ASKBAR
    assert "aucun nouvel appel" in ASKBAR


def test_r1_nav_onglets_hors_du_panneau_ia():
    # La fiche est passée en pile scrollée (« plus de navigation par onglets ») ; l'AskBar reste
    # un panneau injecté SÉPARÉMENT et repliable (startOpen/onClose) — il ne masque jamais la fiche (R1).
    # M61-P1 (panneau IA unifié) : le repli booléen `setAskOpen(false)` est devenu l'état à trois
    # valeurs `iaOuvert` → l'onClose réel ferme via `setIaOuvert('aucun')`. La protection tient (AskBar
    # séparé, repliable, `startOpen`), c'est le mécanisme d'état qui a changé de nom.
    assert "<AskBar" in FICHE and "startOpen" in FICHE
    assert "onClose={() => setIaOuvert('aucun')}" in FICHE
    assert "plus de navigation par onglets" in FICHE


# ───────────────────────── R2 · PJ2 — boutons du parcours de tri ─────────────────────────

TINDER = (ROOT / "frontend/src/components/projets/ParcoursTinder.tsx").read_text(encoding="utf-8")
KANBAN = (ROOT / "frontend/src/components/projets/ProjetKanban.tsx").read_text(encoding="utf-8")


def test_r2_trois_decisions_presentes():
    assert "data-decision-ecarter" in TINDER and "data-decision-retenir" in TINDER
    assert "data-decision-analyser" in TINDER       # la 3e décision manquait (PJ2)


def test_r2_couleurs_colonnes_kanban():
    # une décision = la couleur de sa colonne d'arrivée (M2) — revue UI/UX S13/S14 :
    # les hex locaux sont devenus les tokens de palette (mêmes couleurs, source unique).
    # SECTEUR-2 (mise à jour) : la colonne « à analyser » (st-creuser) a été retirée du KANBAN
    # (cf. test_trois_colonnes_pas_de_colonne_a_analyser) ; le token reste porté par le parcours Tinder.
    assert "st-ecartee" in TINDER and "st-ecartee" in KANBAN   # écartée (#E8695A token)
    assert "st-creuser" in TINDER                              # à analyser (#E8B44C token) — parcours Tinder
    assert "bg-mint" in TINDER                                  # retenue (mint plein = la plus forte)


def test_r2_sortie_distincte_des_decisions():
    # Quitter : sobre, dans la barre haute — jamais confondu avec une décision.
    # DA-FIX-1 Lot 4 (composant Bouton unique, ecaf8e2d) : ~99 boutons migrés vers <Bouton>. Le
    # style sobre de la sortie n'est plus une classe locale `text-txt-mut` mais le NIVEAU « lien »
    # du composant partagé — on vérifie ce niveau (≠ des décisions, qui sont primaire/plein).
    assert "data-parcours-quitter" in TINDER and "✕ Quitter" in TINDER
    i = TINDER.find("data-parcours-quitter")
    assert 'niveau="lien"' in TINDER[max(0, i - 60):i]        # sortie = lien sobre du design system


def test_r2_pas_de_raccourcis_inventes():
    # aucun raccourci clavier n'existe sur les décisions — on n'en affiche pas (règle du lot)
    assert "onKeyDown" not in TINDER.split("DecisionCard")[1]
    assert "on n'en invente pas" in TINDER


# ───────────── R3 · PJ5 — tooltips ×N + jauge, et wording « deux brûlantes » ─────────────

RESULTS = (ROOT / "frontend/src/components/panel/ResultsSection.tsx").read_text(encoding="utf-8")
STATUS = (ROOT / "frontend/src/lib/status.ts").read_text(encoding="utf-8")
LEGEND = (ROOT / "frontend/src/components/map/Legend.tsx").read_text(encoding="utf-8")
TIERBADGE = (ROOT / "frontend/src/components/outils/TierBadge.tsx").read_text(encoding="utf-8")
MAPVIEW = (ROOT / "frontend/src/components/map/MapView.tsx").read_text(encoding="utf-8")
# B2/M12 : le mini-anneau de complétude a quitté la liste (ResultsSection) → carte Kanban CRM.
KANBAN_CRM = (ROOT / "frontend/src/components/crm/Kanban.tsx").read_text(encoding="utf-8")


# Wordings servis VALIDÉS par Vic (arbitrage 07/2026) — tests remis à jour dessus, xfail retirés.

def test_m135_carte_fraction_pas_de_mult():
    # M135 — la carte de tri sert la FRACTION (« 1/5 sous 1 an »), plus jamais un « ×N ».
    assert "data-fraction" in RESULTS
    assert "p.fraction" in RESULTS
    assert "mult_v2.toFixed" not in RESULTS         # aucun ×N nu de scoring ne survit
    # CI-1 : l'assertion `"RR" not in RESULTS` (2 lettres) matchait désormais « TE**RR**AIN » (commentaire
    # CONTENANCE-1) — garde-fou brittle sans valeur ; les 3 asserts ci-dessus couvrent l'intention (aucun ×N brut).


def test_r3_tooltip_jauge_completude():
    # M36 Lot B : la jauge Complétude est RETIRÉE des cartes CRM (quasi-constante, M35 D3) —
    # le verrou garde désormais son ABSENCE.
    assert "part des sources disponibles" not in KANBAN_CRM
    assert "completeness_score" not in KANBAN_CRM


def test_m135_echelle_action():
    # PALIERS-1 — l'échelle SERVIE est UN vocabulaire d'action à quatre valeurs (PALIER_META),
    # plus jamais « Long terme / Neutre / Faible », ni « brûlante / chaude / à creuser » comme label.
    assert "priorite: { label: 'Priorité'" in STATUS
    assert "a_suivre: { label: 'À suivre'" in STATUS
    assert "sans_signal: { label: 'Sans signal'" in STATUS
    assert "ecartee: { label: 'Écartée'" in STATUS
    # L'interdiction des anciens libellés porte sur le bloc PALIER_META (l'échelle d'ACTION) : elle
    # scannait tout le fichier et heurtait BANDE_META D = { label: 'Faible' } — le libellé LÉGITIME de
    # la BANDE de constructibilité (« vocabulaire client gravé », mandat §2), une AUTRE échelle. On
    # borne donc la garde au bloc PALIER_META (comme test_m135_tiers_front_back_alignes le fait déjà).
    palier_blk = STATUS.split("export const PALIER_META", 1)[1].split("export const", 1)[0]
    for mot in ("label: 'Long terme'", "label: 'Neutre'", "label: 'Faible'",
                "label: 'Brûlante'", "label: 'Chaude'", "label: 'À creuser'"):
        assert mot not in palier_blk, f"ancien libellé servi dans l'échelle d'action : {mot}"


def test_r3_desambiguisation_cote_a_cote():
    # M37 : la mention secondaire « (matrice : X) » du TierBadge est RETIRÉE (un seul
    # classement à l'écran, le tier servi). Le tooltip de désambiguïsation disparaît (le
    # repli STATUT_META « hors run » reste légitime). Plus de rendu « (matrice : » interpolé.
    assert "Deux classements distincts" not in TIERBADGE
    assert "(matrice :" not in TIERBADGE.replace("« (matrice : X) »", "")
    # M36 Lot A : étiquette de source VRAIE — cas nominal « Classement servi », repli
    # honnête « Classement historique » ; le jargon « Matrice Q×A » ne s'affiche plus.
    assert "Verdict · Classement servi" in LEGEND
    assert "Verdict · Classement historique" in LEGEND
    assert "Verdict · Matrice Q×A" not in LEGEND


def test_r3_marqueur_commune_etiquette_vraie():
    # M35/M36 : le compteur commune sert les TIERS du run servi — le vocabulaire thermique
    # est désormais LE BON (réservé au tier P, règle R3 respectée) et l'étiquette est vraie.
    assert "parcelles prioritaires ou à suivre au classement servi" in MAPVIEW
    assert "en priorité dossier (matrice Q×A)" not in MAPVIEW   # l'étiquette AFFICHÉE fausse a disparu


# ───────────── R5 — UI des outils O2 (scoreur d'adresse) et O3 (anti-fiche) ─────────────

HEADER = (ROOT / "frontend/src/components/header/Header.tsx").read_text(encoding="utf-8")
# ETUDIER-BIEN-2 (Lot C) — la FUSION « Étudier un bien » (scoreur-adresse + calculette) est DÉFAITE :
# EtudierBien.tsx est SUPPRIMÉ, ses 3 faits de marché uniques passent dans la §Marché de la fiche
# (Lot A) et la Calculette foncière (M23) est restaurée en hôte minimal du <Calculette> partagé.
CALCFONC = (ROOT / "frontend/src/components/outils/CalculetteFonciere.tsx").read_text(encoding="utf-8")
MARCHE = (ROOT / "frontend/src/components/fiche/marche.tsx").read_text(encoding="utf-8")
MODULEPANEL = (ROOT / "frontend/src/components/outils/ModulePanel.tsx").read_text(encoding="utf-8")
FICHE_TSX = FICHE   # RETOURS-11F4 — tout le dossier fiche (découpe en modules par section)
ANSWERING = (ROOT / "src/labuse/copilote_v2/answering.py").read_text(encoding="utf-8")
POURQUOI = (ROOT / "frontend/src/components/fiche/PourquoiPas.tsx").read_text(encoding="utf-8")
API = (ROOT / "frontend/src/lib/api.ts").read_text(encoding="utf-8")
REGISTRY = (ROOT / "frontend/src/components/outils/registry.ts").read_text(encoding="utf-8")


def test_etudier_un_bien_supprime_du_menu():
    # ETUDIER-BIEN-2 (Lot C) — plus d'entrée visible 'scoreur-adresse' au menu, composant supprimé.
    assert "key: 'scoreur-adresse'" not in REGISTRY                     # plus d'entrée registry (menu)
    assert not (ROOT / "frontend/src/components/outils/EtudierBien.tsx").exists()
    assert "': EtudierBien" not in MODULEPANEL                          # plus mappé
    assert "from './EtudierBien'" not in MODULEPANEL                    # plus importé


def test_calculette_fonciere_restauree_et_resolvante():
    # La clé 'calculette-fonciere' reste VIVANTE (hidden), hôte minimal du <Calculette> partagé —
    # ouverte par la fiche §11 / RadarView / copilote via calcPrefill (jamais un 404).
    assert "'calculette-fonciere': CalculetteFonciere" in MODULEPANEL
    assert "hidden: true" in REGISTRY.split("calculette-fonciere")[1][:200]
    # CI-1 : le composant de saisie partagé importé par CalculetteFonciere est EntreeParcelle (ex-ParcelInput, RECETTE-1 F2).
    assert "Calculette" in CALCFONC and "EntreeParcelle" in CALCFONC and "calcPrefill" in CALCFONC
    assert "setModule('calculette-fonciere')" in FICHE_TSX and "setCalcPrefill(idu)" in FICHE_TSX


def test_copilote_retargette_vers_calculette_fonciere():
    # ETUDIER-BIEN-2 (Lot C) — le copilote route « évaluer/scorer » vers calculette-fonciere (module
    # vivant), plus vers scoreur-adresse (module retiré = lien mort proscrit, cf. doctrine answering).
    assert '"calculette-fonciere"' in ANSWERING
    assert 'porte="scoreur-adresse"' not in ANSWERING


def test_marche_fiche_porte_les_3_faits_uniques():
    # Lot A — les 3 faits uniques de l'ex-outil vivent dans la §Marché de la fiche (via /outils/mon-secteur).
    assert "getMonSecteur" in MARCHE and "'mon-secteur'" in MARCHE
    assert "data-secteur-ecart-commune" in MARCHE                       # écart secteur ↔ commune
    # FICHES-V9 (maquette Marche.dc.html) : la MÉDIANE PAR TYPE (ms.par_type, /outils/mon-secteur) est
    # rendue en LIGNES (LigneMarche) dans « Prix médians autour de la parcelle » — plus de Tuiles c3.
    # Le fait unique reste servi ; on vérifie la forme v9, pas l'ancien marqueur.
    assert "par_type" in MARCHE and "parTypeTerrain" in MARCHE and "parTypeMaison" in MARCHE and "parTypeAppart" in MARCHE
    assert "<LigneMarche" in MARCHE and "Prix médians autour de la parcelle" in MARCHE
    for lbl in ("'Terrain nu'", "'Maison'", "'Appartement'"):
        assert lbl in MARCHE, f"ligne médiane par type manquante : {lbl}"
    # Le bloc « Annonces Radar dans le rayon » n'est pas repris par la planche v9 (absent de Marche.dc.html) :
    # le repère de marché autour de la parcelle est l'écart secteur ↔ commune (vérifié ci-dessus).


def test_omnibox_parcelinput_chemin_unique():
    """PATRON OMNIBOX (M137) — un SEUL champ accepte adresse ET IDU, via le composant PARTAGÉ
    ParcelInput. Chemin unique : la reconnaissance d'IDU vit à UN endroit (format.ts `estIdu`,
    LOI-3), AddressAutocomplete la réutilise (plus de regex recopiée), et chaque outil à saisie de
    parcelle passe par ParcelInput (plus de champ IDU brut ni d'onglet par écran)."""
    root = ROOT / "frontend/src"
    PI = (root / "components/ParcelInput.tsx").read_text(encoding="utf-8")
    FORMAT = (root / "lib/format.ts").read_text(encoding="utf-8")
    AAC = (root / "components/AddressAutocomplete.tsx").read_text(encoding="utf-8")
    PP = (root / "components/outils/ParcelPicker.tsx").read_text(encoding="utf-8")
    O5 = (root / "components/outils/blocB.tsx").read_text(encoding="utf-8")
    # 1) la règle IDU a UN seul foyer PAR CÔTÉ : format.ts (front — ParcelInput l'applique à
    # l'Entrée) et api/recherche.py (serveur — RETOURS-16 V5 : l'aiguillage du suggest unifié).
    # AddressAutocomplete n'aiguille PLUS lui-même (aucune regex IDU recopiée) : il envoie la
    # frappe telle quelle au suggest, qui décide par la forme.
    assert "export const estIdu" in FORMAT
    assert "d{5}[0-9A-Za-z]" not in AAC and "rechercheSuggest" in AAC
    # 2) ParcelInput = AddressAutocomplete + aiguillage estIdu sur Entrée — le composant unique
    assert "AddressAutocomplete" in PI and "estIdu" in PI and "onEnterRaw" in PI
    # 3) chaque outil à saisie de parcelle passe par ParcelInput (plus de champ IDU séparé / onglet)
    assert "EntreeParcelle" in CALCFONC                   # CI-1 : Calculette foncière passe par EntreeParcelle (saisie partagée adresse/IDU/clic, ex-ParcelInput)
    assert "ParcelInput" in PP and "<input" not in PP     # ParcelPicker (→ Faisabilité M22) : plus d'input brut
    # CI-1 : O5 (Risques « une parcelle ») est passé au composant partagé EntreeParcelle (RECETTE-1 F2) —
    # plus de dataAttr o5-idu ni d'input brut. Intention préservée : saisie via composant partagé.
    assert "EntreeParcelle" in O5 and "<input" not in O5
    # CI-1 : Courrier via ParcelInput (courrier-idu) ; « Remonter le temps » est devenu « Diligence » (diligence-idu).
    assert 'dataAttr="courrier-idu"' in MODULEPANEL and 'dataAttr="diligence-idu"' in MODULEPANEL


def test_r5_pourquoi_pas_onglet_conditionnel():
    # tiroir « Pourquoi pas ? » ajouté SEULEMENT pour écartées/flaggées (conditionnel), rendu via
    # PourquoiPasTab ; l'onglet est un littéral d'union 'pourquoi' (refactor : plus de constante TAB_POURQUOI).
    assert "'pourquoi'" in FICHE and "Pourquoi pas ?" in FICHE
    assert "verdictEcartee" in FICHE and "SOFT_FLAG" in FICHE     # condition écartée / flaggée
    assert "<PourquoiPasTab" in FICHE and "PourquoiPasTab" in FICHE


def test_r5_pourquoi_pas_hierarchise_et_source():
    assert "RÉDHIBITOIRE" in POURQUOI and "VIGILANCE" in POURQUOI
    assert "data-pourquoi-pas" in POURQUOI
    assert "m.source" in POURQUOI                   # chaque motif porte sa source
    assert "Aucun motif" in POURQUOI                # sans motif : on le dit, rien d'inventé


def test_r5_api_helpers():
    # ETUDIER-BIEN-2 (Lot C) — le binding front `scoreurAdresse` (+ type ScoreurResult) est RETIRÉ
    # avec l'outil ; l'endpoint POST /scoreur-adresse reste dormant côté serveur (aucun appelant front).
    assert "export const scoreurAdresse" not in API and "export interface ScoreurResult" not in API
    assert "getAntiFiche" in API and "/anti-fiche/" in API


def test_m135_tiers_front_back_alignes():
    """PALIERS-1 — le mapping des paliers vit à UN endroit canonique (backend tiers_client) ; le
    front status.ts le reflète EXACTEMENT (TS/Python ne partagent pas un littéral → garde-fou
    anti-dérive). Domaine = 4 valeurs (PALIER_META) + correspondance lecture des anciens codes."""
    import re
    from labuse.scoring.tiers_client import PALIERS_CLIENT, CORRESPONDANCE_LEGACY
    status = (ROOT / "frontend/src/lib/status.ts").read_text(encoding="utf-8")
    # 1) le domaine canonique (PALIER_META) : les 4 codes, chip `label` + libellé `long`, identiques.
    blk = status.split("export const PALIER_META", 1)[1].split("export const CORRESPONDANCE_LEGACY", 1)[0]

    def meta(code: str, src: str) -> tuple[str, str]:
        m = re.search(rf"\b{code}: {{ label: '([^']*)', long: '([^']*)'", src)
        assert m, f"palier {code} introuvable (format label/long)"
        return m.group(1), m.group(2)

    for code in ("priorite", "a_suivre", "sans_signal", "ecartee"):
        court, lng = meta(code, blk)
        assert (court, lng) == PALIERS_CLIENT[code], (
            f"DÉRIVE front/back sur {code} : front={court!r}/{lng!r} ≠ back={PALIERS_CLIENT[code]}")

    # 2) la correspondance lecture des anciens codes est la MÊME des deux côtés (aucune valeur
    #    « Long terme / Neutre / Faible » ne survit : tout projette sur les 4 paliers).
    lblk = status.split("export const CORRESPONDANCE_LEGACY", 1)[1].split("export function codePalier", 1)[0]
    for legacy, canon in CORRESPONDANCE_LEGACY.items():
        m = re.search(rf"\b{legacy}: '([^']*)'", lblk)
        assert m and m.group(1) == canon, (
            f"DÉRIVE correspondance legacy sur {legacy} : front={m and m.group(1)!r} ≠ back={canon!r}")


def test_m135_fraction_sql_egale_python():
    """M135 P2 — le CASE SQL (geojson caché) donne EXACTEMENT la même fraction que
    fraction_humaine (Python) sur toute la plage : un seul arrondi, config-driven, zéro dérive."""
    import re as _re
    from labuse.scoring.fraction_client import fraction_sql_case, fraction_humaine
    case = fraction_sql_case("P")
    seuil = float(_re.search(r"P < ([\d.]+)", case).group(1))
    bornes = [(m.group(2), float(m.group(1))) for m in _re.finditer(r"P >= ([\d.]+) THEN '(1/\d+)'", case)]

    def sql(p: float):
        if p is None or p < seuil:
            return None
        for txt, lo in bornes:                     # bornes décroissantes
            if p >= lo:
                return txt
        return None

    for i in range(0, 1001):
        p = i / 1000
        py = (fraction_humaine(p) or {}).get("texte")
        if sql(p) == py:
            continue
        # tolérance UNIQUEMENT à l'ex æquo EXACT (milieu de deux paliers équidistants) : le choix
        # y est arbitraire (le flottant tranche d'un côté, le seuil SQL de l'autre) — mesure-zéro.
        ecart = min(abs(1.0 / d - p) for d in fraction_sql_case.__globals__["_cfg"]()["paliers"])
        proches = [d for d in fraction_sql_case.__globals__["_cfg"]()["paliers"] if abs(abs(1.0 / d - p) - ecart) < 1e-9]
        assert len(proches) >= 2, f"dérive SQL/Python à p={p} : sql={sql(p)} py={py}"


def test_m135_raison_front_back_alignes():
    """M135 P3 — le miroir TS raison.ts a les MÊMES clés (features) que le Python
    _RAISON_COURTE (le geojson dérive la raison au front, la liste île la reçoit servie)."""
    import re as _re
    from labuse.scoring.p_v2.libelles_client import _RAISON_COURTE
    ts = (ROOT / "frontend/src/lib/raison.ts").read_text(encoding="utf-8")
    ts_keys = set(_re.findall(r"^  (\w+): \(", ts, _re.M))
    assert ts_keys == set(_RAISON_COURTE), (
        f"DÉRIVE raison front/back : front-back={ts_keys ^ set(_RAISON_COURTE)}")
