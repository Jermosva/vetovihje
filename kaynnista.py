"""Windows launcher. No external Python dependencies needed at startup."""
import getpass
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from coordinator import gitleaks

ROOT=Path(__file__).resolve().parent
BASE=ROOT/".ai-runs"


def run(*args,**kwargs):
    subprocess.run([str(x) for x in args],check=True,cwd=ROOT,**kwargs)


def environment(name, packages):
    folder=BASE/name
    py=folder/"Scripts/python.exe"
    if not py.exists():
        venv.create(folder,with_pip=True)
    ready=folder/"installed.txt"
    spec="\n".join(packages)
    if not ready.exists() or ready.read_text()!=spec:
        run(py,"-m","pip","install",*packages)
        run(py,"-m","pip","check")
        ready.write_text(spec)
    return py


def install_tool(tool,package,find=shutil.which):
    if not find(tool):
        run("winget","install","--exact","--id",package,"--source","winget")
        links=Path(os.environ["LOCALAPPDATA"])/"Microsoft/WinGet/Links"
        os.environ["PATH"]+=os.pathsep+str(links)
    found=find(tool)
    if not found:
        sys.exit("Avaa uusi terminaali asennuksen jälkeen ja aja komento uudelleen.")
    return found


# Earlier launcher versions wrote this hook. It fails when gitleaks is not on PATH.
OLD_HOOK="#!/bin/sh\nexec gitleaks git --staged --redact --no-banner\n"
HOOK_TAG="# vetovihje: gitleaks\n"


def leaks():
    exe=install_tool("gitleaks","Gitleaks.Gitleaks",lambda tool:gitleaks())
    run(exe,"version")
    run(exe,"git","--staged","--redact","--no-banner")
    hooks=Path(subprocess.check_output(["git","rev-parse","--git-path","hooks"],cwd=ROOT,text=True).strip())
    path=ROOT/hooks/"pre-commit"
    old=path.read_text(encoding="utf-8") if path.exists() else None
    custom=subprocess.run(["git","config","--get","core.hooksPath"],cwd=ROOT,stdout=subprocess.DEVNULL).returncode==0
    if custom or (old is not None and old!=OLD_HOOK and HOOK_TAG not in old):
        print("Nykyisiä Git-hookeja ei muutettu. Tarkista Gitleaks erikseen.")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",encoding="utf-8",newline="\n") as f:
        f.write(f'#!/bin/sh\n{HOOK_TAG}exec "{Path(exe).as_posix()}" git --staged --redact --no-banner\n')
    path.chmod(0o755)


def google_env():
    env=os.environ.copy()
    env["GEMINI_API_KEY"]=env.get("GEMINI_API_KEY") or getpass.getpass("Gemini API-avain (piilotettu): ").strip()
    if not env["GEMINI_API_KEY"]:
        sys.exit("Avain puuttuu.")
    return env


def main():
    mode=sys.argv[1] if len(sys.argv)>1 else "paneeli"
    if mode=="openhands":
        install_tool("docker","Docker.DockerDesktop")
        run("docker","info","--format","{{.ServerVersion}}")
        work=BASE/"openhands-work"
        work.mkdir(parents=True,exist_ok=True)
        for file in ("pelaajamalli.py","pelaajatulokset.py"):
            target=work/file
            if not target.exists():
                shutil.copyfile(ROOT/file,target)
        print("Avaa http://localhost:8000/canvas kun palvelin on valmis.",flush=True)
        run("docker","run","-it","--rm","-p","127.0.0.1:8000:8000",
            "-e","AGENT_CANVAS_ALLOW_LAN_SESSION_KEY=true","-v","vetovihje-oh:/home/openhands/.openhands",
            "-v",f"{work}:/projects","ghcr.io/openhands/agent-canvas:1.57.0")
        return
    if mode=="pal":
        py=environment("pal",["git+https://github.com/BeehiveInnovations/pal-mcp-server.git@v9.7.0"])
        run(py,"ai_team/pal_chat.py",env=google_env())
        return
    if mode=="docker":
        # Test sandbox for AI-written code: install, build the image and check the isolation.
        from ai_team import sandbox
        install_tool("docker","Docker.DockerDesktop",lambda tool:sandbox.docker())
        exe,reason=sandbox.ready()
        if not exe:
            sys.exit(reason+" Hyväksy Docker Desktopin ehdot, odota moottorin käynnistymistä ja aja komento uudelleen.")
        print("Rakennetaan testikuva:",sandbox.image(exe))
        results=sandbox.selftest()
        for check,(ok,value) in results.items():
            print(("OK   " if ok else "VIRHE"),check+":",value)
        if not all(ok for ok,_ in results.values()):
            sys.exit("Hiekkalaatikon eristys ei ole kunnossa.")
        return
    if mode not in ("paneeli","gemini","gemini-testi","test","leaks"):
        sys.exit("Valitse paneeli, gemini, gemini-testi, test, leaks, docker, pal tai openhands.")
    if mode=="leaks":
        leaks()
        return
    py=environment("ui",["streamlit>=1.43,<2","optuna>=4,<6","google-genai>=1,<3"])
    if mode=="gemini-testi":
        run(py,"-m","ai_team.google_review",env=google_env())
        return
    if mode=="test":
        # test_panel.py drives paneeli.py with Streamlit's AppTest.
        run(py,"-m","unittest","discover","-s","ai_team")
        run(py,"-c","from ai_team.lab import optimize;print(optimize('pisteet_1'))")
        return
    try:
        leaks()
    except (OSError,subprocess.CalledProcessError,SystemExit):
        print("Gitleaks-asennus tai tarkistus kesken. Tarkista komennolla python kaynnista.py leaks.")
    env=os.environ.copy()
    if mode=="gemini":
        # The newest stable Flash model is chosen automatically unless VETO_GEMINI_MODEL is set.
        env=google_env()
    run(py,"-m","streamlit","run","paneeli.py","--server.address=127.0.0.1",
        "--browser.gatherUsageStats=false",env=env)


if __name__=="__main__":
    main()
