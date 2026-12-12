"""Rattachement Cartofriches commun à la fiche et aux contrôles.

Les références de l'export restent intactes. Les DFI apportent une filiation,
pas une nouvelle délimitation de la friche ; le point demeure un repère distinct.
"""
from sqlalchemy import text


def sites_pour_parcelle(db, idu: str) -> list[dict]:
    has_dfi = db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar()
    dfi = ('SELECT idu_mere,idu_fille,date_validation,identifiant_dfi,nature FROM dfi_filiation'
           if has_dfi else "SELECT NULL::text idu_mere,NULL::text idu_fille,NULL::date date_validation,NULL::text identifiant_dfi,NULL::text nature WHERE false")
    rows = db.execute(text(f"""
        WITH RECURSIVE sites AS MATERIALIZED (
            SELECT * FROM spatial_layers WHERE kind='friche'
        ), dfi AS NOT MATERIALIZED ({dfi}), genealogie AS (
            SELECT s.id site_id, ref.idu ancienne_idu, ref.idu actuelle_idu,
                   ARRAY[ref.idu]::text[] chemin, '[]'::jsonb etapes, 0 profondeur
            FROM sites s CROSS JOIN LATERAL jsonb_array_elements_text(
                COALESCE(s.attrs->'refcad','[]'::jsonb)) ref(idu)
            UNION ALL
            SELECT g.site_id,g.ancienne_idu,d.idu_fille::text,
                   g.chemin || d.idu_fille::text,
                   g.etapes || jsonb_build_array(jsonb_build_object(
                       'mere',d.idu_mere,'fille',d.idu_fille,'date',d.date_validation,
                       'document',d.identifiant_dfi,'nature',d.nature)),g.profondeur+1
            FROM genealogie g JOIN LATERAL (SELECT * FROM dfi WHERE idu_mere=g.actuelle_idu OFFSET 0) d ON true
            WHERE g.profondeur<20 AND NOT d.idu_fille=ANY(g.chemin)
        ), actuelles AS (
            SELECT DISTINCT g.* FROM genealogie g JOIN parcels p ON p.idu=g.actuelle_idu
            WHERE g.profondeur>0
        )
        SELECT s.id,s.subtype,s.name,s.attrs,ds.name source_name,
               CASE WHEN COALESCE(s.attrs->'refcad','[]'::jsonb) ? p.idu THEN 'reference_cadastrale'
                    WHEN EXISTS(SELECT 1 FROM actuelles a WHERE a.site_id=s.id AND a.actuelle_idu=p.idu)
                        THEN 'filiation_confirmee'
                    WHEN ST_Dimension(s.geom_2975)=2 THEN 'emprise'
                    ELSE 'point_indicatif' END rattachement,
               COALESCE(ST_Area(ST_Intersection(p.geom_2975,s.geom_2975))
                   /NULLIF(ST_Area(p.geom_2975),0),0) coverage,
               (SELECT jsonb_agg(DISTINCT jsonb_build_object(
                    'ancienne_idu',a.ancienne_idu,'idu',a.actuelle_idu,'etapes',a.etapes))
                    FROM actuelles a WHERE a.site_id=s.id) filiation,
               CASE WHEN ST_Dimension(s.geom_2975)=0 THEN
                   (SELECT jsonb_agg(q.idu ORDER BY q.idu) FROM parcels q
                    WHERE ST_Intersects(q.geom_2975,s.geom_2975)) ELSE NULL END point_sur_parcelles
        FROM sites s JOIN parcels p ON p.idu=:idu
        LEFT JOIN data_sources ds ON ds.id=s.data_source_id
        WHERE COALESCE(s.attrs->'refcad','[]'::jsonb) ? p.idu
            OR ST_Intersects(s.geom_2975,p.geom_2975)
            OR EXISTS(SELECT 1 FROM actuelles a WHERE a.site_id=s.id AND a.actuelle_idu=p.idu)
        ORDER BY s.attrs->>'site_id'
    """), {'idu': idu}).mappings().all()
    result = []
    for row in rows:
        item = dict(row)
        item['filiation'] = sorted(item['filiation'] or [], key=lambda x: (x['ancienne_idu'], x['idu']))
        result.append(item)
    return result
