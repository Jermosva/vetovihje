import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import coordinator as c
from ai_team import develop as d
from ai_team.develop import git

REAL_SCAN = d.scan


def make_repo(root):
    origin, repo = root/"origin.git", root/"repo"
    git("init","-q","--bare",str(origin),cwd=root)
    git("init","-q",str(repo),cwd=root)
    git("checkout","-q","-b","main",cwd=repo)
    for key, value in (("user.name","Testi"),("user.email","testi@example.com")):
        git("config",key,value,cwd=repo)
    (repo/"malli.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (repo/"data.json").write_text("{}", encoding="utf-8")
    git("add","-A",cwd=repo)
    git("commit","-qm","alku",cwd=repo)
    git("remote","add","origin",str(origin),cwd=repo)
    git("push","-q","origin","main",cwd=repo)
    return repo, origin


class Reviewers:
    """Codex asks for one fix, then approves. Summary calls get a short answer."""
    def __init__(self, verdicts):
        self.verdicts, self.prompts = list(verdicts), []

    def __call__(self, name, prompt):
        if prompt.startswith(c.SUMMARY):
            return "🟢 Toteutettu."
        self.prompts.append(prompt)
        return "Arvio\n" + (self.verdicts.pop(0) if self.verdicts else "KORJATTAVAA")


class Develop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo, self.origin = make_repo(self.root)
        self.folder = self.root/"runs"/"20261222-000000-000000"
        self.folder.mkdir(parents=True)
        (self.folder/"report.md").write_text("# Yhteisarvio\n\n## Yhteenveto\n\nLukitse ennuste.\n\n"
                                             "## Keskustelu\n\nVanha keskustelu", encoding="utf-8")
        self.main = git("rev-parse","main",cwd=self.repo).strip()
        self.edits = []
        scan = patch.object(d, "scan", lambda *args, cwd: None)
        scan.start()
        self.addCleanup(scan.stop)

    def edit(self, work, prompt):
        self.edits.append(prompt)
        work = Path(work)
        n = len(self.edits)
        (work/"malli.py").write_text(f"def f():\n    return {n+1}\n", encoding="utf-8")
        (work/".env").write_text("SALAINEN=x", encoding="utf-8")
        (work/"data.json").write_text('{"muutettu": true}', encoding="utf-8")
        return f"Muutin f:n, kierros {n}."

    def implement(self, verdicts, **kwargs):
        calls = Reviewers(verdicts)
        kwargs.setdefault("edit", self.edit)
        state = d.implement(self.folder, calls, repo=self.repo, trees=self.root/"trees", **kwargs)
        return state, calls

    def test_rounds_until_approved_on_separate_branch(self):
        state, calls = self.implement(["KORJATTAVAA","HYVÄKSYTTY"])
        self.assertEqual(len(state["kierrokset"]), 2)
        self.assertEqual(state["haara"], "ai/"+self.folder.name)
        self.assertIn("Lukitse ennuste", self.edits[0])
        self.assertNotIn("Vanha keskustelu", self.edits[0])
        self.assertIn("Arvio", self.edits[1])
        self.assertIn("return 2", calls.prompts[0])
        work = Path(state["polku"])
        self.assertIn("return 3", (work/"malli.py").read_text(encoding="utf-8"))
        self.assertEqual(d.changed(state), ["malli.py"])
        self.assertFalse((work/".env").exists())
        self.assertEqual((work/"data.json").read_text(encoding="utf-8"), "{}")
        self.assertEqual(state["kierrokset"][0]["suojatut"], [".env","data.json"])
        self.assertEqual(git("rev-parse","main",cwd=self.repo).strip(), self.main)
        report = (self.folder/"dev.md").read_text(encoding="utf-8")
        for text in ("## Yhteenveto","🟢 Toteutettu.","Kierros 1 – claude","Kierros 2 – codex",
                     "🟢 Tarkastajat hyväksyivät"):
            self.assertIn(text, report)

    def test_round_limit(self):
        state, _ = self.implement([])
        self.assertEqual(len(state["kierrokset"]), d.MAX_ROUNDS)
        self.assertIn("🟠 Tarkastajat eivät hyväksyneet", (self.folder/"dev.md").read_text(encoding="utf-8"))
        for n in (0, d.MAX_ROUNDS+1):
            with self.assertRaises(ValueError):
                d.implement(self.folder, Reviewers([]), rounds=n, repo=self.repo)

    def test_feedback_continues_previous_rounds(self):
        self.implement(["HYVÄKSYTTY"])
        state, _ = self.implement(["HYVÄKSYTTY"], feedback="Lisää aikaleima.")
        self.assertEqual(len(state["kierrokset"]), 2)
        self.assertEqual(state["kierrokset"][1]["käyttäjä"], "Lisää aikaleima.")
        self.assertIn("Lisää aikaleima.", self.edits[1])
        self.assertIn("Edellisen kierroksen tarkastus", self.edits[1])

    def test_only_protected_changes_fail(self):
        def edit(work, prompt):
            (Path(work)/".env").write_text("SALAINEN=x", encoding="utf-8")
            return "Muutin vain .env-tiedostoa."
        with self.assertRaises(RuntimeError):
            self.implement([], edit=edit)

    def test_commit_requires_gitleaks(self):
        state = d.prepare(self.folder, self.repo, self.root/"trees")
        (Path(state["polku"])/"malli.py").write_text("x = 1\n", encoding="utf-8")
        with patch.object(d, "scan", REAL_SCAN), patch.object(c, "gitleaks", lambda: None):
            with self.assertRaises(RuntimeError):
                d.commit(state["polku"], "ei saa onnistua")
        self.assertEqual(d.changed(state), [])

    def test_tests_and_model_comparison(self):
        def edit(work, prompt):
            (Path(work)/"pelaajamalli.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            (Path(work)/"test_malli.py").write_text(
                "import unittest\nimport pelaajamalli\n\nclass T(unittest.TestCase):\n"
                "    def test_f(self):\n        self.assertEqual(pelaajamalli.f(), 1)\n", encoding="utf-8")
            return "Lisäsin testin."
        self.implement(["HYVÄKSYTTY"], edit=edit)
        with patch.object(d, "compare_models", lambda state: ("| taulukko |", True)):
            self.assertTrue(d.test(self.folder))
        text = (self.folder/"test.md").read_text(encoding="utf-8")
        self.assertIn("🟢 Yksikkötestit (.)", text)
        self.assertIn("🟢 Historiallinen vertailu", text)
        self.assertTrue(json.loads((self.folder/"test.json").read_text())["ok"])
        work = Path(d.load(self.folder)["polku"])
        (work/"test_malli.py").write_text((work/"test_malli.py").read_text().replace("), 1)", "), 2)"))
        d.commit(work, "rikki")
        self.assertFalse(d.test(self.folder, compare=False))
        self.assertIn("🔴 Yksikkötestit", (self.folder/"test.md").read_text(encoding="utf-8"))

    def test_ai_code_runs_without_credentials(self):
        with patch.dict("os.environ", {"ODDS_API_KEY":"x", "GITHUB_TOKEN":"y"}):
            code, out = d.run_code(["python","-c","import os;print(sorted(k for k in os.environ "
                                    "if 'KEY' in k or 'TOKEN' in k))"], self.root, 30)
        self.assertEqual((code, out.strip()), (0, "[]"))

    def test_publish_pushes_branch_only(self):
        self.implement(["HYVÄKSYTTY"])
        with patch.object(d, "gh", lambda: None):
            info = d.publish(self.folder)
        branch = "ai/"+self.folder.name
        self.assertEqual(git("rev-parse",branch,cwd=self.origin).strip(), info["commit"])
        self.assertEqual(git("rev-parse","main",cwd=self.origin).strip(), self.main)
        self.assertIsNone(info["url"])
        self.assertTrue((self.folder/"publish.json").exists())

    def test_pull_request_link(self):
        url = d.compare_url("https://github.com/Jermosva/vetovihje.git", "ai/x", "Otsikko", "Teksti")
        self.assertEqual(url, "https://github.com/Jermosva/vetovihje/compare/main...ai/x"
                              "?expand=1&title=Otsikko&body=Teksti")
        self.assertIn("Jermosva/vetovihje/compare", d.compare_url("git@github.com:Jermosva/vetovihje.git",
                                                                 "ai/x", "a", "b"))

    def test_approval_line(self):
        self.assertTrue(d.approved("Hyvä.\n**HYVÄKSYTTY**"))
        self.assertFalse(d.approved("HYVÄKSYTTY, mutta\nKORJATTAVAA"))
        for path in (".env", "sub/.env.local", ".github/workflows/x.yml", "pelaajavedot.json",
                     "coordinator.py", "ai_team/jobs.py", "CLAUDE.md"):
            self.assertTrue(d.PROTECTED.search(path), path)
        for path in ("pelaajamalli.py", "tests/test_x.py", "README.md"):
            self.assertFalse(d.PROTECTED.search(path), path)
