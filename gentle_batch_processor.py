#!/usr/bin/env python3
"""
Gentle Forced Aligner Batch Processor

Batch processes oral history transcripts through the Gentle forced aligner,
then transforms the output to match Aviary's time-coded transcript format.

Usage:
    python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned
    python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --dry-run
    python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --force
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Optional

import requests

from convert import convert_pdf


# Supported audio/video file extensions
AV_EXTENSIONS = {'.mp4', '.mp3', '.wav', '.m4a', '.mov', '.flac', '.ogg', '.webm', '.mpga'}


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='Batch process transcripts through Gentle forced aligner and convert to Aviary format.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --input-dir ./interviews --output-dir ./aligned
  %(prog)s --input-dir ./interviews --output-dir ./aligned --dry-run
  %(prog)s --input-dir ./interviews --output-dir ./aligned --force
        """
    )
    parser.add_argument(
        '--input-dir', '-i',
        type=Path,
        required=True,
        help='Directory containing AV files and transcript .txt files'
    )
    parser.add_argument(
        '--output-dir', '-o',
        type=Path,
        required=True,
        help='Directory for processed output files'
    )
    parser.add_argument(
        '--gentle-url',
        default='http://localhost:8765',
        help='Gentle API URL (default: http://localhost:8765)'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='List files that would be processed without actually processing them'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        help='Reprocess files even if output already exists'
    )
    parser.add_argument(
        '--timeout',
        type=int,
        default=1800,
        help='Timeout for Gentle API requests in seconds (default: 1800 = 30 minutes)'
    )
    return parser.parse_args()


def convert_pdfs_in_dir(input_dir: Path) -> None:
    """
    Convert any PDF files whose stem matches an AV file in the same directory
    to .txt, skipping PDFs that already have a matching .txt file.
    """
    av_stems = {
        f.stem
        for f in input_dir.iterdir()
        if f.is_file() and f.suffix.lower() in AV_EXTENSIONS
    }

    for pdf_path in sorted(input_dir.glob("*.pdf")):
        if pdf_path.stem not in av_stems:
            continue
        txt_path = input_dir / (pdf_path.stem + ".txt")
        if txt_path.exists():
            print(f"  PDF already converted (txt exists): {pdf_path.name}")
            continue
        print(f"  Converting PDF to txt: {pdf_path.name}")
        try:
            convert_pdf(pdf_path, txt_path)
        except Exception as e:
            print(f"  Error converting {pdf_path.name}: {e}")


def find_file_pairs(input_dir: Path) -> list[tuple[Path, Path]]:
    """
    Find matching pairs of AV files and transcript files.

    Returns list of tuples: (av_file_path, transcript_path)
    Also prints warnings for unmatched files.
    """
    pairs = []
    av_files = {}
    txt_files = {}

    for file_path in input_dir.iterdir():
        if file_path.is_file():
            if file_path.suffix.lower() in AV_EXTENSIONS:
                av_files[file_path.stem] = file_path
            elif file_path.suffix.lower() == '.txt':
                txt_files[file_path.stem] = file_path

    # Find matches
    matched_stems = set(av_files.keys()) & set(txt_files.keys())
    for stem in sorted(matched_stems):
        pairs.append((av_files[stem], txt_files[stem]))

    # Report unmatched files
    unmatched_av = set(av_files.keys()) - matched_stems
    unmatched_txt = set(txt_files.keys()) - matched_stems

    if unmatched_av:
        print(f"Warning: {len(unmatched_av)} AV file(s) without matching transcript:")
        for stem in sorted(unmatched_av):
            print(f"  - {av_files[stem].name}")

    if unmatched_txt:
        print(f"Warning: {len(unmatched_txt)} transcript(s) without matching AV file:")
        for stem in sorted(unmatched_txt):
            print(f"  - {txt_files[stem].name}")

    return pairs


def format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable format."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def send_to_gentle(
    audio_path: Path,
    transcript_path: Path,
    gentle_url: str,
    timeout: int,
    max_retries: int = 3
) -> Optional[dict]:
    """
    Send audio and transcript to Gentle API for alignment.

    Returns the JSON response from Gentle, or None if all retries failed.
    """
    url = f"{gentle_url.rstrip('/')}/transcriptions?async=false"

    # Show file size to give user an idea of processing time
    file_size = audio_path.stat().st_size
    print(f"  File size: {format_file_size(file_size)}")
    print(f"  Uploading and processing (this may take several minutes for large files)...")
    sys.stdout.flush()

    for attempt in range(max_retries):
        try:
            start_time = time.time()
            with open(audio_path, 'rb') as audio_file, open(transcript_path, 'rb') as transcript_file:
                files = {
                    'audio': (audio_path.name, audio_file),
                    'transcript': (transcript_path.name, transcript_file)
                }
                response = requests.post(url, files=files, timeout=timeout)
                response.raise_for_status()
                elapsed = time.time() - start_time
                print(f"  Alignment completed in {elapsed:.1f} seconds")
                return response.json()
        except requests.exceptions.Timeout:
            print(f"  Timeout on attempt {attempt + 1}/{max_retries} (timeout={timeout}s)")
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt * 5  # 5, 10, 20 seconds
                print(f"  Retrying in {wait_time} seconds...")
                time.sleep(wait_time)
        except requests.exceptions.ConnectionError as e:
            print(f"  Connection error on attempt {attempt + 1}/{max_retries}: {e}")
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt * 5
                print(f"  Retrying in {wait_time} seconds...")
                time.sleep(wait_time)
        except requests.exceptions.HTTPError as e:
            print(f"  HTTP error: {e}")
            print(f"  Response: {response.text[:500] if response.text else 'empty'}")
            return None
        except json.JSONDecodeError as e:
            print(f"  Invalid JSON response: {e}")
            print(f"  Response text: {response.text[:500] if response.text else 'empty'}")
            return None

    print(f"  Failed after {max_retries} attempts")
    return None


def format_timestamp(seconds: float) -> str:
    """Convert seconds to [HH:MM:SS] format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    return f"[{hours:02d}:{minutes:02d}:{secs:02d}]"


def normalize_text(text: str) -> str:
    """
    Normalize text by converting curly quotes/apostrophes to straight ones
    and removing them (as seen in Aviary output).
    """
    # Replace curly quotes and apostrophes
    replacements = {
        '\u2018': '',  # Left single quote
        '\u2019': '',  # Right single quote (apostrophe)
        '\u201c': '',  # Left double quote
        '\u201d': '',  # Right double quote
        '\u2014': '',  # Em dash
        "'": '',       # Straight apostrophe
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def parse_paragraphs(transcript: str) -> list[dict]:
    """
    Parse transcript into paragraphs, handling both speaker-labeled lines
    and continuation paragraphs.

    The input format has:
    - Lines starting with SPEAKER: (like "GA:", "BR:", "BOB RAYNOR:")
    - Continuation lines that start with spaces or just text

    Returns list of dicts with:
    - 'speaker': speaker label (or None for continuations)
    - 'text': paragraph text
    - 'content_start_offset': offset where content begins in original
    - 'is_continuation': True if this continues previous speaker
    """
    paragraphs = []
    # Pattern to match speaker labels at the start of lines
    # Optionally allows a timestamp prefix like "00:14 " or "02:17 "
    speaker_pattern = re.compile(r'^(?:\d{1,2}:\d{2}\s+)?([A-Z][A-Za-z\s\.]*?):\s*', re.MULTILINE)
    # Pattern to match PDF page markers and page headers (e.g., "--- Page 1 ---", "ALSTON 2")
    page_marker_pattern = re.compile(r'^---\s*Page\s+\d+\s*---$')
    page_header_pattern = re.compile(r'^[A-Z]+\s+\d+$')

    # Split by lines while tracking offsets
    lines = transcript.split('\n')
    current_offset = 0
    current_speaker = None
    # Track whether previous line was blank (indicates a true paragraph break)
    prev_blank = True

    for line in lines:
        line_start = current_offset
        line_stripped = line.strip()

        if not line_stripped:
            prev_blank = True
            current_offset += len(line) + 1  # +1 for newline
            continue

        # Skip PDF artifacts (page markers and page headers)
        if page_marker_pattern.match(line_stripped) or page_header_pattern.match(line_stripped):
            # Reset prev_blank so surrounding blank lines from page breaks
            # don't interrupt merging of wrapped text across page boundaries
            prev_blank = False
            current_offset += len(line) + 1
            continue

        # Check if line starts with a speaker label
        match = speaker_pattern.match(line_stripped)
        if match:
            speaker = match.group(1).strip()
            text = line_stripped[match.end():].strip()
            content_start = line_start + line.find(line_stripped) + match.end()
            current_speaker = speaker

            paragraphs.append({
                'speaker': speaker,
                'text': text,
                'content_start_offset': content_start,
                'line_start_offset': line_start,
                'is_continuation': False
            })
            prev_blank = False
        else:
            text = line_stripped
            content_start = line_start + line.find(line_stripped)

            # If previous line was NOT blank and we have a preceding paragraph
            # with a speaker, this is a wrapped continuation of the same
            # paragraph — merge it. We check for speaker to avoid merging
            # metadata headers into content.
            if not prev_blank and paragraphs and paragraphs[-1].get('speaker'):
                paragraphs[-1]['text'] += ' ' + text
            else:
                # True continuation paragraph (after a blank line)
                paragraphs.append({
                    'speaker': current_speaker,
                    'text': text,
                    'content_start_offset': content_start,
                    'line_start_offset': line_start,
                    'is_continuation': True
                })
            prev_blank = False

        current_offset += len(line) + 1  # +1 for newline

    return paragraphs


def build_offset_to_timestamp_map(words: list[dict]) -> dict[int, float]:
    """
    Build a mapping from character offsets to timestamps.

    Uses startOffset from Gentle words array to map positions to start times.
    """
    offset_map = {}
    for word in words:
        if word.get('case') == 'success' and 'start' in word:
            offset_map[word['startOffset']] = word['start']
    return offset_map


def find_timestamp_for_paragraph(
    paragraph: dict,
    words: list[dict],
    default_end_offset: int
) -> Optional[float]:
    """
    Find the timestamp for a paragraph.

    Looks for the first successfully aligned word starting from the paragraph's offset.
    """
    start = paragraph['content_start_offset']

    # Find the first aligned word at or after this offset
    for word in words:
        offset = word.get('startOffset', -1)
        if offset >= start:
            if word.get('case') == 'success' and 'start' in word:
                return word['start']

    return None


def transform_to_aviary_format(gentle_json: dict, original_transcript: str) -> str:
    """
    Transform Gentle output to Aviary text format.

    Returns formatted text string with time codes.
    """
    words = gentle_json.get('words', [])

    # Use Gentle's transcript for offset calculation (preserves original line endings)
    # This ensures our offsets match Gentle's word startOffset values
    gentle_transcript = gentle_json.get('transcript', original_transcript)

    # Parse Gentle's transcript into paragraphs (for accurate offset matching)
    paragraphs = parse_paragraphs(gentle_transcript)

    if not paragraphs:
        # If no paragraphs found, return normalized transcript with single timestamp
        return f"[00:00:00]\n{normalize_text(original_transcript)}\n\nTRANSCRIPTION END\n"

    output_lines = []
    last_timestamp = 0.0

    for para in paragraphs:
        timestamp = find_timestamp_for_paragraph(para, words, len(gentle_transcript))

        # Use found timestamp or increment from last
        if timestamp is not None:
            time_str = format_timestamp(timestamp)
            last_timestamp = timestamp
        else:
            time_str = format_timestamp(last_timestamp)

        # Add timestamp line
        output_lines.append(time_str)

        # Add text (with speaker label if not a continuation)
        normalized_text = normalize_text(para['text'])
        if para['is_continuation']:
            # Continuation paragraph - no speaker label
            output_lines.append(normalized_text)
        else:
            # New speaker turn
            speaker_line = f"{para['speaker']}: {normalized_text}"
            output_lines.append(speaker_line)

        # Add blank line between paragraphs
        output_lines.append("")

    # Add transcription end marker
    output_lines.append("TRANSCRIPTION END")
    output_lines.append("")

    return "\n".join(output_lines)


def process_file_pair(
    av_path: Path,
    transcript_path: Path,
    output_dir: Path,
    gentle_url: str,
    timeout: int,
    force: bool = False
) -> bool:
    """
    Process a single AV file + transcript pair.

    Returns True if successful, False otherwise.
    """
    basename = av_path.stem
    output_txt = output_dir / f"{basename}_aligned.txt"
    output_json = output_dir / f"{basename}_gentle.json"

    # Check if already processed
    if not force and output_txt.exists():
        print(f"  Skipping (output exists, use --force to reprocess)")
        return True

    # Read original transcript
    try:
        original_transcript = transcript_path.read_text(encoding='utf-8')
    except Exception as e:
        print(f"  Error reading transcript: {e}")
        return False

    # Send to Gentle
    print(f"  Sending to Gentle API...")
    gentle_result = send_to_gentle(av_path, transcript_path, gentle_url, timeout)

    if gentle_result is None:
        print(f"  Failed to get alignment from Gentle")
        return False

    # Save raw Gentle output
    try:
        output_json.write_text(json.dumps(gentle_result, indent=2), encoding='utf-8')
        print(f"  Saved Gentle output: {output_json.name}")
    except Exception as e:
        print(f"  Warning: Could not save Gentle JSON: {e}")

    # Transform to Aviary format
    print(f"  Transforming to Aviary format...")
    try:
        aviary_text = transform_to_aviary_format(gentle_result, original_transcript)
    except Exception as e:
        print(f"  Error transforming output: {e}")
        return False

    # Write output
    try:
        output_txt.write_text(aviary_text, encoding='utf-8')
        print(f"  Saved aligned transcript: {output_txt.name}")
    except Exception as e:
        print(f"  Error writing output: {e}")
        return False

    return True


def main():
    args = parse_args()

    # Validate input directory
    if not args.input_dir.exists():
        print(f"Error: Input directory does not exist: {args.input_dir}")
        sys.exit(1)

    if not args.input_dir.is_dir():
        print(f"Error: Input path is not a directory: {args.input_dir}")
        sys.exit(1)

    # Create output directory if needed
    if not args.dry_run:
        args.output_dir.mkdir(parents=True, exist_ok=True)

    # Convert any PDFs that match AV file names before scanning for pairs
    print(f"Checking for PDFs to convert in {args.input_dir}...")
    convert_pdfs_in_dir(args.input_dir)

    # Find file pairs
    print(f"Scanning {args.input_dir}...")
    pairs = find_file_pairs(args.input_dir)

    if not pairs:
        print("No matching AV + transcript pairs found.")
        sys.exit(0)

    print(f"Found {len(pairs)} file pair(s) to process.\n")

    # Dry run mode
    if args.dry_run:
        print("DRY RUN - Files that would be processed:")
        for av_path, txt_path in pairs:
            output_txt = args.output_dir / f"{av_path.stem}_aligned.txt"
            status = "SKIP (exists)" if output_txt.exists() and not args.force else "PROCESS"
            print(f"  [{status}] {av_path.name} + {txt_path.name}")
        sys.exit(0)

    # Process files
    successful = 0
    failed = 0
    skipped = 0

    start_time = time.time()

    for i, (av_path, txt_path) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] Processing {av_path.name}...")

        output_txt = args.output_dir / f"{av_path.stem}_aligned.txt"
        if not args.force and output_txt.exists():
            print(f"  Skipping (output exists)")
            skipped += 1
            continue

        if process_file_pair(av_path, txt_path, args.output_dir, args.gentle_url, args.timeout, args.force):
            successful += 1
        else:
            failed += 1

        print()

    # Summary
    elapsed = time.time() - start_time
    print("=" * 50)
    print(f"Processing complete in {elapsed:.1f} seconds")
    print(f"  Successful: {successful}")
    print(f"  Failed: {failed}")
    print(f"  Skipped: {skipped}")


if __name__ == '__main__':
    main()
