"""Chiffrage HT de la seule variante géométrique désignée par la saisie."""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from typing import Annotated

from .decision import sous_sol_a_confier

from pydantic import BaseModel, ConfigDict, Field

Montant = Annotated[str, Field(pattern=r"^[0-9]{1,12}(?:[.][0-9]{1,2})?$")]
CENTIME = Decimal("0.01")


class HypothesesEconomiques(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision_id: str = Field(pattern=r"^ER-[a-f0-9]{32}$")
    scenario_ref: str = Field(min_length=1, max_length=80)
    vente_m2: Montant
    travaux_m2: Montant
    parking_place: Montant
    foncier: Montant
    autres: Montant
    solde_vise: Montant | None = None
    source: str = Field(default="", max_length=240)


def chiffrer(payload, variante, saisie):
    if payload.get("reserve_activite"):
        raise ValueError(payload["reserve_activite"])
    if payload.get("reserve_terrain"):
        raise ValueError(payload["reserve_terrain"])
    if payload.get("reserve_sol"):
        raise ValueError(payload["reserve_sol"]["message"])
    h = HypothesesEconomiques.model_validate(saisie)
    if h.revision_id != payload.get("revision_id") or h.scenario_ref != variante.get("ref"):
        raise ValueError("Le bilan appartient à une autre révision ou à une autre variante.")
    if not variante.get("stationnement", {}).get("prix_sous_reserve") and sous_sol_a_confier(
            variante, (payload.get("entrees") or {}).get("stationnement")):
        raise ValueError("Sous-sol à confier à un architecte. Le prix doit utiliser la révision du plan en surface.")
    decision = variante.get("decision") or {}
    logements = variante.get("resume", {}).get("logements")
    if type(logements) is not int or logements < 0 or not decision.get("coherent") or decision.get("plan") != logements:
        raise ValueError("Décompte du plan incohérent pour le bilan.")
    echecs = [c.get("nom") for c in variante.get("controles") or [] if c.get("resultat") == "Échoué" and c.get("nom")]
    reserve = None
    if echecs:
        reserve = "Contrôle en échec · " + ", ".join(dict.fromkeys(echecs))
    elif decision.get("statut") == "À revoir" or (decision.get("controles") or {}).get("Échoué"):
        reserve = "Le plan est à revoir."
    elif (decision.get("lecture") or {}).get("acces_isole"):
        reserve = "La desserte d’une partie des logements reste à justifier."
    elif any(c.get("nom") == "Accès en zone rouge (PPR)" and c.get("resultat") == "À confirmer"
             for c in variante.get("controles") or []):
        reserve = "Le raccord à la rue traverse la zone rouge du PPR. Sa recevabilité reste à établir."
    quantites = [variante["programme"].get("surface_tenue_m2"), variante["resume"].get("sdp_m2"),
                 variante.get("stationnement", {}).get("places"), 1, 1]
    if any(not isinstance(q, (float, int)) or isinstance(q, bool) or not Decimal(str(q)).is_finite()
           or q < 0 for q in quantites):
        raise ValueError("Une quantité du plan manque pour le bilan.")
    tarifs = [Decimal(s) for s in (h.vente_m2, h.travaux_m2, h.parking_place, h.foncier, h.autres)]
    montants = [(prix * Decimal(str(q))).quantize(CENTIME, rounding=ROUND_HALF_UP) for prix,q in zip(tarifs, quantites)]
    recettes, travaux, parking, terrain, autres = montants
    cout = travaux + parking + terrain + autres
    cible = Decimal(h.solde_vise) if h.solde_vise is not None else None
    signature = dict(revision=h.revision_id, variante=h.scenario_ref, unitaires=[format(t, ".2f") for t in tarifs],
                     quantites=[format(Decimal(str(q)).normalize(), "f") for q in quantites],
                     cible=format(cible, ".2f") if cible is not None else None,
                     source=h.source.strip(), methode=1)
    if reserve:
        signature["reserve_fonciere"] = reserve
    ref = "BE-" + sha256(json.dumps(signature, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return {"ref": ref, "quantites": quantites, "unitaires": tarifs, "montants": montants,
            "recettes": recettes, "cout": cout, "solde": recettes - cout, "cible": cible, "source": h.source.strip(),
            "reserve_fonciere": reserve,
            "foncier_admissible": recettes - travaux - parking - autres - cible if cible is not None and not reserve else None}
