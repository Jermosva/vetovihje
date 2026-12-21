"""Runs AI-written code in a Docker container without network access or secrets.

Each run copies the source into a tmpfs inside a fresh container: no network, no
capabilities, an unprivileged user and a read-only root. Comparisons that need
liiga.fi data first record the responses on the host with the trusted base version
(record), and the containers replay them offline (replay). Without Docker, code runs
only if the user explicitly allows it, in a temporary copy without credentials.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
import coordinator as c
from ai_team.audit import ROOT

FILES = Path(__file__).with_name("kontti")
FLAGS = ["--network","none","--cap-drop","ALL","--security-opt","no-new-privileges",
         "--pids-limit","256","--memory","2g","--cpus","2","--read-only",
         "--tmpfs","/tmp:rw,exec,size=1536m","--user","65534:65534"]
MARK = "@@VETO-TIEDOSTO "
# Copy source and inputs into the tmpfs, run python, then print the requested output files.
SCRIPT = ('mkdir /tmp/w && cp -r /src/. /tmp/w && cp -r /input/. /tmp/w && cd /tmp/w && '
          'python "$@"; code=$?; for f in $VETO_OUT; do echo "'+MARK+'$f"; cat "$f" 2>/dev/null; done; '
          'exit $code')


class Missing(RuntimeError):
    pass


def docker():
    found = shutil.which("docker")
    path = Path(os.getenv("ProgramFiles") or "C:/Program Files")/"Docker/Docker/resources/bin/docker.exe"
    return found or (str(path) if path.exists() else None)


def ready():
    """(docker executable or None, explanation)."""
    exe = docker()
    if not exe:
        return None, "Docker puuttuu. Asenna Docker Desktop komennolla python kaynnista.py docker."
    try:
        r = subprocess.run([exe,"info","--format","{{.ServerVersion}}"], capture_output=True, text=True,
                           timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        r = None
    if not r or r.returncode:
        return None, "Docker Desktop ei ole käynnissä. Käynnistä se ja yritä uudelleen."
    return exe, "Docker "+r.stdout.strip()


def image(exe):
    parts = [FILES/"Dockerfile", FILES/"sitecustomize.py", ROOT/"requirements.txt"]
    tag = "vetovihje-testi:"+hashlib.sha256(b"".join(p.read_bytes() for p in parts)).hexdigest()[:12]
    if subprocess.run([exe,"image","inspect",tag], capture_output=True).returncode:
        with tempfile.TemporaryDirectory() as context:
            for p in parts:
                shutil.copy(p, context)
            r = subprocess.run([exe,"build","-q","-t",tag,context], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=1800)
            if r.returncode:
                raise RuntimeError("Docker-kuvan rakentaminen epäonnistui:\n"+r.stderr[-800:])
    return tag


def execute(args, cwd, timeout, env, container=None):
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env)
        return r.returncode, r.stdout+r.stderr
    except subprocess.TimeoutExpired:
        if container:
            subprocess.run([args[0],"kill",container], capture_output=True)
        return 1, f"Aikakatkaisu {timeout} s"


def host_copy(src, inputs):
    copy = Path(tempfile.mkdtemp(prefix="vetovihje-"))
    shutil.copytree(src, copy, ignore=shutil.ignore_patterns(".git"), dirs_exist_ok=True)
    for name, path in inputs.items():
        shutil.copy(path, copy/name)
    return copy


def host_env(cache=None, mode="replay", now=None):
    env = c.clean_env()
    env.update(PYTHONPATH=str(FILES), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    if cache:
        env.update(VETO_HTTP=mode, VETO_HTTP_DIR=str(Path(cache).resolve()))
    if now:
        env["VETO_NOW"] = now
    return env


def run(args, src, timeout, *, inputs=None, outputs=(), cache=None, now=None, allow_host=False):
    """Run `python *args` in a fresh copy of src. Returns (exit code, output, {file: text})."""
    inputs = inputs or {}
    exe, reason = ready()
    if exe:
        name = "vetovihje-"+uuid.uuid4().hex[:12]
        with tempfile.TemporaryDirectory() as extra:
            for file, path in inputs.items():
                shutil.copy(path, Path(extra)/file)
            cmd = [exe,"run","--rm","--name",name,"--label","vetovihje.tyo="+os.getenv("VETO_JOB","paikallinen"),
                   *FLAGS,"-e","HOME=/tmp","-e","PYTHONDONTWRITEBYTECODE=1","-e","PYTHONIOENCODING=utf-8",
                   "-e","VETO_OUT="+" ".join(outputs),
                   *(["-e","VETO_HTTP=replay","-e","VETO_HTTP_DIR=/cache",
                      "-v",f"{Path(cache).resolve()}:/cache:ro"] if cache else []),
                   *(["-e","VETO_NOW="+now] if now else []),
                   "-v",f"{Path(src).resolve()}:/src:ro","-v",f"{extra}:/input:ro",
                   image(exe),"sh","-c",SCRIPT,"sh",*args]
            code, out = execute(cmd, None, timeout, c.clean_env(), name)
        out, *files = out.split(MARK)
        return code, out, {name.strip(): text for name, _, text in (f.partition("\n") for f in files)}
    if not allow_host:
        raise Missing(reason+" Tekoälyn koodia ei ajettu.")
    copy = host_copy(src, inputs)
    try:
        code, out = execute([sys.executable,*args], copy, timeout, host_env(cache, now=now))
        return code, out, {f:(copy/f).read_text(encoding="utf-8") for f in outputs if (copy/f).exists()}
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def record(args, src, cache, timeout, *, inputs=None, now=None):
    """Run the trusted base version on the host and save its HTTP responses."""
    copy = host_copy(src, inputs or {})
    try:
        return execute([sys.executable,*args], copy, timeout, host_env(cache, "record", now))
    finally:
        shutil.rmtree(copy, ignore_errors=True)


SELFTEST = """
import os, socket
try:
    socket.create_connection(("1.1.1.1", 53), 3)
    net = "auki"
except OSError:
    net = "estetty"
try:
    open("/src/kirjoitustesti", "w")
    src = "kirjoitettava"
except OSError:
    src = "vain luku"
keys = [k for k in os.environ if any(s in k.upper() for s in ("KEY", "TOKEN", "SECRET", "PASSWORD"))]
print(f"verkko={net};kayttaja={os.getuid()};projekti={src};avaimia={len(keys)}")
"""


def selftest():
    """Check the container's isolation. Returns {check: (ok, value)}."""
    _, out, _ = run(["-c", SELFTEST], FILES, 300)
    values = dict(part.split("=",1) for part in out.strip().splitlines()[-1].split(";"))
    return {"Verkko": (values["verkko"] == "estetty", values["verkko"]),
            "Käyttäjä": (values["kayttaja"] != "0", values["kayttaja"]),
            "Projektin tiedostot": (values["projekti"] == "vain luku", values["projekti"]),
            "Avaimia ympäristössä": (values["avaimia"] == "0", values["avaimia"])}


def kill(job):
    """Stop containers that a stopped job left running."""
    exe = docker()
    if not exe:
        return
    ids = subprocess.run([exe,"ps","-q","--filter","label=vetovihje.tyo="+job], capture_output=True,
                         text=True).stdout.split()
    if ids:
        subprocess.run([exe,"kill",*ids], capture_output=True)
