"""Repère de marché communal archivé avec l'esquisse, en lecture seule."""
from datetime import date
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from labuse.ingestion.dvf_marche import VEFA_NATURE_SQL
from labuse.marche_service import DVF_NEUF_VEFA, marche_dvf


def repere_vefa(db, idus):
    communes = {idu[:5] for idu in idus if isinstance(idu, str) and len(idu) >= 5}
    if not idus or len(communes) != 1 or db is None or not hasattr(db, "begin_nested"):
        return None
    insee = next(iter(communes))
    try:
        # Un échec de lecture du marché ne doit pas annuler le calcul d'implantation.
        with db.begin_nested():
            borne = text("SELECT MAX(date_mutation) FROM dvf_mutations_parcelle WHERE " + VEFA_NATURE_SQL)
            fin = db.execute(borne).scalar_one()
            if not isinstance(fin, date):
                return {"etat": "indisponible", "insee": insee}
            prix = marche_dvf(db, idus[0], profil=DVF_NEUF_VEFA)
            if db.execute(borne).scalar_one() != fin:
                return {"etat": "indisponible", "insee": insee}
    except SQLAlchemyError:
        return {"etat": "indisponible", "insee": insee}
    if not prix:
        return {"etat": "indisponible", "insee": insee}
    return {"etat": "lu", "insee": insee, "fin": fin.isoformat(), "annees": prix["fenetre_ans"],
            "ventes": prix["n"], "seuil": prix["seuil_effectif"], "mediane_ttc_m2_bati": prix["mediane_prix_m2_bati"]}
