# Menu OCR Backend Starter

A small Python-only backend project for testing PaddleOCR on menu images.

This starter keeps things simple:
- one input image in
- light preprocessing
- PaddleOCR run
- raw OCR JSON saved
- overlay image saved
- grouped text lines saved for easy debugging

## Project structure

```text
menu-ocr-backend/
├─ app/
│  ├─ config.py
│  ├─ io_utils.py
│  ├─ preprocess.py
│  ├─ ocr_engine.py
│  ├─ line_builder.py
│  └─ cli.py
├─ data/
│  ├─ input/
│  │  └─ tiffins1.jpg
│  └─ output/
├─ main.py
├─ requirements.txt
└─ README.md
```

## Recommended Python version

Use Python 3.10, 3.11, or 3.12.

## Setup

### 1. Create and activate a virtual environment

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Upgrade pip

```bash
python -m pip install --upgrade pip
```

### 3. Install PaddlePaddle first

For CPU-only testing, install PaddlePaddle using the official command:

```bash
python -m pip install paddlepaddle==3.2.0 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
```

Then install the rest:

```bash
python -m pip install -r requirements.txt
```

## Run the sample menu test

```bash
python main.py data/input/tiffins1.jpg
```

## Useful test flags

Skip upscaling:

```bash
python main.py data/input/tiffins1.jpg --skip-upscale
```

Lower or raise OCR confidence threshold:

```bash
python main.py data/input/tiffins1.jpg --text-threshold 0.15
python main.py data/input/tiffins1.jpg --text-threshold 0.40
```

Send output somewhere else:

```bash
python main.py data/input/tiffins1.jpg --output-root debug_runs
```

## What gets saved

After a run, you should see a folder like this:

```text
data/output/tiffins1/
├─ tiffins1_preprocessed.png
├─ ocr_raw.json
├─ ocr_overlay.png
├─ lines.json
└─ ocr_text.txt
```

### Files explained

- `tiffins1_preprocessed.png`: the image actually sent to OCR
- `ocr_raw.json`: full PaddleOCR result object in JSON form
- `ocr_overlay.png`: image with OCR boxes drawn on it
- `lines.json`: grouped lines with bounding boxes and scores
- `ocr_text.txt`: plain text line output for quick inspection

## Debugging workflow

When OCR looks wrong, check these in order:

1. `tiffins1_preprocessed.png`
2. `ocr_overlay.png`
3. `ocr_raw.json`
4. `lines.json`
5. `ocr_text.txt`

That way you can tell whether the issue is:
- image quality
- OCR detection
- text recognition
- or your own line grouping logic

## Next step after this works

Once raw OCR is stable, the next backend-only step should be a separate parser file that turns OCR lines into:
- section headers
- item names
- prices
- optional descriptions

Keep that as a separate stage so OCR debugging stays clean.
