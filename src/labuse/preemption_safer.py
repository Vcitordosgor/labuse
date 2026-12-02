"""COUVERTURE-24 lot 3 — préemption SAFER : LES libellés servis (une seule source pour l'écriture en base,
la fiche, et le test qui les verrouille).

Base : décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017, texte 21), art. 1 — la SAFER de La
Réunion peut préempter, sans condition de durée ni de superficie minimale, les biens entrant dans le champ
de l'article L. 143-1 du code rural et de la pêche maritime, sur toute l'île, et seulement si les droits de
préemption prioritaires du code de l'urbanisme n'ont pas été exercés. Décret lu par Vic le 01/12/2026.

Règle LABUSE : terrain en zone A ou N du PLU ⇒ « Préemption SAFER possible » + base légale + réserve.
Jamais « préempté » ni « soumis à préemption » sans réserve. Commune sans PLU (Saint-Philippe) : non
vérifié (la règle lit le zonage du PLU).
"""
from __future__ import annotations

LIBELLE = "Préemption SAFER possible — terrain en zone agricole ou naturelle du PLU"
BASE_LEGALE = ("Décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017), art. 1 — SAFER de La Réunion, sans "
               "condition de durée ni de superficie minimale ; article L. 143-1 du code rural et de la pêche "
               "maritime")
RESERVE = ("sous réserve des exemptions du code rural (notamment bois et forêts) et après les droits de "
           "préemption de la commune")
#: libellé court de la ligne « non vérifié » (commune sans zonage A/N en base : RNU)
LIBELLE_COURT = "Préemption SAFER"
#: formulations interdites (affirmation sans réserve)
INTERDITS = ("préempté", "soumis à préemption", "soumise à préemption")
