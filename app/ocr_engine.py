from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from paddleocr import PaddleOCR

from app.config import AppConfig


@dataclass(slots=True)
class OCRArtifacts:
    raw_json: dict[str, Any]
    visual_images: dict[str, Any]


class MenuOCREngine:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.pipeline = PaddleOCR(
            use_doc_orientation_classify=config.use_doc_orientation_classify,
            use_doc_unwarping=config.use_doc_unwarping,
            use_textline_orientation=config.use_textline_orientation,
        )

    def run(self, image_path: Path) -> OCRArtifacts:
        results = list(
            self.pipeline.predict(
                input=str(image_path),
                text_rec_score_thresh=self.config.text_rec_score_thresh,
            )
        )
        if not results:
            raise RuntimeError("PaddleOCR returned no results.")

        res = results[0]
        return OCRArtifacts(raw_json=res.json, visual_images=res.img)
