from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppConfig:
    output_root: Path = Path("data/output")
    min_width_for_upscale: int = 1200
    upscale_enabled: bool = True
    use_doc_orientation_classify: bool = False
    use_doc_unwarping: bool = False
    use_textline_orientation: bool = False
    text_rec_score_thresh: float = 0.25
    line_merge_y_ratio: float = 0.65

    def run_output_dir(self, stem: str) -> Path:
        return self.output_root / stem
