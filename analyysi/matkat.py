import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
import json, math, collections
from datetime import datetime, timedelta
P=json.load(open(os.path.join(KANSIO,'pelit.json')))
for g in P: g['t']=datetime.fromisoformat(g['start'].replace('Z','+00:00'))
P.sort(key=lambda g:g['t'])
koti=collections.defaultdict(collections.Counter)
for g in P:
    if g['lat']: koti[g['koti']][(round(g['lat'],3),round(g['lon'],3))]+=1
kp={t:c.most_common(1)[0][0] for t,c in koti.items()}
def km(a,b):
    R=6371; la1,lo1,la2,lo2=map(math.radians,[a[0],a[1],b[0],b[1]])
    h=math.sin((la2-la1)/2)**2+math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 2*R*math.asin(math.sqrt(h))
# edellinen peli joukkueittain
prev={}
for g in P:
    for side,team in [('K',g['koti']),('V',g['vieras'])]:
        pr=prev.get(team)
        g['prev_'+side]=pr
        prev[team]=(g['t'].date(), 'K' if side=='K' else 'V', g['koti'])
    g['etaisyys']=km(kp[g['vieras']],kp[g['koti']]) if g['vieras'] in kp and g['koti'] in kp else None
# vahvuudet: kausittain joukkueen xG puolesta/vastaan kotona/vieraissa, jätä peli itse pois (leave-one-out)
S=collections.defaultdict(lambda:[0,0,0])  # s,team -> xgf, xga, n
for g in P:
    if g['kxg'] is None: continue
    for team,f,a in [(g['koti'],g['kxg'],g['vxg']),(g['vieras'],g['vxg'],g['kxg'])]:
        x=S[(g['s'],team)]; x[0]+=f; x[1]+=a; x[2]+=1
L=collections.defaultdict(lambda:[0,0,0])
for g in P:
    if g['kxg'] is None: continue
    x=L[g['s']]; x[0]+=g['kxg']; x[1]+=g['vxg']; x[2]+=1
rows=[]
for g in P:
    if g['kxg'] is None or g['etaisyys'] is None: continue
    s=g['s']; lk=L[s]; hk=lk[0]/lk[2]; hv=lk[1]/lk[2]; avg=(hk+hv)/2
    def st(team,f,a):
        x=S[(s,team)]; n=x[2]-1
        return ((x[0]-f)/n/avg,(x[1]-a)/n/avg)
    ka,kd=st(g['koti'],g['kxg'],g['vxg']); va,vd=st(g['vieras'],g['vxg'],g['kxg'])
    exp_v=hv*va*kd; exp_k=hk*ka*vd
    pv=g['prev_V']; pk=g['prev_K']
    b2b_v= pv is not None and (g['t'].date()-pv[0]).days==1
    b2b_k= pk is not None and (g['t'].date()-pk[0]).days==1
    roadtrip= pv is not None and pv[1]=='V' and (g['t'].date()-pv[0]).days<=3
    # edellisen vieraspelin paikasta matka
    yon= b2b_v and g['etaisyys']>250
    rows.append(dict(d=g['etaisyys'],rv=g['vxg']/exp_v,rk=g['kxg']/exp_k,gv=g['vg'],gk=g['kg'],ev=exp_v,ek=exp_k,b2bv=b2b_v,b2bk=b2b_k,road=roadtrip,yon=yon))
def rep(name,sel):
    r=[x for x in rows if sel(x)]
    if not r: return
    xv=sum(x['rv']*x['ev'] for x in r)/sum(x['ev'] for x in r); xk=sum(x['rk']*x['ek'] for x in r)/sum(x['ek'] for x in r)
    gv=sum(x['gv'] for x in r)/sum(x['ev'] for x in r); gk=sum(x['gk'] for x in r)/sum(x['ek'] for x in r)
    se=1/math.sqrt(sum(x['ev'] for x in r))
    print(f"{name:42} n={len(r):5} vieras xG/odot {xv:.3f} koti xG/odot {xk:.3f} | vieras maalit/odot {gv:.3f} koti {gk:.3f}  (±{se:.3f})")
rep('kaikki',lambda x:True)
for a,b in [(0,100),(100,200),(200,300),(300,450),(450,900)]: rep(f'matka {a}-{b} km',lambda x,a=a,b=b:a<=x['d']<b)
rep('vieras pelasi eilen',lambda x:x['b2bv'])
rep('vieras pelasi eilen, matka >250 km (yöpyminen?)',lambda x:x['yon'])
rep('vieras toinen vieraspeli putkeen ≤3 pv',lambda x:x['road'])
rep('koti pelasi eilen',lambda x:x['b2bk'])
json.dump({t:list(v) for t,v in kp.items()},open(os.path.join(KANSIO,'kotihallit.json'),'w'),ensure_ascii=False)
print({t:v for t,v in kp.items()})
