"""Modèle prix total Réunion, caractéristiques et réglages du banc maisons."""
from functools import lru_cache
from pathlib import Path
from threading import RLock
from datetime import date
from ..tz import today_reunion
import hashlib

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold
from scipy.spatial import cKDTree
from threadpoolctl import threadpool_limits

VERSION = "maison-quartier-2025-v1"
DOSSIER = Path(__file__).resolve().parents[3] / "data" / "estimateur_maison"
VERROU = RLock()


@lru_cache(maxsize=1)
def donnees():
    with np.load(DOSSIER / "donnees.npz", allow_pickle=False) as archive:
        data = {k: archive[k] for k in archive.files}
    data["index"] = {idu: i for i, idu in enumerate(data["parcelles"])}
    data["empreinte"] = hashlib.sha256((DOSSIER / "donnees.npz").read_bytes()).hexdigest()
    return data


def apprendre(x, y):
    model = HistGradientBoostingRegressor(
        loss="absolute_error", max_iter=160, max_leaf_nodes=15,
        min_samples_leaf=25, learning_rate=0.07, random_state=974,
        early_stopping=False,
    )
    return model.fit(x, y)


def _plis(x, y, groupes):
    """Résidus hors pli (GroupKFold par parcelle)."""
    residus = np.empty(len(y))
    for train, test in GroupKFold(n_splits=4).split(x, y, groupes):
        residus[test] = y[test] - apprendre(x[train], y[train]).predict(x[test])
    return residus


@lru_cache(maxsize=8)
def entrainer(exclusions):
    data = donnees()
    mask = ~np.isin(data["mids"], exclusions)
    index = np.flatnonzero(mask)
    x, y = data["x"][index], data["y"][index]
    residus = _plis(x, y, data["idus"][index])
    return apprendre(x, y), index, residus, cKDTree(x[:, :2])


@lru_cache(maxsize=1)
def base():
    """ESTIMATEUR-FIX-1 — modèle de BASE, entraîné une seule fois par processus et gardé en mémoire :
    toutes les ventes et leurs résidus hors pli. Identique à `entrainer(())`, mais dans son propre cache :
    les réentraînements avec exclusions (cache de 8) ne peuvent plus l'évincer."""
    data = donnees()
    index = np.arange(len(data["y"]))
    x, y = data["x"], data["y"]
    residus = _plis(x, y, data["idus"])
    return apprendre(x, y), index, residus, cKDTree(x[:, :2])


def calculer(idu, surface, exclusions=(), jour=None):
    from .estimer3 import _annee_dec, _arrondi_mille, _wquantiles
    with VERROU, threadpool_limits(limits=1):
        data = donnees()
        if idu not in data["index"]:
            return None
        propres = data["idus"] == idu
        # Seules les ventes RÉELLEMENT présentes dans l'apprentissage comptent comme écartées.
        ecartees = sorted(set(map(str, exclusions)) & set(data["mids"].tolist())) if exclusions else []
        exclus = tuple(sorted(set(ecartees) | set(data["mids"][propres])))
        if exclus:
            # Une vente exclue (écartée, ou vente de la parcelle elle-même) ne participe ni à
            # l'apprentissage ni aux résidus de quartier : réentraînement exact, gardé en cache.
            model, index, residus, tree = entrainer(exclus)
        else:
            # Aucune vente écartée : le modèle de BASE, entraîné une fois, jamais évincé du cache.
            model, index, residus, tree = base()
        obs = data["features"][data["index"][idu]].copy()
        obs[2] = np.log(surface)
        obs[4] = _annee_dec(jour or today_reunion())
        obs[11] = surface / obs[9] if np.isfinite(obs[9]) and obs[9] > 0 else np.nan
        x = data["x"][index]
        distances, voisins = tree.query(obs[:2], k=24)
        poids = np.exp(-distances / 500 - abs(x[voisins, 2] - obs[2]) / .45
                       - abs(x[voisins, 3] - obs[3]) / .8)
        poids = np.where((distances <= 1500) & np.isfinite(poids), poids, 0)
        local = _wquantiles(list(zip(residus[voisins], poids)))[1] or 0
        correction = local * poids.sum() / (poids.sum() + 4)
        prix = _arrondi_mille(float(np.exp(model.predict(obs.reshape(1, -1))[0] + correction)))
        refs = []
        for v, w, distance in zip(voisins, poids, distances):
            if w <= 0:
                continue
            i = index[v]
            refs.append(dict(mid=str(data["mids"][i]), idu=str(data["idus"][i]),
                surface=float(data["surfaces"][i]), terrain=float(data["terrains"][i]),
                prix=float(data["prix"][i]), jour=date.fromisoformat(str(data["dates"][i])),
                distance=round(float(distance), 1), pieces=None))
        return dict(prix=prix, refs=refs, apprentissage=len(index), exclus=len(exclus),
                    empreinte=data["empreinte"], correction_pct=float(np.expm1(correction)*100))


def appliquer(rapport, idu, exclusions):
    from .estimer3 import _arrondi_mille, _fourchettes
    from .miroir import ordonner
    e = rapport["estimation"]
    if rapport["type_bien"] != "maison" or e.get("multi_logement") or not e.get("surface_connue"):
        return rapport
    surface = e.get("surface_utilisee_m2")
    if not surface:
        return rapport
    result = calculer(idu, surface, exclusions)
    if result is None:
        e["repli_note"] = "Caractéristiques du modèle indisponibles pour cette parcelle. Calcul par ventes comparables."
        return rapport
    # Erreurs de validation du candidat, et non celles de l'ancien moteur.
    import json
    calibration = json.loads((DOSSIER / "validation.json").read_text())
    med, q3 = calibration["mediane"], calibration["q3"]
    prix = result["prix"]
    low, high = (_arrondi_mille(prix/(1+med/100)), _arrondi_mille(prix/(1-med/100)))
    low3, high3 = (_arrondi_mille(prix/(1+q3/100)), _arrondi_mille(prix/(1-q3/100)))
    e.update(valeur_eur=prix, valeur_basse=low, valeur_haute=high,
             valeur_basse_q3=low3, valeur_haute_q3=high3,
             fourchettes=_fourchettes(low,high,low3,high3,med,q3),
             eur_m2=round(prix/surface), eur_m2_bas=None, eur_m2_haut=None,
             methode_prix=VERSION, precision_pct=med, ecart_median_pct=med,
             precision_q3_pct=q3, precision_source="validation_modele",
             precision_perimetre="684 maisons, premier semestre 2026",
             pct_20_mesure=calibration["pct20"], total_masque=False,
             fiabilite="moyen", fiabilite_mot="Moyenne", repli_secteur=False,
             repli_note=None, modele_version=VERSION, modele_empreinte=result["empreinte"],
             modele_apprentissage=result["apprentissage"], modele_exclusions=result["exclus"],
             correction_quartier_pct=result["correction_pct"],
             n_comparables=len(result["refs"]), radius_m=1500, commune_fallback=False,
             comparables_desc="Ventes utilisées pour la correction de quartier")
    anciens = {v["id"]:v for v in rapport.get("ventes_retenues", [])}
    rapport["ventes_retenues"] = [
        dict(id=r["mid"],date=str(r["jour"]),surface_m2=r["surface"],terrain_m2=r["terrain"],
             prix_eur=r["prix"],distance_m=round(r["distance"]),pieces=None,piscine=False,ecartee=False)
        for r in result["refs"]]
    rapport["ventes_retenues"].extend(dict(v,ecartee=True) for k,v in anciens.items() if k in exclusions)
    terrain = float(np.exp(donnees()["features"][donnees()["index"][idu],3]))
    top = ordonner(dict(surface=surface,terrain=terrain,pieces=None),result["refs"],"maison",today_reunion())
    rapport["miroir"] = dict(top=top[:3],total=len(top),actives=len(top))
    annees = [r["jour"].year for r in result["refs"]]
    e["periode"] = [min(annees), max(annees)] if annees else None
    rapport["precision_par_niveau"]["surface"] = med
    return rapport
