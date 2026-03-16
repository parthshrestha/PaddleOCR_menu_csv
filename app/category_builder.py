from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any

from app.item_builder import OCRItem
from app.line_builder import OCRLine


SPACE_RE = re.compile(r"\s+")
NON_ALPHA_RE = re.compile(r"[^A-Za-z]+")
PRICE_IN_TEXT_RE = re.compile(r"\$?\s*\d{1,4}(?:\.\d{2})\b")

MIN_HEADER_HEIGHT = 18
MAX_HEADER_WORDS = 6
MAX_HEADER_CHARS = 42
MAX_HEADER_TO_FIRST_ITEM_GAP = 260
MAX_HEADER_GAP = 900
MIN_ITEMS_FOR_CATEGORY = 2


@dataclass(slots=True)
class OCRCategory:
    category_number: int
    name: str
    header_x_min: int
    header_y_min: int
    header_x_max: int
    header_y_max: int
    group_x_min: int
    group_y_min: int
    group_x_max: int
    group_y_max: int
    item_numbers: list[int]
    item_count: int


def _normalize_text(text: str) -> str:
    return SPACE_RE.sub(" ", text.replace("\t", " ").strip())


def _alpha_count(text: str) -> int:
    return len(NON_ALPHA_RE.sub("", text))


def _word_count(text: str) -> int:
    return len([part for part in _normalize_text(text).split(" ") if part])


def _uppercase_ratio(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    upper_count = sum(1 for ch in letters if ch.isupper())
    return upper_count / len(letters)


def _style_bonus(text: str) -> float:
    text = _normalize_text(text)
    upper_ratio = _uppercase_ratio(text)

    if upper_ratio >= 0.85:
        return 1.2
    if upper_ratio >= 0.60:
        return 0.7

    words = [part for part in text.split(" ") if part]
    titleish_count = sum(1 for word in words if word[:1].isupper())
    if words and titleish_count >= max(1, len(words) - 1):
        return 0.35

    return 0.0


def _center_x(x_min: int, x_max: int) -> float:
    return (x_min + x_max) / 2.0


def _x_overlap_ratio(a_x_min: int, a_x_max: int, b_x_min: int, b_x_max: int) -> float:
    overlap = max(0, min(a_x_max, b_x_max) - max(a_x_min, b_x_min))
    if overlap <= 0:
        return 0.0

    a_width = max(1, a_x_max - a_x_min)
    b_width = max(1, b_x_max - b_x_min)
    return overlap / min(a_width, b_width)


def _y_overlap_ratio(a_y_min: int, a_y_max: int, b_y_min: int, b_y_max: int) -> float:
    overlap = max(0, min(a_y_max, b_y_max) - max(a_y_min, b_y_min))
    if overlap <= 0:
        return 0.0

    a_height = max(1, a_y_max - a_y_min)
    b_height = max(1, b_y_max - b_y_min)
    return overlap / min(a_height, b_height)


def _line_has_price_text(text: str) -> bool:
    return bool(PRICE_IN_TEXT_RE.search(_normalize_text(text)))


def _overlaps_item_row_too_much(line: OCRLine, items: list[OCRItem]) -> bool:
    """
    More forgiving than the old token check.
    A real centered header may slightly overlap the first item row visually,
    so only reject when overlap is clearly item-row-like.
    """
    for item in items:
        y_ratio = _y_overlap_ratio(line.y_min, line.y_max, item.y_min, item.y_max)
        x_ratio = _x_overlap_ratio(line.x_min, line.x_max, item.x_min, item.x_max)
        if y_ratio >= 0.72 and x_ratio >= 0.72:
            return True
    return False


def looks_like_category_line(line: OCRLine, items: list[OCRItem]) -> bool:
    text = _normalize_text(line.text)
    if not text:
        return False

    if _line_has_price_text(text):
        return False

    if _alpha_count(text) < 4:
        return False

    if _word_count(text) > MAX_HEADER_WORDS:
        return False

    if len(text) > MAX_HEADER_CHARS:
        return False

    if any(ch in text for ch in [":", ";"]):
        return False
    if "," in text:
        return False
    if text.endswith("."):
        return False

    if line.height < MIN_HEADER_HEIGHT:
        return False

    if _style_bonus(text) <= 0.0:
        return False

    if _overlaps_item_row_too_much(line, items):
        return False

    return True


def _same_columnish(header: OCRLine, item: OCRItem) -> bool:
    header_center = _center_x(header.x_min, header.x_max)
    item_center = _center_x(item.x_min, item.x_max)
    item_width = max(1, item.x_max - item.x_min)

    if abs(header_center - item_center) <= max(220, item_width * 0.35):
        return True

    if _x_overlap_ratio(header.x_min, header.x_max, item.x_min, item.x_max) >= 0.10:
        return True

    expanded_item_x_min = item.x_min - 80
    expanded_item_x_max = item.x_max + 80
    return expanded_item_x_min <= header_center <= expanded_item_x_max


def _next_header_y_in_same_column(headers: list[OCRLine], index: int) -> float:
    current = headers[index]
    current_center = _center_x(current.x_min, current.x_max)

    for candidate in headers[index + 1 :]:
        candidate_center = _center_x(candidate.x_min, candidate.x_max)
        if abs(candidate_center - current_center) <= 240:
            return candidate.y_min

    return math.inf


def _first_item_gap_score(header: OCRLine, items: list[OCRItem], next_header_y: float) -> float:
    """
    Gives a small bonus to headers that have a reasonably close first item below.
    """
    best_gap: int | None = None

    for item in items:
        if item.y_min <= header.y_max:
            continue
        if item.y_min >= next_header_y:
            continue
        if not _same_columnish(header, item):
            continue

        gap = item.y_min - header.y_max
        if gap < 0 or gap > MAX_HEADER_TO_FIRST_ITEM_GAP:
            continue

        if best_gap is None or gap < best_gap:
            best_gap = gap

    if best_gap is None:
        return 0.0

    return max(0.0, 1.0 - (best_gap / MAX_HEADER_TO_FIRST_ITEM_GAP))


def _header_item_score(header: OCRLine, item: OCRItem, next_header_y: float) -> float | None:
    if header.y_max >= item.y_min:
        return None

    if not _same_columnish(header, item):
        return None

    gap = item.y_min - header.y_max
    if gap <= 0 or gap > MAX_HEADER_GAP:
        return None

    if item.y_min >= next_header_y:
        return None

    header_center = _center_x(header.x_min, header.x_max)
    item_center = _center_x(item.x_min, item.x_max)
    item_width = max(1, item.x_max - item.x_min)
    center_penalty = abs(header_center - item_center) / item_width

    return (
        3.0
        + _style_bonus(header.text) * 2.0
        - (gap / 520.0)
        - (center_penalty * 2.0)
    )


def build_categories(lines: list[OCRLine], items: list[OCRItem]) -> list[OCRCategory]:
    headers = [line for line in lines if looks_like_category_line(line, items)]
    headers.sort(key=lambda line: (line.y_min, line.x_min))

    grouped: dict[tuple[str, int, int, int, int], dict[str, Any]] = {}
    uncategorized_items: list[OCRItem] = []

    items_sorted = sorted(items, key=lambda item: (item.y_min, item.x_min))

    # Optional pre-filter: keep header candidates that behave like section starts
    filtered_headers: list[OCRLine] = []
    for idx, header in enumerate(headers):
        next_header_y = _next_header_y_in_same_column(headers, idx)
        structure_bonus = _first_item_gap_score(header, items_sorted, next_header_y)

        possible_items = 0
        for item in items_sorted:
            score = _header_item_score(header, item, next_header_y)
            if score is not None:
                possible_items += 1

        # Keep obviously strong headers, or any header that can explain at least 2 items.
        if possible_items >= 2 or structure_bonus > 0.45:
            filtered_headers.append(header)

    headers = filtered_headers

    # First pass: assign each item to the best valid header band
    for item in items_sorted:
        best_header: OCRLine | None = None
        best_score: float | None = None

        for idx, header in enumerate(headers):
            next_header_y = _next_header_y_in_same_column(headers, idx)
            score = _header_item_score(header, item, next_header_y)
            if score is None:
                continue

            # favor headers with a believable close first-item structure
            score += _first_item_gap_score(header, items_sorted, next_header_y) * 0.8

            if best_score is None or score > best_score:
                best_score = score
                best_header = header

        if best_header is None:
            item.category = "Uncategorized"
            uncategorized_items.append(item)
            continue

        category_name = _normalize_text(best_header.text)
        item.category = category_name

        key = (
            category_name,
            best_header.x_min,
            best_header.y_min,
            best_header.x_max,
            best_header.y_max,
        )
        bucket = grouped.setdefault(
            key,
            {
                "header": best_header,
                "items": [],
            },
        )
        bucket["items"].append(item)

    # Second pass: only keep headers that actually behave like sections
    valid_grouped_values: list[dict[str, Any]] = []
    for entry in grouped.values():
        if len(entry["items"]) >= MIN_ITEMS_FOR_CATEGORY:
            valid_grouped_values.append(entry)
        else:
            for item in entry["items"]:
                item.category = "Uncategorized"
                uncategorized_items.append(item)

    valid_grouped_values.sort(key=lambda entry: (entry["header"].y_min, entry["header"].x_min))

    categories: list[OCRCategory] = []
    category_number = 1

    for entry in valid_grouped_values:
        header = entry["header"]
        category_items: list[OCRItem] = sorted(
            entry["items"],
            key=lambda item: (item.y_min, item.x_min),
        )

        group_x_min = min([header.x_min] + [item.x_min for item in category_items])
        group_y_min = min([header.y_min] + [item.y_min for item in category_items])
        group_x_max = max([header.x_max] + [item.x_max for item in category_items])
        group_y_max = max([header.y_max] + [item.y_max for item in category_items])

        categories.append(
            OCRCategory(
                category_number=category_number,
                name=_normalize_text(header.text),
                header_x_min=header.x_min,
                header_y_min=header.y_min,
                header_x_max=header.x_max,
                header_y_max=header.y_max,
                group_x_min=group_x_min,
                group_y_min=group_y_min,
                group_x_max=group_x_max,
                group_y_max=group_y_max,
                item_numbers=[item.item_number for item in category_items],
                item_count=len(category_items),
            )
        )
        category_number += 1

    if uncategorized_items:
        group_x_min = min(item.x_min for item in uncategorized_items)
        group_y_min = min(item.y_min for item in uncategorized_items)
        group_x_max = max(item.x_max for item in uncategorized_items)
        group_y_max = max(item.y_max for item in uncategorized_items)

        categories.append(
            OCRCategory(
                category_number=category_number,
                name="Uncategorized",
                header_x_min=group_x_min,
                header_y_min=group_y_min,
                header_x_max=group_x_max,
                header_y_max=group_y_min,
                group_x_min=group_x_min,
                group_y_min=group_y_min,
                group_x_max=group_x_max,
                group_y_max=group_y_max,
                item_numbers=[item.item_number for item in sorted(uncategorized_items, key=lambda i: i.item_number)],
                item_count=len(uncategorized_items),
            )
        )

    return categories


def categories_to_dict(categories: list[OCRCategory]) -> list[dict[str, Any]]:
    return [asdict(category) for category in categories]