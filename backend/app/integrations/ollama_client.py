"""Primary translation engine: TranslateGemma served via Ollama.

TranslateGemma expects a specific instruction template (see prompt below) --
deviating from it degrades output quality, so keep this format exact.
"""

from ollama import Client
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_LANGUAGE_NAMES = {
    "hi": "Hindi",
    "ta": "Tamil",
    "kn": "Kannada",
    "te": "Telugu",
    "en": "English",
}

PROMPT_TEMPLATE = (
    "You are a professional {source_name} ({source_code}) to {target_name} "
    "({target_code}) translator. Your goal is to accurately convey the meaning "
    "and nuances of the original text while adhering to {target_name} grammar, "
    "vocabulary, and cultural sensitivities.\n"
    "Produce only the {target_name} translation, without any additional "
    "explanations or commentary. Please translate the following {source_name} "
    "text into {target_name}:\n\n\n{text}"
)


def _client() -> Client:
    return Client(host=f"http://{settings.ollama_host}:{settings.ollama_port}")


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
def translate(text: str, source_lang: str, target_lang: str, glossary_context: str = "") -> str:
    """Translate `text` from source_lang to target_lang using the local model.

    Raises on failure after retries; caller (translation_service) is
    responsible for falling back to Gemini/OpenAI.
    """
    prompt = PROMPT_TEMPLATE.format(
        source_name=_LANGUAGE_NAMES.get(source_lang, source_lang),
        source_code=source_lang,
        target_name=_LANGUAGE_NAMES.get(target_lang, target_lang),
        target_code=target_lang,
        text=text,
    )
    if glossary_context:
        prompt = f"{glossary_context}\n\n{prompt}"

    response = _client().generate(model=settings.ollama_model, prompt=prompt)
    translated = response["response"].strip()

    if not translated:
        raise ValueError("Ollama returned an empty translation")

    logger.info("ollama_translate_success", chars_in=len(text), chars_out=len(translated))
    return translated
