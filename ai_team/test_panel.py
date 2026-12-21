import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ai_team import jobs

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None

APP = str(Path(__file__).resolve().parents[1]/"paneeli.py")
REPORT = ("# Yhteisarvio\n\n## Yhteenveto\n\n🟢 **Mitä tutkittiin?** Pelaajamallia.\n\n"
          "## Tekninen raportti\n\n## 1. Johtopäätös\n\nTekninen osa.\n\n"
          "## Keskustelu\n\n### Kierros 1 – codex\n\nArvio.\n")


@unittest.skipIf(AppTest is None, "Streamlit puuttuu. Aja python kaynnista.py test.")
class Panel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = patch.object(jobs, "RUNS", Path(tmp.name))
        runs.start()
        self.addCleanup(runs.stop)
        self.folder = jobs.new_run(tehtava="Auditoi V7")
        (self.folder/"report.md").write_text(REPORT, encoding="utf-8")

    def app(self):
        at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception, at.exception)
        return at

    def test_summary_is_markdown_and_actions_follow_state(self):
        at = self.app()
        shown = [m.value for m in at.markdown]
        self.assertIn("🟢 **Mitä tutkittiin?** Pelaajamallia.", shown)
        self.assertTrue(any("## 1. Johtopäätös" in m for m in shown))
        self.assertFalse(any("**" in t.value for t in at.text))
        buttons = {b.key: b.disabled for b in at.button if b.key}
        self.assertEqual(buttons, {"hyvaksy": False, "hylkaa": False, "muutokset": False,
                                   "testaa": True, "julkaise": True})

    def test_reject_saves_decision(self):
        at = self.app()
        at.button(key="hylkaa").click().run()
        at.text_area[0].set_value("Ei tarpeen")
        next(b for b in at.button if b.label == "Hylkää").click().run()
        self.assertFalse(at.exception, at.exception)
        self.assertEqual(jobs.decisions(self.folder)[-1]["perustelu"], "Ei tarpeen")

    def test_running_job_shows_progress_and_stop(self):
        jobs.set_status(self.folder, tila="käynnissä", tyo="toteutus", pid=None, alku=jobs.now())
        jobs.log(self.folder, "codex vastasi", "vastaus", "**Arvio** valmis")
        with patch.object(jobs, "stop") as stop:
            at = self.app()
            self.assertTrue(any(e.label.endswith("codex vastasi") for e in at.expander))
            self.assertTrue(at.button(key="hyvaksy").disabled)
            at.button(key="keskeyta").click().run()
        stop.assert_called_once_with(self.folder)

    def test_new_review_page_starts_job(self):
        at = self.app()
        at.sidebar.radio[0].set_value("Uusi katselmointi").run()
        self.assertFalse(at.exception, at.exception)
        with patch.object(jobs, "start") as start:
            next(b for b in at.button if b.label.startswith("Lähetä aineisto")).click().run()
        self.assertEqual(start.call_args.args[1], "katselmointi")
        self.assertEqual(at.sidebar.radio[0].value, "Ehdotukset")
        created = [p for p in jobs.runs() if p != self.folder][0]
        self.assertEqual(json.loads((created/"run.json").read_text(encoding="utf-8"))["nimet"][:2],
                         ["claude", "codex"])
