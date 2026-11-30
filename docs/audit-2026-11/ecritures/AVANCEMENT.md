# AVANCEMENT — CORRECTIONS 2 à 6 (session autonome du 30/11/2026)

Worktree `~/Desktop/labuse-corrections`, branche `fix/corrections-2-6` (depuis `main` local `7d6933510`,
`fix/retouches-1129` fusionnée en avance rapide → `ce2bc7ff4`). API 7712 (lanceur lecture seule
`scripts/api_lecture_seule.py`), front 10512. Base `labuse` : LECTURE SEULE. Essai : `labuse_scanfix`
(schéma `c2`). Téléchargements : `/tmp/correction2/`. q_v20 au départ et à chaque mesure : 433 229 / −444371845711.

Reprendre : `cd ~/Desktop/labuse-corrections && git log --oneline ce2bc7ff4..HEAD`

| Mandat | État | Commits | Compte rendu |
|---|---|---|---|
| CORRECTION-2 | code + mesures + essais faits ; écritures à autoriser ; mesure DVF faite sur 31 parcelles (200 demandées) | `2d7257485` `4305b45cc` `c1faf65d9` `cab39cb8d` | CORRECTION-2-COMPTE-RENDU.md |
| CORRECTION-3 | fait (code, mesure, essais) ; écritures à autoriser | `bd880cd4a` `6b0566cba` `c25f1a94e` `1b8ce97ed` | CORRECTION-3-COMPTE-RENDU.md |
| CORRECTION-4 | fait (aucune écriture nécessaire) | `b7ef5960b` `140f13cba` | CORRECTION-4-COMPTE-RENDU.md |
| CORRECTION-5 | fait ; rafraîchissement du cache à autoriser | `fbc2a5750` `f25037fef` `1b8ce97ed` | CORRECTION-5-COMPTE-RENDU.md |
| CORRECTION-6 | fait en partie (G2 G3 G5 E3 B1 C1 H1 K1 L2 L3 A5) ; reste listé au compte rendu | `d40c2d0bb` `2bdce3a25` `fae23bca0` | CORRECTION-6-COMPTE-RENDU.md |

Fin de session : fix/retouches-1129 refusionnée (déjà à jour, ce2bc7ff4) ; tests : 211 verts, 23 rouges attendus (21 CORRECTION-2 et 2 CORRECTION-5, données à écrire) ; front 47/47, tsc propre ; bilans 0 écart ; serveurs arrêtés.
Requête orpheline en base (pid 28424, lecture seule, lancée par cette session) : annulation refusée par le
garde-fou de l'outil ; `SELECT pg_cancel_backend(28424);` à faire à la main si elle tourne encore.

## 30/11/2026 après-midi — écritures autorisées jouées

12 lots joués dans `labuse` (aucun sauté, aucun annulé), q_v20 et 203 bilans de garde inchangés après chacun :
voir `ECRITURES-JOUEES-1130.md` (sauvegardes, empreintes, retours arrière). Décisions appliquées : C5-D2
(personne publique), C6-D2 (code 99 : code fait, marqueurs à autoriser), C6-D3 (mixité du Port neutre),
piscines (deux nombres + « i »). Mesures C2-D1 et C6-D1 faites, rien appliqué (DECISIONS.md).
Suite complète triée, 22 régressions de la branche corrigées. Requête orpheline 28424 : n'est plus en base.
Serveurs 7712 / 10512 arrêtés. Branche `fix/corrections-2-6`, HEAD : voir `git log -1` (rien poussé, rien fusionné).
