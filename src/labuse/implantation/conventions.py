"""Chargement des conventions d'implantation (hypothèses « Estimé », jamais des règles PLU).

Chaque convention porte un nom et une valeur. Le moteur ne lit QUE ce fichier pour ses
hypothèses géométriques ; aucune valeur d'ici ne peut rendre un contrôle réglementaire « Réussi ».
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_DEFAUT = Path(__file__).resolve().parents[3] / "config" / "implantation_conventions.yaml"


@dataclass(frozen=True)
class Module:
    type: str
    surface_m2: float
    pieces: int
    # ETUDE-REPRISE-4 (étape 9) — part de varangue COMPRISE dans `surface_m2` (décision F4 : habitable varangue
    # comprise). Ouverte, elle n'est ni du plancher clos ni soumise au coefficient murs/cloisons. Mêmes défauts
    # que l'écran (« dont N m² de varangue · intérieur indicatif »), modifiables (Estimé).
    varangue_m2: float = 0.0
    # ETUDE-REPRISE-4 (étape 10) — programme réel : type de base (T1…T5, Studio) d'une ligne saisie, logement
    # aidé (stationnement du logement aidé), duplex (sur deux niveaux : un demi-module par niveau).
    base: str = ""
    social: bool = False
    duplex: bool = False

    @property
    def part(self) -> float:
        """Part de logement portée par UN module dessiné : 0,5 pour un duplex (deux demi-modules superposés)."""
        return 0.5 if self.duplex else 1.0


@dataclass(frozen=True)
class Conventions:
    version: str
    etiquette: str
    # bâtiment
    profondeur_m: float
    largeur_coursive_m: float
    surface_noyau_m2: float        # PLU-CALIBRAGE-10 pt 3 : surface USUELLE d'un noyau (escalier +
                                   # ascenseur + palier) par niveau et par bâtiment, Estimé.
    max_logements_par_noyau: int
    longueur_max_coursive_par_noyau_m: float
    hauteur_etage_m: float
    # ETUDE-REPRISE-2 (étape 3) — TYPE de toiture, hypothèse affichée et modifiable (« pente » ou « terrasse »).
    # En pente : l'égout est le haut des murs (niveaux × étage) et le faîtage est `toiture_pente_m` au-dessus.
    # En terrasse : l'acrotère (`acrotere_m`) EST le haut de façade : égout = sommet = niveaux × étage + acrotère.
    # Remplace l'ancien `toiture_m` figé (2,5 m, FAISA-REGLES-1 E-059), désormais DÉRIVÉ du type. Jamais une
    # règle PLU : la règle (égout / faîtage / prospect) se mesure sur ces hauteurs « Estimé ».
    toiture: str
    toiture_pente_m: float
    acrotere_m: float
    coef_plancher_habitable: float
    retrait_inter_barre_m: float
    inset_zone_m: float
    # modules
    modules: dict[str, Module]
    repartition_equilibre: list[str]
    # stationnement
    place_longueur_m: float
    place_largeur_m: float
    allee_largeur_m: float
    acces_largeur_m: float
    # ETUDE-V6-2 (Lot 3) — surface USUELLE d'une place EN SOUS-SOL, circulation comprise (Estimé) :
    # sert à chiffrer l'emprise du parking enterré. La RAMPE d'accès (largeur mini, pente max, hauteur de
    # niveau) donne sa longueur réelle → emprise au sol de la rampe.
    m2_par_place_sous_sol: float
    rampe_largeur_m: float
    rampe_pente_max_pct: float
    hauteur_sous_sol_m: float
    source: dict[str, Any]
    # ETUDE-REPRISE-4 (étape 10) — catalogue des types OPTIONNELS (Studio, T5), ajoutés au programme SEULEMENT
    # sur choix explicite du client ; et rez-de-chaussée réservé (commerce / local commun) {usage, surface_m2}.
    modules_optionnels: dict = None  # type: ignore[assignment]
    rdc_activite: Any = None
    # ETUDE-FORMES-2 (point 2) — profondeurs ESSAYÉES en plus de `profondeur_m` (Estimé) ; vide = profondeur
    # imposée (saisie client ou rejeu à une profondeur donnée).
    profondeurs_essai: tuple = ()
    # Passage à ménager au nez des places pour la voie de desserte de cette opération.
    passage_desserte_m: float = 0.0
    commande: Any = None

    @property
    def toiture_m(self) -> float:
        """Hauteur de toiture au-dessus du dernier plafond (niveaux × étage) : faîtage en pente, acrotère en
        terrasse."""
        return self.toiture_pente_m if self.toiture == "pente" else self.acrotere_m

    def hauteur_egout_m(self, niveaux: int) -> float:
        """Hauteur à l'égout (haut de façade) d'un volume de `niveaux` niveaux : en terrasse, l'acrotère compte."""
        return round(niveaux * self.hauteur_etage_m + (self.acrotere_m if self.toiture == "terrasse" else 0.0), 2)

    def hauteur_sommet_m(self, niveaux: int) -> float:
        """Hauteur au sommet (faîtage ou acrotère) d'un volume de `niveaux` niveaux."""
        return round(niveaux * self.hauteur_etage_m + self.toiture_m, 2)

    def plancher_clos_m2(self, type_logement: str) -> float:
        """Plancher CLOS d'un module : la part intérieure (habitable − varangue) ÷ coef murs/gaines/cloisons.
        Duplex : la moitié par niveau (étape 10)."""
        m = self.modules[type_logement]
        return m.part * max(0.0, m.surface_m2 - m.varangue_m2) / self.coef_plancher_habitable

    def empreinte_module_m2(self, type_logement: str) -> float:
        """Empreinte DESSINÉE d'un module : plancher clos + varangue (ouverte, comptée à sa surface).
        ETUDE-REPRISE-4 (étape 9) — avant : (habitable varangue comprise) ÷ coef, ce qui traitait la varangue
        comme du clos et la majorait de 25 % (T2 56 → 70 m² clos ; architectes du banc : 47 m² + 9 m² ouverts)."""
        m = self.modules[type_logement]
        return self.plancher_clos_m2(type_logement) + m.part * m.varangue_m2

    def varangue_module_m2(self, type_logement: str) -> float:
        """Varangue portée par UN module dessiné (moitié pour un demi-module de duplex)."""
        m = self.modules.get(type_logement)
        return (m.part * m.varangue_m2) if m else 0.0

    def shab_module_m2(self, type_logement: str, aire_dessinee_m2: float) -> float:
        """Habitable (varangue comprise) d'un module dessiné d'aire donnée : (aire − varangue) × coef + varangue."""
        v = self.varangue_module_m2(type_logement)
        return max(0.0, aire_dessinee_m2 - v) * self.coef_plancher_habitable + v

    def largeur_module(self, type_logement: str) -> float:
        """Largeur d'un module. DOCS-COHERENCE-1 (F5) — `surface_m2` est la surface HABITABLE cible du
        type (décision F4, varangue comprise) ; le module DESSINÉ est plus large que l'habitable intérieur
        (murs, gaines, cloisons). Empreinte = plancher clos + varangue (`empreinte_module_m2`), de sorte que
        SHAB = (empreinte − varangue) × coef + varangue = l'habitable demandée. Déterministe."""
        return self.empreinte_module_m2(type_logement) / (self.profondeur_m - self.largeur_coursive_m)

    def profondeur_logement_m(self) -> float:
        return self.profondeur_m - self.largeur_coursive_m

    def largeur_noyau_m(self) -> float:
        """Largeur de la tranche de noyau, DÉRIVÉE de sa surface usuelle : la tranche traverse la
        profondeur habitable (comme un module), donc largeur = surface_noyau / profondeur habitable.
        Le noyau garde ainsi une SURFACE usuelle (≈ escalier + ascenseur + palier), au lieu d'occuper
        toute la tranche à pleine largeur."""
        return self.surface_noyau_m2 / self.profondeur_logement_m()


TOITURES = ("pente", "terrasse")


def avec_surcharges(conv: Conventions, *, profondeur_m: float | None = None,
                    coef_plancher_habitable: float | None = None,
                    surfaces: dict[str, float] | None = None,
                    varangues: dict[str, float] | None = None,
                    hauteur_etage_m: float | None = None,
                    toiture: str | None = None) -> Conventions:
    """Conventions avec HYPOTHÈSES surchargées (profondeur, plancher→habitable, surface moyenne par
    type). Les bornes gardent la géométrie saine ; ces valeurs restent « Estimé » et ne peuvent
    jamais rendre un contrôle réglementaire « Réussi ». `source` est mis à jour pour transparence."""
    import copy
    from dataclasses import replace

    prof = conv.profondeur_m if profondeur_m is None else max(8.0, min(20.0, float(profondeur_m)))
    coef = (conv.coef_plancher_habitable if coef_plancher_habitable is None
            else max(0.5, min(1.0, float(coef_plancher_habitable))))
    mods = dict(conv.modules)
    if surfaces:
        for t, s in surfaces.items():
            if t in mods and s:
                mods[t] = replace(mods[t], surface_m2=max(20.0, min(160.0, float(s))))
    if varangues:
        for t, v in varangues.items():
            if t in mods and v is not None:
                mods[t] = replace(mods[t], varangue_m2=max(0.0, min(mods[t].surface_m2, float(v))))
    # une varangue ne dépasse jamais la surface (une surface saisie plus petite la borne)
    mods = {t: (replace(m, varangue_m2=min(m.varangue_m2, m.surface_m2)) if m.varangue_m2 > m.surface_m2 else m)
            for t, m in mods.items()}

    # ETUDE-REPRISE-2 (étape 3) — hauteur d'étage courant (bornée 2,50–3,50 m) et type de toiture.
    etage = conv.hauteur_etage_m if hauteur_etage_m is None else max(2.5, min(3.5, float(hauteur_etage_m)))
    if toiture is not None and toiture not in TOITURES:
        raise ValueError(f"toiture inconnue : {toiture!r} (attendu : pente ou terrasse)")
    toit = conv.toiture if toiture is None else toiture

    src = copy.deepcopy(conv.source)
    src.setdefault("batiment", {})["profondeur_m"] = prof
    src["batiment"]["coef_plancher_habitable"] = coef
    src["batiment"]["hauteur_etage_m"] = etage
    src["batiment"]["toiture"] = toit
    for t, m in mods.items():
        src.setdefault("modules", {}).setdefault(t, {})["surface_m2"] = m.surface_m2
        src["modules"][t]["varangue_m2"] = m.varangue_m2

    return replace(conv, profondeur_m=prof, coef_plancher_habitable=coef, modules=mods, source=src,
                   hauteur_etage_m=etage, toiture=toit)


def coef_module_du_bilan(insee: str | None = None) -> float:
    """ETUDE-REPRISE-5 — coefficient plancher clos → habitable du module = 1 / le coefficient du BILAN, lu par la MÊME
    fonction que le Bilan (`Hypotheses.charger(commune)` : base île puis surcharge de la commune)."""
    from ..faisabilite.engine import Hypotheses
    return 1.0 / float(Hypotheses.charger(insee).coef_plancher_habitable)


def charger(path: str | Path | None = None, insee: str | None = None) -> Conventions:
    p = Path(path) if path else _DEFAUT
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    bat = raw["batiment"]
    mods = {k: Module(type=k, surface_m2=float(v["surface_m2"]), pieces=int(v["pieces"]),
                      varangue_m2=float(v.get("varangue_m2", 0.0)), base=k)
            for k, v in raw["modules"].items()}
    st = raw["stationnement"]
    return Conventions(
        version=str(raw["version"]),
        etiquette=str(raw.get("etiquette", "Estimé")),
        profondeur_m=float(bat["profondeur_m"]),
        largeur_coursive_m=float(bat["largeur_coursive_m"]),
        surface_noyau_m2=float(bat["surface_noyau_m2"]),
        max_logements_par_noyau=int(bat["max_logements_par_noyau"]),
        longueur_max_coursive_par_noyau_m=float(bat["longueur_max_coursive_par_noyau_m"]),
        hauteur_etage_m=float(bat["hauteur_etage_m"]),
        toiture=str(bat.get("toiture", "pente")),
        toiture_pente_m=float(bat.get("toiture_pente_m", 2.5)),
        acrotere_m=float(bat.get("acrotere_m", 0.5)),
        coef_plancher_habitable=(coef_module_du_bilan(insee) if bat["coef_plancher_habitable"] == "bilan"
                                 else float(bat["coef_plancher_habitable"])),
        retrait_inter_barre_m=float(bat["retrait_inter_barre_m"]),
        inset_zone_m=float(bat.get("inset_zone_m", 0.1)),
        modules=mods,
        repartition_equilibre=list(raw["repartition_equilibre"]),
        place_longueur_m=float(st["place_longueur_m"]),
        place_largeur_m=float(st["place_largeur_m"]),
        allee_largeur_m=float(st["allee_largeur_m"]),
        acces_largeur_m=float(st["acces_largeur_m"]),
        m2_par_place_sous_sol=float(st.get("m2_par_place_sous_sol", 25.0)),
        rampe_largeur_m=float(st.get("rampe_largeur_m", 3.5)),
        rampe_pente_max_pct=float(st.get("rampe_pente_max_pct", 18.0)),
        hauteur_sous_sol_m=float(st.get("hauteur_sous_sol_m", 3.0)),
        source=raw,
        modules_optionnels={k: dict(v) for k, v in (raw.get("modules_optionnels") or {}).items()},
        profondeurs_essai=tuple(max(8.0, min(20.0, float(x))) for x in (bat.get("profondeurs_essai_m") or ())),
    )
