"""COCORICO-3 lot 2 — numéro et libellé d'affichage d'un emplacement réservé (ER).

POINT UNIQUE de lecture du NUMÉRO d'un ER. Le numéro est servi par la couche GPU dans
`attrs->txt` (parfois préfixé « ER », parfois porté par le libellé quand `txt` ne vaut que « ER ») ;
il n'était jamais lu. Ce module le lit, corrige la faute de frappe « Empalcement réservé » et
compose le libellé d'affichage, pour que la fiche, « Pièges et risques », le Dossier PDF et la
popup de la carte disent tous la MÊME chose.

Aucun bénéficiaire n'est inventé : il n'existe pas en base (l'objet vient du seul libellé GPU).
L'objet absent est DIT (« objet à lire dans la liste annexée au PLU »), jamais deviné.
"""
from __future__ import annotations

import re

# Faute de frappe présente dans ~149 libellés GPU (« Empalcement réservé ») — corrigée À L'AFFICHAGE.
def corriger_typo(texte: str | None) -> str:
    if not texte:
        return texte or ""
    return texte.replace("Empalcement", "Emplacement").replace("empalcement", "emplacement")


# « ER 22 - … », « ER - … », « ER f - … » → le tiret marque la fin du préfixe numéro.
_PREFIX_ER = re.compile(r"^ER\s*\S*\s*[-–—:]\s*", re.IGNORECASE)
# tête générique « Emplacement réservé [pour/aux/à/de…] » retirée pour isoler l'objet.
_LEAD_GEN = re.compile(
    r"^emplacements?\s+r[ée]serv[ée]s?\b\s*(pour|aux?|à|de la|de l['’]|des|du|d['’])?\s*",
    re.IGNORECASE,
)
# un libellé qui EST un ER (vs un corridor écologique / périmètre d'attente codés « 05 »).
_EST_ER = re.compile(r"\bemplacements?\s+r[ée]serv", re.IGNORECASE)
_LIB_ER_PREFIX = re.compile(r"^ER\b", re.IGNORECASE)
_PUR_NUM = re.compile(r"^\d+$")


def est_er(libelle: str | None, txt: str | None) -> bool:
    """Vrai si l'entrée (prescription PLU 05) est bien un EMPLACEMENT RÉSERVÉ et non un autre objet
    rangé sous le même code (corridor écologique, périmètre d'attente L.151-41…)."""
    lib = corriger_typo(libelle or "").strip()
    if _EST_ER.search(lib) or _LIB_ER_PREFIX.match(lib):
        return True
    # « 7 » + txt « ER » : le libellé n'est que le numéro, txt confirme l'ER.
    if _PUR_NUM.match(lib) and (txt or "").strip().lower() == "er":
        return True
    return False


def numero(libelle: str | None, txt: str | None) -> str | None:
    """Le numéro d'ER, lu d'abord dans `attrs->txt` (« 191 », « b », « ER282 »→« 282 »), sinon
    dans le libellé (« ER 22 - … »→« 22 », « 7 »). None si introuvable."""
    t = (txt or "").strip()
    if t:
        m = re.match(r"^ER\s*(.+)$", t, re.IGNORECASE)   # « ER282 »→282, « ER 22 »→22, « ER »→''
        cand = (m.group(1).strip() if m else t)
        if cand and cand.lower() != "er":
            return cand
    lib = corriger_typo(libelle or "").strip()
    m = re.match(r"^ER\s*(\S+)\s*[-–—:]", lib, re.IGNORECASE)
    if m and m.group(1) not in {"-", "–", "—", ":"}:
        return m.group(1)
    if _PUR_NUM.match(lib):
        return lib
    return None


def objet(libelle: str | None) -> str | None:
    """L'objet de l'ER (voirie, logements, équipement…), isolé du libellé GPU. None s'il est
    seulement générique (« Emplacement réservé ») ou réduit au numéro."""
    lib = corriger_typo(libelle or "").strip()
    o = _PREFIX_ER.sub("", lib)
    if o == lib:                       # pas de préfixe « ER n - » → retirer la tête générique
        o = _LEAD_GEN.sub("", lib)
    o = o.strip(" -–—:").strip()
    if not o:
        return None
    if re.fullmatch(r"emplacements?\s+r[ée]serv[ée]s?", o, re.IGNORECASE):
        return None
    if _PUR_NUM.match(o):              # ce qui reste n'est que le numéro
        return None
    return o


# message d'objet manquant — le vrai objet est dans l'annexe du PLU non ingérée (mandat à part).
OBJET_ANNEXE = "objet à lire dans la liste annexée au PLU"


def afficher(libelle: str | None, txt: str | None) -> dict:
    """Vue d'affichage d'un ER : {est_er, numero, objet, objet_absent, libelle}.

    `libelle` = le libellé composé « Emplacement réservé n° 8 — <objet> » (ou « … — objet à lire
    dans la liste annexée au PLU » si l'objet manque). Pour un objet NON-ER (corridor, périmètre
    d'attente) rangé sous « 05 », on rend le libellé GPU tel quel (corrigé de la faute de frappe)."""
    lib_corr = corriger_typo(libelle or "").strip()
    if not est_er(libelle, txt):
        return {"est_er": False, "numero": None, "objet": None,
                "objet_absent": False, "libelle": lib_corr or "Prescription PLU"}
    num = numero(libelle, txt)
    obj = objet(libelle)
    if obj and num and obj.strip() == str(num).strip():
        obj = None
    base = "Emplacement réservé"
    if num:
        base += f" n° {num}"
    if obj:
        return {"est_er": True, "numero": num, "objet": obj,
                "objet_absent": False, "libelle": f"{base} — {obj}"}
    return {"est_er": True, "numero": num, "objet": None,
            "objet_absent": True, "libelle": f"{base} — {OBJET_ANNEXE}"}
