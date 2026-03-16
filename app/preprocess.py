from __future__ import annotations

from pathlib import Path

import cv2

from app.io_utils import ensure_dir


class PreprocessError(RuntimeError):
    pass


def preprocess_for_ocr(image_path: Path, output_path: Path, min_width: int = 1200, upscale_enabled: bool = True) -> Path:
    image = cv2.imread(str(image_path))
    if image is None:
        raise PreprocessError(f"Could not read image: {image_path}")

    processed = image.copy()
    height, width = processed.shape[:2]

    if upscale_enabled and width < min_width:
        scale = min_width / float(width)
        new_size = (int(width * scale), int(height * scale))
        processed = cv2.resize(processed, new_size, interpolation=cv2.INTER_CUBIC)

    ensure_dir(output_path.parent)
    if not cv2.imwrite(str(output_path), processed):
        raise PreprocessError(f"Could not save preprocessed image: {output_path}")

    return output_path
