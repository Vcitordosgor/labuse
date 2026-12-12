"""Une filiation ne remplace ni la référence source ni l'emprise du site."""
import json
import pytest
from sqlalchemy import text
from labuse.api.fiche_blocs3 import cartofriches
from labuse.ingestion.dfi import DDL
from labuse.ingestion.layers_ingest import _insert_layer

@pytest.mark.db
def test_trois_descendantes_point_unique_et_source_intacte(db_session):
    db=db_session
    for stmt in DDL.split(';'):
        if stmt.strip(): db.execute(text(stmt))
    mother='97499000BP0235'
    children=['97499000BP0978','97499000BP0979','97499000BP0980']
    for i,idu in enumerate(children):
        x=55.4+i*.002
        w=f'POLYGON(({x} -21,{x+.001} -21,{x+.001} -20.999,{x} -20.999,{x} -21))'
        db.execute(text('INSERT INTO parcels(idu,commune,geom,geom_2975) VALUES(:i,\'Testville\',ST_GeomFromText(:w,4326),ST_Transform(ST_GeomFromText(:w,4326),2975))'),{'i':idu,'w':w})
        db.execute(text("INSERT INTO dfi_filiation(insee,identifiant_dfi,nature,date_validation,idu_mere,idu_fille) VALUES('97499','0015310','division','2026-02-16',:m,:f)"),{'m':mother,'f':idu})
    attrs={'site_id':'test_filiation','site_nom':'Site témoin','site_statut':'friche avec projet','refcad':[mother],'unite_fonciere_surface':45148,'detail':{'bati_etat':'dégradé'},'export_record':{'unite_fonciere_refcad':'{'+mother+'}'}}
    _insert_layer(db,'friche','friche avec projet','Site témoin',{'type':'Point','coordinates':[55.4025,-20.9995]},None,'Testville',None,attrs)
    for idu in children:
        site=next(x for x in cartofriches(db,idu)['friches'] if x['site_id']=='test_filiation')
        assert site['rattachement']=='filiation_confirmee'
        assert site['references_cadastrales']==[mother]
        assert [x['idu'] for x in site['filiation']]==children
        assert site['point_sur_parcelles']==[children[1]]
        assert site['emprise_friche_confirmee'] is False
        assert site['detail']['bati_etat']=='dégradé'
        assert site['surface_m2']==45148
    stored=db.execute(text("SELECT attrs FROM spatial_layers WHERE attrs->>'site_id'='test_filiation'")).scalar_one()
    assert stored==attrs
    # Une division suivante reste suivie ; pas de rattachement limité à la première génération.
    grandchild='97499000BP0981'
    db.execute(text('UPDATE parcels SET idu=:g WHERE idu=:i'),{'g':grandchild,'i':children[0]})
    db.execute(text("INSERT INTO dfi_filiation(insee,identifiant_dfi,date_validation,idu_mere,idu_fille) VALUES('97499','0015311','2026-10-01',:m,:f)"),{'m':children[0],'f':grandchild})
    site=next(x for x in cartofriches(db,grandchild)['friches'] if x['site_id']=='test_filiation')
    assert len(next(x for x in site['filiation'] if x['idu']==grandchild)['etapes'])==2
