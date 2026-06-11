"""Small Miro REST API client for board, frame, sticky, image, and connector creation."""

from __future__ import annotations

import logging
from typing import Any

import json
import requests

logger = logging.getLogger(__name__)


class MiroClientError(RuntimeError):
    """Raised when Miro API calls fail."""


class MiroClient:
    """Client wrapper around the Miro v2 REST API."""

    def __init__(self, token: str, base_url: str, timeout_seconds: int = 30) -> None:
        token = token.strip().strip("\"'").strip().lstrip("\ufeff")
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if not token:
            raise MiroClientError("MIRO_TOKEN was not loaded. Set it in D:\\miro flow.env or .env.")
        if token.startswith(("sk-", "sk_proj_", "sk-proj-")):
            raise MiroClientError("MIRO_TOKEN contains a non-Miro token. Set a valid Miro OAuth access token.")
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )
        logger.info("Token loaded: YES")
        logger.info("Token length: %d", len(token))
        logger.info("Authorization header being sent: %s", "YES" if self.session.headers.get("Authorization", "").startswith("Bearer ") else "NO")

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send an API request and return JSON, raising helpful errors."""

        url = f"{self.base_url}{path}"
        response = self.session.request(method, url, json=payload, timeout=self.timeout_seconds)
        logger.info("Miro response status code: %d for %s %s", response.status_code, method, path)
        if response.status_code >= 400:
            raise MiroClientError(f"Miro API {method} {path} failed: {response.status_code} {response.text}")
        if not response.text:
            return {}
        return response.json()

    def create_board(self, name: str) -> dict[str, Any]:
        """Create a Miro board."""

        logger.info("Creating Miro board: %s", name)
        return self._request("POST", "/boards", {"name": name})

    def create_frame(self, board_id: str, title: str, x: float, y: float, width: float, height: float) -> dict[str, Any]:
        """Create a frame on a board."""

        return self._request(
            "POST",
            f"/boards/{board_id}/frames",
            {"data": {"title": title}, "position": {"x": x, "y": y}, "geometry": {"width": width, "height": height}},
        )

    def create_sticky(self, board_id: str, content: str, x: float, y: float, color: str = "light_yellow") -> dict[str, Any]:
        """Create a sticky note."""

        return self._request(
            "POST",
            f"/boards/{board_id}/sticky_notes",
            {"data": {"content": content, "shape": "square"}, "style": {"fillColor": color}, "position": {"x": x, "y": y}},
        )

    def create_text(self, board_id: str, content: str, x: float, y: float, width: float = 420) -> dict[str, Any]:
        """Create a text item."""

        return self._request("POST", f"/boards/{board_id}/texts", {"data": {"content": content}, "position": {"x": x, "y": y}, "geometry": {"width": width}})

    def create_image(self, board_id: str, image_url: str, x: float, y: float, width: float = 320) -> dict[str, Any]:
        """Create an image item from a public URL."""

        return self._request(
            "POST",
            f"/boards/{board_id}/images",
            {"data": {"url": image_url}, "position": {"x": x, "y": y}, "geometry": {"width": width}},
        )

    def create_connector(self, board_id: str, start_item_id: str, end_item_id: str) -> dict[str, Any]:
        """Create a connector between two board items."""

        return self._request(
            "POST",
            f"/boards/{board_id}/connectors",
            {
                "startItem": {"id": start_item_id},
                "endItem": {"id": end_item_id},
                "shape": "elbowed",
                "style": {"strokeColor": "#1a1a1a", "strokeWidth": "2.0", "endStrokeCap": "arrow"},
            },
        )
    
    def upload_image_direct(self, board_id: str, file_path, x: float, y: float, width: float) -> dict[str, Any]:
        """Uploads a local image directly using multipart/form-data, bypassing URLs."""
        url = f"{self.base_url}/boards/{board_id}/images"

        # Grab the existing Authorization header from the session, but drop Content-Type
        headers = {
            "Authorization": self.session.headers["Authorization"]
        }

        # Package the position and width settings into a JSON string
        config_data = {
            "position": {"x": x, "y": y},
            "geometry": {"width": width}
        }

        with open(file_path, "rb") as image_file:
            files = {
                "resource": (file_path.name, image_file, "image/png")
            }
            data = {
                "data": json.dumps(config_data)
            }

            response = requests.post(url, headers=headers, files=files, data=data, timeout=self.timeout_seconds)

            if response.status_code not in (200, 201):
                raise MiroClientError(f"Miro API Direct Upload failed: {response.status_code} {response.text}")

            return response.json()