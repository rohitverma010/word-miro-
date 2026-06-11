"""Image URL resolution for Miro image widgets."""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote

logger = logging.getLogger(__name__)


class ImageHostingError(RuntimeError):
    """Raised when an image cannot be exposed via a public URL."""


def public_image_url(image_path: Path, public_base_url: str) -> str:
    """Return a publicly reachable image URL for Miro.

    Miro's image API needs a URL it can fetch from the public internet. Set
    PUBLIC_IMAGE_BASE_URL in D:\\miro flow.env to a server/CDN path that exposes
    the contents of D:\\miro flow\\images.
    """

    if not public_base_url:
        raise ImageHostingError(
            "PUBLIC_IMAGE_BASE_URL is not set. Workflow JSON and board text will still be created, "
            "but Miro image placement requires public image URLs."
        )
    return f"{public_base_url}/{quote(image_path.name)}"
