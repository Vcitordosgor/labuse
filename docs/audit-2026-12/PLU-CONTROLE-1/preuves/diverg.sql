with p as (select idu, geom_2975 g from parcels where commune=:'c' and cadastre_disparue_le is null and substr(idu,9,2) between :'a' and :'b'),
i as (select p.idu, COALESCE(NULLIF(rtrim(split_part(btrim(s.attrs->>'libelle'), ' ', 1), ':'), ''), rtrim(split_part(btrim(s.name), ' ', 1), ':')) tok,
      sum(st_area(st_intersection(s.geom_2975, p.g))) a
      from p join spatial_layers s on s.kind='plu_gpu_zone' and s.geom_2975 && p.g and st_intersects(s.geom_2975, p.g) group by 1,2),
r3 as (select distinct on (idu) idu, tok from i order by idu, a desc nulls last)
select :'c', count(*) n, count(*) filter (where z.zone_lib is distinct from r3.tok) diverg,
       string_agg(case when z.zone_lib is distinct from r3.tok then r3.idu||':'||coalesce(z.zone_lib,'∅')||'≠'||r3.tok end, ' ' order by r3.idu) filter (where z.zone_lib is distinct from r3.tok) ex
from r3 left join parcel_zone_plu z using(idu);
