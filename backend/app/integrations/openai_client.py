"""Final fallback translation engine: OpenAI."""

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_LANGUAGE_NAMES = {"hi": "Hindi", "ta": "Tamil", "kn": "Kannada", "te": "Telugu", "en": "English"}


def _client() -> OpenAI:
    return OpenAI(api_key=settings.openai_api_key)


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=6))
def translate(text: str, source_lang: str, target_lang: str, glossary_context: str = "") -> str:
    target_name = _LANGUAGE_NAMES.get(target_lang, target_lang)
    source_name = _LANGUAGE_NAMES.get(source_lang, source_lang)

    completion = _client().chat.completions.create(
        model=settings.openai_model,
        messages=[
            {
                "role": "system",
                "content": (
                    f"You are a professional legal translator from {source_name} to "
                    f"{target_name}. Preserve all numbers, names, and dates exactly. "
                    f"Return only the translation, no commentary."
                ),
            },
            {"role": "user", "content": f"{glossary_context}\n\n{text}"},
        ],
        temperature=0.2,
    )
    translated = (completion.choices[0].message.content or "").strip()

    if not translated:
        raise ValueError("OpenAI returned an empty translation")

    logger.info("openai_translate_success", chars_in=len(text), chars_out=len(translated))
    return translated
