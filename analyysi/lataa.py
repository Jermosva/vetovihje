import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
import json, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
OUT=os.path.join(DATA,'stats'); os.makedirs(OUT, exist_ok=True)
def get(u):
    with urllib.request.urlopen(u, timeout=40) as r: return r.read()
def hae(t):
    s,i=t
    for url,suf in [(f"https://liiga.fi/api/v2/games/stats/{s}/{i}",''),(f"https://liiga.fi/api/v2/games/{s}/{i}",'_peli')]:
        f=f"{OUT}/{s}_{i}{suf}.json"
        if os.path.exists(f): continue
        try: open(f,'wb').write(get(url))
        except Exception as e: print('virhe',s,i,e,flush=True)
tehtavat=[]
for s in [2024,2025,2026,2027]:
    sch=json.loads(get(f'https://liiga.fi/api/v2/schedule?tournament=runkosarja&season={s}'))
    json.dump(sch, open(os.path.join(DATA,f'schedule_{s}.json'),'w'))
    tehtavat+=[(s,g['id']) for g in sch if g['ended']]
print('pelejä',len(tehtavat),flush=True)
with ThreadPoolExecutor(6) as ex: list(ex.map(hae,tehtavat))
print('VALMIS',flush=True)
