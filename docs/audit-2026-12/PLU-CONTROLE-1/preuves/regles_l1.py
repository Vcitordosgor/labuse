import sys, json, collections, logging
logging.disable(logging.WARNING)
from labuse.faisabilite.zonage import resolve_zone
agg=collections.defaultdict(collections.Counter); ex=collections.defaultdict(list)
for line in sys.stdin:
    c,z,n=line.rstrip('\n').split('|'); n=int(n)
    zz=z.upper().lstrip('0123456789')
    if not (zz.startswith('U') or zz.startswith('AU')): continue
    try: r=resolve_zone(z,c)
    except Exception as e: ex[c].append((z,n,'ERR '+str(e)[:60])); continue
    a=agg[c]; a['n']+=n
    H = (r.hf_m or r.he_m or r.niveaux_max) is not None
    if H and not r.hauteur_estimee: a['H']+=n
    if H and r.hauteur_estimee: a['H_est']+=n
    if r.emprise_sol_pct is not None: a['E']+=n
    if r.recul_voirie_m is not None or r.recul_voirie_alignement or r.recul_voirie_par_largeur: a['RV']+=n
    if r.recul_limites_sep_m is not None or r.recul_limites_formule or r.recul_limites_alignement: a['RL']+=n
    if r.stat_logement not in (None,'a_verifier'): a['S']+=n
    if r.calibree: a['calib']+=n
    if r.regle_non_validee: a['nonval']+=n; ex[c].append((z,n,'non validée: '+str(r.regle_non_validee)[:60]))
    if not r.calibree: ex[c].append((z,n,'non calibrée'))
out={c:dict(a) for c,a in agg.items()}
json.dump({'agg':out,'ex':ex},sys.stdout,ensure_ascii=False)
