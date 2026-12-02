"""FICHE-20-FIX-2 (4) — libellé de la FONCTION d'un dirigeant à partir du code rôle RNE (INPI).

Les libellés viennent de la SOURCE elle-même : le RNE sert, pour le second rôle, le couple
(`secondRoleEntreprise`, `libelleSecondRoleEntreprise`), relevé dans `pm_dirigeants.raw` le 02/12/2026 ;
« 30 = gérant » est documenté au modèle (`models.py`, PmDirigeant.role_entreprise). Un code sans libellé
connu n'est JAMAIS deviné : « fonction non précisée au RNE ».
"""
from __future__ import annotations

_ROLES = {
    "30": "Gérant",                                                # models.py (« 30 » = gérant)
    "41": "Associé unique (qui participe à l'activité EURL)",       # RNE libelleSecondRoleEntreprise
    "53": "Directeur général",                                     # idem
    "65": "Administrateur",                                        # idem
    "75": "Associé indéfiniment responsable",                      # idem
    "99": "Autre fonction",                                        # idem (« Autre »)
}

INCONNUE = "fonction non précisée au RNE"


def fonction_rne(code) -> str:
    return _ROLES.get(str(code).strip() if code is not None else "", INCONNUE)
