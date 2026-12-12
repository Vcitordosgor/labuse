import httpx
import pytest
from sqlalchemy import text

from labuse.ingestion import ban_plus
from labuse.ingestion.injection_sure import InjectionRefusee


def test_import_conserve_toutes_les_parcelles_et_variantes_du_lien(db_session):
    db = db_session
    db.execute(text("DROP TABLE IF EXISTS ban_plus_liens"))
    legacy = ban_plus.DDL.replace(
        "source_id text NOT NULL DEFAULT gen_random_uuid()::text PRIMARY KEY,", ""
    ).replace("ingere_le timestamptz NOT NULL DEFAULT now()",
              "ingere_le timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(id_adr,id_bat)")
    for stmt in legacy.split(";"):
        if stmt.strip():
            db.execute(text(stmt))
    features = [
        {"id": f"lien.{n}", "properties": {
            "id_adr": "ADR1", "id_bat": "BAT1", "idu": idu,
            "type_lien": nature, "nb_adr": 1, "nb_bat": 1,
        }}
        for n, (idu, nature) in enumerate([
            ("97415000BP0978", "BAN"), ("97415000BP0979", "BAN"),
            ("97415000BP0979", "GEO"),
        ])
    ]

    class Client:
        def get(self, url, params):
            return httpx.Response(200, json={"features": features},
                                  request=httpx.Request("GET", url))

    result = ban_plus.ingest_ban_plus(db, client=Client(), log=lambda *_: None)
    assert result["liens"] == 3
    rows = db.execute(text(
        "SELECT source_id,idu,type_lien FROM ban_plus_liens ORDER BY source_id"
    )).all()
    assert rows == [("lien.0", "97415000BP0978", "BAN"),
                    ("lien.1", "97415000BP0979", "BAN"),
                    ("lien.2", "97415000BP0979", "GEO")]
    ban_plus._ensure_source_key(db)  # Migration idempotente, sans perte.
    assert db.execute(text("SELECT count(*) FROM ban_plus_liens")).scalar() == 3

    class TruncatedClient(Client):
        def get(self, url, params):
            return httpx.Response(200, json={"features": features, "numberMatched": 4},
                                  request=httpx.Request("GET", url))

    with pytest.raises(InjectionRefusee, match="flux incomplet"):
        ban_plus.ingest_ban_plus(db, client=TruncatedClient(), log=lambda *_: None)
    assert db.execute(text(
        "SELECT source_id,idu,type_lien FROM ban_plus_liens ORDER BY source_id"
    )).all() == rows
