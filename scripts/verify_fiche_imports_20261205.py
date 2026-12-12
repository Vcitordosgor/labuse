"""Comparaison de la fiche HTTP au calcul direct et aux contrôles recalculés."""
import json
from pathlib import Path
from datetime import datetime, timezone
import httpx
from sqlalchemy import text
from labuse.db import session_factory
from labuse.api.app import _q_v2_fiche, _fiche_cache_json
from labuse.cascade.pipeline import evaluate_parcels
from labuse.fraicheur_caches import _etat_tuyau_subdivise

OUT=Path('artifacts/imports-fiche-20261205')
IDU='97415000BW2027'
report={'idu':IDU,'date':datetime.now(timezone.utc).isoformat()}
response=httpx.get('http://127.0.0.1:8000/parcels/'+IDU,timeout=180)
response.raise_for_status()
served=response.json()
(OUT/'fiche-apres.json').write_text(json.dumps(served,ensure_ascii=False,indent=2))
print('Fiche HTTP reçue',flush=True)
with session_factory()() as db:
    db.execute(text("SET LOCAL statement_timeout='180s'"))
    fresh=json.loads(_fiche_cache_json(_q_v2_fiche(db,IDU)))
    def normalized(d):
        d=json.loads(json.dumps(d));d.pop('analyse_labuse',None)
        if isinstance(d.get('viabilisation'),dict): d['viabilisation'].pop('computed_at',None)
        return d
    a,b=normalized(served),normalized(fresh)
    report['ecarts_api_calcul_direct']=[k for k in set(a)|set(b) if a.get(k)!=b.get(k)]
    report['cache_fiche']=dict(db.execute(text('SELECT computed_at,cle_fraicheur FROM fiche_cache WHERE idu=:i'),{'i':IDU}).mappings().one())
    report['couches_fiche']=_etat_tuyau_subdivise(db)
    before=json.loads(Path('/tmp/fiche-data-after.json').read_text())
    report['blocs_modifies']=[k for k in a if a[k]!=normalized(before).get(k)]
    print('Comparaison directe',report['ecarts_api_calcul_direct'],flush=True)
    pid=db.execute(text('SELECT id FROM parcels WHERE idu=:i'),{'i':IDU}).scalar_one()
    try:
        outcome=evaluate_parcels([pid],db,persist=False)[0]
        relevant={'abf','age_dirigeant','amenites','cavite','friche','icpe','mvt','potentiel_foncier_region','sol_pollue','sup'}
        old={l['layer']:l for l in served['lines'] if l['layer'] in relevant}
        report['controles_recalcules']=[{'controle':v.layer_name,'affiche':old.get(v.layer_name,{}).get('result'),'recalcule':v.result.value,'detail_affiche':old.get(v.layer_name,{}).get('detail'),'detail_recalcule':v.detail} for v in outcome.verdicts if v.layer_name in relevant]
        print('Cascade recalculée sans persistance',flush=True)
    except Exception as exc:
        db.rollback();report['erreur_controles']=type(exc).__name__+': '+str(exc)[:700]
    db.rollback()
(OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
print('Rapport vérification enregistré',flush=True)
