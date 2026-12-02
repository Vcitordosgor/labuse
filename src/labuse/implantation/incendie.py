"""ETUDE-FORMES-3 (point 3) — distance à l'escalier selon la famille du bâtiment (sécurité incendie, habitation).

Source relue sur Légifrance : arrêté du 31 janvier 1986 relatif à la protection contre l'incendie des bâtiments
d'habitation, version en vigueur au 01/12/2026.

* Art. 3, 2° — deuxième famille : « habitations collectives comportant au plus trois étages sur rez-de-chaussée ».
  Au-delà (plancher bas du logement le plus haut à 28 m au plus) : troisième famille.
* Art. 3, 3° — troisième famille A : « la distance entre la porte palière de logement la plus éloignée et l'accès à
  l'escalier soit au plus égale à dix mètres » ; troisième famille B : « habitations ne satisfaisant pas à l'une des
  conditions précédentes ». Les 10 m CLASSENT le bâtiment (A ou B), ils ne l'interdisent pas.
* Art. 30 — « Pour les circulations horizontales à l'air libre des bâtiments de troisième famille B et de quatrième
  famille, la distance maximale à parcourir entre la porte de logement la plus éloignée et l'accès à l'escalier doit
  être de 25 mètres. » Les coursives dessinées par LABUSE sont à l'air libre : en troisième famille, la porte la plus
  éloignée est donc à 25 m au plus de l'escalier (10 m s'il se classe en A, 25 m s'il se classe en B).
* Art. 31 — 15 m pour les circulations « à l'abri des fumées » (chapitre II, section 2) : LABUSE ne dessine pas ce
  type de circulation, la règle ne s'applique pas au plan.
* Deuxième famille : aucune distance porte → escalier dans les art. 4 à 28 (ni à l'art. 30, qui ne vise que 3e B et
  4e famille). Rien n'est établi : la convention de LABUSE (`longueur_max_coursive_par_noyau_m`) reste inchangée.

Un niveau de combles habitables compte comme un étage (il porte des logements superposés).
"""
from __future__ import annotations

from dataclasses import replace

DISTANCE_MAX_3E_FAMILLE_M = 25.0
CITATION_ART_30 = ("arrêté du 31 janvier 1986, art. 30 : 25 m au plus entre la porte de logement la plus éloignée "
                   "et l'accès à l'escalier (circulations à l'air libre, 3e famille B et 4e famille)")


def famille(niveaux_logements: int) -> int:
    """Famille (art. 3) d'un collectif de `niveaux_logements` niveaux habités, rez compris (combles comptés)."""
    return 2 if niveaux_logements <= 4 else 3


def conv_pour_famille(conv, niveaux_logements: int):
    """Conventions bornées par la distance à l'escalier ÉTABLIE pour la famille ; inchangées sinon (2e famille)."""
    if famille(niveaux_logements) < 3:
        return conv
    if conv.longueur_max_coursive_par_noyau_m <= DISTANCE_MAX_3E_FAMILLE_M + 1e-9:
        return conv
    return replace(conv, longueur_max_coursive_par_noyau_m=DISTANCE_MAX_3E_FAMILLE_M)
