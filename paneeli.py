"""AI Control Center. Run with python kaynnista.py"""
import json
import os
import streamlit as st
import coordinator as c
from ai_team import develop, jobs, sandbox
from ai_team.lab import optimize

st.set_page_config(page_title="Vetovihje | AI Control Center", page_icon="🏒", layout="wide")
MARK = {"käynnissä":"🔵","valmis":"🟢","virhe":"🔴","keskeytetty":"🟠","keskeytynyt":"🟠"}
EVENT = {"vaihe":"▶️","työ":"⏳","vastaus":"💬","valmis":"🟢","virhe":"🔴","varoitus":"🟠","päätös":"📝"}


def extras():
    names = []
    if os.getenv("GEMINI_API_KEY"):
        names.append("gemini")
    if os.getenv("VETO_OLLAMA_MODEL"):
        names.append("ollama")
    return names


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


def cut(text, *heads):
    """Split a report at exact level-2 headings. AI answers may contain their own ## headings."""
    parts = []
    for head in heads:
        before, _, text = text.partition("\n## "+head+"\n")
        parts.append(before)
    return parts[1:]+[text]


def describe(name):
    folder = jobs.RUNS/name
    state = jobs.status(folder).get("tila")
    task = jobs.info(folder).get("tehtava","")
    latest = (jobs.decisions(folder) or [{}])[-1].get("tila","")
    return " · ".join(x for x in (MARK.get(state,"⚪")+" "+name, latest, task[:60]) if x)


def picker(key):
    if not extras():
        st.caption("Codex tarkastaa aina. Gemini osallistuu, kun paneeli käynnistetään komennolla "
                   "python kaynnista.py gemini.")
        return ["codex"]
    picked = st.pills("Lisätarkastajat", extras(), selection_mode="multi", key=key)
    return ["codex"]+list(picked or [])


@st.dialog("🟢 Hyväksy ja toteuta")
def approve(folder):
    st.markdown(f"Ehdotus toteutetaan uuteen Git-haaraan `ai/{folder.name}`. Claude muokkaa koodia "
                "erillisessä työhakemistossa pelkillä tiedostotyökaluilla. Komentojen ajo, .env-tiedostot "
                "ja projektikansion ulkopuoliset tiedostot on estetty. Codex tarkastaa jokaisen "
                "kierroksen, ja Claude korjaa havaitut ongelmat.")
    rounds = st.slider("Korjauskierroksia enintään", 1, develop.MAX_ROUNDS, develop.MAX_ROUNDS)
    reviewers = picker("tarkastajat_hyvaksy")
    st.caption("Haaraa ei puskea GitHubiin, eikä main-haaraa muuteta.")
    if st.button("Hyväksy ja aloita toteutus", type="primary"):
        jobs.decide(folder, "hyväksytty")
        jobs.start(folder, "toteutus", kierrokset=rounds, tarkastajat=reviewers)
        st.rerun()


@st.dialog("🔴 Hylkää ehdotus")
def reject(folder):
    reason = st.text_area("Perustelu (vapaaehtoinen)", max_chars=1000)
    memory = st.checkbox("Kirjaa hylkäys myös yhteiseen projektimuistiin",
                         help="Lisää rivin tiedostoon ai_team/MEMORY.md. Se jaetaan Gitin kautta vasta, "
                              "kun commitoit ja puskeat muutoksen itse.")
    if st.button("Hylkää", type="primary"):
        jobs.decide(folder, "hylätty", perustelu=reason)
        if memory:
            c.remember(f"Hylätty ehdotus {folder.name}. {reason}")
        st.rerun()


@st.dialog("🟠 Pyydä muutoksia", width="large")
def changes(folder):
    dev = develop.load(folder)
    st.markdown("Claude korjaa toteutusta palautteesi perusteella, ja tarkastajat arvioivat sen uudelleen."
                if dev else "Tekoälyt jatkavat aiempaa keskustelua palautteesi pohjalta ja laativat "
                            "uuden loppuraportin. Vanha raportti säilyy.")
    text = st.text_area("Palaute tekoälyille", max_chars=4000, height=160)
    if dev:
        rounds = st.slider("Korjauskierroksia enintään", 1, develop.MAX_ROUNDS, 3)
        reviewers = picker("tarkastajat_palaute")
    else:
        rounds = st.slider("Keskustelukierroksia enintään", 2, 10, 2)
    if st.button("Lähetä palaute", type="primary", disabled=not text.strip()):
        jobs.decide(folder, "muutospyyntö", palaute=text)
        if dev:
            jobs.start(folder, "toteutus", kierrokset=rounds, tarkastajat=reviewers, palaute=text)
        else:
            jobs.start(folder, "palaute", kierrokset=rounds, palaute=text)
        st.rerun()


@st.dialog("🔵 Testaa toteutus", width="large")
def tests(folder):
    state = develop.load(folder)
    exe, reason = sandbox.ready()
    host = False
    if exe:
        st.success("Tekoälyn koodi ajetaan Docker-kontissa ilman verkkoyhteyttä, salaisuuksia ja "
                   "kirjoitusoikeutta projektiin. "+reason, title="Hiekkalaatikko käytössä")
    else:
        st.error(reason, title="Hiekkalaatikko ei ole käytettävissä")
        host = st.toggle("Salli ajo tällä koneella ilman Dockeria (ei suositella)",
                         help="Koodi ajetaan väliaikaisessa kopiossa ilman avaimia, mutta sillä on "
                              "verkkoyhteys ja samat oikeudet kuin sinulla.")
    st.code(develop.diff(state, stat=True) or "Ei muutoksia", language=None)
    model = bool(develop.MODEL_FILES & set(develop.changed(state)))
    compare = st.toggle("Vertaa vanhaa ja uutta mallia historiallisella datalla", value=model,
                        disabled=not model,
                        help="Pelaajamalli, joukkueiden Elo-malli ja value-vedot. Vanha versio hakee "
                             "datan ensin, ja molemmat versiot ajetaan samalla datalla ilman verkkoa.")
    if st.button("Aja testit", type="primary", disabled=not (exe or host)):
        jobs.start(folder, "testi", vertailu=compare, isanta=host)
        st.rerun()


@st.dialog("🟣 Julkaise GitHubiin", width="large")
def publish(folder):
    state = develop.load(folder)
    result = json.loads(read(folder/"test.json") or "{}")
    head = develop.git("rev-parse","HEAD",cwd=state["polku"]).strip()
    if not result:
        st.warning("Testejä ei ole ajettu.", title="Testit puuttuvat")
    elif not result["ok"]:
        st.error("Viimeisimmissä testeissä oli virheitä.", title="Testit epäonnistuivat")
    elif result["commit"] != head:
        st.warning("Testit on ajettu vanhemmalle versiolle.", title="Testit eivät ole ajan tasalla")
    st.markdown(f"Haara `{state['haara']}` puskataan GitHubiin, ja sille avataan pull request "
                "main-haaraan. Mitään ei yhdistetä main-haaraan automaattisesti.")
    st.code(develop.diff(state, stat=True), language=None)
    with st.expander("Koko muutos"):
        st.code(develop.diff(state), language="diff")
    ok = st.checkbox("Olen tarkistanut muutokset ja hyväksyn haaran puskemisen GitHubiin")
    if st.button("Puske ja luo pull request", type="primary", disabled=not ok):
        jobs.decide(folder, "julkaisu hyväksytty")
        jobs.start(folder, "julkaisu")
        st.rerun()


def live(folder):
    running = jobs.running(folder)

    @st.fragment(run_every="2s" if running else None)
    def progress():
        state = jobs.status(folder)
        busy = state.get("tila") == "käynnissä"
        # Redraw the whole page once the job ends so the action buttons update.
        if st.session_state.get("seuraa") == folder.name and not busy:
            del st.session_state["seuraa"]
            st.rerun()
        if busy:
            st.session_state["seuraa"] = folder.name
        if not state:
            return
        with st.container(border=True):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f"{MARK.get(state['tila'],'⚪')} **{jobs.LABELS.get(state.get('tyo'),'Työ')}** · "
                            f"{state['tila']} · aloitettu {state.get('alku','')}")
                if busy:
                    st.button("Keskeytä", icon=":material/stop_circle:", key="keskeyta",
                              on_click=jobs.stop, args=(folder,))
            if state.get("virhe"):
                st.error(state["virhe"], title="Työ päättyi virheeseen")
            with st.container(height=280):
                for event in reversed(jobs.events(folder)[-60:]):
                    line = f"{EVENT.get(event['tyyppi'],'·')} `{event['aika'][11:19]}` {event['teksti']}"
                    if event.get("sisalto"):
                        with st.expander(line):
                            st.markdown(event["sisalto"])
                    else:
                        st.markdown(line)
    progress()


def actions(folder):
    busy, dev = jobs.running(folder), develop.load(folder)
    report = (folder/"report.md").exists()
    with st.container(horizontal=True):
        st.button("🟢 Hyväksy", key="hyvaksy", on_click=approve, args=(folder,),
                  disabled=busy or not report or dev is not None,
                  help="Toteutus on jo aloitettu. Jatka pyytämällä muutoksia." if dev else None)
        st.button("🔴 Hylkää", key="hylkaa", on_click=reject, args=(folder,), disabled=busy)
        st.button("🟠 Pyydä muutoksia", key="muutokset", on_click=changes, args=(folder,),
                  disabled=busy or not report)
        st.button("🔵 Testaa", key="testaa", on_click=tests, args=(folder,), disabled=busy or not dev)
        st.button("🟣 Julkaise", key="julkaise", on_click=publish, args=(folder,), disabled=busy or not dev)


def show(folder):
    summary, tech, talk = cut(read(folder/"report.md"), "Yhteenveto", "Tekninen raportti", "Keskustelu")
    dev_summary, dev_changes, dev_rounds = cut(read(folder/"dev.md"), "Yhteenveto", "Muutokset", "Kierrokset")
    shipped = json.loads(read(folder/"publish.json") or "{}")
    if shipped.get("url"):
        st.success(f"Haara `{shipped['haara']}` on GitHubissa. [Avaa pull request]({shipped['url']})",
                   title="Julkaistu")
    overview, technical, work, changed, tested, talks = st.tabs(
        ["Yhteenveto", "Tekninen raportti", "Toteutus", "Muutokset", "Testit", "Keskustelu"])
    with overview:
        if dev_summary:
            st.subheader("Toteutus")
            st.markdown(dev_summary)
        if summary or tech:
            st.subheader("Katselmointi")
            st.markdown(summary or "Raportissa ei ole yhteenvetoa.")
        elif not dev_summary:
            st.markdown(read(folder/"report.md") or "Raportti valmistuu, kun tekoälyt ovat keskustelleet.")
        for entry in reversed(jobs.decisions(folder)):
            st.caption(f"📝 {entry['aika'][:16].replace('T',' ')} · {entry['tila']}"
                       +(f": {entry.get('palaute') or entry.get('perustelu')}"
                         if entry.get("palaute") or entry.get("perustelu") else ""))
    with technical:
        st.markdown(tech or "Teknistä raporttia ei vielä ole.")
    state = develop.load(folder)
    with work:
        if dev_changes:
            st.markdown(dev_changes)
            st.markdown(dev_rounds)
        elif state:
            st.info(f"Toteutus on kesken haarassa `{state['haara']}`. Raportti valmistuu, kun "
                    "tarkastajat ovat arvioineet viimeisen kierroksen.")
        else:
            st.info("Toteutusta ei ole vielä tehty. Aloita painikkeella 🟢 Hyväksy.")
    with changed:
        paths = develop.changed(state) if state else []
        for path in paths:
            with st.expander(path):
                st.code(develop.git("diff",state["pohja_sha"],"HEAD","--",path,cwd=state["polku"]),
                        language="diff")
        if not paths:
            st.info("Muutoksia ei vielä ole.")
    with tested:
        st.markdown(read(folder/"test.md") or "Testejä ei ole ajettu. Käynnistä ne painikkeella 🔵 Testaa.")
    with talks:
        st.markdown(talk or "Keskustelu näkyy tässä, kun ensimmäinen kierros on valmis.")


def start_review():
    s = st.session_state
    names = list(c.NAMES)+list(s.get("lisa") or [])
    try:
        c.context(s["tiedostot"], s["tehtava"])
    except ValueError as err:
        s["virhe"] = str(err)
        return
    folder = jobs.new_run(tehtava=s["tehtava"], nimet=names, tiedostot=s["tiedostot"])
    jobs.start(folder, "katselmointi", tehtava=s["tehtava"], kierrokset=s["kierrokset"], nimet=names,
               tiedostot=s["tiedostot"])
    s["ajo"], s["sivu"] = folder.name, "Ehdotukset"


st.title("Vetovihje · AI Control Center")
st.caption("Tekoälyt työskentelevät erillisissä Git-haaroissa. Mitään ei puskea GitHubiin ilman erillistä "
           "hyväksyntääsi, eikä mitään yhdistetä main-haaraan.")
page = st.sidebar.radio("Valikko", ["Ehdotukset","Uusi katselmointi","Optuna","Työkalut"], key="sivu")

if page == "Ehdotukset":
    names = [p.name for p in jobs.runs()]
    if not names:
        st.info("Käynnistä ensimmäinen katselmointi sivuvalikosta.")
    else:
        if st.session_state.get("ajo") not in names:
            st.session_state["ajo"] = names[0]
        folder = jobs.RUNS/st.selectbox("Ehdotus", names, key="ajo", format_func=describe)
        live(folder)
        actions(folder)
        show(folder)
elif page == "Uusi katselmointi":
    sources = [p for p in c.run(["git","ls-files"],c.ROOT).splitlines()
               if p.endswith((".py",".md",".js",".css",".html"))]
    st.text_area("Tehtävä", c.TASK, key="tehtava", height=120)
    st.multiselect("Lähdetiedostot", sources, default=[f for f in c.FILES if f in sources], key="tiedostot")
    st.slider("Kierrosten enimmäismäärä", 2, 10, 2, key="kierrokset")
    if extras():
        st.pills("Lisäarvioijat", extras(), selection_mode="multi", key="lisa")
    names = list(c.NAMES)+list(st.session_state.get("lisa") or [])
    st.write("Aineisto ja arviot välitetään palveluille "+", ".join(names)+
             f". Enintään {st.session_state['kierrokset']*len(names)+3} kutsua. Käyttö kuluttaa kiintiöitä.")
    preview = st.expander("Tarkista lähetettävä aineisto", on_change="rerun")
    if preview.open:
        with preview:
            try:
                st.code(c.context(st.session_state["tiedostot"], st.session_state["tehtava"]), language=None)
            except ValueError as err:
                st.error(str(err))
    if "virhe" in st.session_state:
        st.error(st.session_state.pop("virhe"), title="Katselmointia ei aloitettu")
    st.button("Lähetä aineisto ja aloita katselmointi", type="primary", on_click=start_review)
    st.caption("Gitleaks tarkistaa jokaisen lähtevän viestin ennen lähetystä.")
elif page == "Optuna":
    st.subheader("Kambin painon vertailu · V7")
    st.write("Ensimmäiset 75 % pelipäivistä valitsevat painon. Loppuosa mittaa tuloksen. Pienempi log loss on parempi.")
    st.warning("Vanhojen ennusteiden ajankohta on epävarma. Tämä on kokeilu, eikä tulos muuta tuotantomallia.")
    kind = st.selectbox("Kohde", ["pisteet_1","pisteet_2","syotot_1","maalit_1"])
    if st.button("Vertaa 21 painoa"):
        try:
            n, m, date, rows = optimize(kind)
            st.caption(f"Valinta {n} riviä · testi {m} riviä alkaen {date}")
            st.dataframe(rows, hide_index=True)
        except ValueError as exc:
            st.warning(str(exc))
else:
    for name in c.NAMES:
        try:
            st.success(name+" löytyi: "+c.cli(name)[-1])
        except Exception:
            st.warning(name+" puuttuu")
    leaks = c.gitleaks()
    (st.success if leaks else st.error)("Gitleaks · "+(leaks or "ei löytynyt. Aja python kaynnista.py leaks."))
    exe, reason = sandbox.ready()
    (st.success if exe else st.warning)("Testien hiekkalaatikko · "+reason)
    st.write("GitHub CLI · "+(develop.gh() or "ei asennettu. Julkaisu avaa pull requestin selaimessa."))
    st.write("Tekoälyn työhakemistot · "+str(develop.TREES))
    st.write("PAL · "+("asennettu" if (jobs.RUNS/"pal/Scripts/pal-mcp-server.exe").exists() else "ei asennettu"))
    st.write("Gemini · "+("määritetty" if "gemini" in extras() else "ei määritetty"))
    st.code("python kaynnista.py gemini\npython kaynnista.py pal\npython kaynnista.py openhands")
    st.caption("PAL ja OpenHands toimivat erillisinä työkaluina. Ohjeet löytyvät ai_team/KAYTTO.md-tiedostosta.")
