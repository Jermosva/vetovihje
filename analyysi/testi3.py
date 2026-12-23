import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
exec(open(os.path.join(KANSIO,'testi1.py')).read().split("base=score")[0])
import ast
V=json.load(open(os.path.join(KANSIO,'..','pelaajavarjo.json')))
evk={(e['x']['s'],e['x']['id'],e['x']['pid']):e for e in ev}
def new(e,Kg=3,Ka=4,xgw=0.5,wl=0.5):
    S=e['S']; m_=mu[e['x']['pos']]
    gsrc=(1-xgw)*S['g']+xgw*S['xg']*(m_['g60']/m_['xg60'])
    g60=(gsrc+Kg*m_['g60'])/(S['h']+Kg); a60=(S['a']+Ka*m_['a60'])/(S['h']+Ka)
    T=e['toi_rec']
    if e['toi_line']: T=wl*e['toi_line']+(1-wl)*T
    return g60*T/3600, a60*T/3600
def old(e,k=10):
    S=e['S']; m_=mu[e['x']['pos']]
    return (S['g']+k*m_['g'])/(S['w']+k),(S['a']+k*m_['a'])/(S['w']+k)
def lam(p): p=min(max(p,1e-6),0.999); return -math.log(1-p)
rows=[]
for key,g in V.items():
    s,i=key.split('_'); s=int(s); i=int(i)
    od=g.get('kertoimet') or {}
    if isinstance(od,str): od=ast.literal_eval(od)
    for pid,pg,pa,pp,pp2,*_ in g['ennusteet']:
        e=evk.get((s,i,pid))
        if not e: continue
        x=e['x']; ng,na=new(e); og,oa=old(e)
        lg,la=lam(pg),lam(pa)
        cg,ca=lg*ng/og, la*na/oa
        rows.append(dict(y=(x['goals']>0,x['assists']>0,(x['goals']+x['assists'])>0),
            prod=(pg,pa,pp), combo=(1-math.exp(-cg),1-math.exp(-ca),1-math.exp(-(cg+ca)) if True else 0),
            prodp_ratio=pp, od=od.get(str(pid),{})))
print('pelaaja-pelejä',len(rows))
for nm in ['prod','combo']:
    t=[0,0,0]
    for r in rows:
        for j in range(3): t[j]+=ll(r[nm][j],r['y'][j])
    print(nm, ' '.join(f'{v/len(rows):.5f}' for v in t))
# combo pisteet: käytä tuotannon pisteiden suhdetta (korrelaatio) - skaalaa tuotannon pistetodennäköisyys
t=0
for r in rows:
    pg,pa,pp=r['prod']; lp=lam(pp); lsum=lam(pg)+lam(pa); cg,ca=lam(r['combo'][0]),lam(r['combo'][1])
    q=1-math.exp(-lp*(cg+ca)/lsum); r['combo']=(r['combo'][0],r['combo'][1],q); t+=ll(q,r['y'][2])
print('combo piste (korrelaatiokorjattu)', round(t/len(rows),5))
# Kambin reilu todennäköisyys vertailuun pisteissä ja syötöissä
for typ,j in [('pisteet_1',2),('syotot_1',1),('maalit_1',0)]:
    rr=[r for r in rows if typ in r['od'] and r['od'][typ][1]]
    if not rr: print(typ,'ei reiluja'); continue
    k=sum(ll(r['od'][typ][1],r['y'][j]) for r in rr)/len(rr)
    pr=sum(ll(r['prod'][j],r['y'][j]) for r in rr)/len(rr); co=sum(ll(r['combo'][j],r['y'][j]) for r in rr)/len(rr)
    print(f'{typ}: n={len(rr)} Kambi {k:.5f} tuotanto {pr:.5f} uusi {co:.5f}')
# Vedot: value>=X, kerroin Kambi
for typ,j in [('maalit_1',0),('syotot_1',1),('pisteet_1',2)]:
    for nm in ['prod','combo']:
        for th in [0.05,0.10]:
            n=w=0
            for r in rows:
                o=r['od'].get(typ)
                if not o: continue
                if r[nm][j]*o[0]-1>=th:
                    n+=1; w+= (o[0]-1) if r['y'][j] else -1
            print(f'{typ:9} {nm:5} value≥{int(th*100)}%: vetoja {n:4} tulos {w:+7.1f} yks ROI {100*w/max(n,1):+6.1f}%')

print('\n== Sekoitus markkina + malli (logit), 2-osainen ristiinvalidointi peleittäin')
def lg(p): p=min(max(p,1e-4),1-1e-4); return math.log(p/(1-p))
def sg(z): return 1/(1+math.exp(-z))
for typ,j in [('pisteet_1',2),('syotot_1',1)]:
    rr=[r for r in rows if typ in r['od'] and r['od'][typ][1]]
    for nm in ['prod','combo']:
        out=[]
        for w in [0,0.1,0.2,0.3,0.5]:
            t=sum(ll(sg((1-w)*lg(r['od'][typ][1])+w*lg(r[nm][j])),r['y'][j]) for r in rr)/len(rr)
            out.append(f'w={w}:{t:.5f}')
        print(typ,nm,' '.join(out))
