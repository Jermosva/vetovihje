import os
KANSIO = os.path.dirname(os.path.abspath(__file__))
# Maalivahdin tasomittari: vanha (joukkueen kaikkien laukausten xG vastaan) vs uusi (maalia kohti
# menneiden laukausten xG, expectedGoalsAgainstShotOnGoal). Reilu vertailu: molemmissa sama
# perusodotus (joukkueen xG vastaan tässä pelissä × liigan maalit/xG-suhde), vain tasomittari vaihtuu.
# Taso lasketaan vain aiemmista peleistä (walk-forward), arvioidaan 1.9.2025 alkaen.
import json, math, collections
from datetime import datetime
M = json.load(open(os.path.join(KANSIO, 'mv.json')))
P = {(g['s'], g['id']): g for g in json.load(open(os.path.join(KANSIO, 'pelit.json')))}
for x in M: x['t'] = datetime.fromisoformat(x['start'].replace('Z', '+00:00'))
# aloittaja = joukkueen eniten peliaikaa saanut maalivahti
paras = {}
for x in M:
    k = (x['s'], x['id'], x['puoli'])
    if k not in paras or x['timeofice'] > paras[k]['timeofice']: paras[k] = x
G = sorted(paras.values(), key=lambda x: x['t'])
for x in G:
    g = P[(x['s'], x['id'])]
    x['xga_team'] = (g['vxg'] if x['puoli'] == 'K' else g['kxg']) or 0
    x['ga_team'] = g['vg'] if x['puoli'] == 'K' else g['kg']   # joukkueen päästämät (sis. tyhjä maali)
ALKU = datetime.fromisoformat('2025-09-01T00:00:00+00:00')
H = 480
def taso(h, t, kentta, K, skaala):
    # skaala = liigan maalit / mittarin xG aiemmista peleistä, jotta mittari on maalien mittakaavassa
    e = o = 0.0
    for y in h:
        w = 0.5 ** ((t - y['t']).days / H)
        odotus = skaala * y[kentta]
        e += w * (odotus - y['goalsAllowed']); o += w * odotus
    return e / (o + K)          # >0 = torjuu odotettua paremmin
def nll(lam, y): return -(y * math.log(lam) - lam - math.lgamma(y + 1))
hist = collections.defaultdict(list)
aiemmat = []                     # (päästetyt, joukkueen xG vastaan, xG maalia kohti) aiemmista peleistä
tulos = collections.defaultdict(float); n = 0
for x in G:
    h = hist[x['pid']]
    if x['t'] >= ALKU and len(h) >= 3 and x['xga_team'] > 0 and aiemmat:
        ga = sum(a[0] for a in aiemmat)
        suhde = ga / sum(a[1] for a in aiemmat)
        skaalat = {'xga_team': suhde, 'xgaSOG': ga / sum(a[2] for a in aiemmat)}
        perus = x['xga_team'] * suhde
        y = x['goalsAllowed']; n += 1
        tulos[('ei korjausta', 0, 0)] += nll(max(perus, 0.05), y)
        for nimi, kentta in [('vanha: joukkueen xG vastaan', 'xga_team'), ('uusi: xG maalia kohti', 'xgaSOG')]:
            for K in [3, 6, 15]:
                for paino in [0.5, 1.0]:
                    lam = max(perus * (1 - paino * taso(h, x['t'], kentta, K, skaalat[kentta])), 0.05)
                    tulos[(nimi, K, paino)] += nll(lam, y)
    h.append(x)
    if x['xga_team'] > 0 and x['xgaSOG'] > 0: aiemmat.append((x['goalsAllowed'], x['xga_team'], x['xgaSOG']))
print('arvioitavia aloittajan pelejä', n, '(pienempi = parempi, Poisson log loss)')
for k, v in sorted(tulos.items(), key=lambda z: z[1]):
    print(f'{k[0]:30} K={k[1]:3} paino={k[2]}  {v / n:.5f}')
