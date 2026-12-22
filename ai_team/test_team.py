import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import coordinator as c
from ai_team.audit import ledger, shadow


class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_blind_then_debate_then_summary(self):
        calls = []
        def fake(name, prompt):
            calls.append((name,prompt))
            return name+" ANSWER\nVALMIS"
        c.discuss("data",10,self.root,fake,task="TEHTÄVÄ")
        self.assertEqual(len(calls),6)
        for _,p in calls[:2]:
            self.assertNotIn("ANSWER",p)
        for _,p in calls[2:5]:
            for n in c.NAMES:
                self.assertIn(n+" ANSWER",p)
        self.assertTrue(calls[5][1].startswith(c.SUMMARY))
        self.assertIn("TEHTÄVÄ",calls[5][1])
        text = (self.root/"report.md").read_text(encoding="utf-8")
        order = [text.index(h) for h in ("## Yhteenveto","## Tekninen raportti","## Keskustelu")]
        self.assertEqual(order,sorted(order))
        for i in (1,2):
            for n in c.NAMES:
                self.assertIn(f"Kierros {i} – {n}",text)

    def test_feedback_continues_discussion(self):
        old = [{"claude":"vanha claude","codex":"vanha codex"}]
        (self.root/"report.md").write_text("vanha raportti", encoding="utf-8")
        prompts = []
        def fake(name, prompt):
            prompts.append(prompt)
            return name+" uusi\nVALMIS"
        c.discuss("data",2,self.root,fake,task="T",history=old,feedback="Tarkenna kalibraatio")
        history = json.loads((self.root/"discussion.json").read_text(encoding="utf-8"))
        self.assertEqual(len(history),3)
        self.assertEqual(history[1]["käyttäjä"],"Tarkenna kalibraatio")
        self.assertTrue(all("Tarkenna kalibraatio" in p and "vanha codex" in p for p in prompts[:2]))
        self.assertEqual((self.root/"report-1.md").read_text(encoding="utf-8"),"vanha raportti")
        text = (self.root/"report.md").read_text(encoding="utf-8")
        for part in ("Kierros 1 – claude","Kierros 2 – käyttäjä","Kierros 3 – codex"):
            self.assertIn(part,text)
        with self.assertRaises(RuntimeError):
            c.discuss("data",2,self.root,fake,stop=lambda: True)

    def test_gitleaks_found_from_winget_packages(self):
        exe = self.root/"Microsoft/WinGet/Packages/Gitleaks.Gitleaks_x/gitleaks.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"")
        with patch("shutil.which",lambda name: None), \
                patch.dict("os.environ",{"LOCALAPPDATA":str(self.root),"ProgramFiles":str(self.root/"pf")}):
            self.assertEqual(c.gitleaks(),str(exe))
            links = self.root/"Microsoft/WinGet/Links/gitleaks.exe"
            links.parent.mkdir(parents=True)
            links.write_bytes(b"")
            self.assertEqual(c.gitleaks(),str(links))

    def test_summary_shortened(self):
        long = "sana "*(c.SUMMARY_WORDS+1)
        answers = iter([long,"🟢 Lyhyt"])
        self.assertEqual(c.summarize("raportti",lambda n,p:next(answers)),"🟢 Lyhyt")
        self.assertIn("ylitti",c.summarize("raportti",lambda n,p:long))

    def test_limit(self):
        c.discuss("data",10,self.root,lambda n,p:"jatka")
        self.assertEqual(len(json.loads((self.root/"discussion.json").read_text())),10)
        for n in [1,11]:
            with self.assertRaises(ValueError):
                c.discuss("",n,self.root)

    def test_partial(self):
        def fake(n,p):
            if n=="claude":
                raise RuntimeError("offline")
            return "OK"
        with self.assertRaises(RuntimeError):
            c.discuss("",2,self.root,fake)
        self.assertFalse((self.root/"report.md").exists())
        self.assertIn("codex",(self.root/"discussion.json").read_text())

    def test_codex_has_no_command_tool(self):
        seen, features = [], ["shell_tool stable true\nunified_exec stable true"]
        def run(args, cwd, prompt=None, timeout=300, explain=None):
            seen.append(args)
            if "features" in args:
                return features[0]
            Path(args[args.index("-o")+1]).write_text("arvio",encoding="utf-8")
        c.codex_switches.cache_clear()
        self.addCleanup(c.codex_switches.cache_clear)
        with patch.object(c,"run",run), patch.object(c,"cli",lambda n: [n]):
            self.assertEqual(c.ask("codex","katselmoi"),"arvio")
            args = seen[-1]
            self.assertEqual({args[i+1] for i,a in enumerate(args) if a == "--disable"},
                             {"shell_tool","unified_exec"})
            self.assertEqual(args[args.index("--sandbox")+1],"read-only")
            self.assertTrue({'approval_policy="never"',"--no-subagents","--ephemeral",
                             "--ignore-user-config"} <= set(args))
            # If a new version has renamed the switch, nothing may be sent to the model.
            c.codex_switches.cache_clear()
            seen.clear()
            features[0] = "muu stable true"
            with self.assertRaises(RuntimeError):
                c.ask("codex","katselmoi")
            self.assertEqual(seen,[["codex","features","list"]])

    def test_ledger(self):
        b = dict(id="1",panos=10,kerroin=2,tn=.6)
        r = {"1":dict(tila="osui",voitto=10),"3":dict(tila="mitätöity")}
        lines = ledger([b,dict(id="2"),dict(id="3")],r)
        self.assertIn("1/3",lines[0])
        self.assertIn("100.00%",lines[-1])
        with self.assertRaises(ValueError):
            ledger([b,b],r)

    def test_matched_only(self):
        game = dict(versio=7,tulokset=[[1,0,1]],ennusteet=[[1,.1,.2,.5,.1],[2,.2,.3,.2,.1]],
                    kertoimet={"1":{"pisteet_1":[2,.5]}},markkina_tn={"1":{"pisteet_1":.5}})
        self.assertEqual(shadow({"a":game})[-1].count("0.69315"),3)

    def test_exclude_private_files(self):
        for f in [".env","../test.py","pelaajavedot.json"]:
            with self.assertRaises(ValueError):
                c.context([f],"test")

    def test_default_input(self):
        self.assertIn("def paivita_varjo",c.context(c.FILES,c.TASK))
