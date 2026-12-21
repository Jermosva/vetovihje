"""Optional Gemini reviewer for the free API tier. No file or tool access.

A Google AI Studio key from a project without billing stays on the free tier: Google
rejects calls over the free quota instead of charging. Free-tier prompts may be used
to improve Google's products, so only send material you are willing to share.
"""
import os
import re

MODEL = None


def flash(names):
    """Newest stable Flash model, which the free tier includes."""
    stable = [n for n in names if re.fullmatch(r"gemini-\d+(\.\d+)?-flash", n)]
    pool = stable or [n for n in names if "flash" in n and not re.search(r"image|tts|audio|live|embed", n)]
    if not pool:
        raise ValueError("Gemini Flash -mallia ei löytynyt.")
    return max(pool, key=lambda n: float(re.search(r"\d+(?:\.\d+)?", n)[0]))


def model(client):
    global MODEL
    MODEL = MODEL or os.environ.get("VETO_GEMINI_MODEL") or flash(
        [m.name.removeprefix("models/") for m in client.models.list()
         if "generateContent" in (getattr(m, "supported_actions", None) or [])])
    if not re.fullmatch(r"gemini-[a-zA-Z0-9._-]+", MODEL):
        raise ValueError("Virheellinen Gemini-mallin tunnus.")
    return MODEL


def review(prompt):
    from google import genai
    try:
        with genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options={"timeout":180000}) as client:
            response = client.models.generate_content(model=model(client), contents=prompt)
            return (response.text or "").strip()
    except Exception as err:
        if "429" in str(err) or "RESOURCE_EXHAUSTED" in str(err):
            raise RuntimeError("Gemini: ilmaistason kiintiö on täynnä. Yritä myöhemmin uudelleen.") from None
        raise RuntimeError("Gemini-kutsu epäonnistui. Tarkista API-avain ja verkkoyhteys.") from None


def smoke():
    answer = review("Reply only OK")
    print(f"Gemini vastasi mallilla {MODEL}: {answer}")
    if answer.strip(" .") != "OK":
        raise SystemExit("Odottamaton vastaus.")


if __name__ == "__main__":
    smoke()
