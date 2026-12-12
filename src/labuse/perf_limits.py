"""Limite locale de rendu PDF. L'admission des Études relève de implantation.file_calcul."""
from __future__ import annotations

import threading
from contextlib import contextmanager

from .config import get_settings

_lock = threading.Lock()
_pdf_sem: threading.BoundedSemaphore | None = None


def _semaphore_pdf() -> threading.BoundedSemaphore:
    global _pdf_sem
    with _lock:
        if _pdf_sem is None:
            _pdf_sem = threading.BoundedSemaphore(max(1, int(get_settings().pdf_rendu_max)))
        return _pdf_sem


@contextmanager
def pdf_slot():
    """Attend une place parmi les rendus PDF de ce worker."""
    with _semaphore_pdf():
        yield
