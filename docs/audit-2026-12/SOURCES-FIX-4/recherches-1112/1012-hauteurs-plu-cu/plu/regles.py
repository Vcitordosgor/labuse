"""Évalue resolve_zone + estimate_capacity (modèle carré, sans géométrie) pour chaque couple
(commune, zone, surface) du fichier d'entrée, avec le code du PYTHONPATH courant (ancien OU nouveau)."""
import csv, json, sys, time
from labuse.faisabilite.zonage import resolve_zone
from labuse.faisabilite.engine import estimate_capacity
inp, out = sys.argv[1], sys.argv[2]
cache_r, res = {}, {}
def num(v): return v if isinstance(v, (int, float)) else (None if v is None else str(v))
t0 = time.time()
rows = list(csv.reader(open(inp)))
for commune, zone, surf in rows:
    k = (commune, zone)
    if k not in cache_r:
        try: cache_r[k] = resolve_zone(zone, commune)
        except Exception as e: cache_r[k] = e
    r = cache_r[k]
    key = (commune, zone, surf)
    if key in res: continue
    if r is None or isinstance(r, Exception):
        res[key] = {"r": None if r is None else "ERR " + str(r)[:80]}; continue
    try:
        f = estimate_capacity(r, float(surf))
        lo, hi = f.fourchette.get("logements_au_sol", (None, None))
        cap = {"calibree_cap": f.calibree, "cause": getattr(f, "cause", None), "lo": lo, "hi": hi}
    except Exception as e:
        cap = {"cap_err": str(e)[:80]}
    res[key] = {"he": num(r.he_m), "hf": num(r.hf_m), "calibree": r.calibree,
                "estimee": getattr(r, "hauteur_estimee", None),
                "a_verifier": getattr(r, "hauteur_a_verifier", None), **cap}
with open(out, "w") as fh:
    for (c, z, s), v in res.items(): fh.write(json.dumps({"c": c, "z": z, "s": s, **v}, ensure_ascii=False) + "\n")
print("OK", len(rows), len(res), round(time.time() - t0), file=sys.stderr)
