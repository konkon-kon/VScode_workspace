"""Image preprocessing (EXIF rotation + long-edge resize) and SHA-256 hashing."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageOps

DEFAULT_MAX_LONG_EDGE = 2000


def compute_sha256(file_path: Path) -> str:
    """Return the hex SHA-256 digest of a file for duplicate detection."""
    if not file_path.exists():
        raise FileNotFoundError(
            f"Cannot compute SHA-256: image file does not exist at {file_path}"
        )

    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_image_for_vlm(
    source_path: Path,
    max_long_edge: int = DEFAULT_MAX_LONG_EDGE,
) -> Image.Image:
    """Apply EXIF orientation correction and shrink long edge before VLM inference."""
    if not source_path.exists():
        raise FileNotFoundError(
            f"Cannot prepare image for VLM: file does not exist at {source_path}"
        )
    if max_long_edge <= 0:
        raise ValueError(
            f"Invalid max_long_edge={max_long_edge} for {source_path}: must be positive."
        )

    with Image.open(source_path) as opened:
        corrected = ImageOps.exif_transpose(opened)
        rgb_image = corrected.convert("RGB")

    width, height = rgb_image.size
    longest_side = max(width, height)
    if longest_side <= max_long_edge:
        return rgb_image

    scale = max_long_edge / longest_side
    new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return rgb_image.resize(new_size, Image.Resampling.LANCZOS)
