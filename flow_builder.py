"""Build serializable workflow data for JSON output and Miro rendering."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from image_extractor import ExtractedImage
from parser import ParsedDocument

logger = logging.getLogger(__name__)


def build_workflow(parsed: ParsedDocument, images: dict[str, ExtractedImage]) -> dict[str, Any]:
    """Combine parsed document data and extracted images into workflow JSON."""

    ordered_images = list(images.values())
    image_index = 0
    image_payload = {
        rel_id: {
            "filename": image.filename,
            "path": str(image.path),
            "content_type": image.content_type,
            "sha256": image.sha256,
        }
        for rel_id, image in images.items()
    }

    sections = []
    for section in parsed.sections:
        steps = []
        for step in section.steps:
            step_images = []
            if image_index < len(ordered_images):
                image = ordered_images[image_index]
                step_images.append(image_payload[image.rel_id])
                image_index += 1

            steps.append(
                {
                    "id": step.id,
                    "title": step.title,
                    "text": step.text,
                    "order": step.order,
                    "images": step_images,
                }
            )

        sections.append(
            {
                "id": section.id,
                "title": section.title,
                "order": section.order,
                "body": section.body,
                "steps": steps,
            }
        )

    return {
        "title": parsed.title,
        "full_text": parsed.full_text,
        "sections": sections,
        "images": image_payload,
    }


def save_workflow(workflow: dict[str, Any], output_path: Path) -> None:
    """Write workflow JSON to disk."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(workflow, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Saved workflow JSON: %s", output_path)
