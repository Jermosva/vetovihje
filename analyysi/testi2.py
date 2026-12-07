import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
exec(open(os.path.join(KANSIO,'testi1.py')).read().split("base=score")[0])
import itertools
def m(Kg,Ka,nrec=5,xgw=0.5,wl=0.5,H2=None):
    def f(e):
        S=e['S']; p=e['x']['pos']; m_=mu[p]
        gsrc=(1-xgw)*S['g']+xgw*S['xg']*(m_['g60']/m_['xg60'])
        g60=(gsrc+Kg*m_['g60'])/(S['h']+Kg); a60=(S['a']+Ka*m_['a60'])/(S['h']+Ka)
        T=e['toi_rec'] if nrec==5 else e[f'toi_{nrec}']
        if e['toi_line']: T=wl*e['toi_line']+(1-wl)*T
        return (g60*T/3600, a60*T/3600)
    return f
# lisää muut ikkunat
hist2={}
for e in ev: pass
res=[]
for Kg in [4,8,12]:
    for Ka in [4,8,12]:
        t=score(m(Kg,Ka),f'Kg={Kg}h Ka={Ka}h xg50 ketju50')
