"""Génère le SQL (lecture seule) du « data pack » : comptes, dates, communes, doublons, incohérences.
Usage: pack_gen.py <cols_file> > pack.sql   (cols_file = sortie de sql/cols.sql pour la base cible)"""
import sys, os, re, collections
sys.path.insert(0, os.path.expanduser('~/Desktop/labuse-sources4/src'))
from labuse.registre.tables import RESERVOIR_TABLES
cols = collections.defaultdict(list)   # table -> [(col, type, udt)]
for line in open(sys.argv[1], encoding='utf-8'):
    p = line.rstrip('\n').split('|')
    if p[0] == 'COL':
        cols[p[1]].append((p[2], p[3], p[4]))
tables = sorted({t for rt in RESERVOIR_TABLES.values() for t in rt.tables if t != 'spatial_layers'})
kinds = sorted({k for rt in RESERVOIR_TABLES.values() for k in rt.couches})
# kinds existants en base mais non déclarés → aussi (fantômes de couche)
kinds_db = set()
COM_CANDS = ['commune', 'commune_nom', 'nom_commune', 'libelle_commune', 'commune_label', 'code_insee', 'insee', 'code_commune', 'commune_insee', 'codgeo', 'depcom', 'com', 'insee_com', 'code_insee_commune', 'insee_commune', 'commune_code', 'idu', 'parcel_id', 'id_parcelle', 'idu_parcelle', 'parcelle_idu', 'parcelle', 'id_parcelle_principale', 'code_iris', 'iris', 'idcar_200m']
INSEE_LIKE = {'code_insee', 'insee', 'code_commune', 'commune_insee', 'codgeo', 'depcom', 'com', 'insee_com', 'code_insee_commune', 'insee_commune', 'commune_code'}
IDU_LIKE = {'idu', 'parcel_id', 'id_parcelle', 'idu_parcelle', 'parcelle_idu', 'parcelle', 'id_parcelle_principale', 'code_iris', 'iris'}
print("SET statement_timeout='120s';")
print("SET default_transaction_read_only = on;")
print("SET work_mem='256MB';")
CTE = ("WITH c AS (SELECT commune, ST_Transform(ST_BuildArea(geom_3857),2975) AS g FROM mvt_communes), "
       "cr AS (SELECT insee, nom FROM communes_referentiel) ")
NORM = "upper(translate(%s, 'éèêëàâäîïôöûüçÉÈÊËÀÂÄÎÏÔÖÛÜÇ''-', 'eeeeaaaiioouucEEEEAAAIIOOUUC  '))"
def q(s): return s.replace("'", "''")
for t in tables:
    if t not in cols:
        print(f"SELECT 'ABSENT','{t}';")
        continue
    cnames = [c for c, _, _ in cols[t]]
    print(f"SELECT 'CNT','{t}', count(*) FROM \"{t}\";")
    for c, ty, udt in cols[t]:
        if ty.startswith('timestamp') or ty == 'date':
            print(f"SELECT 'DATE','{t}','{c}', max(\"{c}\")::text FROM \"{t}\";")
        elif c.lower() in ('millesime', 'annee', 'year', 'campagne', 'date_mutation', 'datemut', 'date_annonce', 'dateparution', 'date_depot', 'date_decision', 'date_autorisation', 'date_reelle_autorisation', 'date_publication_jo', 'date_arrete', 'date_maj', 'date_mise_a_jour', 'last_update', 'situation', 'exercice') and ty in ('text', 'character varying', 'integer', 'smallint', 'bigint', 'numeric'):
            print(f"SELECT 'DATE','{t}','{c}', max(\"{c}\")::text FROM \"{t}\";")
    com = next((c for c in COM_CANDS if c in cnames), None)
    geomcols = [c for c, ty, udt in cols[t] if udt == 'geometry']
    if com:
        if com in IDU_LIKE:
            expr = f"left(\"{com}\",5)"
        else:
            expr = f"\"{com}\"::text"
        if com in INSEE_LIKE or com in IDU_LIKE:
            print(f"SELECT 'COM','{t}','{com}', coalesce(cr.nom, x.k), x.n FROM (SELECT {expr} k, count(*) n FROM \"{t}\" GROUP BY 1) x LEFT JOIN communes_referentiel cr ON cr.insee = x.k ORDER BY 4;")
        else:
            print(f"SELECT 'COM','{t}','{com}', x.k, x.n FROM (SELECT {expr} k, count(*) n FROM \"{t}\" GROUP BY 1) x ORDER BY 4;")
        if geomcols:
            g = geomcols[0]
            if com in INSEE_LIKE or com in IDU_LIKE:
                nomexpr = f"(SELECT nom FROM cr WHERE cr.insee = {expr})"
            else:
                nomexpr = expr
            print(f"{CTE} SELECT 'INCOH','{t}','{com}/{g}', count(*) FROM \"{t}\" t WHERE {expr} IS NOT NULL AND t.\"{g}\" IS NOT NULL AND NOT EXISTS (SELECT 1 FROM c WHERE ST_Intersects(ST_Transform(t.\"{g}\",2975), c.g) AND {NORM % 'c.commune'} = {NORM % nomexpr});")
    else:
        print(f"SELECT 'COM','{t}','(aucune colonne commune)', NULL, NULL;")
    excl = " - ".join(f"'{c}'" for c in ['id', 'created_at', 'updated_at', 'ingestion_run_id', 'ingested_at', 'inserted_at', 'imported_at', 'run_id'])
    print(f"SELECT 'DUP','{t}', count(*) - count(DISTINCT md5((to_jsonb(t) - {excl})::text)) FROM \"{t}\" t;")
# spatial_layers par kind
print("SELECT 'KINDS', string_agg(kind, ',' ORDER BY kind) FROM (SELECT DISTINCT kind FROM spatial_layers) x;")
for k in kinds:
    print(f"SELECT 'KCNT','{k}', count(*), count(*) FILTER (WHERE data_source_id IS NULL), count(*) FILTER (WHERE commune IS NULL), string_agg(DISTINCT data_source_id::text, ','), max(created_at)::text, min(created_at)::text FROM spatial_layers WHERE kind='{k}';")
    print(f"SELECT 'KSUB','{k}', coalesce(subtype,'∅'), coalesce(data_source_id::text,'NULL'), count(*) FROM spatial_layers WHERE kind='{k}' GROUP BY 3,4 ORDER BY 5 DESC;")
    print(f"SELECT 'KCOMATTR','{k}', coalesce(commune,'∅'), count(*) FROM spatial_layers WHERE kind='{k}' GROUP BY 3 ORDER BY 3;")
    print(f"{CTE} SELECT 'KCOM','{k}', c.commune, count(*) FROM spatial_layers s JOIN c ON ST_Intersects(coalesce(s.geom_2975, ST_Transform(s.geom,2975)), c.g) WHERE s.kind='{k}' GROUP BY 3 ORDER BY 3;")
    print(f"{CTE} SELECT 'KINCOH','{k}', count(*) FROM spatial_layers s WHERE s.kind='{k}' AND s.commune IS NOT NULL AND NOT EXISTS (SELECT 1 FROM c WHERE ST_Intersects(coalesce(s.geom_2975, ST_Transform(s.geom,2975)), c.g) AND {NORM % 'c.commune'} = {NORM % 's.commune'});")
    print(f"SELECT 'KDUP','{k}', count(*) - count(DISTINCT md5(ST_AsBinary(s.geom)::text || '|' || coalesce(s.subtype,'') || '|' || coalesce(s.name,'') || '|' || coalesce(s.attrs::text,''))) FROM spatial_layers s WHERE s.kind='{k}';")
    print(f"SELECT 'KDUPGEO','{k}', count(*) - count(DISTINCT md5(ST_AsBinary(s.geom)::text || '|' || coalesce(s.subtype,''))) FROM spatial_layers s WHERE s.kind='{k}';")
