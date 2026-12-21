"""Offline V7 sensitivity analysis. No production writes."""
import json
import math
from statistics import mean
from ai_team.audit import ROOT


def samples(kind="pisteet_1"):
    index = ("maalit_1","syotot_1","pisteet_1","pisteet_2").index(kind)
    games = json.loads((ROOT/"pelaajavarjo.json").read_text(encoding="utf-8-sig"))
    rows = []
    for g in games.values():
        if g.get("versio") != 7 or not g.get("tulokset"):
            continue
        scores = {str(i):(m,a) for i,m,a in g["tulokset"]}
        for pid,*probs in g["ennusteet"]:
            key = str(pid)
            market = (g.get("kertoimet") or {}).get(key,{}).get(kind,[None,None])[1]
            if key not in scores or market is None or probs[index] is None:
                continue
            m,a = scores[key]
            rows.append((g["pvm"],probs[index],market,(m>=1,a>=1,m+a>=1,m+a>=2)[index]))
    return rows


def split(rows):
    dates = sorted({row[0] for row in rows})
    if len(dates)<4:
        raise ValueError("Tarvitaan vähintään neljä eri pelipäivää.")
    start = dates[int(.75*len(dates))]
    return [r for r in rows if r[0]<start],[r for r in rows if r[0]>=start]


def loss(rows,w):
    def logit(x):
        if not 0<=x<=1:
            raise ValueError("Virheellinen todennäköisyys")
        x=min(1-1e-6,max(1e-6,x))
        return math.log(x/(1-x))
    def score(p,q,y):
        z=(1-w)*logit(p)+w*logit(q)
        return math.log1p(math.exp(-z if y else z))
    return mean(score(p,q,y) for _,p,q,y in rows)


def optimize(kind):
    import optuna
    train,test=split(samples(kind))
    sampler=optuna.samplers.GridSampler({"w":list(range(21))},seed=42)
    study=optuna.create_study(direction="minimize",sampler=sampler)
    study.optimize(lambda t:loss(train,t.suggest_int("w",0,20)/20),n_trials=21)
    chosen=study.best_params["w"]/20
    return (len(train),len(test),min(x[0] for x in test),
            [{"Arvio":label,"Markkinapaino":w,"Testin log loss":loss(test,w)}
             for label,w in [("Optuna",chosen),("Nykyinen",.9),("Oma",0.),("Kambi",1.)]])
