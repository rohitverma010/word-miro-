"""DOCX parsing utilities for extracting workflow sections and steps."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph

logger = logging.getLogger(__name__)


@dataclass
class WorkflowStep:
    """A single actionable workflow step parsed from the document."""

    id: str
    title: str
    text: str
    order: int
    image_refs: list[str] = field(default_factory=list)


@dataclass
class TimelineSection:
    """A timeline section containing ordered workflow steps."""

    id: str
    title: str
    order: int
    body: list[str] = field(default_factory=list)
    steps: list[WorkflowStep] = field(default_factory=list)


@dataclass
class ParsedDocument:
    """Structured representation of a DOCX workflow document."""

    title: str
    full_text: str
    sections: list[TimelineSection]


def _iter_block_items(parent: DocxDocument | _Cell) -> Any:
    """Yield paragraphs and tables in their document order."""

    parent_elm = parent.element.body if isinstance(parent, DocxDocument) else parent._tc
    for child in parent_elm.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def _table_text(table: Table) -> list[str]:
    """Return non-empty text rows from a DOCX table."""

    rows: list[str] = []
    for row in table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells if cell.text.strip()]
        if cells:
            rows.append(" | ".join(cells))
    return rows


def _paragraph_image_refs(paragraph: Paragraph) -> list[str]:
    """Return relationship IDs for images referenced by a paragraph."""

    refs: list[str] = []
    blips = paragraph._element.xpath(".//a:blip")
    for blip in blips:
        embed = blip.get(qn("r:embed"))
        link = blip.get(qn("r:link"))
        if embed:
            refs.append(embed)
        if link:
            refs.append(link)
    return refs


_STEP_HEADING_RE = re.compile(r"^Step\s+\d+:", re.IGNORECASE)


def _is_section_heading(paragraph: Paragraph, text: str) -> bool:
    """Return True only for genuine section/chapter headings, NOT for step headings.

    In this document every step title uses the Word 'Heading 2' style, e.g.
    "Step 7: Select Vendors and Apply Credits".  The old code treated ALL
    heading-styled paragraphs as section breaks, which caused every step title
    to be discarded and their images to be orphaned.

    Rule: 'Heading 2' paragraphs whose text matches 'Step N:' are steps, not
    section headings.  Everything else that is styled as a heading, or that
    looks like a section label (all-caps, timeline keyword), is a section.
    """
    style_name = (paragraph.style.name if paragraph.style is not None else "").lower()
    # "Step N: ..." in Heading 2 style → step, not a section heading
    if style_name == "heading 2" and _STEP_HEADING_RE.match(text):
        return False
    if style_name.startswith("heading"):
        return True
    if re.match(r"^(timeline|phase|section|day|week|month|part)\b", text, flags=re.I):
        return True
    return len(text) <= 90 and text.isupper() and len(text.split()) > 1


def _is_step_heading(paragraph: Paragraph, text: str) -> bool:
    """Return True when a paragraph is a step title styled as 'Heading 2'."""
    style_name = (paragraph.style.name if paragraph.style is not None else "").lower()
    return style_name == "heading 2" and _STEP_HEADING_RE.match(text) is not None


def _is_step(text: str) -> bool:
    """Infer whether text represents an ordered workflow step (body-text fallback).

    Only matches explicitly numbered lines (e.g. "1. Do thing", "Step 3: ...").
    Action-word detection is intentionally excluded: body description paragraphs
    that start with verbs like "Click", "Select", etc. are NOT steps — they are
    the description text that follows a Heading 2 step title.
    """

    return bool(
        re.match(r"^\s*(step\s+\d+|\d+[\).:-]|[a-zA-Z][\).])\s+", text, flags=re.I)
    )


def _clean_step_title(text: str) -> str:
    """Build a concise sticky-note title from step text."""

    cleaned = re.sub(r"^\s*(step\s+\d+[\).:,-]?)\s*", "", text, flags=re.I).strip()
    return cleaned[:80] if cleaned else text[:80]


def parse_document(docx_path: Path) -> ParsedDocument:
    """Parse the DOCX file into sections, steps, text, and image relationships.

    Image assignment strategy
    --------------------------
    In this document the structure of every step is:

        [Heading 2]  Step N: <title>
        [Normal]     <body text>
        [Normal]     [Visual Reference Frame]:
        [Normal]     <empty paragraph containing the image blip>
        [Normal]     <empty spacer>

    The image blip therefore appears in a Normal paragraph that comes AFTER
    the step heading, not before it.  We track the current open step and
    append any image refs we encounter to it until the next step/section
    heading replaces it.
    """

    if not docx_path.exists():
        raise FileNotFoundError(f"Input DOCX not found: {docx_path}")

    logger.info("Parsing DOCX: %s", docx_path)
    document = Document(str(docx_path))
    sections: list[TimelineSection] = []
    full_text_parts: list[str] = []
    section_counter = 0
    step_counter = 0
    current_section: TimelineSection | None = None
    current_step: WorkflowStep | None = None   # the step whose image refs we're accumulating

    def ensure_section() -> TimelineSection:
        nonlocal section_counter, current_section
        if current_section is None:
            section_counter += 1
            current_section = TimelineSection(id=f"section-{section_counter}", title="Workflow", order=section_counter)
            sections.append(current_section)
        return current_section

    for block in _iter_block_items(document):
        lines = _table_text(block) if isinstance(block, Table) else [block.text.strip()]
        image_refs = [] if isinstance(block, Table) else _paragraph_image_refs(block)

        # Assign any image refs found in this block to the currently open step.
        # This handles the document pattern where the image blip lives in a
        # Normal paragraph that follows the step heading.
        if image_refs and current_step is not None:
            current_step.image_refs.extend(image_refs)

        for text in [line for line in lines if line]:
            full_text_parts.append(text)

            if isinstance(block, Paragraph) and _is_section_heading(block, text):
                # Genuine section heading — open a new section, reset current step
                section_counter += 1
                current_section = TimelineSection(id=f"section-{section_counter}", title=text, order=section_counter)
                sections.append(current_section)
                current_step = None
                continue

            if isinstance(block, Paragraph) and _is_step_heading(block, text):
                # Step title styled as Heading 2 — create the step immediately;
                # its image refs will be filled by subsequent Normal paragraphs.
                step_counter += 1
                section = ensure_section()
                current_step = WorkflowStep(
                    id=f"step-{step_counter}",
                    title=_clean_step_title(text),
                    text=text,
                    order=step_counter,
                    image_refs=[],
                )
                section.steps.append(current_step)
                continue

            section = ensure_section()
            # Body text or plain-text step detection (fallback for non-heading styles)
            if _is_step(text) and not isinstance(block, Table):
                step_counter += 1
                current_step = WorkflowStep(
                    id=f"step-{step_counter}",
                    title=_clean_step_title(text),
                    text=text,
                    order=step_counter,
                    image_refs=[],
                )
                section.steps.append(current_step)
            else:
                section.body.append(text)

    title = full_text_parts[0] if full_text_parts else docx_path.stem
    logger.info("Parsed %d sections and %d steps", len(sections), step_counter)
    return ParsedDocument(title=title, full_text="\n".join(full_text_parts), sections=sections)