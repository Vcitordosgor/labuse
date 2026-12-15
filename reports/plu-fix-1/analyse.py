import csv, json, sys, collections as C
D = "/Users/openclaw/Desktop/labuse-plu-fix/reports/plu-fix-1/"
rows = list(csv.DictReader(open(D + "zone_avant_apres.csv")))
mode = sys.argv[1]
if mode == "entree":   # couples à évaluer (avant ET après, toute famille)
    s = set()
    for r in rows:
        for z in (r["zone_avant"], r["zone_apres"]):
            if z: s.add((r["commune"], z, r["surface"]))
    w = csv.writer(open(D + "../../../../private/tmp/x", "w")) if False else csv.writer(sys.stdout)
    for t in sorted(s): w.writerow(t)
    sys.exit()
def load(p):
    return {(d["c"], d["z"], d["s"]): d for d in map(json.loads, open(p))}
old, new = load(sys.argv[2]), load(sys.argv[3])
def sig(d):
    if not d or d.get("r", 1) is None: return None
    return d
cnt = C.defaultdict(C.Counter); ex = C.defaultdict(list); detail = []
for r in rows:
    if r["disparue"] == "t": continue
    c = r["commune"]; za, zb = r["zone_avant"], r["zone_apres"]
    a = old.get((c, za, r["surface"])) if za else None
    b = new.get((c, zb, r["surface"])) if zb else None
    k = []
    if za != zb: k.append("zone")
    ha = (a or {}).get("he"); hb = (b or {}).get("he")
    if ha != hb: k.append("hauteur")
    if (a or {}).get("calibree") != (b or {}).get("calibree"): k.append("calibre")
    ca = ((a or {}).get("lo"), (a or {}).get("hi")); cb = ((b or {}).get("lo"), (b or {}).get("hi"))
    if ca != cb: k.append("capacite")
    cnt[c]["parcelles"] += 1
    if not k: continue
    cnt[c]["change"] += 1
    for x in k: cnt[c][x] += 1
    if za and not zb: cnt[c]["zone_perdue"] += 1
    if za != zb and za and zb: cnt[c]["zone_autre"] += 1
    if za != zb and r["fam_avant"] != r["fam_apres"]: cnt[c]["famille"] += 1
    if "hauteur" in k and isinstance(ha, (int, float)) and not isinstance(hb, (int, float)): cnt[c]["chiffre_retire"] += 1
    line = dict(idu=r["idu"], commune=c, surface=r["surface"], quoi="+".join(k),
                zone_avant=za, zone_apres=zb, fam_avant=r["fam_avant"], fam_apres=r["fam_apres"],
                he_avant=ha, he_apres=hb, calibree_avant=(a or {}).get("calibree"), calibree_apres=(b or {}).get("calibree"),
                cap_avant="%s-%s" % ca, cap_apres="%s-%s" % cb, cause_apres=(b or {}).get("cause"))
    detail.append(line)
w = csv.DictWriter(open(D + "parcelles_qui_changent.csv", "w", newline=""), fieldnames=list(detail[0])); w.writeheader(); w.writerows(detail)
cols = ["parcelles","change","zone","zone_perdue","zone_autre","famille","hauteur","chiffre_retire","calibre","capacite"]
tot = C.Counter()
print("| commune | " + " | ".join(cols) + " |"); print("|" + "---|" * (len(cols) + 1))
for c in sorted(cnt):
    tot.update(cnt[c]); print(f"| {c} | " + " | ".join(str(cnt[c][x]) for x in cols) + " |")
print("| **Total** | " + " | ".join(f"**{tot[x]}**" for x in cols) + " |")
json.dump({c: dict(v) for c, v in cnt.items()}, open(D + "comptes_par_commune.json", "w"), ensure_ascii=False, indent=1)
