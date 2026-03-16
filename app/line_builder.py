from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any

from app.config import AppConfig


@dataclass(slots=True)
class OCRLine:
    text: str
    score: float
    x_min: int
    y_min: int
    x_max: int
    y_max: int

    @property
    def width(self) -> int:
        return max(1, self.x_max - self.x_min)

    @property
    def height(self) -> int:
        return max(1, self.y_max - self.y_min)


@dataclass(slots=True)
class OCRToken:
    text: str
    score: float
    x_min: int
    y_min: int
    x_max: int
    y_max: int

    @property
    def width(self) -> int:
        return max(1, self.x_max - self.x_min)

    @property
    def center_y(self) -> float:
        return (self.y_min + self.y_max) / 2.0

    @property
    def height(self) -> int:
        return max(1, self.y_max - self.y_min)


def extract_ocr_payload(raw_json: Any) -> dict[str, Any]:
    payload: Any = raw_json

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return {}

    if isinstance(payload, list):
        if not payload:
            return {}
        return extract_ocr_payload(payload[0])

    if not isinstance(payload, dict):
        return {}

    if "rec_texts" in payload or "rec_boxes" in payload or "rec_polys" in payload:
        return payload

    if isinstance(payload.get("res"), dict):
        inner = payload["res"]
        if "rec_texts" in inner or "rec_boxes" in inner or "rec_polys" in inner:
            return inner

    if isinstance(payload.get("prunedResult"), dict):
        inner = payload["prunedResult"]
        if "rec_texts" in inner or "rec_boxes" in inner or "rec_polys" in inner:
            return inner

    return payload


def _normalize_boxes(raw_boxes: Any) -> list[list[int]]:
    normalized: list[list[int]] = []
    if not isinstance(raw_boxes, (list, tuple)):
        return normalized

    for box in raw_boxes:
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        try:
            normalized.append([int(v) for v in box])
        except (TypeError, ValueError):
            continue

    return normalized


def _boxes_from_polys(raw_polys: Any) -> list[list[int]]:
    boxes: list[list[int]] = []
    if not isinstance(raw_polys, (list, tuple)):
        return boxes

    for poly in raw_polys:
        if not isinstance(poly, (list, tuple)) or not poly:
            continue

        xs: list[int] = []
        ys: list[int] = []

        for point in poly:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                continue
            try:
                x = int(point[0])
                y = int(point[1])
            except (TypeError, ValueError):
                continue
            xs.append(x)
            ys.append(y)

        if not xs or not ys:
            continue

        boxes.append([min(xs), min(ys), max(xs), max(ys)])

    return boxes


def build_tokens(raw_json: Any) -> list[OCRToken]:
    payload = extract_ocr_payload(raw_json)
    texts = payload.get("rec_texts", []) or []
    scores = payload.get("rec_scores", []) or []
    boxes = _normalize_boxes(payload.get("rec_boxes", []) or [])

    if not boxes:
        boxes = _boxes_from_polys(payload.get("rec_polys", []) or [])

    count = min(len(texts), len(scores), len(boxes))
    tokens: list[OCRToken] = []

    for i in range(count):
        x_min, y_min, x_max, y_max = boxes[i]
        text = str(texts[i]).strip()
        if not text:
            continue

        try:
            score = float(scores[i])
        except (TypeError, ValueError):
            score = 0.0

        tokens.append(
            OCRToken(
                text=text,
                score=score,
                x_min=x_min,
                y_min=y_min,
                x_max=x_max,
                y_max=y_max,
            )
        )

    tokens.sort(key=lambda token: (token.y_min, token.x_min))
    return tokens


def build_lines(raw_json: Any, config: AppConfig) -> list[OCRLine]:
    tokens = build_tokens(raw_json)
    if not tokens:
        return []

    grouped: list[list[OCRToken]] = []

    for token in tokens:
        if not grouped:
            grouped.append([token])
            continue

        current_group = grouped[-1]
        avg_center_y = sum(item.center_y for item in current_group) / len(current_group)
        avg_height = sum(item.height for item in current_group) / len(current_group)
        tolerance = max(10.0, avg_height * config.line_merge_y_ratio)

        if abs(token.center_y - avg_center_y) <= tolerance:
            current_group.append(token)
        else:
            grouped.append([token])

    lines: list[OCRLine] = []
    for group in grouped:
        group.sort(key=lambda token: token.x_min)

        text = " ".join(token.text for token in group)
        score = sum(token.score for token in group) / len(group)
        x_min = min(token.x_min for token in group)
        y_min = min(token.y_min for token in group)
        x_max = max(token.x_max for token in group)
        y_max = max(token.y_max for token in group)

        lines.append(
            OCRLine(
                text=text,
                score=round(score, 4),
                x_min=x_min,
                y_min=y_min,
                x_max=x_max,
                y_max=y_max,
            )
        )

    lines.sort(key=lambda line: (line.y_min, line.x_min))
    return lines


def lines_to_dict(lines: list[OCRLine]) -> list[dict[str, Any]]:
    return [asdict(line) for line in lines]


def lines_to_plain_text(lines: list[OCRLine]) -> str:
    return "\n".join(line.text for line in lines)