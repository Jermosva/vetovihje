"""Offline helpers for model comparisons. Python imports this module at startup.

VETO_HTTP=record saves every requests response under VETO_HTTP_DIR, VETO_HTTP=replay
serves them back without network and refuses anything that was not recorded.
VETO_NOW freezes datetime.now() so date-window logic sees the snapshot's moment.
"""
import os


def _freeze(moment):
    import datetime as dt
    fixed = dt.datetime.fromisoformat(moment.replace("Z", "+00:00"))

    class Frozen(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz else fixed.astimezone().replace(tzinfo=None)

        @classmethod
        def utcnow(cls):
            return fixed.astimezone(dt.timezone.utc).replace(tzinfo=None)

    dt.datetime = Frozen


def _http(mode, folder):
    import hashlib
    import json
    from base64 import b64decode, b64encode
    from pathlib import Path
    import requests
    from requests.structures import CaseInsensitiveDict

    folder = Path(folder)
    original = requests.sessions.Session.request

    def request(self, method, url, params=None, **kwargs):
        full = requests.Request(method, url, params=params).prepare().url
        path = folder/(hashlib.sha256(f"{method.upper()} {full}".encode()).hexdigest()+".json")
        if mode == "record":
            response = original(self, method, url, params=params, **kwargs)
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"url":full,"status":response.status_code,
                                        "type":response.headers.get("content-type",""),
                                        "body":b64encode(response.content).decode()}), encoding="utf-8")
            return response
        if not path.exists():
            raise requests.ConnectionError("Offline-tila: vastausta ei ole tallennettu: "+full)
        saved = json.loads(path.read_text(encoding="utf-8"))
        response = requests.models.Response()
        response.status_code, response.url = saved["status"], saved["url"]
        response.headers = CaseInsensitiveDict({"content-type": saved["type"]})
        response._content = b64decode(saved["body"])
        response.encoding = requests.utils.get_encoding_from_headers(response.headers) or "utf-8"
        return response

    requests.sessions.Session.request = request


if os.getenv("VETO_NOW"):
    _freeze(os.environ["VETO_NOW"])
if os.getenv("VETO_HTTP") in ("record", "replay"):
    _http(os.environ["VETO_HTTP"], os.environ["VETO_HTTP_DIR"])
