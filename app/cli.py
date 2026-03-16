from __future__ import annotations

import argparse
from pathlib import Path

from app.category_builder import build_categories, categories_to_dict
from app.config import AppConfig
from app.io_utils import ensure_dir, save_csv, save_json, save_pil_image, save_text
from app.item_builder import build_items, items_to_dict
from app.item_visualizer import render_category_boxes, render_item_boxes
from app.line_builder import (
    build_lines,
    build_tokens,
    extract_ocr_payload,
    lines_to_dict,
    lines_to_plain_text,
)
from app.ocr_engine import MenuOCREngine
from app.preprocess import preprocess_for_ocr


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run PaddleOCR on a menu image.")
    parser.add_argument("image", type=Path, help="Path to the image to process")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("data/output"),
        help="Root folder for debug/output files",
    )
    parser.add_argument(
        "--skip-upscale",
        action="store_true",
        help="Skip image upscaling during preprocessing",
    )
    parser.add_argument(
        "--min-width",
        type=int,
        default=1200,
        help="Upscale images smaller than this width",
    )
    parser.add_argument(
        "--text-threshold",
        type=float,
        default=0.25,
        help="Minimum recognition score PaddleOCR should keep",
    )
    return parser


def _price_to_float(price_text: str) -> float | None:
    cleaned = price_text.replace("$", "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _build_item_csv_rows(items) -> list[dict]:
    rows: list[dict] = []
    for item in items:
        rows.append(
            {
                "item_number": item.item_number,
                "category": item.category,
                "name": item.name,
                "description": item.description,
                "price_text": item.price,
                "price_value": _price_to_float(item.price),
                "source_text": item.source_text,
                "line_count": item.line_count,
                "x_min": item.x_min,
                "y_min": item.y_min,
                "x_max": item.x_max,
                "y_max": item.y_max,
            }
        )
    return rows


def _build_category_csv_rows(categories) -> list[dict]:
    rows: list[dict] = []
    for category in categories:
        rows.append(
            {
                "category_number": category.category_number,
                "name": category.name,
                "item_count": category.item_count,
                "item_numbers": ",".join(str(n) for n in category.item_numbers),
                "header_x_min": category.header_x_min,
                "header_y_min": category.header_y_min,
                "header_x_max": category.header_x_max,
                "header_y_max": category.header_y_max,
                "group_x_min": category.group_x_min,
                "group_y_min": category.group_y_min,
                "group_x_max": category.group_x_max,
                "group_y_max": category.group_y_max,
            }
        )
    return rows


def main() -> None:
    args = build_parser().parse_args()
    if not args.image.exists():
        raise SystemExit(f"Image not found: {args.image}")

    config = AppConfig(
        output_root=args.output_root,
        min_width_for_upscale=args.min_width,
        upscale_enabled=not args.skip_upscale,
        text_rec_score_thresh=args.text_threshold,
    )

    run_dir = ensure_dir(config.run_output_dir(args.image.stem))
    preprocessed_path = run_dir / f"{args.image.stem}_preprocessed.png"

    preprocess_for_ocr(
        image_path=args.image,
        output_path=preprocessed_path,
        min_width=config.min_width_for_upscale,
        upscale_enabled=config.upscale_enabled,
    )

    engine = MenuOCREngine(config)
    artifacts = engine.run(preprocessed_path)

    save_json(run_dir / "ocr_raw.json", artifacts.raw_json)

    ocr_res_img = artifacts.visual_images.get("ocr_res_img")
    if ocr_res_img is not None:
        save_pil_image(run_dir / "ocr_overlay.png", ocr_res_img)

    preprocessed_visual = artifacts.visual_images.get("preprocessed_img")
    if preprocessed_visual is not None:
        save_pil_image(run_dir / "preprocessed_visual.png", preprocessed_visual)

    payload = extract_ocr_payload(artifacts.raw_json)
    tokens = build_tokens(artifacts.raw_json)
    lines = build_lines(artifacts.raw_json, config)

    save_json(run_dir / "lines.json", lines_to_dict(lines))
    save_text(run_dir / "ocr_text.txt", lines_to_plain_text(lines))

    items = build_items(tokens)
    categories = build_categories(lines, items)

    save_json(run_dir / "items.json", items_to_dict(items))
    save_json(run_dir / "categories.json", categories_to_dict(categories))

    save_csv(
        run_dir / "menu_items.csv",
        _build_item_csv_rows(items),
        [
            "item_number",
            "category",
            "name",
            "description",
            "price_text",
            "price_value",
            "source_text",
            "line_count",
            "x_min",
            "y_min",
            "x_max",
            "y_max",
        ],
    )

    save_csv(
        run_dir / "menu_categories.csv",
        _build_category_csv_rows(categories),
        [
            "category_number",
            "name",
            "item_count",
            "item_numbers",
            "header_x_min",
            "header_y_min",
            "header_x_max",
            "header_y_max",
            "group_x_min",
            "group_y_min",
            "group_x_max",
            "group_y_max",
        ],
    )

    render_item_boxes(preprocessed_path, items, run_dir / "items_overlay.png")
    render_category_boxes(preprocessed_path, categories, run_dir / "categories_overlay.png")

    print(f"Done. Output saved to: {run_dir}")
    print(f"OCR payload keys: {', '.join(sorted(payload.keys())) if payload else '[none found]'}")
    print(f"Detected token count: {len(tokens)}")
    print(f"Detected line count: {len(lines)}")
    print(f"Detected item count: {len(items)}")
    print(f"Detected category count: {len(categories)}")
    print(f"CSV saved: {run_dir / 'menu_items.csv'}")
    print(f"CSV saved: {run_dir / 'menu_categories.csv'}")

    print("Category preview:")
    for category in categories[:12]:
        print(f"- #{category.category_number}: {category.name} ({category.item_count} items)")

    print("Item preview:")
    for item in items[:20]:
        desc_suffix = f" | desc={item.description}" if item.description else ""
        print(f"- #{item.item_number}: {item.name} -> {item.price} | category={item.category}{desc_suffix}")


if __name__ == "__main__":
    main()