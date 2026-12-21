import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import coordinator as c
from ai_team import jobs


class Jobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = patch.object(jobs, "RUNS", Path(tmp.name))
        runs.start()
        self.addCleanup(runs.stop)
        self.folder = jobs.new_run(tehtava="Testitehtävä")

    def test_runs_and_decisions(self):
        (jobs.RUNS/"ui").mkdir()
        self.assertEqual(jobs.runs(), [self.folder])
        (self.folder/"decision.json").write_text('{"tila": "Hylkää", "aika": "x"}', encoding="utf-8")
        jobs.decide(self.folder, "muutospyyntö", palaute="Lisää testi")
        self.assertEqual([d["tila"] for d in jobs.decisions(self.folder)], ["Hylkää","muutospyyntö"])
        self.assertEqual(jobs.events(self.folder)[-1]["sisalto"], "Lisää testi")

    def test_worker_reports_success_and_error(self):
        def ok(folder, job, call, stop):
            jobs.log(folder, "työ "+job["x"])
        def fail(folder, job, call, stop):
            raise RuntimeError("rikki")
        for kind, func, state in (("testi", ok, "valmis"), ("julkaisu", fail, "virhe")):
            (self.folder/"job.json").write_text(json.dumps({"tyo":kind,"x":"1"}), encoding="utf-8")
            with patch.dict(jobs.TASKS, {kind: func}):
                jobs.main(self.folder)
            self.assertEqual(jobs.raw_status(self.folder)["tila"], state)
        self.assertIn("työ 1", [e["teksti"] for e in jobs.events(self.folder)])
        self.assertIn("rikki", jobs.raw_status(self.folder)["virhe"])

    def test_stop_kills_process_tree(self):
        proc = subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])
        self.addCleanup(proc.kill)
        jobs.set_status(self.folder, tila="käynnissä", pid=proc.pid, alku=jobs.now())
        self.assertTrue(jobs.running(self.folder))
        jobs.stop(self.folder)
        proc.wait(10)
        self.assertFalse(jobs.alive(proc.pid))
        self.assertEqual(jobs.status(self.folder)["tila"], "keskeytetty")
        self.assertTrue((self.folder/"STOP").exists())

    def test_dead_worker_is_detected(self):
        jobs.set_status(self.folder, tila="käynnissä", pid=999999, alku=jobs.now())
        self.assertEqual(jobs.status(self.folder)["tila"], "keskeytynyt")

    def test_start_runs_real_worker(self):
        (self.folder/"input.txt").write_text("Tehtävä\n# Pelaajamallin paikallinen auditointi", encoding="utf-8")
        jobs.start(self.folder, "palaute", palaute="x").wait(30)
        # No discussion.json yet, so the worker must fail cleanly instead of hanging.
        self.assertEqual(jobs.status(self.folder)["tila"], "virhe")
        with self.assertRaises(RuntimeError):
            jobs.set_status(self.folder, tila="käynnissä", pid=None, alku=jobs.now())
            jobs.start(self.folder, "testi")

    def test_guard_blocks_secrets(self):
        with self.assertRaises(ValueError):
            jobs.guard('api_key = "abcdefghijklmnop"')
        with patch.object(c, "gitleaks", lambda: None), self.assertRaises(RuntimeError):
            jobs.guard("tavallinen teksti")
        if c.gitleaks():
            jobs.guard("tavallinen teksti")
            with self.assertRaises(ValueError):
                jobs.guard("aws = AKIA"+"QWERTYUIOPASDFGH")

    def test_tracked_call_logs_answers(self):
        with patch.object(jobs, "guard", lambda text: None):
            answer = jobs.tracked(self.folder, lambda n, p: "vastaus "+n)("codex", "kysymys")
        self.assertEqual(answer, "vastaus codex")
        self.assertEqual(jobs.events(self.folder)[-1]["sisalto"], "vastaus codex")
