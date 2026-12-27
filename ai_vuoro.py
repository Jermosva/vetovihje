import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Onko tekoälyn uutishaun (ai_arviot.yml) vuoro. GitHubin oma ajastus myöhästyy tunteja, joten haku käynnistyy NHL-päivityksen
# perässä (cron-job.org käynnistää sen joka tunti). Tämä päästää läpi vain kaksi ajoa päivässä: yhden kummassakin ikkunassa.
# Pelkkä vakiokirjasto: tarkistus ajetaan ennen asennuksia.

# (alku, loppu) Suomen aikaa. Päivä: Liigan kokoonpanot on julkaistu. Ilta: ennen NHL-yötä.
IKKUNAT = (("14.10", "18.00"), ("21.10", "23.59"))


def onko_vuoro(nyt, edellinen):
    # nyt ja edellinen = Suomen aika ilman aikavyöhykettä. edellinen None = hakua ei ole tehty
    for alku, loppu in IKKUNAT:
        alkaa, paattyy = (nyt.replace(hour=int(t[:2]), minute=int(t[3:]), second=0, microsecond=0) for t in (alku, loppu))
        if alkaa <= nyt <= paattyy + timedelta(minutes=1):
            return edellinen is None or edellinen < alkaa
    return False


def main():
    try:
        paivitetty = json.loads(Path("ai_arviot.json").read_text(encoding="utf-8"))["paivitetty"]
        edellinen = datetime.fromisoformat(paivitetty).astimezone().replace(tzinfo=None)       # TZ=Europe/Helsinki (ai_arviot.yml)
    except (OSError, ValueError, KeyError):
        edellinen = None
    kasin = os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    vuoro = kasin or onko_vuoro(datetime.now(timezone.utc).astimezone().replace(tzinfo=None), edellinen)
    print("vuoro=" + ("on" if vuoro else ""))


if __name__ == "__main__":
    main()
