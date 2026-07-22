"""Parses an uploaded DOCX into ordered, position-aware segments.

Each returned segment carries enough `position_meta` to let the rendering
service later rebuild the document structure (paragraph index, table
coordinates, style name) without needing the original file at render time.
"""

from dataclasses import dataclass, field
from typing import Any

import docx
from docx.document import Document as DocxDocument
from docx.table import Table


@dataclass
class ParsedSegment:
    segment_index: int
    segment_type: str  # clause | paragraph | table_cell | heading
    source_text: str
    position_meta: dict[str, Any] = field(default_factory=dict)


def _classify_paragraph(style_name: str, text: str) -> str:
    if style_name and style_name.lower().startswith("heading"):
        return "heading"
    # crude clause detector: legal clauses commonly start with a number + period
    stripped = text.strip()
    if stripped[:3].rstrip(".").isdigit():
        return "clause"
    return "paragraph"


def parse_docx(file_path: str) -> list[ParsedSegment]:
    document: DocxDocument = docx.Document(file_path)
    segments: list[ParsedSegment] = []
    index = 0

    for block_index, block in enumerate(document.element.body):
        tag = block.tag.split("}")[-1]

        if tag == "p":
            para = next(p for p in document.paragraphs if p._p is block)
            text = para.text.strip()
            if not text:
                continue
            segments.append(
                ParsedSegment(
                    segment_index=index,
                    segment_type=_classify_paragraph(para.style.name, text),
                    source_text=text,
                    position_meta={
                        "kind": "paragraph",
                        "block_index": block_index,
                        "style": para.style.name,
                    },
                )
            )
            index += 1

        elif tag == "tbl":
            table = next(t for t in document.tables if t._tbl is block)
            index = _parse_table(table, block_index, index, segments)

    return segments


def _parse_table(
    table: Table, block_index: int, start_index: int, segments: list[ParsedSegment]
) -> int:
    index = start_index
    for row_idx, row in enumerate(table.rows):
        for col_idx, cell in enumerate(row.cells):
            text = cell.text.strip()
            if not text:
                continue
            segments.append(
                ParsedSegment(
                    segment_index=index,
                    segment_type="table_cell",
                    source_text=text,
                    position_meta={
                        "kind": "table_cell",
                        "block_index": block_index,
                        "row": row_idx,
                        "col": col_idx,
                    },
                )
            )
            index += 1
    return index
