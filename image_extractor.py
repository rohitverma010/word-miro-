"""Extract embedded DOCX images to disk."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from docx import Document

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExtractedImage:
    """Metadata for an extracted image."""

    rel_id: str
    filename: str
    path: Path
    content_type: str
    sha256: str


def _extension(content_type: str, original_name: str) -> str:
    """Choose a reliable file extension for an image content type."""

    mapping = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/gif": ".gif",
        "image/bmp": ".bmp",
        "image/tiff": ".tiff",
        "image/webp": ".webp",
    }
    return mapping.get(content_type.lower(), Path(original_name).suffix or ".bin")


def extract_images(docx_path: Path, images_dir: Path) -> dict[str, ExtractedImage]:
    """Extract all embedded images from a DOCX and return them by relationship ID."""

    if not docx_path.exists():
        raise FileNotFoundError(f"Input DOCX not found: {docx_path}")

    images_dir.mkdir(parents=True, exist_ok=True)
    document = Document(str(docx_path))
    extracted: dict[str, ExtractedImage] = {}

    for rel_id, rel in document.part.rels.items():
        if not rel.reltype.endswith("/image"):
            continue

        blob = rel.target_part.blob
        content_type = rel.target_part.content_type
        digest = hashlib.sha256(blob).hexdigest()
        ext = _extension(content_type, rel.target_ref)
        filename = f"{rel_id}_{digest[:12]}{ext}"
        path = images_dir / filename
        path.write_bytes(blob)
        extracted[rel_id] = ExtractedImage(rel_id=rel_id, filename=filename, path=path, content_type=content_type, sha256=digest)

    logger.info("Extracted %d images into %s", len(extracted), images_dir)
    return extracted
