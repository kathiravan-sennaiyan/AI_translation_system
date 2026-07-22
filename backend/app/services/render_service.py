"""Rebuilds the translated document's layout and renders a Unicode PDF.

Uses an HTML/CSS intermediate representation (via Jinja2 + WeasyPrint)
rather than trying to write translated text directly back into DOCX XML --
this gives much more reliable control over Devanagari/Tamil/Kannada/Telugu
font rendering and text reflow.
"""

import os
import uuid

from jinja2 import Environment, select_autoescape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from weasyprint import HTML

from app.core.config import settings
from app.models.segment import Segment
from app.models.translation import Translation

_FONT_BY_LANGUAGE = {
    "hi": "Noto Sans Devanagari",
    "ta": "Noto Sans Tamil",
    "kn": "Noto Sans Kannada",
    "te": "Noto Sans Telugu",
}

_TEMPLATE = """
<html>
<head>
<style>
  @page { size: A4; margin: 2.5cm; }
  body { font-family: "{{ font_family }}", sans-serif; font-size: 12pt; line-height: 1.6; }
  .heading { font-weight: bold; font-size: 14pt; margin-top: 1.2em; }
  .clause { margin: 0.6em 0; }
  table { border-collapse: collapse; width: 100%; margin: 1em 0; }
  td, th { border: 1px solid #999; padding: 6px; text-align: left; }
</style>
</head>
<body>
{% for block in blocks %}
  {% if block.type == "heading" %}
    <div class="heading">{{ block.text }}</div>
  {% elif block.type == "table_row" %}
    <table><tr>{% for cell in block.cells %}<td>{{ cell }}</td>{% endfor %}</tr></table>
  {% else %}
    <div class="clause">{{ block.text }}</div>
  {% endif %}
{% endfor %}
</body>
</html>
"""

_env = Environment(autoescape=select_autoescape())
_template = _env.from_string(_TEMPLATE)


async def _fetch_ordered_segments(db: AsyncSession, document_id: uuid.UUID) -> list[dict]:
    stmt = (
        select(Segment, Translation)
        .join(Translation, Translation.segment_id == Segment.id)
        .where(Segment.document_id == document_id)
        .order_by(Segment.segment_index)
    )
    result = await db.execute(stmt)
    blocks = []
    for segment, translation in result.all():
        if segment.segment_type == "heading":
            blocks.append({"type": "heading", "text": translation.target_text})
        elif segment.segment_type == "table_cell":
            blocks.append(
                {
                    "type": "table_row",
                    "cells": [translation.target_text],
                    "row": segment.position_meta.get("row"),
                }
            )
        else:
            blocks.append({"type": "clause", "text": translation.target_text})
    return blocks


async def render_document(db: AsyncSession, document_id: uuid.UUID, target_language: str) -> str:
    blocks = await _fetch_ordered_segments(db, document_id)
    font_family = _FONT_BY_LANGUAGE.get(target_language, "Noto Sans")

    html_content = _template.render(blocks=blocks, font_family=font_family)

    output_dir = os.path.join(settings.storage_dir, str(document_id))
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"translated_{target_language}.pdf")

    HTML(string=html_content).write_pdf(output_path)
    return output_path
