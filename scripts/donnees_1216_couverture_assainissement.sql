WITH z AS (SELECT commune, ST_Union(geom_2975) g FROM spatial_layers WHERE kind='zonage_assainissement' GROUP BY 1),
u AS (SELECT m.commune, p.idu, p.geom_2975 FROM mvt_parcels m JOIN parcels p ON p.idu=m.idu
      WHERE m.zone_fam IN ('U','AU') AND m.commune IN (SELECT commune FROM z))
SELECT u.commune, count(*) n_u,
       count(*) FILTER (WHERE ST_Intersects(ST_PointOnSurface(u.geom_2975), z.g)) n_couv,
       round(100.0*count(*) FILTER (WHERE ST_Intersects(ST_PointOnSurface(u.geom_2975), z.g))/count(*),1) pct
FROM u JOIN z USING (commune) GROUP BY 1 ORDER BY 1;
