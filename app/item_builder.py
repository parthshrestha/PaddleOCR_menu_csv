from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from app.line_builder import OCRToken


PRICE_ONLY_RE = re.compile(r"^\$?\s*(\d{1,4}(?:\.\d{2})?)\s*$")
LEADING_BULLET_RE = re.compile(r"^[•·\-–—*★☆\s]+")
NON_ALPHA_RE = re.compile(r"[^A-Za-z]+")
SPACE_RE = re.compile(r"\s+")

ROW_MERGE_Y_RATIO = 0.50
MAX_NAME_TO_PRICE_GAP = 380
MAX_NAME_JOIN_GAP = 180
MAX_NAME_TOKENS = 6
MAX_DESC_BELOW_GAP = 38

BADGE_WORDS = {
    "FEATURED",
    "NEW",
    "POPULAR",
    "SPICY",
}


@dataclass(slots=True)
class OCRItem:
    item_number: int
    name: str
    price: str
    description: str
    x_min: int
    y_min: int
    x_max: int
    y_max: int
    source_text: str
    line_count: int
    category: str = "Uncategorized"


@dataclass(slots=True)
class PriceMatch:
    price_text: str
    price_value: float
    name_text: str


def _normalize_spaces(text: str) -> str:
    return SPACE_RE.sub(" ", text.replace("\t", " ").strip())


def _alpha_count(text: str) -> int:
    return len(NON_ALPHA_RE.sub("", text))


def _uppercase_ratio(text: str) -> float:
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    upper_count = sum(1 for ch in letters if ch.isupper())
    return upper_count / len(letters)


def _word_count(text: str) -> int:
    return len([part for part in _normalize_spaces(text).split(" ") if part])


def _normalize_price_value(raw: str) -> float | None:
    cleaned = raw.replace("$", "").strip()
    if not cleaned:
        return None

    if "." in cleaned:
        try:
            return float(cleaned)
        except ValueError:
            return None

    if not cleaned.isdigit():
        return None

    # OCR sometimes returns 1475 instead of 14.75
    if len(cleaned) in (3, 4):
        return int(cleaned) / 100.0

    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_price_text(text: str) -> str | None:
    normalized = _normalize_spaces(text)
    match = PRICE_ONLY_RE.fullmatch(normalized)
    if not match:
        return None

    value = _normalize_price_value(match.group(1))
    if value is None:
        return None

    return f"${value:.2f}"


def is_price_token(token: OCRToken) -> bool:
    return normalize_price_text(token.text) is not None


def extract_price_match(text: str) -> PriceMatch | None:
    price_text = normalize_price_text(text)
    if price_text is None:
        return None

    value = _normalize_price_value(price_text)
    if value is None:
        return None

    normalized = _normalize_spaces(text)
    normalized = LEADING_BULLET_RE.sub("", normalized).strip()

    return PriceMatch(
        price_text=price_text,
        price_value=value,
        name_text=normalized,
    )


def _is_badge_token(token: OCRToken) -> bool:
    text = _normalize_spaces(token.text).upper().replace(" ", "")
    return text in {word.replace(" ", "") for word in BADGE_WORDS}


def _looks_like_headerish_text(text: str) -> bool:
    text = _normalize_spaces(text)
    if not text:
        return False

    if _word_count(text) > 5:
        return False
    if len(text) > 36:
        return False
    if "," in text or ":" in text or ";" in text:
        return False

    upper_ratio = _uppercase_ratio(text)
    if upper_ratio >= 0.75:
        return True

    words = [part for part in text.split(" ") if part]
    titleish = sum(1 for word in words if word[:1].isupper())
    return bool(words) and titleish >= max(1, len(words) - 1)


def _looks_like_nameish_token(token: OCRToken) -> bool:
    text = _normalize_spaces(token.text)
    if not text:
        return False

    if is_price_token(token):
        return False

    if _is_badge_token(token):
        return False

    if _alpha_count(text) < 2:
        return False

    if text.count(",") >= 2:
        return False

    # Long sentence-like fragments are usually descriptions, not the title.
    if len(text) > 50 and _uppercase_ratio(text) < 0.55:
        return False

    return True


def _token_style_score(token: OCRToken) -> float:
    text = _normalize_spaces(token.text)
    score = 0.0

    upper_ratio = _uppercase_ratio(text)
    if upper_ratio > 0.85:
        score += 2.2
    elif upper_ratio > 0.55:
        score += 1.3
    elif text[:1].isupper():
        score += 0.6

    if text.count(",") == 1:
        score -= 0.3
    elif text.count(",") >= 2:
        score -= 1.0

    if len(text) > 36:
        score -= 0.5

    return score


def _group_tokens_into_rows(tokens: list[OCRToken]) -> list[list[OCRToken]]:
    if not tokens:
        return []

    sorted_tokens = sorted(tokens, key=lambda token: (token.y_min, token.x_min))
    rows: list[list[OCRToken]] = []

    for token in sorted_tokens:
        if not rows:
            rows.append([token])
            continue

        current_row = rows[-1]
        avg_center_y = sum(item.center_y for item in current_row) / len(current_row)
        avg_height = sum(item.height for item in current_row) / len(current_row)
        tolerance = max(10.0, avg_height * ROW_MERGE_Y_RATIO)

        if abs(token.center_y - avg_center_y) <= tolerance:
            current_row.append(token)
        else:
            rows.append([token])

    for row in rows:
        row.sort(key=lambda token: token.x_min)

    return rows


def _split_window_for_item(
    row_tokens: list[OCRToken],
    price_token: OCRToken,
) -> tuple[list[OCRToken], list[OCRToken]]:
    if not row_tokens:
        return [], []

    # Pick the best anchor nearest to the price.
    best_anchor: OCRToken | None = None
    best_anchor_index = -1
    best_score: float | None = None

    for idx, token in enumerate(row_tokens):
        if not _looks_like_nameish_token(token):
            continue

        gap = price_token.x_min - token.x_max
        if gap < 0 or gap > MAX_NAME_TO_PRICE_GAP:
            continue

        score = _token_style_score(token) - (gap / 220.0)
        if best_score is None or score > best_score:
            best_score = score
            best_anchor = token
            best_anchor_index = idx

    if best_anchor is None:
        return [], []

    selected_name_tokens: list[OCRToken] = [best_anchor]
    skipped_non_name = 0

    # Grow left so two-word / three-word names get fully captured.
    for idx in range(best_anchor_index - 1, -1, -1):
        candidate = row_tokens[idx]
        gap = selected_name_tokens[0].x_min - candidate.x_max

        if gap > MAX_NAME_JOIN_GAP + (skipped_non_name * 70):
            break

        if _is_badge_token(candidate):
            skipped_non_name += 1
            continue

        if _looks_like_nameish_token(candidate):
            selected_name_tokens.insert(0, candidate)
            if len(selected_name_tokens) >= MAX_NAME_TOKENS:
                break
            continue

        # Allow one or two tiny decorative OCR fragments between words.
        if _alpha_count(candidate.text) <= 1 or candidate.width < 42:
            skipped_non_name += 1
            continue

        break

    selected_ids = {id(token) for token in selected_name_tokens}
    inline_desc_tokens: list[OCRToken] = []

    for token in row_tokens:
        if id(token) in selected_ids:
            continue
        if _is_badge_token(token):
            continue
        if token.x_min >= price_token.x_min:
            continue
        if token.x_max <= selected_name_tokens[-1].x_max:
            continue
        if is_price_token(token):
            continue
        inline_desc_tokens.append(token)

    return selected_name_tokens, inline_desc_tokens


def _band_overlap(token: OCRToken, x_min: int, x_max: int) -> float:
    overlap = max(0, min(token.x_max, x_max) - max(token.x_min, x_min))
    width = max(1, token.x_max - token.x_min)
    return overlap / width


def _collect_below_description_tokens(
    rows: list[list[OCRToken]],
    row_index: int,
    name_tokens: list[OCRToken],
    price_token: OCRToken,
) -> list[OCRToken]:
    if not name_tokens:
        return []

    desc_tokens: list[OCRToken] = []
    current_y_max = max([price_token.y_max] + [token.y_max for token in name_tokens])

    band_x_min = min(token.x_min for token in name_tokens) - 20
    band_x_max = price_token.x_min - 8

    for next_idx in range(row_index + 1, min(len(rows), row_index + 3)):
        next_row = rows[next_idx]
        next_row_y_min = min(token.y_min for token in next_row)
        gap = next_row_y_min - current_y_max

        if gap < 0 or gap > MAX_DESC_BELOW_GAP:
            break

        if any(is_price_token(token) for token in next_row):
            break

        local_tokens = [
            token
            for token in next_row
            if token.x_min < price_token.x_min and _band_overlap(token, band_x_min, band_x_max) >= 0.18
        ]
        if not local_tokens:
            break

        row_text = " ".join(token.text for token in sorted(local_tokens, key=lambda t: t.x_min))
        if _looks_like_headerish_text(row_text):
            break

        desc_tokens.extend(local_tokens)
        current_y_max = max(token.y_max for token in local_tokens)

    return desc_tokens


def _clean_name_text(text: str) -> str:
    text = _normalize_spaces(text)
    text = LEADING_BULLET_RE.sub("", text).strip()
    return text


def _tokens_to_text(tokens: list[OCRToken]) -> str:
    return _normalize_spaces(" ".join(token.text for token in sorted(tokens, key=lambda t: (t.y_min, t.x_min))))


def build_items(tokens: list[OCRToken]) -> list[OCRItem]:
    rows = _group_tokens_into_rows(tokens)
    items: list[OCRItem] = []
    item_number = 1

    for row_index, row in enumerate(rows):
        price_tokens = [token for token in row if is_price_token(token)]
        if not price_tokens:
            continue

        price_tokens.sort(key=lambda token: token.x_min)
        left_boundary = -10**9

        for price_token in price_tokens:
            window_tokens = [
                token
                for token in row
                if token.x_max <= price_token.x_min + 2 and token.x_min >= left_boundary
            ]

            name_tokens, inline_desc_tokens = _split_window_for_item(window_tokens, price_token)
            if not name_tokens:
                left_boundary = price_token.x_max + 2
                continue

            below_desc_tokens = _collect_below_description_tokens(rows, row_index, name_tokens, price_token)
            all_desc_tokens = inline_desc_tokens + below_desc_tokens

            name_text = _clean_name_text(_tokens_to_text(name_tokens))
            price_text = normalize_price_text(price_token.text)
            description_text = _tokens_to_text(all_desc_tokens)

            if not name_text or not price_text:
                left_boundary = price_token.x_max + 2
                continue

            source_tokens = name_tokens + all_desc_tokens + [price_token]
            source_tokens_sorted = sorted(source_tokens, key=lambda t: (t.y_min, t.x_min))

            x_min = min(token.x_min for token in source_tokens_sorted)
            y_min = min(token.y_min for token in source_tokens_sorted)
            x_max = max(token.x_max for token in source_tokens_sorted)
            y_max = max(token.y_max for token in source_tokens_sorted)

            items.append(
                OCRItem(
                    item_number=item_number,
                    name=name_text,
                    price=price_text,
                    description=description_text,
                    x_min=x_min,
                    y_min=y_min,
                    x_max=x_max,
                    y_max=y_max,
                    source_text=_tokens_to_text(source_tokens_sorted),
                    line_count=1 + (1 if description_text else 0),
                    category="Uncategorized",
                )
            )
            item_number += 1
            left_boundary = price_token.x_max + 2

    return items


def items_to_dict(items: list[OCRItem]) -> list[dict[str, Any]]:
    return [asdict(item) for item in items]