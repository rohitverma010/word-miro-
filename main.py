"""Entry point for generating a Miro workflow from HowTo_Documentation.docx."""

from __future__ import annotations
import time
import urllib.parse
import logging
import sys
from getpass import getpass
from pathlib import Path
from typing import Any

import config
from flow_builder import build_workflow, save_workflow
from image_extractor import extract_images
from image_hosting import ImageHostingError, public_image_url
from miro_client import MiroClient, MiroClientError
from parser import parse_document


LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
logger = logging.getLogger(__name__)


def configure_logging() -> None:
    """Configure console and file logging."""
    log_path = config.settings.base_dir / "app.log"
    logging.basicConfig(
        level=logging.INFO,
        format=LOG_FORMAT,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )


def _sticky_content(step: dict[str, Any]) -> str:
    """Create Miro-safe sticky-note content."""
    text = step["text"].replace("\n", "<br>")
    return f"<strong>{step['title']}</strong><br>{text}"


def _create_image_with_retry(
    client: MiroClient,
    board_id: str,
    url: str,
    x: float,
    y: float,
    size: int,
    retries: int = 3,
    delay: float = 4.0,
) -> dict[str, Any] | None:
    """
    Attempt to upload an image to Miro with automatic retries.

    Returns the Miro response dict on success, or None after all retries fail.
    Waits `delay` seconds between attempts to give the tunnel time to recover.
    """
    for attempt in range(1, retries + 1):
        try:
            return client.create_image(board_id, url, x, y, size)
        except MiroClientError as exc:
            if attempt == retries:
                logger.warning(
                    "Image upload failed after %d attempts — giving up on %s: %s",
                    retries, url, exc,
                )
                return None
            logger.warning(
                "Image upload attempt %d/%d failed, retrying in %.0fs: %s",
                attempt, retries, delay, exc,
            )
            time.sleep(delay)
    return None  # unreachable, satisfies type checker


def render_to_miro(workflow: dict[str, Any]) -> dict[str, Any]:
    """Create a new Miro board and render all steps in a snake (zig-zag) layout.

    Layout (STEPS_PER_ROW = 3):
        Row 0 (even):  Step  1 →  Step  2 →  Step  3
        Row 1 (odd):   Step  6 ←  Step  5 ←  Step  4
        Row 2 (even):  Step  7 →  Step  8 →  Step  9
        Row 3 (odd):   Step 12 ← Step 11 ← Step 10
        …

    Every step's screenshot is placed directly below its sticky note.
    Each step carries its own image in step["images"][0] — assigned by
    the parser in document order, one image per step.
    """

    # ------------------------------------------------------------------ layout constants
    STEPS_PER_ROW:  int = 3     # columns in the snake grid
    SHAPE_WIDTH:    int = 400   # sticky-note width  (px)
    SHAPE_HEIGHT:   int = 120   # sticky-note height (px)
    HORIZONTAL_GAP: int = 300   # gap between column centres
    VERTICAL_GAP:   int = 500   # vertical gap between rows (leaves room for screenshot)
    IMAGE_WIDTH:    int = 400   # screenshot width
    IMAGE_GAP:      int = 150   # gap between sticky bottom and screenshot top

    # ------------------------------------------------------------------ client
    client = MiroClient(
        config.settings.miro_token,
        config.settings.miro_api_base_url,
        config.settings.request_timeout_seconds,
    )
    board = client.create_board(config.settings.board_name)
    board_id = board["id"]
    item_ids:      list[str] = []
    failed_images: list[str] = []

    # ------------------------------------------------------------------ flatten steps
    all_steps: list[dict[str, Any]] = []
    for section in workflow["sections"]:
        for step in section["steps"]:
            all_steps.append(step)

    # ------------------------------------------------------------------ validation summary
    total_steps  = len(all_steps)
    total_images = sum(len(s["images"]) for s in all_steps)
    mapped       = sum(1 for s in all_steps if s["images"])
    unmapped     = total_images - mapped
    missing      = total_steps - mapped

    print(f"\n{'='*50}")
    print(f"Total Steps Found:  {total_steps}")
    print(f"Total Images Found: {total_images}")
    print(f"Mapped Images:      {mapped}")
    print(f"Unmapped Images:    {unmapped}")
    print(f"Missing Images:     {missing}")
    print(f"{'='*50}")
    for i, step in enumerate(all_steps):
        if step["images"]:
            print(f"Step {i+1:3d} -> {step['images'][0]['filename']}")
        else:
            print(f"WARNING: Step {i+1:3d} has no image.")
    print(f"{'='*50}\n")

    # ------------------------------------------------------------------ coordinate helpers
    def _snake_xy(step_index: int) -> tuple[float, float]:
        """Return the board (x, y) centre of a step given its 0-based index."""
        row     = step_index // STEPS_PER_ROW
        col_pos = step_index %  STEPS_PER_ROW
        col = col_pos if row % 2 == 0 else (STEPS_PER_ROW - 1) - col_pos
        x = col * (SHAPE_WIDTH + HORIZONTAL_GAP)
        y = row * (SHAPE_HEIGHT + VERTICAL_GAP)
        return float(x), float(y)

    def _image_xy(step_x: float, step_y: float) -> tuple[float, float]:
        """Return the board (x, y) centre of the screenshot below the step."""
        return step_x, step_y + SHAPE_HEIGHT + IMAGE_GAP

    # ------------------------------------------------------------------ section labels
    for section in workflow["sections"]:
        if not section["steps"]:
            continue
        first_global = next(
            (i for i, s in enumerate(all_steps) if s["id"] == section["steps"][0]["id"]),
            0,
        )
        label_row = first_global // STEPS_PER_ROW
        label_y   = label_row * (SHAPE_HEIGHT + VERTICAL_GAP) - SHAPE_HEIGHT
        label_x   = -220.0
        client.create_text(
            board_id,
            f"<strong>{section['title']}</strong>",
            label_x,
            label_y,
            360,
        )

    # ------------------------------------------------------------------ draw steps + screenshots
    for step_index, step in enumerate(all_steps):
        sx, sy = _snake_xy(step_index)
        ix, iy = _image_xy(sx, sy)

        # Log coordinates for debugging
        logger.info("Step %d: x=%.0f y=%.0f", step_index + 1, sx, sy)
        print(f"Step {step_index+1:3d}: x={sx:6.0f} y={sy:6.0f}", end="")

        # Sticky note
        sticky = client.create_sticky(board_id, _sticky_content(step), sx, sy)
        item_ids.append(sticky["id"])

        # Screenshot — taken directly from this step's own images list
        if step["images"]:
            image_payload = step["images"][0]   # one image per step, in document order
            local_path    = Path(image_payload["path"])
            logger.info("Image %d: x=%.0f y=%.0f  file=%s", step_index + 1, ix, iy, local_path.name)
            print(f"   Image {step_index+1:3d}: x={ix:6.0f} y={iy:6.0f}  [{local_path.name}]")
            try:
                client.upload_image_direct(board_id, local_path, ix, iy, IMAGE_WIDTH)
            except Exception as exc:
                logger.warning("Screenshot upload failed for step %d: %s", step_index + 1, exc)
                failed_images.append(image_payload["filename"])
                client.create_text(
                    board_id,
                    f"Screenshot: {image_payload['filename']}",
                    ix, iy, IMAGE_WIDTH,
                )
        else:
            logger.info("Step %d has no screenshot.", step_index + 1)
            print(f"   (no screenshot)")

    # ------------------------------------------------------------------ connectors in document order
    for start_id, end_id in zip(item_ids, item_ids[1:]):
        client.create_connector(board_id, start_id, end_id)

    if failed_images:
        logger.warning(
            "%d screenshot(s) could not be uploaded: %s",
            len(failed_images),
            ", ".join(failed_images),
        )

    return {
        "board":          board,
        "board_id":       board_id,
        "items_created":  len(item_ids),
        "failed_images":  failed_images,
    }


def ensure_miro_token() -> None:
    """Prompt for and persist MIRO_TOKEN when it is missing."""
    logger.info("Token loaded: %s", "YES" if config.settings.miro_token else "NO")
    logger.info("Token length: %d", len(config.settings.miro_token))

    if (
        config.settings.miro_token
        and not config.is_placeholder(config.settings.miro_token)
        and not config.is_probably_wrong_miro_token(config.settings.miro_token)
    ):
        return

    print("MIRO_TOKEN is missing, invalid, or still a placeholder in D:\\miro flow.env.")
    token = getpass("Enter your Miro access token: ").strip()
    if not token:
        raise MiroClientError("A real MIRO_TOKEN is required in D:\\miro flow.env")

    config.update_env_value("MIRO_TOKEN", token)
    config.settings = config.load_settings()


def reset_miro_token_after_auth_failure() -> None:
    """Prompt for a replacement token after Miro rejects authorization."""
    print("Miro rejected the current token. Paste a valid Miro access token to retry.")
    token = getpass("Enter your Miro access token: ").strip()
    if not token:
        raise MiroClientError("A valid MIRO_TOKEN is required to create the Miro board")
    config.update_env_value("MIRO_TOKEN", token)
    config.settings = config.load_settings()


def main() -> int:
    """Run the full extraction, JSON generation, and Miro board creation flow."""
    configure_logging()

    try:
        config.settings.images_dir.mkdir(parents=True, exist_ok=True)
        config.settings.output_dir.mkdir(parents=True, exist_ok=True)

        parsed = parse_document(config.settings.input_docx)
        images = extract_images(config.settings.input_docx, config.settings.images_dir)
        workflow = build_workflow(parsed, images)
        save_workflow(workflow, config.settings.workflow_json)

        ensure_miro_token()

        try:
            miro_result = render_to_miro(workflow)
        except MiroClientError as exc:
            if "401" not in str(exc):
                raise
            logger.warning("Miro authorization failed: %s", exc)
            reset_miro_token_after_auth_failure()
            miro_result = render_to_miro(workflow)

        logger.info(
            "Created Miro board %s with %d sticky notes (%d image(s) failed)",
            miro_result["board_id"],
            miro_result["items_created"],
            len(miro_result.get("failed_images", [])),
        )
        return 0

    except (FileNotFoundError, MiroClientError, ImageHostingError, OSError, ValueError) as exc:
        logger.exception("Application failed: %s", exc)
        return 1
    except Exception as exc:
        logger.exception("Unexpected failure: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())