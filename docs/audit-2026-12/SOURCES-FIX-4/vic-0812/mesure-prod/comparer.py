import json, sys
d = "/private/tmp/claude-502/s/220832768022/scratchpad/mesure-prod/"
def lire(f, passe):
    out = {}
    for l in open(d + f):
        if l.startswith("{"):
            j = json.loads(l)
            if j["passe"] == passe: out[j["idu"]] = j["r"]
    return out
A, B = lire("mesure_auj.jsonl", "auj"), lire("mesure_b2018.jsonl", "b2018")
sdp = lambda r: (r or {}).get("sdp") or 0
err = [k for k in A if "erreur" in (A[k] or {}) or "erreur" in (B.get(k) or {})]
plus = sorted(((k, sdp(A[k]), sdp(B.get(k))) for k in A if k in B and sdp(A[k]) > sdp(B[k]) + 0.5),
              key=lambda x: x[1] - x[2], reverse=True)
moins = [k for k in A if k in B and sdp(A[k]) + 0.5 < sdp(B[k])]
tot = sum(a - b for _, a, b in plus)
print(f"mesurées {len(A)} / {len(B)} · erreurs {len(err)} · capacité servie PLUS GRANDE aujourd'hui {len(plus)}"
      f" · total {tot:.0f} m² SDP · dont « à vérifier »/0 avec 2018 : {sum(1 for _,a,b in plus if not b)}"
      f" · plus petite aujourd'hui {len(moins)} · identiques {len(A)-len(plus)-len(moins)-len(err)}")
for k, a, b in plus[:10]:
    print(f"| {k} | {a:,.0f} | {b:,.0f} | +{a-b:,.0f} | {(B[k] or {}).get('verdict','')[:70]} |".replace(",", " "))
json.dump({"plus": plus, "moins": moins, "erreurs": err, "total_m2": tot}, open(d + "resultat.json", "w"))
