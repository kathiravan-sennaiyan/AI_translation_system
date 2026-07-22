"""Detects names, dates, amounts, and reference numbers before translation.

Placeholders are masked prior to translation and restored/transliterated
afterward, rather than being passed through the translation model -- this
keeps proper nouns and figures accurate regardless of translation quality.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

import spacy

_DATE_RE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b")
_AMOUNT_RE = re.compile(r"(?:Rs\.?|₹)\s?[\d,]+(?:\.\d+)?")
_PARCEL_RE = re.compile(r"\b(?:Khasra|Khata)\s*No\.?\s*[\d/]+\b", re.IGNORECASE)


@dataclass
class Placeholder:
    type: str  # name | date | amount | parcel_number
    span: tuple[int, int]
    value: str


@lru_cache
def _nlp():
    # In production, swap for a fine-tuned legal/Indic NER model.
    return spacy.load("en_core_web_sm")


def detect_placeholders(text: str) -> list[Placeholder]:
    placeholders: list[Placeholder] = []

    for match in _DATE_RE.finditer(text):
        placeholders.append(Placeholder("date", match.span(), match.group()))

    for match in _AMOUNT_RE.finditer(text):
        placeholders.append(Placeholder("amount", match.span(), match.group()))

    for match in _PARCEL_RE.finditer(text):
        placeholders.append(Placeholder("parcel_number", match.span(), match.group()))

    doc = _nlp()(text)
    for ent in doc.ents:
        if ent.label_ in {"PERSON", "ORG", "GPE"}:
            placeholders.append(Placeholder("name", (ent.start_char, ent.end_char), ent.text))

    placeholders.sort(key=lambda p: p.span[0])
    return placeholders


def mask_text(text: str, placeholders: list[Placeholder]) -> tuple[str, dict[str, str]]:
    """Replace each placeholder span with a stable token, return the masked
    text plus a token -> original-value map for later restoration."""
    masked = text
    token_map: dict[str, str] = {}
    # Replace from the end so earlier spans stay valid as we mutate the string.
    for i, ph in enumerate(reversed(placeholders)):
        token = f"__PH_{len(placeholders) - i - 1}__"
        start, end = ph.span
        masked = masked[:start] + token + masked[end:]
        token_map[token] = ph.value
    return masked, token_map
