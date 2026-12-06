with p as (select idu, geom_2975 g, st_area(geom_2975) ap from parcels where commune=:'c' and cadastre_disparue_le is null and substr(idu,9,2) between :'a' and :'b'),
i as (select p.idu, p.ap, coalesce(s.attrs->>'libelle', s.name) lib, sum(st_area(st_intersection(p.g, st_makevalid(s.geom_2975)))) a
      from p join spatial_layers s on s.kind='plu_gpu_zone' and s.geom_2975 && p.g and st_intersects(s.geom_2975, p.g) group by 1,2,3),
k as (select idu, count(*) filter (where a >= 10 and a >= 0.05*ap) n_sig, count(*) n_all,
      count(distinct split_part(lib,' ',1)) filter (where a >= 10 and a >= 0.05*ap) n_code from i group by idu)
select :'c' commune, count(*) filter (where n_all>=2) touche_2plus, count(*) filter (where n_sig>=2) cheval_5pct, count(*) filter (where n_code>=2) cheval_codes_distincts from k;
