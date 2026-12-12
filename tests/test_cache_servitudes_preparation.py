from sqlalchemy import text
from labuse.couche_intersection import groupes_geometrie,filtre_kinds,inserer_tranche


def test_preparation_preserve_surfaces_geometries_et_zones(db_session):
    s=db_session
    s.execute(text('CREATE TEMP TABLE parcels(id int PRIMARY KEY,geom_2975 geometry) ON COMMIT DROP'))
    s.execute(text('CREATE TEMP TABLE spatial_layers(id int PRIMARY KEY,kind text,subtype text,geom_2975 geometry) ON COMMIT DROP'))
    s.execute(text('CREATE TEMP TABLE ci_test(parcel_id int,layer_id int,kind text,subtype text,area_m2 float8,geom_2975 geometry) ON COMMIT DROP'))
    for i,w in enumerate(['POLYGON((1 1,4 1,4 4,1 4,1 1))','POLYGON((8 8,12 8,12 12,8 12,8 8))','POLYGON((20 20,22 20,22 22,20 22,20 20))','POLYGON((10 0,12 0,12 2,10 2,10 0))','POLYGON((-1 -1,15 -1,15 15,-1 15,-1 -1))'],1):
        s.execute(text('INSERT INTO parcels VALUES(:i,ST_GeomFromText(:w,2975))'),{'i':i,'w':w})
    geometries=[('sup','pm1','GEOMETRYCOLLECTION(POLYGON((0 0,10 0,10 10,0 10,0 0)),LINESTRING(2 2,8 8))'),('sup','pm1','GEOMETRYCOLLECTION(POLYGON((0 0,10 0,10 10,0 10,0 0)),LINESTRING(2 2,8 8))'),('dpu','simple','GEOMETRYCOLLECTION(POLYGON((0 0,10 0,10 10,0 10,0 0)),LINESTRING(8 5,12 5),POINT(12 10))'),('sup','i3','MULTILINESTRING((1 1,11 11))'),('plu_gpu_zone','U','GEOMETRYCOLLECTION(POLYGON((0 0,10 0,10 10,0 10,0 0)),LINESTRING(2 2,8 8))')]
    for i,(k,t,w) in enumerate(geometries,1):
        s.execute(text('INSERT INTO spatial_layers VALUES(:i,:k,:t,ST_GeomFromText(:w,2975))'),{'i':i,'k':k,'t':t,'w':w})
    f=filtre_kinds(True)
    inserer_tranche(s,1,100,f,groupes_geometrie(s,f),'ci_test')
    rows=s.execute(text('''WITH expected AS (SELECT p.id AS pid,sl.id AS lid,sl.kind,CASE WHEN sl.kind='plu_gpu_zone' THEN ST_Intersection(sl.geom_2975,p.geom_2975) ELSE ST_Intersection(p.geom_2975,sl.geom_2975) END AS g FROM parcels p JOIN spatial_layers sl ON ST_Intersects(p.geom_2975,sl.geom_2975)) SELECT e.pid,e.lid,e.kind,ST_AsText(e.g) AS expected,ST_AsText(c.geom_2975) AS actual,ST_Equals(e.g,c.geom_2975) AS same_topology,ST_Area(e.g)=c.area_m2 AS same_area,ST_AsEWKB(ST_Normalize(e.g))=ST_AsEWKB(ST_Normalize(c.geom_2975)) AS same_geom,ST_AsEWKB(e.g)=ST_AsEWKB(c.geom_2975) AS same_bytes FROM expected e FULL JOIN ci_test c ON c.parcel_id=e.pid AND c.layer_id=e.lid''')).mappings().all()
    assert rows and all(r['same_area'] and r['same_topology'] for r in rows),[dict(r) for r in rows if not r['same_topology'] or not r['same_area']]
    assert all(r['same_bytes'] for r in rows if r['kind']=='plu_gpu_zone')
    assert {r['lid'] for r in rows}=={1,2,3,4,5}


def test_ordre_dpu_identique_malgre_insertion_inverse_du_cache(db_session):
    from labuse.api.app import _DISPOSITIFS_SQL,_DISPOSITIFS_SQL_MAT
    s=db_session
    s.execute(text('CREATE TEMP TABLE parcels(id int,idu text,geom_2975 geometry) ON COMMIT DROP'))
    s.execute(text('CREATE TEMP TABLE spatial_layers(id int,kind text,subtype text,name text,attrs jsonb,data_source_id int,geom_2975 geometry) ON COMMIT DROP'))
    s.execute(text('CREATE TEMP TABLE data_sources(id int,source_millesime text,source_horizon_at timestamptz,last_sync_at timestamptz,updated_at timestamptz) ON COMMIT DROP'))
    s.execute(text('CREATE TEMP TABLE parcel_couche_intersection(parcel_id int,layer_id int,kind text,subtype text,area_m2 float8) ON COMMIT DROP'))
    s.execute(text("INSERT INTO parcels VALUES(1,'temoin',ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 1,0 0))',2975))"))
    for i,label in [(1,'Délégation DPU CENTRE-VILLE'),(2,'DPU')]:
        s.execute(text("INSERT INTO spatial_layers SELECT :i,'dpu','dpu',:label,NULL,NULL,geom_2975 FROM parcels"),{'i':i,'label':label})
    s.execute(text("INSERT INTO parcel_couche_intersection VALUES(1,2,'dpu','dpu',1),(1,1,'dpu','dpu',1)"))
    direct=[dict(r) for r in s.execute(_DISPOSITIFS_SQL,{'idu':'temoin'}).mappings()]
    cached=[dict(r) for r in s.execute(_DISPOSITIFS_SQL_MAT,{'idu':'temoin'}).mappings()]
    assert direct==cached
    assert cached[0]['libelle']=='Délégation DPU CENTRE-VILLE'
