# PDF to Text Converter

Batch-converts PDF files to plain text. Handles multi-column layouts and tables common in oral history transcripts.

## Setup

```bash
pip install -r requirements.txt
```

## Usage

```bash
python convert.py [input_folder] [--output-dir OUTPUT_DIR]
```

**Convert all PDFs in the current directory:**
```bash
python convert.py
```

**Convert all PDFs in a specific folder:**
```bash
python convert.py /path/to/pdfs
```

**Write output files to a different folder:**
```bash
python convert.py /path/to/pdfs --output-dir /path/to/output
```

## Output

Each PDF produces a `.txt` file with the same base name (e.g. `alston-legacy.pdf` → `alston-legacy.txt`). By default the `.txt` file is written alongside the PDF. Use `--output-dir` to collect all output in one place.

Pages are separated by markers:
```
--- Page 1 ---

...text...

--- Page 2 ---

...text...
```

## How It Works

- **Tables** are extracted and rendered as `cell | cell` rows before the surrounding text.
- **Multi-column text** is detected by finding horizontal gaps between words. Columns are read left-to-right, each top-to-bottom, so the output reads naturally even when the source PDF uses a two-column layout.
- **Single-column pages** are passed through as-is.
