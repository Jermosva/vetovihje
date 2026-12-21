"""Optional Gemini reviewer. No file or tool access."""
import os
import re


def review(prompt):
    from google import genai
    model=os.environ.get("VETO_GEMINI_MODEL","")
    if not re.fullmatch(r"gemini-[a-zA-Z0-9._-]+",model):
        raise ValueError("Valitse Gemini-malli Google AI Studiosta.")
    try:
        with genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                          http_options={"timeout":180000}) as client:
            response=client.models.generate_content(model=model,contents=prompt)
            return (response.text or "").strip()
    except Exception:
        raise RuntimeError("Gemini-kutsu epäonnistui. Tarkista malli, API-avain ja kiintiö.") from None
