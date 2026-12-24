import time

import requests

# Yhteinen verkkohaku ajastetuille ajoille. Lyhyt katkos ei saa kaataa ajoa: silloin illan vedot jäisivät kirjaamatta.

AIKAKATKAISU = 30        # sekuntia: ilman rajaa jumiutunut haku pysäyttäisi myös seuraavat ajot
YRITYKSIA = 3
TAUKO = 3                # sekuntia ennen uutta yritystä, kasvaa joka kerralla


def hae_json(osoite):
    # None = haku epäonnistui. Vain ohimenevä virhe yritetään uudelleen (katkos, ruuhka tai palvelinvika).
    for yritys in range(1, YRITYKSIA + 1):
        try:
            vastaus = requests.get(osoite, timeout=AIKAKATKAISU)
            if vastaus.status_code == 200:
                return vastaus.json()
            virhe = vastaus.status_code
            if virhe != 429 and virhe < 500:
                break
        except (requests.RequestException, ValueError) as poikkeus:
            virhe = type(poikkeus).__name__
        if yritys < YRITYKSIA:
            time.sleep(TAUKO * yritys)
    print("VIRHE:", osoite, virhe)
    return None
