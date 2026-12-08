import csv, sys, time, psycopg
from labuse.faisabilite.zone_servie import sql_zone_servie
OUT = sys.argv[1]
src = ("SELECT idu, commune, geom_2975 AS g, ST_Area(geom_2975) AS a FROM parcels "
       "WHERE left(idu,5) = %(insee)s AND section IS NOT DISTINCT FROM %(sec)s")
apres_sql = sql_zone_servie("__SRC__").replace("%", "%%").replace("__SRC__", src)
q = f"""
SELECT p.idu, p.commune, round(ST_Area(p.geom_2975)) a, p.cadastre_disparue_le IS NOT NULL disp,
       zp.zone_lib, zp.zone_fam, n.zone, n.fam::text, n.pct
FROM parcels p
LEFT JOIN parcel_zone_plu zp ON zp.idu = p.idu
LEFT JOIN ({apres_sql}) n ON n.idu = p.idu
WHERE left(p.idu,5) = %(insee)s AND p.section IS NOT DISTINCT FROM %(sec)s
"""
con = psycopg.connect("postgresql://openclaw@localhost:5432/labuse", autocommit=True)
con.execute("SET statement_timeout = 60000"); con.execute("SET default_transaction_read_only = on")
secs = con.execute("SELECT left(idu,5), section, count(*) FROM parcels GROUP BY 1,2 ORDER BY 1,2").fetchall()
w = csv.writer(open(OUT, "w", newline=""))
w.writerow(["idu","commune","surface","disparue","zone_avant","fam_avant","zone_apres","fam_apres","pct_apres"])
t0 = time.time(); err = []
for i, (insee, sec, n) in enumerate(secs):
    try:
        for r in con.execute(q, {"insee": insee, "sec": sec}): w.writerow(r)
    except Exception as e:
        err.append((insee, sec, str(e)[:120])); con.rollback() if not con.autocommit else None
    if i % 200 == 0: print(i, len(secs), insee, round(time.time()-t0), flush=True)
print("FIN", round(time.time()-t0), "erreurs", err, flush=True)
