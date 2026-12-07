"""PDF-RETOUCHES-1 (n° 30, suite prod) — calcul coûteux PARTAGÉ entre les workers d'une même machine.

Constat prod (DEPLOY-1207) : les 5 workers uvicorn chauffaient le MÊME classement Successions en même
temps → 109-112 s chacun au lieu de 46 s, charge 17 sur 6 cœurs, à chaque redémarrage et vers 00:00.

Principe : UN seul processus calcule une clé donnée ; les autres attendent et relisent son résultat.
- Élection : verrou exclusif `fcntl.flock` sur un fichier `<nom>-<empreinte>.lock`. Le système le
  libère si le processus qui calcule MEURT (crash, kill) → un processus en attente l'obtient, ne trouve
  pas de résultat et reprend le calcul. Aucun verrou orphelin possible.
- Partage du résultat : fichier pickle `<nom>-<empreinte>.pkl` écrit de façon atomique (tmp + rename)
  dans un dossier LOCAL (`.local/cache/partage`, ou `LABUSE_CACHE_PARTAGE_DIR`). Rien n'est écrit en base.
- La clé est la clé de FRAÎCHEUR de l'appelant : clé identique ⇒ mêmes entrées ⇒ même résultat ; une
  clé nouvelle (jour, run, ingestion) donne un nouveau fichier. Les anciens fichiers sont purgés.
- Attente bornée (`attente_max_s`) : au-delà, le processus calcule lui-même (repli, jamais bloqué).

Mono-machine par construction (tous les workers partagent le disque), comme le déploiement (1 VPS).
"""
from __future__ import annotations

import fcntl
import hashlib
import logging
import os
import pickle
import time
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("labuse.cache_partage")

_MANQUE = object()
#: fichiers de résultat plus vieux que ça (et pas la clé courante) → purgés au prochain dépôt.
PURGE_APRES_S = 2 * 24 * 3600
#: compteur de calculs RÉELLEMENT exécutés par ce processus (lu par les tests et le journal).
calculs_executes = {"n": 0}


def dossier_defaut() -> Path:
    env = os.environ.get("LABUSE_CACHE_PARTAGE_DIR")
    if env:
        return Path(env)
    from .config import _repo_root
    return _repo_root() / ".local" / "cache" / "partage"


def _chemins(dossier: Path, nom: str, cle: str) -> tuple[Path, Path]:
    h = hashlib.sha256(cle.encode("utf-8")).hexdigest()[:32]
    return dossier / f"{nom}-{h}.pkl", dossier / f"{nom}-{h}.lock"


def _lire(f: Path, cle: str) -> Any:
    try:
        with open(f, "rb") as fh:
            cle_lue, valeur = pickle.load(fh)
    except FileNotFoundError:
        return _MANQUE
    except Exception as e:  # noqa: BLE001 — fichier tronqué/illisible : on le traite comme absent
        log.warning("cache partagé illisible %s : %s", f.name, e)
        return _MANQUE
    return valeur if cle_lue == cle else _MANQUE   # garde contre une collision d'empreinte


def _deposer(f: Path, cle: str, valeur: Any) -> None:
    tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as fh:
        pickle.dump((cle, valeur), fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, f)   # atomique : un lecteur voit l'ancien état ou le fichier complet, jamais un demi


def _purger(dossier: Path, nom: str, garder: Path) -> None:
    limite = time.time() - PURGE_APRES_S
    verrou_garde = garder.with_suffix(".lock")
    for p in [*dossier.glob(f"{nom}-*.pkl"), *dossier.glob(f"{nom}-*.lock")]:
        try:
            if p not in (garder, verrou_garde) and p.stat().st_mtime < limite:
                p.unlink()
        except OSError:
            pass


def calcul_partage(nom: str, cle: str, calcul: Callable[[], Any], *, attente_max_s: float = 240.0,
                   dossier: Path | None = None, pas_s: float = 0.2) -> Any:
    """Rend le résultat de `calcul()` pour `cle`, calculé par UN SEUL processus de la machine.

    Ordre : fichier déjà déposé → sinon prendre le verrou (attendre qu'un autre finisse) → relire le
    fichier → sinon calculer, déposer, libérer. Toute panne du mécanisme (disque, droits) → calcul local
    direct : le partage est une optimisation, jamais une condition pour répondre."""
    try:
        d = dossier or dossier_defaut()
        d.mkdir(parents=True, exist_ok=True)
        f, verrou = _chemins(d, nom, cle)
        v = _lire(f, cle)
        if v is not _MANQUE:
            return v
        fl = open(verrou, "a+")
    except Exception as e:  # noqa: BLE001
        log.warning("cache partagé indisponible (%s) : calcul local", e)
        calculs_executes["n"] += 1
        return calcul()
    with fl:
        t0 = time.monotonic()
        while True:
            try:
                fcntl.flock(fl, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() - t0 > attente_max_s:
                    log.warning("cache partagé %s : attente > %.0fs, calcul local", nom, attente_max_s)
                    calculs_executes["n"] += 1
                    return calcul()
                time.sleep(pas_s)
        try:
            v = _lire(f, cle)          # un autre processus a fini pendant qu'on attendait
            if v is not _MANQUE:
                return v
            calculs_executes["n"] += 1
            v = calcul()
            try:
                _deposer(f, cle, v)
                _purger(d, nom, f)
            except Exception as e:  # noqa: BLE001 — dépôt raté : on sert quand même le résultat
                log.warning("cache partagé %s : dépôt impossible (%s)", nom, e)
            return v
        finally:
            fcntl.flock(fl, fcntl.LOCK_UN)
