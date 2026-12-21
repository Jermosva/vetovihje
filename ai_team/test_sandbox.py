import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch
from ai_team import google_review, sandbox


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = ('{"polku": "%s"}' % self.path).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


FETCH = "import requests, sys; print(requests.get(sys.argv[1], params={'kausi': 2027}).json()['polku'])"


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root/"src"
        self.src.mkdir()
        (self.src/"malli.py").write_text("print('malli')\n", encoding="utf-8")

    def test_docker_command_is_isolated(self):
        seen = []
        def execute(cmd, cwd, timeout, env, container=None):
            seen.append((cmd, env))
            return 0, "tuloste\n"+sandbox.MARK+"kirjanpito.json\n[1]\n"
        with patch.object(sandbox, "ready", lambda: ("docker", "Docker 29")), \
                patch.object(sandbox, "image", lambda exe: "vetovihje-testi:x"), \
                patch.object(sandbox, "execute", execute), \
                patch.dict("os.environ", {"ODDS_API_KEY": "salainen"}):
            code, out, files = sandbox.run(["malli.py"], self.src, 60, outputs=("kirjanpito.json",),
                                           cache=self.root, now="2026-10-06T15:29:00+00:00")
        cmd, env = seen[0]
        self.assertEqual((code, out.strip(), files), (0, "tuloste", {"kirjanpito.json": "[1]\n"}))
        joined = " ".join(cmd)
        for flag in ("--network none", "--read-only", "--cap-drop ALL", "--user 65534:65534",
                     "no-new-privileges", ":/src:ro", ":/cache:ro", "VETO_HTTP=replay"):
            self.assertIn(flag, joined)
        self.assertNotIn("salainen", joined)
        self.assertNotIn("ODDS_API_KEY", env)

    def test_refuses_without_docker_or_permission(self):
        with patch.object(sandbox, "ready", lambda: (None, "Docker puuttuu.")):
            with self.assertRaises(sandbox.Missing):
                sandbox.run(["malli.py"], self.src, 60)
            code, out, _ = sandbox.run(["malli.py"], self.src, 60, allow_host=True)
        self.assertEqual((code, out.strip()), (0, "malli"))

    def test_record_then_replay_offline(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/schedule"
        cache = self.root/"http"
        code, out = sandbox.record(["-c", FETCH, url], self.src, cache, 60)
        self.assertEqual((code, out.strip()), (0, "/schedule?kausi=2027"))
        server.shutdown()
        server.server_close()
        with patch.object(sandbox, "ready", lambda: (None, "")):
            code, out, _ = sandbox.run(["-c", FETCH, url], self.src, 60, cache=cache, allow_host=True)
            self.assertEqual((code, out.strip()), (0, "/schedule?kausi=2027"))
            code, out, _ = sandbox.run(["-c", FETCH, url+"2"], self.src, 60, cache=cache, allow_host=True)
        self.assertNotEqual(code, 0)
        self.assertIn("Offline-tila", out)

    def test_frozen_clock(self):
        script = "from datetime import datetime, timezone; print(datetime.now(timezone.utc).isoformat())"
        with patch.object(sandbox, "ready", lambda: (None, "")):
            _, out, _ = sandbox.run(["-c", script], self.src, 60, now="2026-10-06T15:29:00+00:00",
                                    allow_host=True)
        self.assertEqual(out.strip(), "2026-10-06T15:29:00+00:00")

    def test_selftest_reads_container_result(self):
        line = "verkko=estetty;kayttaja=65534;projekti=vain luku;avaimia=0"
        with patch.object(sandbox, "run", lambda *a, **k: (0, line+"\n", {})):
            self.assertTrue(all(ok for ok, _ in sandbox.selftest().values()))
        with patch.object(sandbox, "run", lambda *a, **k: (0, line.replace("estetty", "auki"), {})):
            self.assertFalse(sandbox.selftest()["Verkko"][0])

    def test_gemini_picks_newest_stable_flash(self):
        names = ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-image",
                 "gemini-3.0-flash-preview"]
        self.assertEqual(google_review.flash(names), "gemini-2.5-flash")
        self.assertEqual(google_review.flash(["gemini-3.0-flash-preview", "gemini-2.5-pro"]),
                         "gemini-3.0-flash-preview")
        with self.assertRaises(ValueError):
            google_review.flash(["gemini-2.5-pro"])
