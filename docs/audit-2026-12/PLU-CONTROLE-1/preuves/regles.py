# lecture seule : pour chaque (commune, zone_lib) -> présence des règles clés + statut
import sys, json, collections
from labuse.plu import destinations as d
from labuse.plu.destinations import iter_regles_feuilles
def leaves(r):
    out={}
    for chemin,f in iter_regles_feuilles(r or {}):
        out[".".join(chemin)]=f
    return out
def cles(r):
    L=leaves(r)
    def has(prefix): 
        return any(k.startswith(prefix) and not v.get('absent') for k,v in L.items())
    def lu(prefix):  # valeur ou silence prouvé
        return any(k.startswith(prefix) for k in L)
    st=collections.Counter(v.get('statut') for v in L.values())
    return dict(hauteur=has('hauteur'), emprise=lu('emprise_sol'), recul_voie=lu('retraits.voie'),
                recul_lim=lu('retraits.limites_separatives'), stationnement=lu('stationnement'),
                propose=st.get('propose',0), valide=st.get("valide",0), nfeuilles=len(L))
if __name__=='__main__':
    # stdin: commune|zone_lib|n
    res=[]
    for line in sys.stdin:
        c,z,n=line.rstrip('\n').split('|')
        r=d.regles_zone(c,z)
        r2=d.regles_zone(c,z,completer_renvoi=True)
        k=cles(r); k2=cles(r2)
        res.append(dict(commune=c,zone=z,n=int(n),**k,etude_hauteur=k2['hauteur']))
    json.dump(res,sys.stdout,ensure_ascii=False)
