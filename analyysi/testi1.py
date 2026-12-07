import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
import json, math, sys
from collections import defaultdict
from datetime import datetime
R=json.load(open(os.path.join(KANSIO,'rivit.json')))
def pos(x):
    rc=(x['rc'] or ''); r=(x['role'] or '')
    return 'D' if ('DEFENSE' in r or rc.endswith('P')) else 'F'
for x in R:
    x['t']=datetime.fromisoformat(x['start'].replace('Z','+00:00')); x['pos']=pos(x)
R.sort(key=lambda x:x['t'])
# keskiarvot
mu={}
for p in 'FD':
    rr=[x for x in R if x['pos']==p]; th=sum(x['timeofice'] for x in rr)/3600
    mu[p]=dict(g=sum(x['goals'] for x in rr)/len(rr), a=sum(x['assists'] for x in rr)/len(rr),
               g60=sum(x['goals'] for x in rr)/th, a60=sum(x['assists'] for x in rr)/th,
               xg60=sum(x['expectedGoalsPlayer'] for x in rr)/th, toi=sum(x['timeofice'] for x in rr)/len(rr))
print({p:{k:round(v,3) for k,v in d.items()} for p,d in mu.items()})
hist=defaultdict(list)
H=480; ALKU=datetime.fromisoformat('2025-09-01T00:00:00+00:00')
ev=[]
for x in R:
    h=hist[x['pid']]
    if x['t']>=ALKU and len(h)>=1:
        S=defaultdict(float)
        for y in h:
            w=0.5**((x['t']-y['t']).days/H)
            S['w']+=w; S['g']+=w*y['goals']; S['a']+=w*y['assists']; S['h']+=w*y['timeofice']/3600; S['xg']+=w*y['expectedGoalsPlayer']
        rec=h[-5:]; toi_rec=sum(y['timeofice'] for y in rec)/len(rec)
        same=[y['timeofice'] for y in h[-20:] if y['line']==x['line']]
        ev.append(dict(x=x,S=dict(S),n=len(h),toi_rec=toi_rec,toi_line=(sum(same)/len(same) if same else None)))
    h.append(x)
print('arvioitavia',len(ev))
def ll(p,y):
    p=min(max(p,1e-6),1-1e-6); return -(y*math.log(p)+(1-y)*math.log(1-p))
def score(fn, name):
    tot=defaultdict(float)
    for e in ev:
        lg,la=fn(e); x=e['x']
        for k,lam,y in [('g',lg,x['goals']>0),('a',la,x['assists']>0),('p',lg+la,(x['goals']+x['assists'])>0)]:
            tot[k]+=ll(1-math.exp(-lam),y)
    n=len(ev); print(f"{name:45} maali {tot['g']/n:.5f}  syöttö {tot['a']/n:.5f}  piste {tot['p']/n:.5f}")
    return tot
def m0(k):
    def f(e):
        S=e['S']; m=mu[e['x']['pos']]
        return ((S['g']+k*m['g'])/(S['w']+k), (S['a']+k*m['a'])/(S['w']+k))
    return f
def m1(K, toi='rec', xgw=0.0, wl=0.5):
    def f(e):
        S=e['S']; p=e['x']['pos']; m=mu[p]
        gsrc=(1-xgw)*S['g']+xgw*S['xg']*(m['g60']/m['xg60'])
        g60=(gsrc+K*m['g60'])/(S['h']+K); a60=(S['a']+K*m['a60'])/(S['h']+K)
        if toi=='rec': T=e['toi_rec']
        elif toi=='line': T=e['toi_line'] if e['toi_line'] else e['toi_rec']; T=wl*T+(1-wl)*e['toi_rec']
        elif toi=='avg': T=S['h']*3600/S['w']
        return (g60*T/3600, a60*T/3600)
    return f
base=score(lambda e:(mu[e['x']['pos']]['g'],mu[e['x']['pos']]['a']),'perustaso (pelipaikan keskiarvo)')
for k in [5,10,20]: score(m0(k),f'M0 per peli, kutistus {k} peliä')
for K in [1,2,4]: score(m1(K,'avg'),f'M1 per 60 × pitkän ajan peliaika, K={K}h')
for K in [1,2,4]: score(m1(K,'rec'),f'M1 per 60 × 5 viime pelin peliaika, K={K}h')
for K in [2]:
    score(m1(K,'line',wl=0.5),f'M1 + illan ketjun peliaika 50%, K={K}h')
    score(m1(K,'line',wl=1.0),f'M1 + illan ketjun peliaika 100%, K={K}h')
    for xw in [0.3,0.5,0.7]: score(m1(K,'line',xgw=xw,wl=0.5),f'M2 maalit {int(xw*100)}% xG, K={K}h')
