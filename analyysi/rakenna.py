import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(KANSIO, 'data')
import json, glob, os, sys
from collections import defaultdict
D=os.path.join(DATA,'stats')
rivit=[]; pelit=[]; mv=[]
for s in [2024,2025,2026,2027]:
    for g in json.load(open(os.path.join(DATA,f'schedule_{s}.json'))):
        if not g['ended']: continue
        fs=f"{D}/{s}_{g['id']}.json"; fp=f"{D}/{s}_{g['id']}_peli.json"
        try: st=json.load(open(fs)); pe=json.load(open(fp))
        except Exception: continue
        gm=pe['game']; rink=gm.get('iceRink') or {}
        info={'s':s,'id':g['id'],'start':g['start'],'koti':g['homeTeamName'],'vieras':g['awayTeamName'],
              'kg':g['homeTeamGoals'],'vg':g['awayTeamGoals'],'kxg':g.get('expectedHomeTeamGoals'),'vxg':g.get('expectedAwayTeamGoals'),
              'fin':g['finishedType'],'lat':rink.get('latitude'),'lon':rink.get('longitude'),'halli':rink.get('name')}
        # kokoonpano
        line={}
        for puoli,key in [('K','homeTeamPlayers'),('V','awayTeamPlayers')]:
            for p in pe.get(key,[]):
                line[p['id']]=(p.get('line'),p.get('role'),p.get('roleCode'))
        # tyhjä maali -poistot
        for puoli,key in [('K','homeTeam'),('V','awayTeam')]:
            ev=gm[key].get('goalKeeperEvents') or []
            info['pois_'+puoli]=[e.get('beginTime') for e in ev if e.get('emptyNet')]
        pelit.append(info)
        for puoli,key in [('K','homeTeam'),('V','awayTeam')]:
            agg=defaultdict(lambda: defaultdict(float)); gagg=defaultdict(lambda: defaultdict(float))
            for per in st.get(key,[]):
                for p in per.get('periodPlayerStats',[]):
                    a=agg[p['playerId']]; q=p['period']
                    for k in ['timeofice','goals','assists','shots','blockedShots','powerplayGoals','powerplayAssists','corsiFor','corsiAgainst','fsZoneStartsOz','fsZoneStartsDz','faceoffsTotal']:
                        a[k]+=q.get(k) or 0
                    for k in ['expectedGoalsPlayer','expectedGoalsTeam','expectedGoalsAgainst','totalPasses','successfulPasses','playerPassesUnderPressure']:
                        a[k]+=p.get(k) or 0
                for p in per.get('goaliePeriodStats',[]):
                    a=gagg[p['playerId']]; q=p['period']
                    for k in ['timeofice','saves','goalsAllowed','shotsOnGoal']: a[k]+=q.get(k) or 0
                    a['xgaSOG']+=p.get('expectedGoalsAgainstShotOnGoal') or 0
            for pid,a in agg.items():
                if a['timeofice']<=0: continue
                l,r,rc=line.get(pid,(None,None,None))
                rivit.append(dict(s=s,id=g['id'],start=g['start'],puoli=puoli,pid=pid,line=l,role=r,rc=rc,**a))
            for pid,a in gagg.items():
                if a['timeofice']<=0: continue
                mv.append(dict(s=s,id=g['id'],start=g['start'],puoli=puoli,pid=pid,**a))
json.dump(pelit,open(os.path.join(KANSIO,'pelit.json'),'w'))
json.dump(rivit,open(os.path.join(KANSIO,'rivit.json'),'w'))
json.dump(mv,open(os.path.join(KANSIO,'mv.json'),'w'))
print(len(pelit),len(rivit),len(mv))
