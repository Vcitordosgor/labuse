import json,math,random,base64
import numpy as np
SRC='/mnt/user-data/uploads/openclaw/Desktop/etude-reprise/pro/sonde-T06-programme_reel.json'
d=json.load(open(SRC)); V=d['variantes'][0]; g=V['geojson']
fe={}
for f in g['features']: fe.setdefault(f['properties']['kind'],[]).append(f)
par=[18,14.3,9.7,14,-9.9,12.9,-13.4,12.7,-21.7,12.2,-40.4,11.1,-37.8,2.5,-35.1,-6.7,-33.2,-15,-4.9,-15.3,7.1,-15.4,26.3,-15.7,34.5,-15.7,33.3,-13.6,27.8,-3.7,22,6.9]
L=np.array(par).reshape(-1,2); Gp=np.array(fe['parcelle'][0]['geometry']['coordinates'][0])[:-1]
mu=Gp.mean(0); X=np.c_[Gp-mu,np.ones(len(Gp))]; M=np.linalg.lstsq(X,L,rcond=None)[0]
assert np.abs(X@M-L).max()<0.2
def tr(c): c=np.array(c); return [tuple(p) for p in (np.c_[c-mu,np.ones(len(c))]@M)]
def ring(f): 
    r=tr(f['geometry']['coordinates'][0]); return r[:-1] if np.allclose(r[0],r[-1]) else r
K={k:[(ring(f) if f['geometry']['type']=='Polygon' else tr(f['geometry']['coordinates']),f['properties']) for f in v] for k,v in fe.items()}
PAR=K['parcelle'][0][0]; ZONE=K['zone'][0][0]; VOIE=[v[0] for v in K['voie']]; PPR=K['ppr_bleue'][0][0]
A=math.radians(25); ca,sa=math.cos(A),math.sin(A); s=10; kk=.5; zs=9.5; cx=445; cy=385; C0=(0,-2)
def rot(p,k):
    x,y=p[0]-C0[0],p[1]-C0[1]
    for _ in range(k%4): x,y=-y,x
    return (x+C0[0],y+C0[1])
def P(x,y,z=0): return (round(cx+s*(x*ca-y*sa)), round(cy-s*kk*(x*sa+y*ca)-z*zs))
def sh(c,f): r,gg,b=[int(c[i:i+2],16) for i in (1,3,5)]; return '#%02X%02X%02X'%(int(r*f),int(gg*f),int(b*f))
def area(p): return sum(p[i][0]*p[(i+1)%len(p)][1]-p[(i+1)%len(p)][0]*p[i][1] for i in range(len(p)))/2
S=lambda q:' '.join('%d,%d'%t for t in q)
def flat(poly,k,z,fill,extra=''):
    return f'<polygon points="{S([P(*rot(p,k),z) for p in poly])}" fill="{fill}" {extra}></polygon>'
def prism(poly,k,z0,h,col):
    p=[rot(q,k) for q in poly]
    if area(p)<0: p=p[::-1]
    out=''
    for i in range(len(p)):
        a,b=p[i],p[(i+1)%len(p)]; dx,dy=b[0]-a[0],b[1]-a[1]; n=(dy,-dx); ln=math.hypot(*n) or 1
        if n[0]*sa+n[1]*ca<-1e-6:
            f=min(.8,max(.5,.55+.2*(-n[1]/ln)))
            out+=f'<polygon points="{S([P(*a,z0),P(*b,z0),P(*b,z0+h),P(*a,z0+h)])}" fill="{sh(col,f)}"></polygon>'
    return out+f'<polygon points="{S([P(*q,z0+h) for q in p])}" fill="{col}"></polygon>'
def order(items,k):
    bb=[]
    for it in items:
        p=[rot(q,k) for q in it[0]]; xs=[q[0] for q in p]; ys=[q[1] for q in p]; bb.append((min(xs),min(ys),max(xs),max(ys)))
    n=len(items); e=.05
    beh=lambda a,b:(bb[a][0]>=bb[b][2]-e or bb[a][1]>=bb[b][3]-e)
    left=set(range(n)); out=[]
    while left:
        pick=[a for a in left if not any(b!=a and beh(b,a) and not beh(a,b) for b in left)]
        a=max(pick or left,key=lambda i:(bb[i][0]+bb[i][2])*sa+(bb[i][1]+bb[i][3])*ca)
        out.append(items[a]); left.remove(a)
    return out
COL={'T2':'#4ADE80','T3':'#D1FAE5','T4':'#FBBF24'}
mods=[(p,pr['type_logement']) for p,pr in K['module']]; noy=[p for p,_ in K['noyau']]; cou=[p for p,_ in K['coursive']]; emp=[p for p,_ in K['batiment_emprise']]
print('modules',[t for _,t in mods],'noyaux',len(noy),'coursives',len(cou),'emprises',len(emp))
def floor(L,k):
    z=L*2.8; o=''.join(prism(p,k,z,.25,'#2D3833') for p,_ in order([(p,0) for p in emp],k))
    items=[(p,COL[t],2.3) for p,t in mods if not(L==3 and t=='T4')]+[(p,'#55615B',2.3) for p in noy]+[(p,'#3F4A44',.12) for p in cou]
    return o+''.join(prism(p,k,z+.25,h,c) for p,c,h in order(items,k))
def pts_of(sv):
    import re
    return [tuple(map(int,q.split(','))) for m in re.findall(r'points="([^"]+)"',sv) for q in m.split()]
# voisins et voies FICTIFS (exemple)
NB=[(-38,24,-22,34,6),(-16,23,-2,35,9),(4,24,14,33,3),(-66,24,-52,36,3),(34,26,48,38,6),(46,2,58,14,6),(52,-16,64,-4,3),(-66,-4,-54,8,6),(-66,-22,-52,-10,3),(-40,-40,-24,-28,6),(-16,-42,-2,-30,3),(6,-41,20,-29,6),(26,-42,38,-31,3),(60,-40,72,-28,6)]
R=lambda x0,y0,x1,y1:[(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
dg=lambda y:18-0.55*(y-14.3)
ROADS=[R(-80,15.5,78,21),R(-80,-26,78,-21.5),R(-50,-48,-44.5,48),[(dg(15.5)+.8,15.5),(dg(15.5)+7.3,15.5),(dg(-48)+7.3,-48),(dg(-48)+.8,-48)]]
def scene(k):
    G={}
    G['par']=S([P(*rot(p,k)) for p in PAR]); G['zone']=S([P(*rot(p,k)) for p in ZONE])
    G['ppr']=S([P(*rot(p,k)) for p in PPR])
    gr=''.join(flat(p,k,0,'#2A332E') for p,_ in K['allee']+K['acces'])+''.join(flat(p,k,0,'#3A4640') for p,_ in K['place'])
    G['ter']=gr
    ss=''.join(prism(p,k,-3.4,.2,'#1C2420') for p,_ in K['sous_sol_emprise'])
    ss+=''.join(flat(p,k,-3.2,'#262E2A') for p,_ in K['allee_ss'])+''.join(flat(p,k,-3.2,'#3A4640') for p,_ in K['place_ss'])+''.join(flat(p,k,-3.2,'#566259') for p,_ in K['rampe'])
    G['ss']=ss
    for L in range(4): G['f%d'%L]=floor(L,k)
    G['roads']=''.join(flat(p,k,0,'#1B211E','style="stroke: none"') for p in ROADS)
    dep=lambda b:(sum(rot((b[0],b[1]),k))+sum(rot((b[2],b[3]),k)))  # proxy
    def D(b):
        c=rot(((b[0]+b[2])/2,(b[1]+b[3])/2),k); return c[0]*sa+c[1]*ca
    pc=rot(C0,k); d0=pc[0]*sa+pc[1]*ca
    nb=sorted(NB,key=D,reverse=True)
    G['nbB']=''.join(prism(R(*b[:4]),k,0,b[4],'#3A443F') for b in nb if D(b)>d0)
    G['nbF']=''.join(prism(R(*b[:4]),k,0,b[4],'#3A443F') for b in nb if D(b)<=d0)
    G['nbL']=''.join('<text x="%d" y="%d" text-anchor="middle">%d m</text>'%(lambda q:(q[0],q[1]+6,b[4]))(P(*rot(((b[0]+b[2])/2,(b[1]+b[3])/2),k),b[4])) for b in NB)
    labs={}
    for key in ['f0','f1','f2','f3']:
        x,y=min(pts_of(G[key])); labs[key]=(x-14,y+4)
    x,y=max(pts_of(G['ss'])); labs['ss']=(x+14,y+4)
    G['lab']=labs
    zt=10.95
    G['hand']=[P(*rot(q,k),zt) for q in [(-1,-5.6),(-16.6,-5.6),(9,8.6)]]
    G['top']=P(*rot((0,-5.6),k),12.2)
    G['all']=pts_of(G['ss'])+pts_of(G['f3'])+[tuple(map(int,q.split(','))) for q in G['par'].split()]
    return G
SC=[scene(k) for k in range(4)]
allp=[p for G in SC for p in G['all']]
print('bbox',min(p[0] for p in allp),max(p[0] for p in allp),min(p[1] for p in allp),max(p[1] for p in allp))
print('sizes',[sum(len(v) for v in G.values() if isinstance(v,str)) for G in SC])
# vue aérienne
s2=8; ax,ay=640,385
T=lambda x,y:(round(ax+s2*x),round(ay-s2*y)); S2=lambda Lq:' '.join('%d,%d'%T(x,y) for x,y in Lq)
random.seed(7); roofs=['#8C8378','#A39A8E','#77808A','#9A8F7E','#6F7A74']
AE={}
AE['roads']=''.join(f'<polygon points="{S2(p)}" fill="#5F635F"></polygon>' for p in ROADS)
AE['nb']=''.join(f'<polygon points="{S2(R(*b[:4]))}" fill="{roofs[i%5]}" style="stroke: #1A1F1C; stroke-width: 1"></polygon>' for i,b in enumerate(NB))
tr_=''
for _ in range(120):
    x=random.uniform(-78,76); y=random.uniform(-47,47)
    if any(b[0]-2<x<b[2]+2 and b[1]-2<y<b[3]+2 for b in NB) or (-43<x<dg(y)+9 and -18<y<16) or 14.5<y<22 or -27<y<-20.5 or -51<x<-43.5 or dg(y)-1<x<dg(y)+9: continue
    X_,Y_=T(x,y); tr_+=f'<circle cx="{X_}" cy="{Y_}" r="{random.choice([9,12,15])}" fill="{random.choice(["#24402B","#2C4A30","#1F3826"])}"></circle>'
AE['trees']=tr_; AE['par']=S2(PAR); AE['zone']=S2(ZONE); AE['ppr']=S2(PPR)
AE['emp']=''.join(f'<polygon points="{S2(p)}" fill="#4ADE80" fill-opacity="0.82" style="stroke: #07130C; stroke-width: 1.5"></polygon>' for p in emp)
AE['ss']=''.join(f'<polygon points="{S2(p)}" fill="none" style="stroke: #FFFFFF; stroke-width: 1.2; stroke-dasharray: 6 4; stroke-opacity: 0.8"></polygon>' for p,_ in K['sous_sol_emprise'])
AE['places']=''.join(f'<polygon points="{S2(p)}" fill="#C9D1CC" fill-opacity="0.55" style="stroke: #0B0F0D; stroke-width: .8"></polygon>' for p,_ in K['place'])
# cotes : arêtes fusionnées quand elles sont presque alignées
pp=PAR; n=len(pp); segs=[]; i0=0
def ang(a,b): return math.atan2(b[1]-a[1],b[0]-a[0])
start=0
for i in range(1,n+1):
    a1=ang(pp[(i-1)%n],pp[i%n]); a2=ang(pp[i%n],pp[(i+1)%n]); dd=abs((a2-a1+math.pi)%(2*math.pi)-math.pi)
    if dd>math.radians(18): segs.append((start,i)); start=i
cot=''; lens=[]
for a,b in segs:
    ln=sum(math.dist(pp[j%n],pp[(j+1)%n]) for j in range(a,b)); pa,pb=pp[a%n],pp[b%n]
    if ln<8: continue
    mx,my=(pa[0]+pb[0])/2,(pa[1]+pb[1])/2; cxp=sum(p[0] for p in pp)/n; cyp=sum(p[1] for p in pp)/n
    vx,vy=mx-cxp,my-cyp; vl=math.hypot(vx,vy) or 1; X_,Y_=T(mx+vx/vl*3.2,my+vy/vl*3.2)
    cot+=f'<text x="{X_}" y="{Y_+5}" text-anchor="middle">{("%.1f"%ln).replace(".",",")} m</text>'; lens.append(round(ln,1))
AE['cot']=cot; print('cotes',lens,'perimetre',round(sum(math.dist(pp[j],pp[(j+1)%n]) for j in range(n)),1))
AE['voie']=[S2(v) for v in VOIE]
AE['hz']=T(-29,-2)
AE['zc']=T(8,3)
AE['e1']=T(-0.2,-5.6); AE['z1']=T(22,5)
b64=lambda t:'data:image/svg+xml;base64,'+base64.b64encode(t.encode()).decode()
IMG={'plan':b64(V['planche_svg']),'coupe':b64(V['coupe_svg'])}
print('xmlns plan','xmlns' in V['planche_svg'][:300],'viewBox',V['planche_svg'][:120])
json.dump({'SC':SC,'AE':AE,'IMG':IMG},open('scene.json','w'))
