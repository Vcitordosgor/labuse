"""PDF-RETOUCHES-1 (n° 30, suite prod) — avec 5 workers, UN SEUL calcule le classement.

Sans base : on rejoue `calcul_partage` dans 5 processus réels (comme les 5 workers uvicorn), chacun
comptant ses calculs dans un fichier. Preuves : 1 seul calcul, 5 résultats identiques ; et si le
processus qui calcule MEURT, un autre reprend (le système libère le verrou flock)."""
from __future__ import annotations

import multiprocessing as mp
import os
import time
from pathlib import Path

from labuse import cache_partage

_CTX = mp.get_context("fork")


def _calcul_lent(journal: Path, duree: float, valeur):
    def f():
        with open(journal, "a") as fh:
            fh.write(f"{os.getpid()}\n")
        time.sleep(duree)
        return valeur
    return f


def _worker(dossier: str, journal: str, depart, sortie) -> None:
    depart.wait()
    v = cache_partage.calcul_partage("test", "cle-1", _calcul_lent(Path(journal), 1.0, {"classement": [3, 1, 2]}),
                                     dossier=Path(dossier), pas_s=0.05)
    sortie.put((os.getpid(), v))


def test_cinq_workers_un_seul_calcul(tmp_path):
    journal = tmp_path / "calculs.txt"
    depart, sortie = _CTX.Event(), _CTX.Queue()
    procs = [_CTX.Process(target=_worker, args=(str(tmp_path), str(journal), depart, sortie)) for _ in range(5)]
    for p in procs:
        p.start()
    depart.set()                                   # les 5 démarrent ensemble, comme au boot
    res = [sortie.get(timeout=30) for _ in procs]
    for p in procs:
        p.join(timeout=30)
        assert p.exitcode == 0
    assert len(journal.read_text().split()) == 1   # UN seul calcul sur 5 workers
    assert {repr(v) for _, v in res} == {repr({"classement": [3, 1, 2]})}
    # un 6e appel (même clé, ex. la veille nocturne d'un autre worker) relit sans recalculer
    v = cache_partage.calcul_partage("test", "cle-1", _calcul_lent(journal, 0, None), dossier=tmp_path)
    assert v == {"classement": [3, 1, 2]} and len(journal.read_text().split()) == 1


def _meurt_en_calculant(dossier: str, journal: str, pret) -> None:
    def f():
        with open(journal, "a") as fh:
            fh.write(f"{os.getpid()}\n")
        pret.set()
        time.sleep(0.5)
        os._exit(9)                                # mort brutale en plein calcul, sans rien déposer
    cache_partage.calcul_partage("test", "cle-2", f, dossier=Path(dossier))


def test_le_worker_qui_calcule_meurt_un_autre_reprend(tmp_path):
    journal = tmp_path / "calculs.txt"
    pret = _CTX.Event()
    a = _CTX.Process(target=_meurt_en_calculant, args=(str(tmp_path), str(journal), pret))
    a.start()
    assert pret.wait(10)                           # A tient le verrou et calcule
    t0 = time.monotonic()
    v = cache_partage.calcul_partage("test", "cle-2", _calcul_lent(journal, 0, "repris"), dossier=tmp_path, pas_s=0.05)
    a.join(10)
    assert a.exitcode == 9
    assert v == "repris" and len(journal.read_text().split()) == 2
    assert time.monotonic() - t0 < 5               # reprise dès la mort de A, pas au bout de l'attente maximale


def test_cle_nouvelle_recalcule_et_panne_disque_calcule_localement(tmp_path):
    journal = tmp_path / "calculs.txt"
    assert cache_partage.calcul_partage("test", "j1", _calcul_lent(journal, 0, 1), dossier=tmp_path) == 1
    assert cache_partage.calcul_partage("test", "j2", _calcul_lent(journal, 0, 2), dossier=tmp_path) == 2
    assert len(journal.read_text().split()) == 2
    bloque = tmp_path / "fichier"
    bloque.write_text("x")                         # « dossier » qui est un fichier → mécanisme indisponible
    assert cache_partage.calcul_partage("test", "j3", _calcul_lent(journal, 0, 3), dossier=bloque / "d") == 3
