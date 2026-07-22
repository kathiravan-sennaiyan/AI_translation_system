"""First fallback translation engine: Google Gemini."""

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_LANGUAGE_NAMES = {"hi": "Hindi", "ta": "Tamil", "kn": "Kannada", "te": "Telugu", "en": "English"}

_configured = False


def _ensure_configured() -> None:
    global _configured
    if not _configured:
        genai.configure(api_key=settings.gemini_api_key)
        _configured = True


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=6))
def translate(text: str, source_lang: str, target_lang: str, glossary_context: str = "") -> str:
    _ensure_configured()
    model = genai.GenerativeModel(settings.gemini_model)

    target_name = _LANGUAGE_NAMES.get(target_lang, target_lang)
    prompt = (
        f"Translate the following legal document text from "
        f"{_LANGUAGE_NAMES.get(source_lang, source_lang)} to {target_name}. "
        f"Preserve all numbers, names, and dates exactly. "
        f"Return only the translation, no commentary.\n\n"
        f"{glossary_context}\n\nText:\n{text}"
    )

    response = model.generate_content(prompt)
    translated = (response.text or "").strip()

    if not translated:
        raise ValueError("Gemini returned an empty translation")

    logger.info("gemini_translate_success", chars_in=len(text), chars_out=len(translated))
    return translated
