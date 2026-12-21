"""Background jobs for the control panel. One job at a time per run folder.

The panel starts `python -m ai_team.jobs <folder>`, follows events.jsonl and
status.json, and can stop the whole process tree. Every outgoing prompt passes the
secret filter and Gitleaks first.
"""
import ctypes
import json
import os
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import coordinator as c
from ai_team import develop, sandbox
from ai_team.audit import ROOT, report

RUNS = Path(os.getenv("VETO_RUNS") or ROOT/".ai-runs")
LABELS = {"katselmointi":"Katselmointi","palaute":"Palautteen käsittely","toteutus":"Toteutus",
          "testi":"Testit","julkaisu":"Julkaisu"}


def now():
    return datetime.now().isoformat(timespec="seconds")


def runs():
    return sorted((p for p in RUNS.glob("[0-9]"*8+"-*") if p.is_dir() and
                   ((p/"report.md").exists() or (p/"run.json").exists())), reverse=True)


def new_run(**info):
    folder = RUNS/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    (folder/"run.json").write_text(json.dumps({**info,"luotu":now()},ensure_ascii=False,indent=2),
                                   encoding="utf-8")
    return folder


def info(folder):
    path = folder/"run.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def log(folder, text, kind="info", body=""):
    with (folder/"events.jsonl").open("a",encoding="utf-8") as f:
        f.write(json.dumps({"aika":now(),"tyyppi":kind,"teksti":text,"sisalto":body},
                           ensure_ascii=False)+"\n")


def events(folder):
    path = folder/"events.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def decide(folder, state, **extra):
    entries = decisions(folder)+[{"tila":state,"aika":now(),**extra}]
    (folder/"decision.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2),encoding="utf-8")
    log(folder, "Päätös: "+state, "päätös", extra.get("palaute") or extra.get("perustelu") or "")


def decisions(folder):
    path = folder/"decision.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        # os.kill(pid, 0) would terminate the process on Windows.
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel.CloseHandle(handle)
        return code.value == 259
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def raw_status(folder):
    path = folder/"status.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def set_status(folder, **values):
    (folder/"status.json").write_text(json.dumps({**raw_status(folder),**values},ensure_ascii=False),
                                      encoding="utf-8")


def status(folder):
    state = raw_status(folder)
    if state.get("tila") == "käynnissä" and not alive(state.get("pid")):
        started = datetime.fromisoformat(state.get("alku") or "2000-01-01")
        if state.get("pid") or (datetime.now()-started).total_seconds() > 60:
            state["tila"] = "keskeytynyt"
    return state


def running(folder):
    return status(folder).get("tila") == "käynnissä"


def start(folder, kind, **params):
    if running(folder):
        raise RuntimeError("Tälle ehdotukselle on jo työ käynnissä.")
    (folder/"STOP").unlink(missing_ok=True)
    (folder/"job.json").write_text(json.dumps({"tyo":kind,**params},ensure_ascii=False),encoding="utf-8")
    set_status(folder, tila="käynnissä", tyo=kind, pid=None, alku=now(), loppu=None, virhe=None)
    log(folder, "Aloitettu: "+LABELS[kind], "vaihe")
    env = c.clean_env("GEMINI_API_KEY")
    env.update(PYTHONIOENCODING="utf-8", VETO_JOB=folder.name)
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    with (folder/"worker.log").open("a",encoding="utf-8") as out:
        proc = subprocess.Popen([sys.executable,"-m","ai_team.jobs",str(folder)], cwd=ROOT, env=env,
                                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                creationflags=flags, start_new_session=os.name != "nt")
    if raw_status(folder).get("pid") is None and raw_status(folder).get("tila") == "käynnissä":
        set_status(folder, pid=proc.pid)
    return proc


def stop(folder):
    (folder/"STOP").write_text(now(), encoding="utf-8")
    pid = raw_status(folder).get("pid")
    if alive(pid):
        if os.name == "nt":
            subprocess.run(["taskkill","/PID",str(pid),"/T","/F"], capture_output=True)
        else:
            os.killpg(int(pid), signal.SIGTERM)
    sandbox.kill(folder.name)
    set_status(folder, tila="keskeytetty", loppu=now())
    log(folder, "Käyttäjä keskeytti työn", "virhe")


def guard(text):
    """Refuse to send anything that looks like a secret."""
    if c.SECRET.search(text):
        raise ValueError("Aineisto näyttää sisältävän salaisuuden. Mitään ei lähetetty.")
    exe = c.gitleaks()
    if not exe:
        raise RuntimeError("Gitleaks puuttuu. Aja python kaynnista.py leaks.")
    r = subprocess.run([exe,"stdin","--redact","--no-banner"], input=text.encode("utf-8"),
                       capture_output=True, timeout=120)
    if r.returncode:
        raise ValueError("Gitleaks löysi mahdollisen salaisuuden tai ei voinut tarkistaa aineistoa. "
                         "Mitään ei lähetetty.")


def tracked(folder, call=c.ask):
    def wrapped(name, prompt):
        guard(prompt)
        log(folder, name+" työskentelee", "työ")
        answer = call(name, prompt)
        log(folder, name+" vastasi", "vastaus", answer)
        return answer
    return wrapped


def task_of(folder):
    task = info(folder).get("tehtava")
    if task:
        return task
    text = (folder/"input.txt").read_text(encoding="utf-8")
    return text.split("\n# Pelaajamallin paikallinen auditointi")[0].strip()


def review_task(folder, job, call, stop):
    data = c.context(job.get("tiedostot") or c.FILES, job["tehtava"])
    (folder/"audit.md").write_text(report(), encoding="utf-8")
    (folder/"input.txt").write_text(data, encoding="utf-8")
    c.discuss(data, job.get("kierrokset",2), folder, call, job["tehtava"],
              tuple(job.get("nimet") or c.NAMES), progress(folder), stop=stop)


def feedback_task(folder, job, call, stop):
    history = json.loads((folder/"discussion.json").read_text(encoding="utf-8"))
    names = tuple(job.get("nimet") or [n for n in history[-1] if n != "käyttäjä"] or c.NAMES)
    c.discuss((folder/"input.txt").read_text(encoding="utf-8"), job.get("kierrokset",2), folder,
              call, task_of(folder), names, progress(folder), history=history,
              feedback=job["palaute"], stop=stop)


def implement_task(folder, job, call, stop):
    def edit(work, prompt):
        guard(prompt)
        log(folder, "claude muokkaa koodia rajatuilla tiedosto-oikeuksilla", "työ")
        answer = develop.claude_edit(work, prompt)
        log(folder, "claude valmis", "vastaus", answer)
        return answer
    develop.implement(folder, call, job.get("kierrokset",develop.MAX_ROUNDS),
                      tuple(job.get("tarkastajat") or ("codex",)), job.get("palaute",""), edit,
                      lambda text, kind="info": log(folder, text, kind), stop)


def progress(folder):
    return lambda i, row: log(folder, f"Kierros {i} valmis", "vaihe")


TASKS = {
    "katselmointi": review_task,
    "palaute": feedback_task,
    "toteutus": implement_task,
    "testi": lambda folder, job, call, stop: develop.test(
        folder, lambda text, kind="info": log(folder, text, kind), job.get("vertailu", True),
        job.get("isanta", False)),
    "julkaisu": lambda folder, job, call, stop: develop.publish(
        folder, lambda text, kind="info": log(folder, text, kind)),
}


def main(folder):
    folder = Path(folder)
    job = json.loads((folder/"job.json").read_text(encoding="utf-8"))
    set_status(folder, pid=os.getpid())
    stop = lambda: (folder/"STOP").exists()
    try:
        TASKS[job["tyo"]](folder, job, tracked(folder), stop)
    except develop.Stopped:
        set_status(folder, tila="keskeytetty", loppu=now())
        log(folder, "Työ keskeytettiin", "virhe")
        return 1
    except Exception as err:
        message = c.SECRET.sub("[salattu]", f"{type(err).__name__}: {err}")[:2000]
        set_status(folder, tila="virhe", loppu=now(), virhe=message)
        log(folder, "Virhe: "+message, "virhe")
        return 1
    set_status(folder, tila="valmis", loppu=now())
    log(folder, "Valmis: "+LABELS[job["tyo"]], "valmis")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
