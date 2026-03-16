from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from app.category_builder import OCRCategory
from app.item_builder import OCRItem


ITEM_PALETTE: list[tuple[int, int, int]] = [
    (231, 76, 60),
    (52, 152, 219),
    (46, 204, 113),
    (241, 196, 15),
    (155, 89, 182),
    (230, 126, 34),
    (26, 188, 156),
    (149, 165, 166),
]

CATEGORY_PALETTE: list[tuple[int, int, int]] = [
    (255, 0, 255),
    (0, 255, 255),
    (255, 140, 0),
    (50, 205, 50),
    (255, 105, 180),
    (138, 43, 226),
    (70, 130, 180),
    (255, 215, 0),
]


def _padded_box(
    width: int,
    height: int,
    x_min: int,
    y_min: int,
    x_max: int,
    y_max: int,
    pad: int,
) -> list[int]:
    return [
        max(0, x_min - pad),
        max(0, y_min - pad),
        min(width - 1, x_max + pad),
        min(height - 1, y_max + pad),
    ]


def render_item_boxes(image_path: Path, items: list[OCRItem], output_path: Path) -> Path:
    base = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(base)

    for index, item in enumerate(items):
        color = ITEM_PALETTE[index % len(ITEM_PALETTE)]
        box = _padded_box(base.width, base.height, item.x_min, item.y_min, item.x_max, item.y_max, 3)
        draw.rectangle(box, outline=color, width=3)

        label = f"{item.item_number}"
        label_width = 20
        label_box = [box[0], max(0, box[1] - 16), min(base.width - 1, box[0] + label_width), box[1]]
        draw.rectangle(label_box, fill=color)
        draw.text((label_box[0] + 4, label_box[1] + 1), label, fill=(255, 255, 255))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(output_path)
    return output_path


def render_category_boxes(image_path: Path, categories: list[OCRCategory], output_path: Path) -> Path:
    base = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(base)

    for index, category in enumerate(categories):
        color = CATEGORY_PALETTE[index % len(CATEGORY_PALETTE)]

        group_box = _padded_box(
            base.width,
            base.height,
            category.group_x_min,
            category.group_y_min,
            category.group_x_max,
            category.group_y_max,
            8,
        )
        header_box = _padded_box(
            base.width,
            base.height,
            category.header_x_min,
            category.header_y_min,
            category.header_x_max,
            category.header_y_max,
            4,
        )

        draw.rectangle(group_box, outline=color, width=4)
        draw.rectangle(header_box, outline=color, width=2)

        label = f"{category.category_number}: {category.name}"
        label_width = min(base.width - group_box[0], max(80, len(label) * 8 + 10))
        label_box = [
            group_box[0],
            max(0, group_box[1] - 18),
            min(base.width - 1, group_box[0] + label_width),
            group_box[1],
        ]
        draw.rectangle(label_box, fill=color)
        draw.text((label_box[0] + 4, label_box[1] + 2), label, fill=(255, 255, 255))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(output_path)
    return output_path