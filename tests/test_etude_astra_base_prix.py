"""Rejeu d'une base de prix sur deux générations de moteur. Tables privées à la connexion."""
import json

import pytest
from sqlalchemy import text
from fastapi import HTTPException

from labuse.api.modules import EtudeBasePrixIn, EtudeIn, etude_base_prix_surface
from labuse.implantation.revisions import MOTEUR_VERSION
from labuse.implantation.service import _study_id


@pytest.mark.db
def test_base_prix_ancienne_epinglee_malgre_deux_recalculs(db_session):
    db_session.execute(text("CREATE TEMP TABLE etude_revisions (study_id text PRIMARY KEY, payload jsonb, moteur_version text) ON COMMIT DROP"))
    demande = EtudeIn(idus=["parcelle-test"], stationnement="sous_sol", niveaux_sous_sol=1)
    sous_sol = _study_id(demande.model_dump())
    en_surface = _study_id({**demande.model_dump(), "stationnement": "aerien", "niveaux_sous_sol": None})
    origine, premiere, suivante, recente = ("ER-" + c * 32 for c in "abcd")
    req = EtudeBasePrixIn(origine=origine, demande=demande)

    def ecrire(cle, config, revision, version, nombre):
        payload = {"study_id": config, "revision_id": revision, "variantes": [{
            "role": "votre_programme", "stationnement": {"mode": "aerien"},
            "decision": {"coherent": True, "plan": nombre}, "resume": {"logements": nombre}}]}
        db_session.execute(text("INSERT INTO etude_revisions VALUES (:c, CAST(:p AS jsonb), :v) "
                                "ON CONFLICT (study_id) DO UPDATE SET payload=EXCLUDED.payload"),
                           {"c": cle, "p": json.dumps(payload), "v": version})

    ecrire(origine, sous_sol, origine, "ancienne", 32)
    ecrire(recente, en_surface, recente, MOTEUR_VERSION, 21)
    ecrire(MOTEUR_VERSION + ":" + en_surface, en_surface, recente, MOTEUR_VERSION, 21)
    with pytest.raises(HTTPException) as exc:
        etude_base_prix_surface(req, db_session)
    assert exc.value.status_code == 409
    for cle in (premiere, "ancienne:" + en_surface):
        ecrire(cle, en_surface, premiere, "ancienne", 15)
    assert etude_base_prix_surface(req, db_session)["revision_id"] == premiere
    for cle in (suivante, "ancienne:" + en_surface):
        ecrire(cle, en_surface, suivante, "ancienne", 17)
    assert etude_base_prix_surface(req.model_copy(update={"surface": suivante}), db_session)["revision_id"] == premiere
    with pytest.raises(HTTPException) as exc:
        etude_base_prix_surface(req.model_copy(update={"demande": EtudeIn(idus=["autre"])}), db_session)
    assert exc.value.status_code == 409
