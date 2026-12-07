"""Chargement de la configuration : variables d'environnement + fichiers YAML.

Les règles et poids de la cascade/scoring vivent en YAML (brief §2/§7 : « règles
et poids en config », tunables, nourris par le feedback). Le code ne hardcode pas
de seuil métier.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# SECTEUR-1 (S6) — source UNIQUE des noms de modèles + garde des modèles retirés. Module au niveau
# `labuse` (PAS dans le package `ai`, dont l'__init__ importe l'agent → config : cycle évité).
from .ai_models import DEFAULT_AGENT_MODEL as _DEFAULT_AGENT_MODEL, RETIRED_MODELS as _RETIRED_MODELS


def _repo_root() -> Path:
    # src/labuse/config.py -> remonter à la racine du dépôt
    return Path(__file__).resolve().parents[2]


# ── .env ROBUSTE au mode de lancement (correctif C1, revue Vic 07/07) ──
# Chargé par l'APPLICATION elle-même, chemin résolu depuis la RACINE DU DÉPÔT — plus jamais
# dépendant du cwd ni de qui lance quoi d'où (une relance nue du serveur avait privé le
# copilote d'ANTHROPIC_API_KEY → stub alors que la clé existait). override=False : un
# environnement explicitement posé par l'opérateur garde la priorité.
load_dotenv(_repo_root() / ".env", override=False)


class Settings(BaseSettings):
    """Réglages d'environnement (préfixe LABUSE_)."""

    model_config = SettingsConfigDict(env_prefix="LABUSE_", env_file=str(_repo_root() / ".env"),
                                      extra="ignore")

    database_url: str = "postgresql+psycopg://labuse:labuse@localhost:5432/labuse"

    # ── Pool de connexions SQLAlchemy (VITESSE-FIX-1 lot A) ──
    # Défauts = comportement historique EXPLICITÉ (5 + 10 = 15 connexions/worker) : la pression de
    # connexions est INCHANGÉE vs l'implicite précédent (garde-fou : 5 workers × 15 = 75 < max_connections).
    # `pool_recycle` (nouveau) évite les connexions mortes après une longue inactivité (aucun effet vitesse
    # direct, robustesse). `pool_pre_ping` (déjà en place) reste actif.
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_recycle_s: int = 1800          # 30 min ; -1 = jamais recyclé
    db_pool_pre_ping: bool = True
    db_pool_timeout_s: float = 30.0        # NU4-FIX-1 (E/R2) — attente max d'une connexion du pool
    # `statement_timeout` appliqué UNIQUEMENT aux requêtes de l'API (SET LOCAL par requête via get_db) —
    # JAMAIS au moteur partagé, car les batchs CLI (ingestion, scoring, résiduel) tournent légitimement
    # des minutes/heures. 0 = désactivé. 60 s : plafond « anti-emballement » qui ne coupe AUCUNE requête
    # de service légitime (la fiche pré-lot-B monte à ~15 s, ~23 s sous charge ; après lot B ~1 s → peut
    # être resserré). Réglable en prod par LABUSE_API_STATEMENT_TIMEOUT_MS.
    api_statement_timeout_ms: int = 60000
    # ETUDE-ASYNC-1 — borne DURE du moteur d'implantation (Étude de faisabilité). Le calcul tourne dans un
    # PROCESSUS SÉPARÉ (jamais la boucle de l'API) ; au-delà de cette borne le processus est TUÉ (SIGTERM
    # puis SIGKILL — plus jamais de thread fantôme qui affame les autres requêtes) et le client reçoit le
    # message honnête « étude trop lourde, relancez ». Réglable en prod par LABUSE_ETUDE_TIMEOUT_S ; une
    # valeur basse (recette) force un dépassement pour prouver la mise à mort.
    # ETUDE-PLAFOND-1 (décision Vic) — on LAISSE le calcul finir, quitte à attendre : la prod (VPS) est
    # ~1,7× plus lente que le Mac (3,25 s vs 1,91 s sur la même boucle), donc Saint-André à N=150 (30,4 s
    # froid sur le Mac) y prendrait 50–75 s, AU BORD ou AU-DESSUS de l'ancien plafond de 60 s. Borne portée
    # à 120 s pour que la grille N=150 ABOUTISSE partout (le résultat ne baisse pas) au lieu d'être tuée.
    # Toute la chaîne AVAL est relevée en conséquence (front fetch 150 s, Caddy/nginx read_timeout 150 s —
    # cf. docs/deploiement/etude-v6-2-timeouts.md) ; le keep-alive uvicorn (75 s) borne les connexions
    # INACTIVES, pas une requête en vol → inchangé.
    etude_timeout_s: float = 120.0
    # ETUDE-FIABLE-1 (LOT A) — DÉTERMINISME de la recherche d'implantation. Le RÉSULTAT ne dépend plus de
    # la vitesse de la machine : la grille examine un NOMBRE FIXE de candidats (constante de config), dans
    # le même ordre partout → mêmes candidats, même meilleur, même chiffre. Le budget en SECONDES n'arbitre
    # plus le résultat ; il reste un GARDE-FOU (filet) qui, s'il coupe avant d'avoir examiné les N candidats
    # prévus, marque la recherche « partielle » (honnête) au lieu de rendre un chiffre non reproductible.
    #   · etude_grille_max_candidats : nombre de candidats examinés (plafond déterministe). La grille pleine
    #     vaut au plus 3 formes × 6 niveaux × 15 fractions = 270 (144 en grille grossière > 5000 m²).
    #   · etude_grille_garde_fou_s : filet de sécurité temps, SOUS etude_timeout_s (120 s). S'il coupe → partielle.
    # Valeur retenue = 150 (ETUDE-FIABLE-1 LOT A2/A3, décision Vic) : le résultat est IDENTIQUE de N=150 à
    # 270 (le meilleur candidat tombe dans les 150 premiers → capmax 28/18/12), et 150 laisse PLUS de marge
    # sous le filet de 45 s que 200 (Saint-André ~42,9 s à N=200 était trop près du filet). Durées à N=150
    # (Mac 8 c, mesure propre) reportées dans reports/ETUDE-FIABLE-1.md (tableau A3). La grille complète (270)
    # dépasse 60 s sur Saint-André (67,8 s → tuée) : on ne l'utilise pas. Le filet 45 s reste SOUS la borne
    # API (60 s) avec marge pour planches/enrichissements.
    # ETUDE-FIABLE-1 (R2) — le filet était à 45 s, mais la grille N=150 de Saint-André prend ~49 s À FROID
    # (cache vide) : le filet la coupait → « partielle » non reproductible (R2 rouge sur un Mac lent/chargé).
    # Le filet ne doit JAMAIS couper le N retenu sur les témoins.
    # ETUDE-PLAFOND-1 — N=150 GARDÉ (le résultat ne baisse pas). La prod ~1,7× plus lente que le Mac → le
    # filet est porté de 57 à 100 s pour laisser la grille N=150 ABOUTIR sur le serveur (Saint-André y
    # grimpe à 50–75 s à froid), au lieu de rendre « partielle ». 100 s reste SOUS la borne dure (120 s),
    # donc « partielle » est toujours signalée AVANT la mise à mort du processus (marge de 20 s pour les
    # enrichissements + l'enregistrement de la révision).
    etude_grille_max_candidats: int = 150      # LABUSE_ETUDE_GRILLE_MAX_CANDIDATS (déterministe)
    etude_grille_garde_fou_s: float = 100.0    # LABUSE_ETUDE_GRILLE_GARDE_FOU_S (filet, pas le résultat)
    # FIX-NU3-3 (K-CHG-01/02/03, décision Vic) — SOUS CHARGE, deux goulots CPU/RAM écrasaient « fiche &
    # carte < 1 s » à 25 users (weasyprint à 26 s, 26 processus d'étude, swap saturé). On les met en FILE :
    #   · `pdf_rendu_max` : nb de rendus PDF (weasyprint) simultanés — les suivants ATTENDENT (deux à la fois) ;
    #   · `etude_processus_max` : plafond de processus d'étude simultanés — au-delà, la file est pleine → 503
    #     honnête (« trop de monde, réessayez ») plutôt que de faire tomber fiche/carte pour tout le monde.
    # Bornes volontairement basses sur le Mac 8 c/8 Go ; relevables en prod (VPS 6 c/11 Go) par env.
    pdf_rendu_max: int = 2                     # LABUSE_PDF_RENDU_MAX
    etude_processus_max: int = 3              # LABUSE_ETUDE_PROCESSUS_MAX
    etude_file_attente_s: float = 20.0        # attente max d'une place avant 503 (LABUSE_ETUDE_FILE_ATTENTE_S)
    # NU4-FIX-1 (E/R1) — le rendu PDF (weasyprint/Cairo/Pango) tourne HORS-PROCESS (pool de processus
    # enfants, spawn) : un crash natif ou un OOM tue l'ENFANT, jamais le worker API. Mémoire bornée par
    # enfant (RLIMIT_AS) et enfant recyclé après N rendus (fuites fonts/cairo non cumulées). Timeout dur.
    pdf_process_isole: bool = True             # LABUSE_PDF_PROCESS_ISOLE (0 = rendu in-process, legacy/CI)
    pdf_mem_max_mo: int = 1536                 # borne mémoire d'un process de rendu (0 = pas de borne)
    pdf_recycle_tasks: int = 40                # rendus avant recyclage d'un process enfant
    pdf_rendu_timeout_s: float = 120.0         # délai dur d'un rendu avant abandon propre (RenderError)

    # ── Mode de déploiement : local (démo dev) | pilot (client encadré) | production ──
    # Pilote/production : cookies Secure, CORS restreint, /docs protégés, auth OBLIGATOIRE
    # (sans LABUSE_AUTH_PASSWORD, les routes métier répondent 503 — fail-closed, jamais ouvert).
    env: str = "local"
    # POST-DEPLOY-1 (décision Vic) — le COMPTE « pilote » PARTAGÉ est SUPPRIMÉ : plus aucune connexion
    # par mot de passe partagé, plus de second facteur partagé. Seuls les comptes NOMINATIFS (email +
    # argon2id + 2FA TOTP par compte) se connectent. `auth_password` ne sert PLUS à se connecter : il
    # reste l'INTERRUPTEUR qui ACTIVE l'authentification (présent → routes métier gardées ; absent hors
    # 'local' → 503 fail-closed). Mot de passe en clair OU "sha256:<hexdigest>" ; jamais en dur.
    auth_password: str | None = None
    # Clé de signature des cookies de session ; absente → clé éphémère (sessions perdues au
    # redémarrage — acceptable en local, à définir en pilote).
    secret_key: str | None = None
    session_hours: float = 12.0
    # PARCOURS-FIX-1 (Lot 2.4) — « Se souvenir de moi » : durée de session ÉTENDUE quand la case est
    # cochée à la connexion (défaut 30 jours). Décochée → `session_hours` (12 h), le défaut raisonnable.
    session_hours_souvenir: float = 24.0 * 30
    # AUDIT COMPTES · A5 — seuil du SIGNAL de partage de compte (dashboard admin) : nombre d'IP
    # distinctes actives simultanément au-delà duquel un compte est signalé (jamais bloqué).
    # 1 licence = 1 accès ; 3 postes simultanés = partage probable. Purement informatif.
    sessions_signal_seuil: int = 3
    # K1 (rattrapage KelFoncier) — DRAPEAU RGPD : le filtre par ÂGE du dirigeant (INPI RNE) reste
    # FERMÉ par défaut. L'âge est une donnée personnelle sensible, question ouverte pour l'avocat
    # (diffusibilité INPI). Tant que ce drapeau est false, l'endpoint refuse toute clé `age_*` et
    # l'UI ne montre pas le contrôle. Ne PAS activer sans arbitrage juridique.
    filtre_age_dirigeant: bool = False
    # RADAR-VEILLE-1 (R3) — DRAPEAU « dépôt agence » (parcours « Publier une annonce »). FERMÉ par défaut :
    # une question juridique (loi Hoguet, modèle d'abonnement sans commission) est en attente chez l'avocat
    # de Vic. Tant que ce drapeau est false, les endpoints de dépôt refusent (404) et l'UI admin ne montre
    # pas le parcours ; rien ne s'ouvre aux clients. Ne PAS activer sans la réponse de l'avocat.
    # LABUSE_RADAR_DEPOT_AGENCE_ACTIF=1 pour ouvrir (admin uniquement).
    radar_depot_agence_actif: bool = False
    # ESTIMATEUR-FIX-1 — modèle maison (data/estimateur_maison/, scikit-learn). Absent/false = DÉSACTIVÉ :
    # les maisons s'estiment par la méthode des ventes comparables, à l'identique de main. Toute panne du
    # modèle retombe sur cette méthode avec une note (jamais de 500). LABUSE_MODELE_MAISON=1 pour l'activer.
    modele_maison: bool = False
    # RADAR-AUTO-1 (Lot A) — jeton DÉDIÉ de l'extension de capture (en-tête X-Radar-Token). JAMAIS le
    # mot de passe admin : l'extension tourne sur le Mac de Vic et ne doit porter qu'un secret révocable,
    # sans pouvoir ouvrir de session. Vide = les endpoints /admin/radar/capture|etat|confirmation
    # refusent (401) hors session admin. LABUSE_RADAR_TOKEN=… pour l'activer.
    radar_token: str | None = None
    # RADAR-FIX-2 (Lot C) — INTERRUPTEUR UNIQUE des notifications Radar. « off » (défaut) = les deux
    # jobs qui PRÉVIENNENT le client restent gelés (radar-cloche pose les alertes, digest e-maile) ;
    # la DONNÉE continue (cycle de vie, DVF, mensuel). « on » = on rallume les notifications. À basculer
    # sur la machine qui capture (Mac mini) une fois les veilles clients créées. LABUSE_RADAR_NOTIFS=on.
    radar_notifs: str = "off"
    # Origine publique (https://…) autorisée en CORS hors local ; vide = même origine seulement.
    public_url: str | None = None

    # Commune pilote — paramétrable (brief §12 : Saint-Paul par défaut).
    pilot_commune_insee: str = "97415"
    pilot_commune_name: str = "Saint-Paul"

    mnt5m_path: str = "data/mnt5m/reunion.tif"
    config_dir: str = "config"
    http_timeout_s: float = 20.0

    # GABARIT-3D-1 (pilote) — fond d'altitudes LiDAR HD 1 m local (COG Float32, EPSG:2975, REUN89),
    # lu par la scène 3D du Gabarit. Construit par scripts/gabarit_3d_fond.py ; hors-git (data/*).
    # Absent → la scène se dégrade (terrain en lacune), jamais une erreur. LABUSE_MNT1M_COG_PATH.
    mnt1m_cog_path: str = "data/mnt1m/fond_1m.tif"
    mnt5m_path: str = "data/mnt5m/reunion.tif"

    # RADAR (pige) — répertoire PRIVÉ des captures : hors racine publique, jamais servi par le web,
    # inclus au backup (mandat RADAR V0 §2). Surchargé par LABUSE_PIGE_CAPTURES_DIR en dev/tests.
    pige_captures_dir: str = "/srv/labuse/pige/captures"

    # RETOURS-16 V1 — cache disque des tuiles ortho TRAITÉES par le proxy (fondu de côte + no-data).
    # Purgeable sans risque (les tuiles se re-fabriquent à la demande) ; LABUSE_ORTHO_PROXY_CACHE_DIR.
    ortho_proxy_cache_dir: str = ".local/ortho-proxy-cache"

    # Agent IA (post-cœur) — provider "stub" par défaut (aucun appel réseau). SECTEUR-1 (S6) : le nom du
    # modèle vient de ai/models.py (source unique) ; un env `LABUSE_AI_MODEL` retiré est REFUSÉ au démarrage
    # (validateur plus bas) — plus jamais un appel prod qui échoue en silence sur un modèle mort.
    ai_provider: str = "stub"
    ai_model: str = _DEFAULT_AGENT_MODEL

    # ── Wave adresses/courrier/IA : protection & plans (Phase 0 : PAS de système de
    # comptes — quotas au niveau session/IP, gating par plan STUBBÉ ; le « mandat
    # Auth & Plans » remplacera plan_defaut par le plan du compte connecté) ──
    quota_fiches_jour: int = 300          # consultations de fiches parcelle / jour / sujet
    rate_limit_rpm: int = 60              # requêtes / minute / sujet (endpoints métier)
    # Carto de masse (P0 « avant multi-comptes ») — les tuiles vectorielles z≥12 portent le
    # référentiel scoré (idu + q/a + flags) et le geojson île peut renvoyer 200k parcelles :
    # deux canaux d'exfiltration. On NE met PAS les tuiles sous le rate-limit 60/min (une carte
    # qui panne charge des dizaines de tuiles/s — ce n'est pas du scraping) : quota JOURNALIER
    # généreux à la place. Calibrage : usage humain intense (heures de navigation z9-16, cache
    # navigateur 1 h) reste < ~15-20k tuiles/j ; l'île scorée entière ne fait que quelques
    # milliers de tuiles → 40k laisse re-parcourir l'île plusieurs fois avant de gêner, mais
    # une boucle de moisson multi-zoom trippe. Dépassement → 429 « reprend à minuit » (throttle,
    # jamais un gel auto). Le geojson île (dump massif) : quota d'appels/jour (un humain en charge
    # une poignée par session ; 400 est large, une boucle de moisson par commune/bbox trippe).
    quota_tuiles_jour: int = 40000        # tuiles vectorielles /map/tiles / jour / sujet
    quota_carto_jour: int = 400           # dumps geojson carto (/map/parcels.geojson) / jour / sujet
    # Exemption DEV de la protection (audit local, crawl QA). ⚠ JAMAIS d'exemption
    # « localhost » : derrière nginx sur un VPS, TOUT le trafic arrive en 127.0.0.1 et une
    # telle exemption tuerait la protection en prod. En prod derrière proxy de confiance,
    # l'IP réelle vient de X-Forwarded-For (voir trusted_proxies).
    dev_mode: bool = False                # LABUSE_DEV_MODE=1 → quotas/rate-limit désactivés
    # FRONT-CHIFFRES-2 — COURT-CIRCUITE LA PROTECTION ANTI-SCRAPING (compteur 60/min + gel de
    # récidive + quotas de consultation fiches/carto/tuiles), comme dev_mode MAIS sans ses autres
    # effets. Flag LOCAL de dev/ops (ex. rejouer le banc de cohérence pendant des redémarrages
    # d'API) : le banc ne doit JAMAIS dépendre de LABUSE_DEV_MODE (note PRE-DEPLOY-1). Prod ne le
    # pose pas ; explicite, jamais une détection localhost. Off par défaut.
    rate_limit_off: bool = False          # LABUSE_RATE_LIMIT_OFF=1 → protection anti-scraping désactivée
    # IPs des proxys de confiance (séparées par des virgules, ex. "127.0.0.1"). Quand le
    # pair TCP est l'un d'eux, le sujet anti-scraping = 1er hop non-proxy de X-Forwarded-For
    # (en partant de la droite : la partie gauche de l'en-tête est forgeable par le client).
    trusted_proxies: str = ""
    rate_burst_gel: int = 3               # bursts le même jour avant gel + alerte admin
    # M7 — voie QA du golden en PROD : IPs (CSV) exemptées de rate-limit/quotas, à la manière
    # de dev_mode mais CIBLÉE (jamais globale). Ex. l'IP publique du Mac. Vide = personne.
    qa_allowlist: str = ""                # LABUSE_QA_ALLOWLIST=ip1,ip2
    abuse_alert_seuil: int = 60           # score abuse_scores déclenchant l'alerte
    nl_quota_jour: int = 30               # requêtes de recherche NL / jour / sujet (Lot 6)
    # DASHBOARD-V1 · D1 — quota Copilote PAR LICENCE (comptes connectés) : défaut 80/jour,
    # surchargeable par compte (comptes.copilote_quota_jour, éditable au dashboard). Le quota
    # historique nl_quota_jour reste celui des sujets SANS compte (pilote/anonyme).
    copilote_questions_jour_defaut: int = 80
    # RETOURS-8 (R3) — le plafond Copilote/IA d'un compte est désormais exprimé en EUROS/jour (défaut
    # 2,00 €), éditable au dashboard. L'app le convertit en « ≈ N questions » au coût moyen réel des 30
    # derniers jours du compte (repli : coût moyen global, puis plancher `copilote_cout_moyen_defaut`).
    # Les missions lourdes (Sonnet) comptent à leur COÛT RÉEL — c'est l'intérêt du plafond en €.
    copilote_budget_eur_defaut: float = 2.0
    copilote_cout_moyen_defaut: float = 0.008   # coût moyen d'une question (repli d'affichage/conversion)
    dossier_quota_mois: int = 20          # Dossiers parcelle / mois (plan Essentiel, Lot 4)
    plan_defaut: str = "integral"         # stub : essentiel | integral (pilote = intégral)
    raison_sociale: str = "Pilote LABUSE"  # mention « Généré via LABUSE pour … » (Lot 4)
    etiquettes_format: str = "63.5x38.1"  # planche d'étiquettes du publipostage (Lot 2A)

    # ── Courrier postal par API (Lot 2B) — prestataire retenu : Merci Facteur
    # (couverture DOM confirmée, API publique v1.2, sandbox). Sans clé → provider
    # « stub » : les endpoints répondent, AUCUN envoi ni bouton côté front. ──
    courrier_provider: str = "stub"       # stub | mercifacteur
    mercifacteur_api_key: str | None = None
    mercifacteur_api_secret: str | None = None
    courrier_cout_lettre_eur: float = 2.69   # lettre verte 3 pages Merci Facteur (grille 2026)
    courrier_marge: float = 1.5              # (hérité) prix = coût prestataire × marge, si prix client non fixé
    # RETOURS-25 (pt 13) — PRIX CLIENT tout compris (impression + enveloppe + affranchissement) et DÉLAI
    # d'envoi, affichés dans l'intro du Courrier. Lus ICI (config), jamais écrits en dur côté front.
    courrier_prix_client_eur: float = 2.50   # prix client tout compris, par courrier
    courrier_delai_jours: str = "3 à 5"      # OUTILS-REFONTE-1 — envoi depuis La Réunion (était « 7 à 10 »)
    courrier_max_jour: int = 100             # plafond anti-abus d'envois / jour / sujet

    # ── Offre INTÉGRAL — abonnement mensuel (parcours d'entrée · E1) ──
    # Prix mensuel TTC. SOURCE DE VÉRITÉ UNIQUE du prix Intégral : lu par src/labuse/offres.py,
    # jamais réécrit en dur ailleurs (front compris). Changer le prix = changer CETTE ligne.
    integral_prix_eur_mois: int = 349
    # ── Module Flash : rapport parcelle à l'unité (mandat module-flash) ──
    # Prix TTC affiché/facturé. SOURCE DE VÉRITÉ UNIQUE du prix Flash (lu par offres.py).
    flash_price_eur: float = 79.0
    # Stockage local des PDF générés (relatif à la racine du dépôt si non absolu).
    flash_storage_dir: str = "outputs/flash"
    # Validité du lien de téléchargement signé (jours) — re-téléchargeable jusque-là.
    flash_token_days: int = 30
    # Stripe — clés JAMAIS committées ; mode test (sk_test_…) en dev, bascule documentée.
    # Sans clé : la page d'achat affiche « bientôt disponible », AUCUN bouton de paiement
    # factice (leçon P0 TANIA, non négociable).
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_price_id: str | None = None
    # DASHBOARD-V1 · D2 — clé RESTREINTE lecture seule (Tour de contrôle) : jamais la clé
    # complète, jamais en dur. Absente → le dashboard affiche « non configuré » proprement.
    # Posée LABUSE_STRIPE_RESTRICTED_KEY (ou STRIPE_RESTRICTED_KEY nu, lu en repli au module).
    stripe_restricted_key: str | None = None
    # DASHBOARD-V1 · D3 — répertoire des dumps de backup (GB-054) : la tuile « dernier backup »
    # lit le mtime du .dump le plus récent (ambre ≥ 2 j, rouge ≥ 7 j, « absent » honnête sinon).
    backup_dir: str = "/var/backups/labuse"
    # CRON-1 (K1) — exploitation planifiée : dossier des fichiers d'ÉTAT des jobs (un JSON par job)
    # + dossier des LOGS. Défauts DEV (repo-local) ; le VPS pointe /opt/labuse/state et /var/log/labuse.
    jobs_state_dir: str = ".local/state/jobs"        # LABUSE_JOBS_STATE_DIR
    jobs_log_dir: str = ".local/log/labuse"          # LABUSE_JOBS_LOG_DIR
    # RETOURS-9 (Q2.4) — dossier des VERROUS de jobs. Défaut DEV repo-local (le VPS pointe /run/lock).
    # Passé au wrapper run-job.sh par « Lancer maintenant » pour que le bouton marche EN LOCAL (le Mac
    # n'a ni /var/log/labuse ni /run/lock écrivables — sinon le job échoue silencieusement).
    jobs_lock_dir: str = ".local/lock"               # LABUSE_JOBS_LOCK_DIR (env_prefix + nom de champ)
    disque_seuil_pct: int = 80                        # K9 — alerte disque au-delà (constante nommée ;
    # OPS-URGENCE-2 (mandat Vic) : seuil abaissé 85→80 pour prévenir AVANT la zone rouge (le disque a
    # atteint 94,6 % le 05/11 ; alerter à 80 laisse de la marge pour agir — rotation filets/journaux).
    # OPS-NUIT-1 point 6(e) (décision Vic) — PLANCHER du seuil « job en retard » : un job fréquent
    # (healthcheck, 15 min) ne crie plus après 22 min ; retard réel au-delà de 1 h. LABUSE_JOB_RETARD_SEUIL_MIN_H.
    job_retard_seuil_min_h: float = 1.0
    # OPS-NUIT-2 — TOLÉRANCE /readyz : un redéploiement redémarre le service ; /readyz répond « pas
    # prêt » quelques secondes le temps que le port rouvre. La vigie ne doit PAS ouvrir d'incident pour
    # cette coupure courte : elle n'alerte que si /readyz reste « pas prêt » AU-DELÀ de ce délai (preuve
    # prod 03/11 14h15 Paris : incident ouvert puis refermé en ~2 min = le restart du déploiement).
    readyz_tolerance_s: float = 120.0                  # LABUSE_READYZ_TOLERANCE_S (coupure < 2 min tolérée)
    # DISQUE-EXTERNE-1 (14/10) — fraîcheur de la copie hors-VPS sur le disque externe du Mac. Le Mac
    # dépose un marqueur `.copie-externe.json` dans backup_dir après chaque copie vérifiée ; au-delà de
    # ce seuil (jours), le récap ouvre l'incident « branche le disque ». LABUSE_COPIE_EXTERNE_SEUIL_J.
    copie_externe_seuil_j: int = 10
    # FIX-NU3-3 (K-SAV + OPS-SAUVEGARDE-1 §7) — la vigie « sauvegarde » juge désormais la FRAÎCHEUR du
    # dernier dump, pas seulement sa présence (le dump du 29/10 restait « OK » 3 jours alors que plus
    # rien n'était produit). Alerte au-delà de `sauvegarde_seuil_h` (30 h = un cycle quotidien + marge) ;
    # une panne durable (> 24 h après le 1er seuil) ESCALADE d'un cran (mail explicite à Vic, 1/jour).
    sauvegarde_seuil_h: int = 30                       # LABUSE_SAUVEGARDE_SEUIL_H
    sauvegarde_escalade_h: int = 24                    # panne > ce délai après le 1er seuil → escalade
    # FIX-NU3-3 (K-RAD-01, escalade Vic) — vigie SERVEUR du silence Radar : si aucune passe (pige_passes)
    # n'est arrivée depuis `radar_muet_seuil_h`, l'ingestion depuis l'extension s'est tue (Mac endormi,
    # verrou figé). Deux nuits sans passe (2× ~24 h) → escalade mail à Vic. Ne touche PAS l'extension.
    radar_muet_seuil_h: int = 30                       # LABUSE_RADAR_MUET_SEUIL_H (1 nuit ratée + marge)
    radar_muet_escalade_h: int = 48                    # 2 nuits muettes → escalade
    # FIX-NU3-3 (K-SAV-03) — une restauration de contrôle plus vieille que ce seuil (ou jamais jouée)
    # ouvre un incident : une sauvegarde non testée n'est pas une sauvegarde.
    restore_test_seuil_j: int = 35                     # LABUSE_RESTORE_TEST_SEUIL_J (mensuel + marge)
    # AUTONOMIE-1 — le CALCUL DE NUIT tourne désormais sur le serveur (plus sur le Mac). Fenêtre
    # [debut_h, fin_h[ en heure RÉUNION ; le job s'abstient hors fenêtre et s'ABANDONNE proprement si
    # la fenêtre est dépassée pendant qu'il tourne. nice/ionice le mettent sous les requêtes servies ;
    # un plafond mémoire (setrlimit AS) protège les 8 Go de la prod. Cadence : il ne se relance QUE si
    # une entrée a changé (injection, source avancée) ET au plus une fois par semaine sinon.
    calcul_nuit_debut_h: int = 1                        # LABUSE_CALCUL_NUIT_DEBUT_H (01h Réunion)
    calcul_nuit_fin_h: int = 5                          # LABUSE_CALCUL_NUIT_FIN_H  (05h Réunion)
    calcul_nuit_cadence_min_jours: int = 7             # au plus 1×/semaine sans déclencheur d'entrée
    calcul_nuit_mem_mo: int = 6000                     # plafond mémoire du calcul (RLIMIT_AS), Mo
    calcul_nuit_nice: int = 15                         # priorité CPU (0=normal, 19=idle)
    calcul_nuit_ionice: int = 7                        # classe best-effort la plus basse (0-7)
    # Contrôle AVANT promotion d'un run de nuit : l'écart de paliers CLIENT avec le run précédent ne
    # doit pas dépasser ce pourcentage, sinon on NE PROMEUT PAS et on alerte (dérive anormale).
    calcul_nuit_palier_delta_max_pct: float = 3.0      # LABUSE_CALCUL_NUIT_PALIER_DELTA_MAX_PCT
    # OPS-NUIT-2 (DEPLOY-AUTONOMIE-2, piège cron) — le contrôle de cohérence du calcul de nuit LIT le
    # dernier passage du banc (coherence-banc, 03h45). Comme le banc tourne APRÈS le début du calcul
    # (02h), la ligne `coherence_runs` doit être FRAÎCHE (≤ ce seuil) pour être probante : au-delà,
    # c'est celle d'hier → cohérence « en attente », PAS un faux « contrôles en échec ». 12 h sépare
    # proprement le banc de cette nuit de celui de la veille. LABUSE_CALCUL_NUIT_COHERENCE_MAX_AGE_H.
    calcul_nuit_coherence_max_age_h: float = 12.0
    # DEPLOY-AUTONOMIE (décision Vic) — GATE DE PROMOTION du calcul de nuit. True (défaut) = pleine
    # autonomie : un run dont TOUS les contrôles passent est promu seul. False (ou LABUSE_CALCUL_NUIT_
    # PROMEUT=0) = le run est CALCULÉ + CONTRÔLÉ + le verdict MAILÉ, mais la bascule attend le geste de
    # Vic (« première mise en service sous l'œil de Vic », AUTONOMIE-1). Posé à 0 en prod la 1ʳᵉ nuit.
    calcul_nuit_promeut: bool = True                   # LABUSE_CALCUL_NUIT_PROMEUT
    # AUTONOMIE-1 — injection AUTOMATIQUE des sources de classe A (référence à faible risque) la nuit,
    # avec contrôles (comptes, géométries valides, couverture 974) et RETOUR ARRIÈRE si un contrôle
    # échoue. L'écart de comptes avec la version précédente ne doit pas dépasser ce pourcentage.
    injection_nuit_delta_max_pct: float = 15.0         # LABUSE_INJECTION_NUIT_DELTA_MAX_PCT
    # COUVERTURE-24 lot 2 — `injection_nuit_couverture_974_min` (20 communes) SUPPRIMÉ : jamais lu. La règle
    # qui le remplace est « jamais moins de communes qu'avant » (autonomie.controler_injection).
    # AUTONOMIE-1 — incidents vivants : tout incident ouvert depuis plus de ce nombre de jours remonte
    # (escalade `escalade:ancien:*`) dans le mail quotidien tant qu'il demande une décision humaine.
    incident_ancien_seuil_j: int = 3                   # LABUSE_INCIDENT_ANCIEN_SEUIL_J
    # ── JOHN-TAYLOR-1 — le second de bord (agent d'exploitation, onglet « John Taylor », admin seul) ──
    # John lit tout en LECTURE, agit sur ordre de Vic dans une LISTE FERMÉE d'actions, écrit le résumé
    # du matin et mène la veille. Désactivé par défaut (comme toute surface IA sans clé : repli propre).
    john_actif: bool = True                            # LABUSE_JOHN_ACTIF (0 = onglet présent, chat en repli)
    # PLAFOND MENSUEL de coût IA de John (euros). Au plafond, John répond qu'il est en pause jusqu'au mois
    # prochain : AUCUN appel modèle n'est lancé tant que le mois n'a pas tourné (coupure propre, pas une
    # erreur). Le coût est lu du ledger `ia_log` sur les surfaces `john-*` du mois courant (Réunion).
    john_plafond_eur: float = 50.0                     # LABUSE_JOHN_PLAFOND_EUR (configurable)
    # Rétention des conversations du chat (jours). Au-delà, elles sont purgées (RGPD + hygiène).
    john_conversations_jours: int = 90                 # LABUSE_JOHN_CONVERSATIONS_JOURS
    # VP-001 (mandat VPS) — dossier des binaires pg_dump/pg_restore quand le PATH sert une
    # MAUVAISE version (Mac : Homebrew 16 devant le client 18). Absent → PATH, avec garde de
    # version (backup-db refuse un pg_dump plus vieux que le serveur au lieu d'échouer cryptique).
    pg_bin_dir: str | None = None
    # DASHBOARD-V1 · MAILS (Brevo) — templates du cycle de vie client, référencés PAR ID en .env
    # (mandat). Absents → mode « non configuré » propre (bouton visible, raison servie, zéro
    # envoi silencieux). Aucun envoi automatique en V1 : l'app rappelle, Vic déclenche.
    # DASHBOARD-V1 · D9 — durée par défaut d'un compte d'essai (paramétrable, mandat : 48 h).
    essai_duree_heures: int = 48
    brevo_api_key: str | None = None
    brevo_tpl_essai: str | None = None
    brevo_tpl_souscription: str | None = None
    brevo_tpl_onboarding_1: str | None = None
    brevo_tpl_onboarding_2: str | None = None
    brevo_tpl_onboarding_3: str | None = None
    brevo_tpl_relance_carte: str | None = None
    brevo_tpl_suspension: str | None = None
    brevo_tpl_retablissement: str | None = None
    brevo_tpl_radar: str | None = None                 # RADAR (legacy) — ID 12
    brevo_tpl_radar_digest: str | None = None          # RADAR-DIGESTS — digest quotidien (ID 12)
    brevo_tpl_radar_alerte: str | None = None          # RADAR-DIGESTS — alerte de veille (ID 13)
    # COMPTE-2 Lot 1 — surcharges .env OPTIONNELLES des six templates 14→19 (défaut = ID canonique).
    brevo_tpl_mdp_oublie: str | None = None            # ID 14
    brevo_tpl_mdp_modifie: str | None = None           # ID 15
    brevo_tpl_resiliation: str | None = None           # ID 16
    brevo_tpl_flash_pret: str | None = None            # ID 17
    brevo_tpl_email_change: str | None = None          # ID 18
    brevo_tpl_retour_traite: str | None = None         # ID 19
    # SMTP (M21 — transport e-mail unique) — env LABUSE_SMTP_* + LABUSE_MAIL_FROM.
    # Sans hôte configuré : le mail est JOURNALISÉ et marqué non-envoyé (jamais « envoyé »).
    # Le mot de passe (mot de passe d'application Gmail) vit dans le .env, JAMAIS dans le code.
    smtp_host: str | None = None                 # LABUSE_SMTP_HOST (ex. smtp.gmail.com)
    smtp_port: int = 587                         # LABUSE_SMTP_PORT (587 = STARTTLS)
    smtp_user: str | None = None                 # LABUSE_SMTP_USER (ex. contactlabuse@gmail.com)
    smtp_password: str | None = None             # LABUSE_SMTP_PASSWORD (mot de passe d'application, 16 c.)
    smtp_starttls: bool = True                   # LABUSE_SMTP_STARTTLS
    # PARCOURS-FIX-1 (point 2) — ÉTANCHÉITÉ DU DRY-RUN. `load_dotenv(.env)` (config.py:34) réinjecte
    # dans le process TOUTE variable du `.env`, dont `BREVO_API_KEY` (non préfixé) : un opérateur qui
    # « teste en local » avec une vraie clé Brevo envoyait de VRAIS mails sans le vouloir (incident
    # PARCOURS-CLIENT-1 G1 : 1ʳᵉ invitation partie pour de vrai). Désormais, EN LOCAL, l'envoi RÉSEAU
    # (SMTP ou Brevo) exige ce drapeau EXPLICITE ; sans lui, tout mail est écrit en `.eml` (transport
    # fichier, `mail_dryrun_dir`) et AUCUN appel réseau n'est fait, quoi que contienne le `.env`.
    # En pilote/production l'envoi réel est TOUJOURS actif (la config VPS porte les secrets ET pose
    # ce drapeau) — jamais de mail client silencieusement avalé en prod. Garde : `envoi_reel_autorise`.
    mail_reel: bool = False                      # LABUSE_MAIL_REEL=1 pour autoriser l'envoi RÉEL en local
    # Dossier où le transport .eml écrit les mails en dry-run (défaut : <racine>/outputs/mails_dryrun).
    mail_dryrun_dir: str | None = None           # LABUSE_MAIL_DRYRUN_DIR
    # Expéditeur AFFICHÉ (alias vérifié Google) — jamais l'adresse Gmail brute.
    mail_from: str = "LABUSE <contact@labuse.immo>"   # LABUSE_MAIL_FROM
    smtp_from: str = "LABUSE <contact@labuse.immo>"   # rétro-compat (déprécié — utiliser mail_from)
    # Alertes exploitation (génération en échec après paiement, etc.).
    admin_email: str | None = None
    # O4 — adresse de contact HUMAINE affichée aux prospects (écran « paiement interrompu » :
    # « Écrivez à … — je réponds moi-même »). Adresse personnelle assumée, distincte de l'expéditeur
    # transactionnel `mail_from`. À CONFIRMER par Vic (défaut = valeur de la maquette validée).
    contact_email: str = "victor@labuse.immo"

    # ── PREMIER EURO (commerce/premier-euro) — auth réelle + abonnements ──
    # Base publique des liens signés (invitation, reset, retour Checkout).
    # ENV-AWARE : en local, ces URLs doivent pointer sur le serveur LOCAL — sinon après un
    # paiement de test on est renvoyé sur la PROD (app.labuse.immo) et la page /flash/retour
    # tourne dans le vide. Résolu par le validateur ci-dessous : None → localhost en 'local',
    # prod sinon. Un LABUSE_PUBLIC_BASE_URL explicite prime toujours.
    public_base_url: str | None = None
    # Refonte 22/07 : AUCUN email automatique (Resend supprimé) — les liens d'invitation
    # et de reset s'affichent en CLI/admin, Vic les envoie à la main.
    # Produits créés par `labuse stripe-provisionne` — les IDs reviennent en .env.
    stripe_price_integral: str | None = None   # Intégral 349 €/mois · 1 licence = 1 accès
    stripe_price_flash: str | None = None      # Flash 79 € · paiement unique, un rapport
    # Version des CGV en vigueur — l'acceptation est horodatée AVEC cette version.
    # Bump 2026-07-23 : retrait du sous-traitant « Resend » de l'art. 8 (aucun email auto ;
    # la version DOIT suivre tout changement du texte pour garder l'unicité version→texte).
    cgv_version: str = "2026-10-09"
    # LEX-D — mention fiscale du pied de facture Stripe. DÉFAUT = franchise en base (art. 293 B
    # du CGI) ; à BASCULER par Vic dès l'assujettissement TVA (décision comptable). Signalé au
    # rapport : le MRR visé dépasse le seuil de franchise dans l'année.
    facture_mention: str = ("TVA non applicable, art. 293 B du CGI. "
                            "LABUSE — pré-analyse foncière sur données publiques.")
    # Verrouillage login : N échecs → verrou temporaire (minutes).
    login_echecs_max: int = 5
    login_verrou_minutes: int = 15
    # POST-DEPLOY-1 (décision Vic) — le login pilote PARTAGÉ est SUPPRIMÉ pour de bon : POST /login
    # n'accepte QUE le login nominatif (identifiant requis). Un POST sans identifiant répond en échec
    # NEUTRE (401, même page). L'ancien interrupteur LABUSE_LOGIN_PILOTE_ACTIF n'existe plus.

    # ── M26-A — Copilote (socle agentique) ──
    # Quota provisoire (la vraie valeur sera fixée avec l'offre) ; compté kind='agent'
    # dans usage_compteurs, même scope que la propriété du run (compte, sinon session/IP).
    copilote_quota_jour: int = 10          # runs Copilote / jour / sujet
    copilote_timeout_run_s: float = 120.0  # budget global d'exécution d'un run
    copilote_max_appels_moteurs: int = 12  # plafond d'appels moteurs (retries inclus)
    # Garde-fou de DERNIER RECOURS sur le nombre de parcelles instruites (arbitrage Vic,
    # revue plafond M26-A — 5 000 validé sur mesure : exhaustif run 1 = 56,8 s < 120 s).
    # TOUJOURS un plafond en PARCELLES, jamais un budget en temps : un seuil temporel
    # rendrait le même brief non reproductible d'un jour à l'autre. S'il mord, la
    # requalification s'applique intégralement (« N examinées sur M candidates »).
    copilote_max_candidats: int = 5000
    copilote_top_restitution: int = 20     # top-N restitué (toutes missions M26-A)
    copilote_sessions_paralleles: int = 4  # faisabilité/charge : pool borné (arbitrage Vic)
    # M78 · 1f — plafonds Copilote v2 (VALEURS EN CONFIG, jamais en dur ; au plafond : message clair,
    # jamais un échec silencieux). Sonnet partout (Opus interdit sans justification). Chaque appel
    # modèle est déjà journalisé dans ia_log (kind copilote-route|select|formule).
    # SUITE-1 S7 — `copilote_v2_missions_jour` SUPPRIMÉ (obsolète, aucun lecteur) : le plafond du
    # Copilote (chat /ask ET missions lourdes /runs) est UNIFIÉ par compte via `quota_du_compte`
    # (comptes.copilote_quota_jour, édité au dashboard ; défaut config `nl_quota_jour`).
    copilote_v2_tokens_mission: int = 40_000   # plafond de tokens par mission (routage+outils+formulation)
    copilote_v2_instructions_lourdes_max: int = 1  # RECHERCHE/VERIFICATION simultanées / utilisateur (le reste en file)
    # RETOURS-8 (R11) → COPILOTE-4 — rétention des conversations Copilote : défaut 30 JOURS (était 7 ;
    # le Copilote devient une CONVERSATION persistante, on garde le fil un mois). Réglage admin
    # surchargeable à chaud via app_reglages `copilote_retention_jours` ; purge par `copilote-purge`.
    copilote_v2_retention_jours: int = 30      # historique conversations/missions conservé N jours (§2b)
    copilote_v2_veilles_max: int = 20          # plafond de veilles actives par compte (§4)
    copilote_v2_contexte_ttl_minutes: int = 10   # M107 (arbitrage Vic) : 10 min d'INACTIVITÉ → le
                                                 # fil repart de zéro (M102-B1 posait 120). Le front
                                                 # lit cette valeur (servie par /ask) et ANNONCE
                                                 # l'expiration — jamais un fil vidé en silence.
                                                 # ATTENTION mesuré : 10 min est court pour qui
                                                 # réfléchit à sa réponse — ajustable ICI.

    @model_validator(mode="after")
    def _base_url_selon_env(self) -> "Settings":
        # public_base_url non posée → localhost en 'local' (retours Checkout/liens pointent sur
        # le serveur LOCAL), prod sinon. Un LABUSE_PUBLIC_BASE_URL explicite prime (déjà non-None).
        if not self.public_base_url:
            self.public_base_url = ("http://127.0.0.1:8000" if self.env == "local"
                                    else "https://app.labuse.immo")
        return self

    @model_validator(mode="after")
    def _ai_model_non_retire(self) -> "Settings":
        # SECTEUR-1 (S6) — fail-closed au DÉMARRAGE : un `LABUSE_AI_MODEL` resté sur un modèle RETIRÉ
        # (ex. le claude-3-5-haiku de la prod) fait échouer le boot avec un message clair, au lieu de
        # planter en silence à chaque appel (not_found_error). Un modèle mort ne doit jamais passer.
        if self.ai_model in _RETIRED_MODELS:
            raise ValueError(
                f"LABUSE_AI_MODEL = « {self.ai_model} » est un modèle RETIRÉ de l'API Anthropic — "
                f"le remplacer (défaut : {_DEFAULT_AGENT_MODEL}).")
        return self

    @model_validator(mode="after")
    def _dossiers_jobs_absolus(self) -> "Settings":
        # CRON-PROD-1 — les dossiers d'ÉTAT / LOG / VERROU des jobs DOIVENT être absolus et IDENTIQUES
        # entre le CRON (qui ÉCRIT l'état, CWD = $HOME de l'utilisateur `labuse`) et l'API (qui LIT
        # l'état pour /healthz/crons, systemd WorkingDirectory=/opt/labuse/app). Un défaut RELATIF
        # (`.local/state/jobs`) se résolvait contre le CWD de CHAQUE process : le cron écrivait dans
        # /home/labuse/.local/state/jobs, l'API lisait /opt/labuse/app/.local/state/jobs — un snapshot
        # GELÉ de l'ancien déploiement → /healthz/crons voyait 6 crons « en retard / jamais vus »
        # alors qu'ils tournaient chaque nuit (constat 19/10). On ancre tout chemin RELATIF sur $HOME
        # (sémantique XDG de `.local/state`) : cron et API tournent tous deux sous `labuse`, donc
        # convergent. Un chemin ABSOLU (env explicite, tests en tmp) passe INCHANGÉ.
        base = Path.home()
        for champ in ("jobs_state_dir", "jobs_log_dir", "jobs_lock_dir"):
            p = Path(getattr(self, champ))
            if not p.is_absolute():
                setattr(self, champ, str(base / p))
        return self

    @property
    def config_path(self) -> Path:
        p = Path(self.config_dir)
        return p if p.is_absolute() else _repo_root() / p

    @property
    def mnt1m_cog_file(self) -> Path:
        """Chemin résolu du fond d'altitudes 1 m (GABARIT-3D-1)."""
        p = Path(self.mnt1m_cog_path)
        return p if p.is_absolute() else _repo_root() / p

    @property
    def mnt5m_file(self) -> Path:
        return _repo_root() / self.mnt5m_path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def envoi_reel_autorise(settings=None) -> bool:
    """PARCOURS-FIX-1 (point 2) — GARDE UNIQUE d'étanchéité du dry-run mail.

    Renvoie True ssi l'envoi RÉSEAU (SMTP ou Brevo) est autorisé :
      · env `pilot`/`production` → TOUJOURS (la config VPS porte les secrets ET pose `LABUSE_MAIL_REEL` ;
        on n'avale jamais un mail client en prod, même si le drapeau manque par erreur) ;
      · env `local` → UNIQUEMENT si `LABUSE_MAIL_REEL` est posé.
    Sans quoi le transport est `.eml` (fichier) et AUCUN appel réseau n'est fait — quoi que contienne
    le `.env` (où `BREVO_API_KEY` est réinjecté par `load_dotenv`). C'est le point d'étanchéité UNIQUE,
    lu par `mail.send_email` (SMTP) et `brevo.envoyer_template` (transactionnel)."""
    s = settings or get_settings()
    env = (getattr(s, "env", None) or "local").strip().lower()
    if env in ("pilot", "pilote", "production", "prod"):
        return True
    return bool(getattr(s, "mail_reel", False))


def base_url_probleme(url: str | None = None) -> str | None:
    """COMPTE-3 (Lot 2) — SOURCE UNIQUE de la garde sur l'URL de base des liens de mails.

    Renvoie un message d'avertissement (français, prêt à afficher) si l'URL de base est inutilisable
    pour un destinataire DISTANT — absente, vide, ou pointant sur la machine locale (`localhost`,
    `127.0.0.1`, `0.0.0.0`) — sinon `None`. Un envoi depuis un environnement mal configuré (Vic teste
    en local) n'est JAMAIS bloqué, mais l'écran ne peut pas le cacher : la page Comptes, la fiche,
    `/readyz` et chaque entrée `mail_queue` lisent tous cette même fonction."""
    u = ((url if url is not None else get_settings().public_base_url) or "").strip()
    if not u:
        return "Aucune URL de base n'est configurée (LABUSE_PUBLIC_BASE_URL) — les liens des mails seront vides."
    bas = u.lower()
    if "localhost" in bas or "127.0.0.1" in bas or "0.0.0.0" in bas:
        return f"Les liens des mails pointent sur {u} — aucun client ne pourra cliquer."
    return None


def exiger_base_url_publique(url: str | None = None) -> str:
    """URGENCE-1 (NU-F-018) — FAIL-CLOSED pour tout mail : exige une URL de base PUBLIQUE ABSOLUE
    (https://app.labuse.immo en prod), posée par `LABUSE_PUBLIC_BASE_URL`. Lève RuntimeError si l'URL
    est absente/vide ou pointe sur la machine locale — AUCUN mail ne doit partir avec un lien mort. La
    variable d'environnement est donc OBLIGATOIRE pour envoyer : un test échoue si elle manque. Renvoie
    l'URL validée (sans slash final)."""
    u = ((url if url is not None else get_settings().public_base_url) or "").strip()
    probleme = base_url_probleme(u)
    if probleme:
        raise RuntimeError(f"{probleme} Renseignez LABUSE_PUBLIC_BASE_URL (ex. https://app.labuse.immo) "
                           "avant tout envoi de mail.")
    return u.rstrip("/")


@lru_cache(maxsize=None)
def load_yaml_config(name: str) -> dict[str, Any]:
    """Charge un fichier de config YAML par nom (sans extension), avec cache.

    Ex. load_yaml_config("cascade_rules") -> config/cascade_rules.yaml
    """
    path = get_settings().config_path / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Config introuvable : {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config {name} : racine YAML attendue = mapping, obtenu {type(data)}")
    return data


def approbation_couverture_plu(insee: str) -> str | None:
    """Date de la couverture, au jour ou au mois selon la précision de la pièce."""
    try:
        communes = load_yaml_config("plu_dates_gpu").get("communes", {})
    except FileNotFoundError:
        return None
    date = communes.get(insee, {}).get("date_approbation_ecrite")
    return "/".join(reversed(date.split("-"))) if date else None


def cascade_rules() -> dict[str, Any]:
    return load_yaml_config("cascade_rules")


def seuils_geometrie() -> dict[str, Any]:
    """M129 P1.4 — seuils géométriques sortis du dur (bati / etage0_ext / division_or)."""
    return load_yaml_config("seuils_geometrie")


def completeness_weights() -> dict[str, Any]:
    return load_yaml_config("completeness_weights")


def opportunity_weights() -> dict[str, Any]:
    return load_yaml_config("opportunity_weights")


def wfs_layers() -> dict[str, Any]:
    return load_yaml_config("wfs_layers")


def pipeline() -> dict[str, Any]:
    """Colonnes & priorités du Kanban de prospection (config/pipeline.yaml)."""
    return load_yaml_config("pipeline")


def shortlist() -> dict[str, Any]:
    """Pondérations de la shortlist promoteur (config/shortlist.yaml) — calibration métier."""
    return load_yaml_config("shortlist")


def plh() -> dict[str, Any]:
    """Orientations habitat du PLH du TCO (config/plh_tco.yaml) — LOT 4.1, données extraites."""
    return load_yaml_config("plh_tco")


@lru_cache(maxsize=1)
def rules_version() -> str:
    """Empreinte courte des configs de règles (pour estampiller les évaluations)."""
    import hashlib

    h = hashlib.sha1(usedforsecurity=False)
    for name in ("cascade_rules", "completeness_weights", "opportunity_weights"):
        h.update(yaml.safe_dump(load_yaml_config(name), sort_keys=True).encode("utf-8"))
    return h.hexdigest()[:12]


def reset_config_cache() -> None:
    """Vide les caches (utile en tests quand on bascule de config)."""
    load_yaml_config.cache_clear()
    get_settings.cache_clear()
    rules_version.cache_clear()


# Permet de surcharger le répertoire de config via env même quand .env absent.
if os.environ.get("LABUSE_CONFIG_DIR"):
    get_settings.cache_clear()
