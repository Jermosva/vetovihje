import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import coordinator as c
from ai_team import develop as d, sandbox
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
        comparisons = [("Pelaajamalli", {"pelaajamalli.py"}, lambda state, host: ("| taulukko |", True)),
                       ("Value-vedot", {"laske_value.py"}, lambda state, host: self.fail("ei muutettu"))]
        with patch.object(sandbox, "ready", lambda: (None, "Docker puuttuu.")):
            with self.assertRaises(sandbox.Missing):
                d.test(self.folder)
            with patch.object(d, "COMPARISONS", comparisons):
                self.assertTrue(d.test(self.folder, allow_host=True))
            text = (self.folder/"test.md").read_text(encoding="utf-8")
            self.assertIn("🟢 Yksikkötestit (.)", text)
            self.assertIn("🟢 Vertailu: Pelaajamalli", text)
            self.assertIn("isäntäkone", text)
            self.assertTrue(json.loads((self.folder/"test.json").read_text())["ok"])
            work = Path(d.load(self.folder)["polku"])
            (work/"test_malli.py").write_text((work/"test_malli.py").read_text().replace("), 1)", "), 2)"))
            d.commit(work, "rikki")
            self.assertFalse(d.test(self.folder, compare=False, allow_host=True))
        self.assertIn("🔴 Yksikkötestit", (self.folder/"test.md").read_text(encoding="utf-8"))

    def test_ai_code_runs_without_credentials(self):
        with patch.dict("os.environ", {"ODDS_API_KEY":"x", "GITHUB_TOKEN":"y"}), \
                patch.object(sandbox, "ready", lambda: (None, "")):
            code, out, _ = sandbox.run(["-c","import os;print(sorted(k for k in os.environ "
                                        "if 'KEY' in k or 'TOKEN' in k))"], self.root/"repo", 30,
                                       allow_host=True)
        self.assertEqual((code, out.strip()), (0, "[]"))

    def test_elo_comparison(self):
        out = "Paras yhdistelmä: K = {} | kotietu = 50\nBrier, malli:     {}\nBrier, perustaso: 0.2500\n"
        runs = [(0, out.format(20, "0.2400"), {}), (0, out.format(30, "0.2380"), {})]
        with patch.object(d, "both", lambda *a, **k: (runs, None)):
            text, ok = d.compare_elo({}, False)
        self.assertTrue(ok)
        self.assertIn("| 🟢 Brier, malli | 0.2400 | 0.2380 | -0.0020 |", text)
        with patch.object(d, "both", lambda *a, **k: (runs[::-1], None)):
            self.assertFalse(d.compare_elo({}, False)[1])

    def test_value_comparison(self):
        base = self.root/"pohja"
        base.mkdir()
        bet = lambda i, odds: {"id":i,"tyyppi":"Voittaja","valinta":"HIFK","kerroin":odds,"value":5,"ottelu":"HIFK - TPS"}
        (base/"varjo.json").write_text(json.dumps([{**bet("a",2.0),"tila":"osui"},
                                                   {**bet("b",2.0),"tila":"ei osunut"}]), encoding="utf-8")
        (base/"kirjanpito.json").write_text("[]", encoding="utf-8")
        shot = self.root/"ottelut.json"
        shot.write_text(json.dumps([{"commence_time":"2026-10-06T15:30:00Z"}]), encoding="utf-8")
        seen = {}
        def both(state, key, args, timeout, host, **options):
            seen.update(options)
            old = {"kirjanpito.json": json.dumps([bet("a",2.0)]), "varjo.json": "[1, 2]"}
            new = {"kirjanpito.json": json.dumps([bet("a",2.0), bet("b",2.0)]), "varjo.json": "[1, 2, 3]"}
            return [(0, "", old), (0, "", new)], None
        with patch.object(d, "snapshots", lambda: [shot]), patch.object(d, "base_tree", lambda s: base), \
                patch.object(d, "both", both):
            text, ok = d.compare_value({}, False)
        self.assertIsNone(ok)
        self.assertEqual(seen["now"], "2026-10-06T15:29:00+00:00")
        self.assertEqual(seen["outputs"], ("kirjanpito.json", "varjo.json"))
        self.assertEqual(sorted(seen["inputs"]), ["kirjanpito.json", "ottelut.json", "varjo.json"])
        for part in ("| Vedot | 1 | 2 |", "| Ehdokkaat | 2 | 3 |", "| ROI ratkaistuista | +100.0% | +0.0% |",
                     "Vain uusi valitsee:\n- HIFK - TPS"):
            self.assertIn(part, text)

    def test_publish_pushes_branch_only(self):
        self.implement(["HYVÄKSYTTY"])
        branch, notes = "ai/"+self.folder.name, self.folder/"dev.md"
        text = notes.read_bytes()
        notes.unlink()
        with patch.object(d, "gh", lambda: None):
            with self.assertRaises(OSError):  # no description, so nothing may be pushed
                d.publish(self.folder)
            self.assertEqual(git("branch","--list",branch,cwd=self.origin), "")
            notes.write_bytes(text)
            info = d.publish(self.folder)
        self.assertEqual(git("rev-parse",branch,cwd=self.origin).strip(), info["commit"])
        self.assertEqual(git("rev-parse","main",cwd=self.origin).strip(), self.main)
        self.assertIsNone(info["url"])
        self.assertTrue((self.folder/"publish.json").exists())

    def test_discard_keeps_unfinished_edits_and_spares_published_branch(self):
        state, _ = self.implement(["HYVÄKSYTTY"])
        work, branch = Path(state["polku"]), state["haara"]
        old = d.base_tree(state)
        (work/"uusi.py").write_text("kesken = True\n", encoding="utf-8")
        kept = d.discard(self.folder)
        saved = (kept/"muutokset.diff").read_text(encoding="utf-8")
        self.assertIn("+    return 2", saved)
        self.assertIn("+kesken = True", saved)
        self.assertFalse(work.exists() or old.exists())
        self.assertEqual(git("branch","--list",branch,cwd=self.repo), "")
        self.assertEqual(git("rev-parse","main",cwd=self.repo).strip(), self.main)
        self.assertIsNone(d.load(self.folder))
        # The same proposal can be implemented again. Once it is on GitHub, nothing is removed.
        state, _ = self.implement(["HYVÄKSYTTY"])
        with patch.object(d, "gh", lambda: None):
            d.publish(self.folder)
        (self.folder/"publish.json").unlink()
        with self.assertRaises(RuntimeError):
            d.discard(self.folder)
        self.assertTrue(Path(state["polku"]).exists())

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
