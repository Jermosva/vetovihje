import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
import coordinator as c
from ai_team import chat
from ai_team.audit import ROOT

KEY = 'api_key = "'+"abcdefghijklmnop"+'"'


def block_secrets(text):
    if c.SECRET.search(text):
        raise ValueError("salaisuus")


class Models:
    """Scripted answers. Records every prompt and the session it was sent to."""
    def __init__(self, **answers):
        self.answers = {n:list(a) for n,a in answers.items()}
        self.calls = []

    def __call__(self, name, session, prompt):
        self.calls.append((name,session,prompt))
        answer = self.answers[name].pop(0) if self.answers.get(name) else f"{name} vastaa {len(self.calls)}"
        if isinstance(answer,Exception):
            raise answer
        return answer, {"id":(session or {}).get("id") or f"{name}-{len(self.calls)}"}, {
            "uudet":10,"välimuisti":5,"vastaus":2}

    def names(self):
        return [n for n,_,_ in self.calls]


class ChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = chat.Project()
        cls.map = cls.project.map()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.said = []
        report = patch.object(chat,"latest_report",lambda: ("Ajo X\n🟢 Yhteenveto","# Raportti"))
        report.start()
        self.addCleanup(report.stop)

    def chat(self, models, folder="a", **options):
        options.setdefault("project",self.project)
        return chat.Chat(self.root/folder,call=models,guard=block_secrets,say=self.said.append,**options)

    def test_map_covers_project_without_code(self):
        source = sum(map(len,self.project.texts.values()))
        self.assertLess(len(self.map),source/10)
        for part in ("## pelaajamalli.py","paivita_varjo(ennusteet, kambi)","## sovellus.js",
                     "vetovihje.yml ajaa järjestyksessä: tarkista_tulokset.py","kirjanpito.json ("):
            self.assertIn(part,self.map)
        self.assertNotIn("return ",self.map)
        self.assertNotIn(".env",self.map)

    def test_reads_only_tracked_source(self):
        code = self.project.read("pelaajamalli.py:paivita_varjo")
        self.assertIn("def paivita_varjo",code)
        self.assertNotIn("def tulosta_ennakko",code)
        self.assertTrue(self.project.read("pelaajamalli.py:1-3").startswith("rivit 1-3/"))
        for path in (".env","../x.py","kirjanpito.json",".ai-runs/ui/x.py",str(ROOT/"malli.py"),
                     ".github/workflows/vetovihje.yml"):
            self.assertIn("ei voi lukea",self.project.read(path),path)
        whole = self.project.read("pelaajamalli.py")
        self.assertLess(len(whole),chat.READ_CHARS+200)
        self.assertRegex(whole,r"Loput: LUE: pelaajamalli\.py:\d+-\d+")
        self.assertIn("pelaajamalli.py:",self.project.search("DEF PAIVITA_VARJO"))
        with self.assertRaises(ValueError):
            chat.Project([".env"])
        self.assertEqual(list(chat.Project(["malli.py"]).texts),["malli.py"])

    def test_every_source_file_passes_filter_after_redaction(self):
        for path in self.project.texts:
            self.assertIsNone(c.SECRET.search(chat.redact(self.project.texts[path])),path)
        text = "a = 1\n"+KEY+"\nb = 2"
        self.assertEqual(chat.redact(text),"a = 1\n"+chat.HIDDEN+"\nb = 2")

    def test_later_messages_send_only_new_content(self):
        models = Models()
        talk = self.chat(models)
        talk.turn("Mitä projekti tekee?")
        talk.turn("Entä malli?")
        self.assertEqual(models.names(),["claude","codex","codex","claude"])
        for _,session,prompt in models.calls[:2]:
            self.assertIsNone(session)
            self.assertIn(self.map,prompt)
            self.assertIn("Mitä projekti tekee?",prompt)
        self.assertIn("claude vastaa 1",models.calls[1][2])
        # Later turns resume the session: no map, rules or messages already seen.
        self.assertEqual(models.calls[2][1:],({"id":"codex-2"},"[käyttäjä]\nEntä malli?"))
        self.assertEqual(models.calls[3][1:],({"id":"claude-1"},
            "[codex]\ncodex vastaa 2\n\n[käyttäjä]\nEntä malli?\n\n[codex]\ncodex vastaa 3"))
        self.assertIn("2 kutsua, 20 uutta",talk.usage())

    def test_continues_from_disk(self):
        self.chat(Models()).turn("Ensimmäinen")
        models = Models()
        self.chat(models).turn("Toinen")
        self.assertEqual(models.calls[0][1],{"id":"codex-2"})
        self.assertNotIn("Projektikartta",models.calls[0][2])

    def test_one_model_and_catch_up(self):
        models = Models()
        talk = self.chat(models)
        talk.turn("Claude, tarkista malli")
        talk.turn("@codex mitä mieltä olet?")
        self.assertEqual(models.names(),["claude","codex"])
        self.assertIn("claude vastaa 1",models.calls[1][2])
        for text, name in (("Codex: hei","codex"),("Claude ja Codex, hei",None),("Claude, Codex, hei",None),
                           ("@claude ja @codex hei",None),("Clauden vastaus oli hyvä",None),("Hei",None)):
            self.assertEqual(chat.addressed(text),name,text)

    def test_code_is_fetched_on_request(self):
        models = Models(claude=["LUE: `pelaajamalli.py:paivita_varjo`\n- HAE: tallenna_varjo\nLUE: .env","Valmis."])
        talk = self.chat(models)
        talk.turn("Claude, miten varjo päivittyy?")
        sent = models.calls[1][2]
        self.assertIn("def paivita_varjo",sent)
        self.assertIn("--- HAE: tallenna_varjo ---",sent)
        self.assertIn("--- LUE: .env ---\nTiedostoa ei voi lukea",sent)
        self.assertNotIn("Projektikartta",sent)
        self.assertEqual([m["teksti"] for m in talk.messages],["Claude, miten varjo päivittyy?","Valmis."])

    def test_fetch_limit(self):
        models = Models(claude=["LUE: malli.py"]*chat.FETCHES+["LUE: malli.py\nVastaus."])
        talk = self.chat(models)
        talk.turn("Claude, lue")
        self.assertEqual(len(models.calls),chat.FETCHES+1)
        self.assertIn("viimeinen haku",models.calls[-1][2])
        self.assertEqual(talk.messages[-1]["teksti"],"Vastaus.")

    def test_filtered_part_is_not_sent(self):
        project = chat.Project(["malli.py","hae_sarjat.py"])
        with patch.object(chat,"redact",lambda t: t):
            text = self.chat(Models(),project=project).fetch([("LUE","hae_sarjat.py"),("LUE","malli.py:1-5")],False)
        self.assertIn("--- LUE: hae_sarjat.py ---\nEi lähetetty",text)
        self.assertIn("rivit 1-5/",text)

    def test_models_can_discuss_within_limit(self):
        models = Models(claude=["Kysymys?\n**JATKA**","Selvä."],codex=["Vastaus.\nJATKA"])
        talk = self.chat(models)
        talk.turn("Claude, keskustele Codexin kanssa")
        self.assertEqual(models.names(),["claude","codex","claude"])
        self.assertEqual(talk.messages[1]["teksti"],"Kysymys?")
        models = Models(claude=["x\nJATKA"]*9,codex=["y\nJATKA"]*9)
        self.chat(models,"b",rounds=2).turn("Hei")
        self.assertEqual(len(models.calls),4)

    def test_lost_and_long_sessions_restart_with_recap(self):
        models = Models(codex=["Ok.",RuntimeError("no rollout found for thread id x")])
        talk = self.chat(models)
        talk.turn("Ensimmäinen kysymys")
        talk.turn("Codex, toinen kysymys")
        name, session, prompt = models.calls[-1]
        self.assertEqual((name,session),("codex",None))
        for part in ("# Projektikartta","# Keskustelu tähän asti","Ensimmäinen kysymys","claude vastaa 1",
                     "# Uudet viestit\n\n[käyttäjä]\nCodex, toinen kysymys"):
            self.assertIn(part,prompt)
        talk.state["istunnot"]["claude"]["merkit"] = chat.SESSION_CHARS+1
        talk.turn("Claude, kolmas")
        self.assertIsNone(models.calls[-1][1])
        self.assertLess(talk.state["istunnot"]["claude"]["merkit"],chat.SESSION_CHARS)

    def test_other_model_answers_when_one_fails(self):
        models = Models(claude=[RuntimeError("käyttöraja täynnä")])
        talk = self.chat(models)
        talk.turn("Hei")
        self.assertEqual([m["kuka"] for m in talk.messages],["käyttäjä","codex"])
        self.assertTrue(any("käyttöraja täynnä" in s for s in self.said))
        talk.turn("Claude, uudestaan")
        self.assertIn("codex vastaa 2",models.calls[-1][2])

    def test_changed_file_updates_map(self):
        models = Models()
        talk = self.chat(models)
        talk.turn("Claude, hei")
        talk.state["istunnot"]["claude"]["tiedostot"] = {**self.project.hashes,"malli.py":"vanha","poistettu.py":"x"}
        talk.turn("Claude, jatka")
        prompt = models.calls[-1][2]
        self.assertIn("## malli.py",prompt)
        self.assertNotIn("## pelaajamalli.py",prompt)
        self.assertIn("Ei enää luettavissa: poistettu.py",prompt)

    def test_secrets_are_not_sent_or_saved(self):
        models = Models(claude=[KEY,"\x1b[2Jok"])
        talk = self.chat(models)
        with self.assertRaises(ValueError):
            talk.turn(KEY)
        self.assertEqual((models.calls,talk.messages),([],[]))
        talk.turn("Claude, hei")
        self.assertEqual(len(talk.messages),1)
        self.assertFalse(any("abcdefgh" in s for s in self.said))
        talk.turn("Claude, uudestaan")
        self.assertEqual(talk.messages[-1]["teksti"],"[2Jok")

    def test_answer_that_gitleaks_refuses_does_not_block_the_chat(self):
        def guard(text):
            if "GITLEAKS" in text:
                raise ValueError("Gitleaks löysi mahdollisen salaisuuden")
        models = Models(claude=["esimerkki GITLEAKS"])
        talk = chat.Chat(self.root/"a",self.project,call=models,guard=guard,say=self.said.append)
        talk.turn("Hei")
        self.assertEqual([m["kuka"] for m in talk.messages],["käyttäjä","codex"])
        talk.turn("Codex, jatka")
        self.assertEqual(models.names(),["claude","codex","codex"])

    def test_commands_keep_restrictions(self):
        seen = []
        def run(args, cwd, prompt=None, timeout=300, explain=None):
            seen.append((args,Path(cwd)))
            if "features" in args:
                return "shell_tool stable true\nunified_exec stable true"
            if args[0] == "claude":
                return json.dumps({"result":"ok","session_id":"s1","usage":{"input_tokens":2,
                    "cache_creation_input_tokens":7,"cache_read_input_tokens":90,"output_tokens":3}})
            total = 100*len([1 for a,_ in seen if a[0] == "codex" and "exec" in a])
            return "\n".join(map(json.dumps,[{"type":"thread.started","thread_id":"t1"},
                {"type":"item.completed","item":{"type":"agent_message","text":"Tarkistan"}},
                {"type":"item.completed","item":{"type":"agent_message","text":"ok"}},
                {"type":"turn.completed","usage":{"input_tokens":total,"cached_input_tokens":total//2,
                                                  "output_tokens":total//10}}]))
        c.codex_switches.cache_clear()
        self.addCleanup(c.codex_switches.cache_clear)
        with patch.object(c,"run",run), patch.object(c,"cli",lambda n: [n]), \
                patch.object(chat,"DESK",self.root/"desk"):
            answer, session, used = chat.send("claude",None,"x")
            self.assertEqual((answer,session,used),("ok",{"id":"s1"},{"uudet":9,"välimuisti":90,"vastaus":3}))
            chat.send("claude",session,"x")
            answer, session, used = chat.send("codex",None,"x")
            self.assertEqual((answer,used),("ok",{"uudet":50,"välimuisti":50,"vastaus":10}))
            # Codex reports a running total, so the second call must show only its own share.
            self.assertEqual(chat.send("codex",session,"x")[2],used)
        calls = [a for a,_ in seen if "features" not in a]
        for args in calls[:2]:
            self.assertEqual(args[args.index("--tools")+1],"")
            self.assertTrue({"--strict-mcp-config","--restricted","--safe-mode"} <= set(args))
        self.assertIn("--session-id",calls[0])
        self.assertEqual(calls[1][-2:],["--resume","s1"])
        for args in calls[2:]:
            self.assertEqual(args[args.index("--sandbox")+1],"read-only")
            self.assertIn('approval_policy="never"',args)
            self.assertEqual(args[args.index("shell_tool")-1],"--disable")
            self.assertNotIn("apps",args)
        self.assertEqual(calls[3][-3:],["resume","t1","-"])
        self.assertTrue(all(cwd == self.root/"desk" for a,cwd in seen if "features" not in a))
        self.assertFalse(chat.develop.TREES.resolve().is_relative_to(ROOT))

    def test_error_text_from_cli_output(self):
        self.assertEqual(chat.claude_error('{"is_error":true,"result":"Raja täynnä"}'),"Raja täynnä")
        self.assertIsNone(chat.claude_error("muu"))
        self.assertEqual(chat.codex_error('{"type":"error","message":"a"}\nroska\n'
                                          '{"type":"turn.failed","error":{"message":"Raja"}}'),"Raja")

    def test_terminal_loop(self):
        def play(models, *lines):
            script = iter(lines)
            def read():
                try:
                    return next(script)
                except StopIteration:
                    raise EOFError from None
            self.said.clear()
            with patch.object(chat,"CHATS",self.root/"chats"):
                chat.main(None,2,read,self.said.append,call=models,guard=block_secrets)
            return "\n".join(self.said)
        self.assertIn("Tuntematon komento",play(Models(),"Claude, moi","/uusi","Claude, toinen","/outo","/apua","/kulutus"))
        models = Models()
        text = play(models,"/keskustelut","/jatka 9","/jatka 2","Claude, jatkuuko?","lopeta","Claude, ei enää")
        self.assertIn("Jatketaan",text)
        self.assertIn("Anna numero",text)
        self.assertEqual(len(models.calls),1)
        self.assertEqual(models.calls[0][1],{"id":"claude-1"})
        self.assertEqual(len(list((self.root/"chats").iterdir())),2)

    def test_command_line(self):
        with patch.object(chat,"main",return_value=0) as main:
            for args, files in ((["--all","--chat"],None),(["--chat"],c.FILES),(["--chat","--files","malli.py"],["malli.py"])):
                with patch("sys.argv",["coordinator.py",*args]):
                    self.assertEqual(c.main(),0)
                self.assertEqual(main.call_args.args,(files,2))
        for args in (["--all"],["--all","--files","malli.py","--chat"],["--chat","--offline"]):
            with patch("sys.argv",["coordinator.py",*args]), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    c.main()
