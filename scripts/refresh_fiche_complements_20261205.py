"""Compléments ciblés de la relance ; aucun secret dans le rapport."""
import json
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import abf_merimee, inpi_rne, taxe_amenagement_delta as taxe
from labuse.connectors.merimee import MerimeeConnector
from labuse.connectors.inpi_rne import InpiRneConnector

OUT = Path('artifacts/imports-fiche-20261205/complements.json')
report = []

def run(name, scope, fn):
    row = {'source': name, 'perimetre': scope, 'debut': datetime.now(timezone.utc).isoformat()}
    report.append(row)
    print('DÉBUT', name, flush=True)
    with session_factory()() as db:
        try:
            db.execute(text("SET LOCAL statement_timeout='240s'"))
            db.execute(text("SET LOCAL lock_timeout='10s'"))
            row['resultat'] = fn(db)
            db.commit()
            row['statut'] = 'réussi'
        except Exception as e:
            db.rollback()
            row['statut'] = 'échec — anciennes données conservées'
            row['erreur'] = type(e).__name__ + ': ' + str(e)[:600]
    row['fin'] = datetime.now(timezone.utc).isoformat()
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    print('FIN', name, row['statut'], flush=True)

class NoticesRelues:
    coords = staticmethod(MerimeeConnector.coords)
    def fetch_reunion(self):
        return iter(json.loads(Path('/tmp/fiche-merimee-import.json').read_text()))

def rne(db):
    fiche = json.loads(Path('/tmp/fiche-data-after.json').read_text())
    sirens = sorted({x['siren'] for x in fiche['pm_voisines']['acquereurs']})
    connector = InpiRneConnector(timeout=25, throttle_s=.5)
    companies = []
    for siren in sirens:
        company = connector.fetch_company(siren)
        if company is None:
            raise RuntimeError('Une société attendue est absente du RNE ; données antérieures conservées')
        companies.append(company)
    class Strict:
        def fetch_companies(self, sirens, throttle_s=None):
            return iter(companies)
    return inpi_rne.ingest_inpi_rne(db, sirens, connector=Strict())

def fiscalite(db):
    before = db.execute(text("SELECT part_communale_pct,delib_date,maj_at FROM taxe_amenagement_taux WHERE insee='97415'")).mappings().one()
    result = taxe.ingest_taxe_amenagement(db)
    if '97415' not in result['communes']:
        raise RuntimeError('Saint-Paul absent de la réponse DELTA')
    after = db.execute(text("SELECT part_communale_pct,delib_date,maj_at FROM taxe_amenagement_taux WHERE insee='97415'")).mappings().one()
    result['saint_paul'] = {'avant':dict(before),'apres':dict(after)}
    result['source_datee'] = db.execute(text("UPDATE data_sources SET last_sync_at=now(),updated_at=now() WHERE name=:n"),{'n':taxe.SOURCE_NAME}).rowcount
    return result

if __name__ == '__main__':
    run('Monuments historiques — reprise corrigée', 'La Réunion', lambda db: abf_merimee.ingest(db, connector=NoticesRelues()))
    run('INPI RNE', 'Les deux sociétés citées dans le voisinage de BW2027', rne)
    run('Taxe d’aménagement — DGFiP DELTA', 'La Réunion, contrôle Saint-Paul', fiscalite)
