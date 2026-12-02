"""Contrat d'entrée/sortie unique du Gabarit réglementaire (CDC §2).

Toutes les données — fictives ou réelles — passent par `GabaritInput`. Les champs
sont volontairement optionnels au niveau du type pour représenter un chargement
INCOMPLET ; la rigueur est portée par `validate.py` AVANT tout calcul. Les noms de
champs reprennent EXACTEMENT le contrat du CDC (camelCase) pour que le JSON servi
soit identique côté front.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# GeoJSON transporté tel quel (dict). La forme est vérifiée par validate.py + shapely.
GeoJSON = dict[str, Any]


class RegulatorySource(BaseModel):
    """Provenance réglementaire. `document` non vide est le minimum (CDC §2)."""

    model_config = ConfigDict(extra="forbid")
    document: Optional[str] = None
    zone: Optional[str] = None
    article: Optional[str] = None
    versionDate: Optional[str] = None
    provider: Optional[str] = None


class ParcelInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = None
    geometry: Optional[GeoJSON] = None
    areaM2: Optional[float] = None
    source: Optional[RegulatorySource] = None


class Setback(BaseModel):
    """Un recul associé à une limite classée (voie / séparative latérale / fond)."""

    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = None
    ruleId: Optional[str] = None
    type: Optional[Literal["road", "side", "rear"]] = None
    geometry: Optional[GeoJSON] = None  # LineString (la limite)
    setbackM: Optional[float] = None
    source: Optional[RegulatorySource] = None


class ReculSepFormule(BaseModel):
    """MOTEUR-VERITE-FIX-1 (LOT 1, corrige la régression D-024) — recul séparatif EN FORMULE
    (« L ≥ H/2, minimum N m »). H est la hauteur à l'ÉGOUT du bâtiment ENVISAGÉ, pas le faîtage
    maximal de la zone : le moteur évalue chaque nombre de niveaux admis (1..niveauxMax, égout
    envisagé = n × etageM) et RETIENT le scénario qui donne le plus de plancher. La formule ne
    s'applique qu'aux limites où le règlement exige un retrait (setbacks `limite-sep`)."""

    model_config = ConfigDict(extra="forbid")
    fraction: float                      # 0,5 pour H/2, 1/3 pour H/3…
    minimumM: float                      # plancher du règlement (« minimum 3 m »)
    etageM: float                        # hauteur d'un niveau (hypothèse île, 3 m)
    niveauxMax: int                      # niveaux admis par la hauteur réglementaire de la zone
    margeM: float = 0.0                  # MOTEUR-VERITE-FIX-4 LOT 6 : marge au-dessus du dernier
    #  plancher quand H = hauteur TOTALE de façade (acrotère / égout de toiture) — H envisagé
    #  = n × etageM + margeM ; 0 pour la référence égout (H = n × etageM)
    reference: str = "egout"             # 'egout' | 'hauteur_totale_facade' (pour l'affichage)
    formule: Optional[str] = None        # texte de la règle, pour l'affichage
    # MOTEUR-VERITE-FIX-8 LOT 3 — hauteur de RÉFÉRENCE PRUDENTE (faîtage maximal de la zone) : sert
    # au rejeu de contrôle « sans la règle » à rétablir le retrait prudent (fraction × faîtage, ce
    # que fait main), pour séparer l'effet de la règle niveau-par-niveau des changements de géométrie.
    hauteurReferenceM: Optional[float] = None


class MaxFootprint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ruleId: Optional[str] = None
    percent: Optional[float] = None
    status: Optional[Literal["integrated", "absent"]] = None   # 'absent' = silence prouvé du règlement
    source: Optional[RegulatorySource] = None


class MaxHeight(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ruleId: Optional[str] = None
    meters: Optional[float] = None
    status: Optional[Literal["integrated", "not_integrated"]] = None   # 'not_integrated' = forme non chiffrée (prospect)
    # GABARIT-6 — `meters` porte le FAÎTAGE quand la zone en fixe un, sinon l'ÉGOUT. `basis` dit lequel
    # (jamais un faîtage implicite) ; `egoutMeters` = l'égout quand la règle distingue les deux (sous-ligne).
    basis: Optional[Literal["faitage", "egout"]] = None
    egoutMeters: Optional[float] = None
    source: Optional[RegulatorySource] = None
    # RECETTE-PROD-1 (A7) — hauteur ESTIMÉE : zone à enveloppe calibrée dont la hauteur est une table
    # graphique par secteur (non chiffrable en valeur unique). La valeur est SERVIE et UTILISÉE (volume),
    # mais étiquetée « Estimé » à l'écran et dans les PDF (jamais présentée comme la valeur validée).
    estimee: bool = False


class Exclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = None
    ruleId: Optional[str] = None
    type: Optional[str] = None
    label: Optional[str] = None
    geometry: Optional[GeoJSON] = None  # Polygon
    source: Optional[RegulatorySource] = None


RuleCategory = Literal["setback", "maxFootprint", "maxHeight", "exclusion", "other"]


class ApplicableRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = None
    label: Optional[str] = None
    category: Optional[RuleCategory] = None
    integrationStatus: Optional[Literal["integrated", "not_integrated"]] = None
    detail: Optional[str] = None
    source: Optional[RegulatorySource] = None


class GabaritInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parcel: Optional[ParcelInput] = None
    setbacks: list[Setback] = Field(default_factory=list)
    # MOTEUR-VERITE-FIX-1 (LOT 1) — présent quand le recul séparatif est une formule liée à la
    # hauteur : engine.compute_gabarit évalue alors les variantes niveau par niveau.
    reculSepFormule: Optional[ReculSepFormule] = None
    maxFootprint: Optional[MaxFootprint] = None
    maxHeight: Optional[MaxHeight] = None
    exclusions: list[Exclusion] = Field(default_factory=list)
    applicableRules: list[ApplicableRule] = Field(default_factory=list)
    sources: list[RegulatorySource] = Field(default_factory=list)


# ----------------------------------------------------------------------------- sortie


class AppliedRule(BaseModel):
    """Règle EFFECTIVEMENT appliquée, regroupée par (ruleId, valeur, source)."""

    ruleId: str
    category: RuleCategory
    label: str
    value: Optional[float] = None
    unit: Optional[str] = None
    detail: Optional[str] = None
    source: RegulatorySource


class NonIntegratedRule(BaseModel):
    id: Optional[str] = None
    label: str
    detail: Optional[str] = None    # GABARIT-6 — pourquoi non intégrée (souvent avec la citation PLU)
    source: RegulatorySource


class Coverage(BaseModel):
    """Les QUATRE familles de couverture réglementaire (CDC §6). Pas un compte de
    segments ni d'articles PLU."""

    reculs: bool
    hauteur: bool
    emprise: bool
    risques: bool

    @property
    def familles_verifiees(self) -> int:
        return sum((self.reculs, self.hauteur, self.emprise, self.risques))


class GabaritResult(BaseModel):
    """Résultat du moteur. Aucun champ estimatif (logements/étages/sdp/coût/valeur/
    potentiel) — liste noire testée."""

    # NU5-FIX-1 (A-O1/O2) — « inconstructible » est un verdict DISTINCT de « incomplete » (donnée
    # manquante) : la parcelle ne peut RIEN recevoir (zone fermée A/N, AU non ouverte, habitat
    # interdit, terrain exigu, PPR rédhibitoire), lu via `faisabilite.potentiel_batir` (même robinet
    # que la fiche). Aucun volume n'est servi ; `message` porte le motif. Le front l'affiche en
    # « inconstructible » (jamais « le calcul reprendra… »).
    status: Literal["ok", "incomplete", "inconstructible"]
    message: Optional[str] = None
    validationErrors: list[str] = Field(default_factory=list)
    # provenance/diagnostic du raccordement réel (jamais estimatif) — prouve d'où
    # viennent les données réelles et ce qui est différé (ex. classification GABARIT-2)
    raccordement: Optional[dict[str, Any]] = None

    # présents seulement si status == "ok"
    surfaceParcelleM2: Optional[float] = None
    zoneImplantationM2: Optional[float] = None
    # RECETTE-OUTILS-3 (S7, décision Vic) — la zone d'implantation DÉDUIT l'emprise du bâti existant
    # conservé : `zoneImplantationM2` est la valeur APRÈS déduction, `batiDeduitM2` l'emprise retranchée
    # (m²). None si pas de bâti à déduire. Appliqué au service (app + PDF lisent la même géométrie).
    batiDeduitM2: Optional[float] = None
    # FICHE-20-FIX-2 (2) — emprise bâtie TOTALE (BD TOPO découpée, mesurée) : la même que la fiche.
    batiEmpriseM2: Optional[float] = None
    zoneAvantDeductionM2: Optional[float] = None   # zone d'implantation AVANT déduction du bâti
    batiConserveM2: Optional[float] = None
    empriseSupplementaireM2: Optional[float] = None
    exempleEmpriseM2: Optional[float] = None
    exempleEmpriseGeoJSON: Optional[GeoJSON] = None
    surfacesContinuesM2: list[float] = Field(default_factory=list)
    # FRONT-CHIFFRES-2 (F57/F50) — % de la parcelle dans la zone dominante quand elle est « à cheval »
    # (round(portion / cadastre × 100)), calculé UNE fois au service. Deux sites front (GabaritLine +
    # panneau Gabarit) le recomputaient à l'identique → divergence possible ; ils lisent ce champ. None si non « à cheval ».
    pctPortionZone: Optional[int] = None
    # FIX-FINAL-1 (NU-D-027) — part de la parcelle en zone d'EXCLUSION (PPR rouge & autres interdictions),
    # mesurée sur le dessin. > 50 % ⇒ « majoritairement inconstructible » (bandeau écran/PDF, coche
    # « risques intégrés » retirée). None si aucune exclusion.
    partExcluePct: Optional[float] = None
    # CHASSE-DOCS-FIX-1 (Lot 5) — sur parcelle à cheval, la surface servie EST la contenance cadastrale ;
    # cette note dit la part en zone constructible (« dont ~X m² en zone Ud »). None hors à-cheval.
    surfaceNote: Optional[str] = None
    plafondEmpriseM2: Optional[float] = None
    plafondEmpriseStatus: Optional[str] = None   # 'absent' → « Non réglementé » (silence prouvé)
    hauteurReglementaireM: Optional[float] = None
    hauteurSource: Optional[RegulatorySource] = None
    hauteurStatus: Optional[str] = None          # 'not_integrated' → « Non chiffrée » (prospect)
    hauteurBase: Optional[str] = None            # 'faitage' | 'egout' — ce que porte hauteurReglementaireM
    hauteurEstimee: bool = False                 # RECETTE-PROD-1 (A7) — hauteur issue d'une table graphique
    #   par secteur → valeur ESTIMÉE (étiquette « Estimé » à l'écran et dans les PDF)
    hauteurEgoutM: Optional[float] = None        # égout, en sous-ligne, quand la règle distingue faîtage/égout
    # CHASSE-CALCULS-FIX-1 Lot 6 (E-C1) — l'extrusion 3D est posée À PLAT (le relief n'entre pas dans
    # le volume) : on le DIT quand une hauteur permet un 3D. `terrainNote` est affichée en mode 3D.
    terrainNote: Optional[str] = None

    # MOTEUR-VERITE-FIX-1 (LOT 1) — scénario RETENU quand le recul séparatif est une formule H/n :
    # nombre de niveaux qui maximise le plancher, recul effectivement appliqué, phrase de preuve.
    niveauxRetenus: Optional[int] = None
    reculSepRetenuM: Optional[float] = None
    reculSepScenario: Optional[str] = None

    coverage: Optional[Coverage] = None
    appliedRules: list[AppliedRule] = Field(default_factory=list)
    nonIntegratedRules: list[NonIntegratedRule] = Field(default_factory=list)

    # géométries pour la carte (GeoJSON 4326) — seulement après validation réussie
    contourGeoJSON: Optional[GeoJSON] = None
    zoneImplantationGeoJSON: Optional[GeoJSON] = None
    retraitsGeoJSON: Optional[GeoJSON] = None
    exclusionsGeoJSON: Optional[GeoJSON] = None
    # MOTEUR-VERITE-FIX-10 — zone d'implantation du scénario retenu APRÈS LES RECULS mais AVANT la
    # découpe des exclusions (dont la zone rouge PPR). Sert à mesurer le rouge sur la GÉOMÉTRIE EXACTE
    # du scénario (per-côté), pas sur un inset uniforme qui diffère (AB0752/AB0823 Bras-Panon).
    assietteScenarioGeoJSON: Optional[GeoJSON] = None
    # GABARIT-6 P4 — bâti EXISTANT (emprise BD TOPO + hauteur LiDAR HD), FAIT contextuel : aucun calcul
    # réglementaire n'en dépend. FeatureCollection (4326), une Feature par bâtiment, propriétés
    # { hauteur_m, h_source: 'lidar'|'bdtopo' }. None si la parcelle ne porte aucun bâti.
    batiExistantGeoJSON: Optional[GeoJSON] = None
