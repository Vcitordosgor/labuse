"""CIRCUIT-P (lot 1.1) — LE RÉSUMÉ, composé CÔTÉ SERVEUR.

La page où Vic ira le plus souvent se lit en dix secondes : le Résumé ne montre QUE ce qui cloche.
Une ligne = un chiffre, un titre, une phrase en français, un verbe, et une CIBLE (où cliquer mène).
Trois groupes, dans cet ordre (règle 2) :
  1. « À faire, un geste de toi »      — un geste humain suffit
  2. « À corriger, un mandat pour CC »  — du code à écrire
  3. « À décider, quand tu veux »       — une décision, sans urgence
Zéro problème → aucune ligne, et la page dit « Tout coule. »

Le front NE RECALCULE RIEN : il rend ce que `composer()` produit. La règle de composition est ici,
avec un test par ligne possible (voir tests/test_circuit_p_lot1.py).

Chaque `cible` porte un `type` (`reservoir` | `robinet` | `pompe`) et des `ids`. Le front s'en sert
pour naviguer : une seule cible → page de détail ; plusieurs → circuit déplié sur ces ids.

Certaines lignes n'ont pas encore de source de données live et sortent donc à 0 (documenté au
compte-rendu comme accroche) : « écarts à la règle » et « choix LABUSE » (CIRCUIT-4, `regles_*`),
« horloge qui ment » (détecteur, `horloges`). La MÉCANIQUE est là et testée ; le branchement suit.
"""
from __future__ import annotations

# OUTILS-S2 Lot C (C.4) — verrous NON BLOQUANTS (avertissements) : cassés, ils N'empêchent PAS le
# déploiement (deploy -w) et sont EXCLUS du bandeau « À corriger » (bloquants). MÊME ensemble que
# `AVERTISSEMENT` de l'endpoint /verifier (api/dashboard.py). G8 = fraîcheur de veille / sources sans
# contrôle. Une source unique évite que « À corriger » et « À faire » se contredisent sur G8.
VERROUS_AVERTISSEMENT = {"G8"}


def _noms(items: list[dict], limite: int = 4) -> str:
    noms = [i.get("nom") or str(i.get("id")) for i in items]
    if len(noms) <= limite:
        return ", ".join(noms)
    return ", ".join(noms[:limite]) + f" et {len(noms) - limite} autre" + ("s" if len(noms) - limite > 1 else "")


def _ligne(n, couleur, titre, phrase, verbe, cible_type, ids):
    if not n:
        return None
    return {"n": n, "couleur": couleur, "titre": titre, "phrase": phrase, "verbe": verbe,
            "cible": {"type": cible_type, "ids": list(ids)}}


def composer(reservoirs: list[dict], robinets: list[dict], *,
             compteurs: dict, residuel: dict | None, run_servi: str, candidat: str | None,
             fuite_robinets=(), eau_robinets=(),
             regles_ecart: list[str] = (), regles_choix: list[str] = (),
             horloges: list[str] = (), verrous: dict | None = None,
             sources_sans_controle: list[dict] = ()) -> dict:
    """Compose le bloc `resume`. Chaque réservoir / robinet porte déjà son `etat` ([couleur, lib])
    (posé par l'endpoint via circuit_etats) : le résumé n'invente pas d'état, il regroupe.
    CIRCUIT-P3 (lot 2) : `fuite_robinets` / `eau_robinets` sont les ids de robinets REGISTRE dérivés
    par `circuit_etats.robinets_touches` (via le chiffre_id) — les MÊMES que ceux dont l'état passe
    « fuite »/« eau ancienne » dans le Circuit. Le Résumé et le Circuit comptent donc à l'identique
    (fini le « 2 fuites » à gauche / « 0 à regarder » à droite)."""
    # ── groupe 1 — À faire, un geste de toi ──────────────────────────────────────────────────
    # CIRCUIT-P2 (lot 2.4) — les lignes du Résumé sont dérivées du LIBELLÉ d'état déjà calculé
    # (etat_reservoir), source unique de vérité : un réservoir a un seul état, donc une seule ligne.
    # Cela garantit l'aller (chaque id d'une ligne est « à regarder ») ET le retour (chaque réservoir
    # « à regarder » a sa ligne) — un `absente` sans veille sort « vide » (gris), jamais « jamais
    # vérifié ». Un réservoir non couvert (« horloge qui ment », « agent en route ») est transitoire
    # ou 0 live ; sa ligne arrive via un paramètre dédié (horloges) ou un lot ultérieur.
    def lib(r):
        return (r.get("etat") or ["", ""])[1]
    quar = [r for r in reservoirs if lib(r) == "en quarantaine"]
    # TESTS-1 lot 1 — l'état INVISIBLE (rouge, CIRCUIT-6/G2 : branchée mais vide sur les témoins)
    # comptait « à regarder » sans AUCUNE ligne ici : 7 réservoirs rouges muets sur la base de test,
    # 1 (DPE ADEME) sur la base réelle. Un rouge sans ligne est exactement ce que la partition 2.3
    # interdit (chaque « à regarder » a sa ligne).
    invis = [r for r in reservoirs if lib(r) == "INVISIBLE — branchée mais vide"]
    neuf = [r for r in reservoirs if lib(r) == "nouvelle version à injecter"]
    jamais = [r for r in reservoirs if lib(r) == "jamais vérifié"]
    reverif = [r for r in reservoirs if lib(r) == "à vérifier"]
    injoign = [r for r in reservoirs if lib(r) == "producteur injoignable"]
    agents_route = [r for r in reservoirs if lib(r) == "agent en route"]
    eau_rob = sorted(eau_robinets)          # ids REGISTRE (via chiffre_id), pas les libellés de table
    eau_nouvelle = bool(residuel and residuel.get("changees"))

    g1 = [
        _ligne(len(quar), "rouge", "version en quarantaine",
               f"{_noms(quar)} — entrée, mesurée, pas servie : le filtre l'a arrêtée.",
               "Décider", "reservoir", [r["id"] for r in quar]),
        _ligne(len(invis), "rouge", "branchées mais vides (INVISIBLES)",
               f"{_noms(invis)} — la source est connectée, la fiche existe, mais RIEN n'arrive "
               "sur les témoins : le client ne la voit nulle part. Remplir ou débrancher.",
               "Voir", "reservoir", [r["id"] for r in invis]),
        _ligne(len(neuf), "ambre", "réservoir plein, à injecter",
               f"{_noms(neuf)} — le producteur a publié plus récent que ce que sert l'app.",
               "Injecter", "reservoir", [r["id"] for r in neuf]),
        _ligne(1 if eau_nouvelle else 0, "ambre", "eau nouvelle dans la pompe",
               f"{(residuel or {}).get('detail', 'des entrées ont changé')} — à calculer, puis à "
               "basculer après lecture de la note de version.",
               "Calculer", "pompe", []),
        _ligne(len(eau_rob), "ambre", "robinets servent de l'eau ancienne",
               "Calculés sur une version plus vieille que celle du réservoir. Le prochain calcul "
               "les purge.", "Voir", "robinet", eau_rob),
        _ligne(len(jamais), "ambre", "réservoirs jamais vérifiés",
               "Ni sonde ni agent n'est allé voir chez le producteur. Un agent revient avec une "
               "preuve.", "Envoyer les agents", "reservoir", [r["id"] for r in jamais]),
        _ligne(len(reverif), "ambre", "réservoirs à revérifier",
               "Le dernier contrôle est plus vieux que la cadence attendue.",
               "Vérifier", "reservoir", [r["id"] for r in reverif]),
        _ligne(len(injoign), "ambre", "producteurs injoignables",
               f"{_noms(injoign)} — la dernière sonde n'a pas pu joindre le producteur.",
               "Vérifier", "reservoir", [r["id"] for r in injoign]),
        _ligne(len(agents_route), "mauve", "agents en route",
               f"{_noms(agents_route)} — un agent lit chez le producteur, le résultat arrive.",
               "Voir", "reservoir", [r["id"] for r in agents_route]),
    ]

    # ── groupe 2 — À corriger, un mandat pour CC ─────────────────────────────────────────────
    fuite_rob = sorted(fuite_robinets)      # ids REGISTRE (via chiffre_id), pas les libellés de table
    warn = [r for r in reservoirs if lib(r) == "filtre avec des KO"]
    hm_rob = [rb for rb in robinets if rb.get("hors_moteur")]
    ecart_ids = list(regles_ecart)
    horloge_ids = list(horloges)

    g2 = [
        _ligne(len(fuite_rob), "rouge", "fuites mesurées",
               f"{len(fuite_rob)} robinets donnent un autre chiffre que le moteur sur les témoins. "
               "Chaque fuite a sa cause et son fichier.", "Voir", "robinet", fuite_rob),
        _ligne(len(ecart_ids), "rouge", "écarts à la règle",
               "Le calcul ne dit pas ce que dit le texte officiel. À trancher avec Stéphanie, "
               "extrait en face.", "Voir", "robinet", ecart_ids),
        _ligne(len(horloge_ids), "rouge", "horloge qui ment",
               "Le cron saute des communes déjà peuplées et tamponne quand même « à jour ».",
               "Voir", "reservoir", horloge_ids),
        _ligne(len(warn), "ambre", "filtres passés avec des KO",
               f"{_noms(warn)} — servies, mais des contrôles avertissent.",
               "Voir", "reservoir", [r["id"] for r in warn]),
        _ligne(len(hm_rob), "ambre", "affichages calculés hors moteur",
               f"Dans {len(hm_rob)} robinets : un chemin unique, pas encore un moteur nommé.",
               "Voir", "robinet", [rb["id"] for rb in hm_rob]),
        # CIRCUIT-5 (lot 6.2) — les VERROUS cassés remontent en rouge : la même vérité que
        # `labuse circuit verrous` (dernier passage journalisé), jamais recalculée ici.
        # OUTILS-S2 Lot C (C.4) — « À corriger » ne compte que les BLOQUANTS : les avertissements
        # (G8, fraîcheur de veille) n'y figurent pas (deploy -w) — ils vivent dans « sources sans
        # contrôle » (ci-dessous) et en « À faire » (ambre). Plus de contradiction G8.
        _ligne(len([c for c in (verrous or {}).get("casses", []) if c not in VERROUS_AVERTISSEMENT]),
               "rouge", "verrous cassés",
               "Le dernier passage de « labuse circuit verrous » a cassé : "
               + ", ".join(c for c in (verrous or {}).get("casses", []) if c not in VERROUS_AVERTISSEMENT)
               + ". Le déploiement refuse tant que ça tient. Chaque verrou a sa phrase dans VERROUS.md.",
               "Voir", "compteur", []),
        # CRON-1 lot 2 (G8) — les sources que PERSONNE ne contrôle, NOMMÉES : avec l'agent à 0 €, une
        # source hors sonde n'a plus aucun contrôleur. Ligne ROUGE tant qu'il y en a.
        _ligne(len(sources_sans_controle), "rouge", "sources sans contrôle (agent à 0 €)",
               ("Personne ne vérifie : " + ", ".join(s["name"] for s in sources_sans_controle) + ". "
                "Fixer LABUSE_AGENT_PLAFOND_EUR (l'agent du dimanche les reprend) ou leur poser une sonde amont.")
               if sources_sans_controle else "",
               "Voir", "compteur", []),
    ]

    # ── groupe 3 — À décider, quand tu veux ──────────────────────────────────────────────────
    choix_ids = list(regles_choix)
    cadences = [r for r in reservoirs if r.get("cadence_statut") == "proposee"]

    g3 = [
        _ligne(len(choix_ids), "gris", "choix LABUSE à confirmer",
               "Des définitions à nous, sans texte officiel derrière. Confirme-les ou change-les.",
               "Voir", "robinet", choix_ids),
        _ligne(len(cadences), "gris", "cadences proposées à valider",
               "Les rythmes de publication devinés pour ces sources. Corrige ceux qui ne collent "
               "pas.", "Voir", "reservoir", [r["id"] for r in cadences]),
        # CIRCUIT-5 (lot 6.2) — les tables orphelines et les réservoirs muets attendent le
        # geste de Vic : listés, jamais supprimés en autonomie.
        _ligne(len((verrous or {}).get("orphelines", [])), "gris", "tables orphelines à purger",
               "Hors carte, hors exploitation — chacune avec son action proposée "
               "(TABLES-ORPHELINES.md). « labuse tables purger --apply » les déplace vers le "
               "schéma poubelle, jamais un DROP.", "Voir", "compteur", []),
        _ligne(len((verrous or {}).get("muets", [])) + len((verrous or {}).get("rattachements", [])),
               "gris", "réservoirs sans lecteur, données sans réservoir",
               "Source à retirer, ou lecteur manquant ? Et des tables servies sans ligne au "
               "catalogue. La question est posée dans TABLES-ORPHELINES.md.",
               "Voir", "compteur", []),
    ]

    groupes = [
        {"titre": "À faire, un geste de toi", "lignes": [x for x in g1 if x]},
        {"titre": "À corriger, un mandat pour CC", "lignes": [x for x in g2 if x]},
        {"titre": "À décider, quand tu veux", "lignes": [x for x in g3 if x]},
    ]
    total = sum(len(g["lignes"]) for g in groupes)

    # ── quatre repères — LUS des compteurs uniques (règle 2.2), jamais recalculés ──────────────
    a_jour = compteurs.get("a_jour", 0)
    n_res = compteurs.get("reservoirs", len(reservoirs))
    coh = compteurs.get("robinets_coherents", 0)
    n_rob = compteurs.get("robinets", len(robinets))
    kpis = [
        {"valeur": a_jour, "sur": n_res, "libelle": "réservoirs à jour et vérifiés", "detail": "compteur"},
        {"valeur": coh, "sur": n_rob, "libelle": "robinets sans rien à signaler"},
        {"valeur": compteurs.get("chiffres", len({c for rb in robinets for c in rb.get('chiffres') or []})),
         "libelle": "chiffres définis une fois"},
        {"valeur": run_servi, "candidat": candidat, "libelle": "run servi"},
    ]
    return {
        "total": total,
        "kpis": kpis,
        "groupes": groupes,
        "reste": {"reservoirs": n_res, "robinets": n_rob,
                  "chiffres": compteurs.get("chiffres", 0)},
    }


# ══════════════════════ CIRCUIT-P4 (lot 2) — L'ONGLET « À FAIRE » ══════════════════════
# Une LISTE ordonnée, calculée ICI (le front ne recalcule rien), vide si rien à faire. CINQ types
# de lignes SEULEMENT, chacune avec un verbe et UN bouton d'action (plus, parfois, un lien discret
# « voir »/« lire ») :
#   · Injecter — une source en « nouvelle version » (la vanne existe).
#   · Déposer  — une manuelle « échue » (le dépôt de fichier existe).
#   · Calculer — des sources injectées OU des règles PLU changées depuis le run servi (lot 4 enrichit
#                la liste « ce que ça touche »).
#   · Basculer — un candidat prêt ; bouton GRISÉ avec la raison tant qu'un Calculer le précède
#                (ou que la note de version n'est pas lue).
#   · Décider  — un verrou cassé, lien vers son détail.
# Le nombre de l'onglet = le nombre de lignes. Ordre : le flux de la donnée (injecter → calculer →
# basculer), puis le manuel (déposer), puis la décision (décider) — arbitrage écrit au rapport.

def _ligne_af(type_, couleur, titre, phrase, bouton, *, ghost=None, cible=None):
    ligne = {"type": type_, "couleur": couleur, "titre": titre, "phrase": phrase, "bouton": bouton}
    if ghost:
        ligne["ghost"] = ghost
    if cible:
        ligne["cible"] = cible
    return ligne


#: CIRCUIT-P7 (lot 4) — un calcul unique décide si « Calculer » apparaît (le front ne recompte rien).
def _calculer_present(calculer: dict | None, residuel: dict | None) -> bool:
    if calculer and calculer.get("actif"):
        return True
    return bool(residuel and residuel.get("changees"))


def total_a_faire(reservoirs: list[dict], *, fuites_robinets=(), ecarts=(),
                  verrous: dict | None = None, candidat: str | None = None,
                  calculer: dict | None = None, residuel: dict | None = None,
                  tuiles: dict | None = None) -> int:
    """CIRCUIT-P7 (lot 4) — L'INVARIANT, une fonction : le compteur « À faire » = la somme EXACTE des
    pastilles non vertes (Sources + Circuit) et des actions en attente. C'est ce que rend la tuile
    « tâches à effectuer » du Pilotage (lecture) ET la longueur de la liste de `composer_a_faire`.
      · Sources non vertes qui font une ligne : nouvelle version de CLASSE B (Injecter — les A s'injectent
        seules la nuit, TABLEAU-1) · échue (Déposer). « jamais vérifiée » (gris), « à jour » (mint) et
        « sonde en panne » (non bloquant, TABLEAU-1 → section santé) n'en font pas.
      · Circuit non vert : chaque robinet qui lit hors moteur (fuite) · chaque écart ouvert · chaque
        verrou cassé BLOQUANT (Décider). G8 (avertissement) ne compte pas — il vit dans « tout tourne ».
      · Actions en attente : Calculer (des entrées ont changé) · Basculer (un candidat est prêt).
      · Tuiles périmées (DASHBOARD-FIX-1 point 5) : la ligne BLOQUANTE « Reconstruire les tuiles » de
        composer_a_faire compte aussi ici — sans elle l'invariant tuile Pilotage = onglet se brisait
        dès qu'une bascule laissait les tuiles en arrière."""
    from . import autonomie
    def lib(r):
        return (r.get("etat") or ["", ""])[1]

    def _injectable_b(r):
        if lib(r) != "nouvelle version":
            return False
        return autonomie.classe_source(r.get("nom") or "", r.get("categorie"))[0] == "B"
    n_src = sum(1 for r in reservoirs if _injectable_b(r) or lib(r) == "échue")
    casses_bloquants = [v for v in (verrous or {}).get("casses", []) if v not in VERROUS_AVERTISSEMENT]
    n_circuit = len(list(fuites_robinets)) + len(list(ecarts)) + len(casses_bloquants)
    n_actions = (1 if _calculer_present(calculer, residuel) else 0) + (1 if candidat else 0)
    n_tuiles = 1 if (tuiles or {}).get("perime") else 0
    return n_src + n_circuit + n_actions + n_tuiles


def composer_a_faire(reservoirs: list[dict], *, residuel: dict | None, candidat: str | None,
                     run_servi: str, verrous: dict | None = None,
                     fuites_robinets: list[dict] = (), ecarts: list[dict] = (),
                     etats_compte: dict | None = None, contexte: str | None = None,
                     dates: dict | None = None, derniere_bascule: str | None = None,
                     calculer: dict | None = None, tuiles: dict | None = None) -> dict:
    """Compose l'onglet « À faire » (lot 2, invariant CIRCUIT-P7 lot 4). Ordre : ROUGE (verrou cassé →
    fuite → écart → sonde en panne), puis AMBRE (injecter → calculer → basculer → déposer). Chaque
    pastille non verte de Sources et du Circuit a SA ligne ici (fuite et écart du contrôle compris —
    c'était le bug à fermer) ; « jamais vérifiée » n'en fait pas (elle appelle l'agent depuis Sources).
    `calculer` (lot 4) porte le détail du registre ; sinon on retombe sur le signal résiduel."""
    def lib(r):
        return (r.get("etat") or ["", ""])[1]

    lignes: list[dict] = []

    # ── ROUGE d'abord ────────────────────────────────────────────────────────────────────────
    # (R1) verrous cassés BLOQUANTS — une ligne rouge par verrou (le déploiement refuse tant que ça
    # tient). OUTILS-S2 Lot C (C.4) : G8 (VERROUS_AVERTISSEMENT) est un AVERTISSEMENT non bloquant
    # (fraîcheur de veille) — exclu du bandeau « À corriger » (bloquants), il NE remonte PAS en rouge
    # ici mais en AMBRE plus bas (même vérité partout). On sépare les deux listes maintenant.
    casses = (verrous or {}).get("casses", [])
    verrous_bloquants = [v for v in casses if v not in VERROUS_AVERTISSEMENT]
    verrous_avert = [v for v in casses if v in VERROUS_AVERTISSEMENT]
    for verrou in verrous_bloquants:
        lignes.append(_ligne_af(
            "decider", "rouge", f"Décider — verrou {verrou} cassé",
            f"Le dernier passage de « labuse circuit verrous » a cassé sur {verrou}. Le déploiement "
            "refuse tant que ça tient ; chaque verrou a sa phrase dans VERROUS.md.",
            {"label": "Décider", "action": "decider", "verrou": verrou},
            cible={"type": "compteur", "ids": []}))

    # (R2) FUITE — un robinet lit hors moteur (prend son chiffre ailleurs qu'au moteur). CIRCUIT-P7
    # lot 4 : cette ligne MANQUAIT (le bug). « voir dans le Circuit » ouvre le robinet.
    for rb in fuites_robinets:
        lignes.append(_ligne_af(
            "decider", "rouge", f"Décider — fuite : « {rb.get('nom') or rb.get('id')} » lit hors moteur",
            "Ce robinet prend ses chiffres dans une requête propre au lieu du moteur.",
            {"label": "Décider", "action": "decider", "robinet": rb.get("id")},
            ghost={"label": "voir dans le Circuit", "action": "voir_circuit"},
            cible={"type": "robinet", "ids": [rb.get("id")]}))

    # (R3) ÉCART — une donnée diffère entre deux lectures (circuit_ecarts ouvert). Idem : manquait.
    for e in ecarts:
        nom = e.get("chiffre_id") or "un chiffre"
        va, vb = e.get("valeur_a"), e.get("valeur_b")
        ra, rb = e.get("robinet_a"), e.get("robinet_b")
        rid = e.get("robinet_a_id")
        detail = (f"{ra} : {va} · {rb} : {vb}" if rb else f"{ra} : {va}")
        lignes.append(_ligne_af(
            "decider", "rouge", f"Décider — écart : « {nom} » diffère entre deux endroits",
            f"{detail}. Même chiffre, deux lectures.",
            {"label": "Décider", "action": "decider", "ecart": nom},
            ghost={"label": "voir dans le Circuit", "action": "voir_circuit"},
            cible=({"type": "robinet", "ids": [rid]} if rid else {"type": "compteur", "ids": []})))

    # (R4) SONDE EN PANNE — TABLEAU-1 (point 3+5) : signal NON BLOQUANT (une panne de sonde n'a jamais
    # rendu la donnée fausse). Ce n'est pas une décision de Vic → PLUS de carte rouge ici ; l'état
    # remonte dans « Est-ce que tout tourne ? » (tuile Veille). Le grace injoignable < 7 j est posé en
    # amont (circuit_etats.etat_reservoir) : un amont simplement en panne n'est même pas « en panne ».

    # (R5) RECONSTRUIRE LES TUILES — ALGO-FIX-1 (point 4) : les tuiles matérialisées (mvt_parcels) sont
    # PÉRIMÉES vs le run/résiduel servi (une bascule trop longue pour être enchaînée, ou un re-score
    # hors geste). Ligne BLOQUANTE : tant qu'elle tient, la carte sert l'ANCIEN run — et le DIT
    # (/map/tiles/meta.perime). « Reconstruire » relance le geste build-mvt.
    tu = tuiles or {}
    if tu.get("perime"):
        est = tu.get("estimation_min")
        run_carte = tu.get("run_carte")
        carte_le = (tu.get("carte_le") or "")[:10]
        if tu.get("motif") == "run" and run_carte:
            pourquoi = f"Les tuiles de la carte sont bâties sur « {run_carte} » alors que l'app sert « {run_servi} »"
        else:  # amont : même run mais résiduel/score recalculé depuis le build des tuiles
            pourquoi = (f"Les tuiles de la carte datent du {carte_le or 'dernier build'} ; le résiduel/le score "
                        f"servi a été recalculé depuis (run « {run_servi} »)")
        lignes.append(_ligne_af(
            "reconstruire", "rouge", "Reconstruire les tuiles de la carte",
            (pourquoi + (f" — reconstruction estimée à ~{est} min." if est else " — à reconstruire.")
             + " En attendant, la carte affiche l'ancien run et le signale."),
            {"label": "Reconstruire", "action": "reconstruire"},
            cible={"type": "compteur", "ids": []}))

    # ── AMBRE ensuite : injecter → calculer → basculer → déposer ───────────────────────────────
    # TABLEAU-1 (point 5) — le VERROU D'AVERTISSEMENT (G8) ne fait PLUS de carte « à décider » : c'est un
    # signal NON BLOQUANT (fraîcheur de veille), il vit désormais dans « Est-ce que tout tourne ? ». On ne
    # met devant Vic que de vraies décisions. (`verrous_avert` reste calculé pour la section santé.)

    # (1) INJECTER — une ligne par source de CLASSE B en nouvelle version (celles qui attendent le clic de
    # Vic). TABLEAU-1 (point 1) : les sources de CLASSE A (référence à faible risque — Population INSEE,
    # Annuaire, SUP, OFB/APER…) s'injectent SEULES la nuit (job injection-nuit) → elles ne sont JAMAIS une
    # décision de Vic et ne remontent plus ici. Classe lue par nom (toutes les A visées y sont nommées).
    from . import autonomie
    for r in reservoirs:
        if lib(r) == "nouvelle version":
            classe, _ = autonomie.classe_source(r.get("nom") or "", r.get("categorie"))
            if classe != "B":
                continue
            vanne = r.get("vanne") or {}
            vu = (r.get("veille") or {}).get("vu")
            lignes.append(_ligne_af(
                "injecter", "ambre", f"Injecter {r['nom']}",
                (f"Le producteur a publié {('« ' + str(vu) + ' »') if vu else 'plus récent'} que "
                 f"ce que sert l'app ({r.get('millesime') or 'version inconnue'}). Source structurante : "
                 "elle ne s'injecte jamais seule — à toi de valider."),
                {"label": "Injecter", "action": "injecter", "source": r["id"],
                 "vanne": vanne.get("label")},
                cible={"type": "reservoir", "ids": [r["id"]]}))

    # (2) CALCULER — sources injectées OU règles PLU changées depuis le run servi (lot 4 enrichit).
    calc = calculer if (calculer and calculer.get("actif")) else None
    calc_present = _calculer_present(calculer, residuel)
    if calc:
        lignes.append(_ligne_af(
            "calculer", "ambre", calc.get("titre") or "Calculer le résiduel",
            calc.get("phrase") or "Des entrées ont changé depuis le run servi.",
            {"label": "Calculer", "action": "calculer"},
            ghost={"label": "voir les changements", "action": "voir_changements"}))
    elif calc_present:
        lignes.append(_ligne_af(
            "calculer", "ambre", "Calculer le résiduel",
            f"{residuel.get('detail', 'Des entrées ont changé')} — à recalculer, puis à basculer.",
            {"label": "Calculer", "action": "calculer"},
            ghost={"label": "voir les changements", "action": "voir_changements"}))

    # (3) BASCULER — candidat prêt ; grisé tant qu'un Calculer le précède (le score lit la capacité).
    if candidat:
        raison = "après le calcul du résiduel" if calc_present else None
        lignes.append(_ligne_af(
            "basculer", "ambre", f"Basculer sur {candidat}",
            (f"Candidat prêt. {'À faire après le calcul ci-dessus — le score lit la capacité.' if calc_present else 'Lis la note de version, puis bascule.'}"),
            {"label": "Basculer", "action": "basculer", "candidat": candidat,
             "disabled": bool(raison), "raison": raison},
            ghost={"label": "Lire la note", "action": "note_version", "candidat": candidat}))

    # (4) DÉPOSER — une ligne par manuelle échue (le dépôt de fichier existe).
    for r in reservoirs:
        if lib(r) == "échue":
            cad = r.get("cadence_jours")
            lignes.append(_ligne_af(
                "deposer", "ambre", f"Déposer {r['nom']}",
                (f"Source manuelle échue{f' — cadence {cad} j' if cad else ''} : dernier dépôt "
                 f"{(r.get('dernier_controle') or '')[:10] or 'jamais'}. Ne touche ni le résiduel ni le score."),
                {"label": "Déposer un fichier", "action": "deposer", "source": r["id"]},
                cible={"type": "reservoir", "ids": [r["id"]]}))

    ec = etats_compte or {}
    calme = {
        "nouvelles": ec.get("nouvelle version", 0),
        "pannes": ec.get("sonde en panne", 0),
        "jamais": ec.get("jamais vérifiée", 0),
        "vitrine": ec.get("total", len(reservoirs)),
        # COUVERTURE-24 — le nombre CLIENT (sources_catalog.compter_sources), à côté de la vitrine admin
        "comptees": ec.get("comptees"),
        "derniere_bascule": derniere_bascule,
    }
    return {"total": len(lignes), "lignes": lignes, "contexte": contexte,
            "dates": dates or {}, "calme": calme}
