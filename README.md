# Gentle Batch Processor for Aviary-Style Transcripts

A Python command-line tool that batch processes oral history transcripts through the [Gentle forced aligner](https://github.com/strob/gentle), then transforms the output to match Aviary's time-coded transcript format.

## Prerequisites

1. **Gentle** must be running locally (or on an accessible server). See the [Gentle repository](https://github.com/strob/gentle) for installation instructions.

2. **Python 3.9+** with the `requests` library:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### Basic Usage

```bash
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned
```

This will:
1. Scan `./interviews` for matching pairs of AV files and `.txt` transcripts (matched by filename)
2. Send each pair to Gentle for alignment
3. Transform the output to Aviary format
4. Save results to `./aligned`

### Command-Line Options

| Option | Description |
|--------|-------------|
| `--input-dir`, `-i` | Directory containing AV files and transcript `.txt` files (required) |
| `--output-dir`, `-o` | Directory for processed output files (required) |
| `--gentle-url` | Gentle API URL (default: `http://localhost:8765`) |
| `--dry-run` | List files that would be processed without actually processing them |
| `--force` | Reprocess files even if output already exists |
| `--timeout` | Timeout for Gentle API requests in seconds (default: 1800 = 30 minutes) |

### Examples

```bash
# Preview what would be processed (no actual processing)
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --dry-run

# Force reprocessing of all files (even if output exists)
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --force

# Use a remote Gentle server
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned \
    --gentle-url http://192.168.1.100:8765

# Increase timeout for very large files
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --timeout 3600
```

## Input Format

### Directory Structure

Place your AV files and transcripts in the input directory, matched by filename:

```
interviews/
├── interview_001.mp4
├── interview_001.txt
├── interview_002.mp3
├── interview_002.txt
└── ...
```

### Supported AV Formats

- `.mp4`, `.mp3`, `.wav`, `.m4a`, `.mov`, `.flac`, `.ogg`, `.webm`

### Transcript Format

Transcripts should be plain text files with speaker labels at the start of lines:

```
BOB RAYNOR: This is Bob Raynor, speaking with Gerald Alston...
GERALD ALSTON: I was raised up at the Wedge Plantation...
BR: How old were you then?
GA: I might have been like nine, eleven years old...
```

Continuation paragraphs (without speaker labels) are also supported:

```
GA: Well, Mr. Holbrook learned me a lot of stuff about cutting trees...
  Then after he retire, I was out here for about a year and a half by myself...
```

## Output Format

For each processed file, the script creates:

- `{basename}_aligned.txt` - Time-coded transcript in Aviary format
- `{basename}_gentle.json` - Raw Gentle output (for debugging/reference)

### Aviary Format Example

```
[00:00:01]
BOB RAYNOR: This is Bob Raynor, speaking with Gerald Alston on November 23rd, 2015...

[00:00:23]
GERALD ALSTON: I was raised up at the Wedge Plantation...

[00:01:00]
BR: How old were you then?

[00:01:01]
GA: I might have been like nine, eleven years old...

...

TRANSCRIPTION END
```

Features of the output:
- Time codes in `[HH:MM:SS]` format at the start of each paragraph
- Speaker labels for new speaker turns
- Continuation paragraphs without speaker labels
- Curly quotes and apostrophes normalized
- `TRANSCRIPTION END` marker at the end

## Processing Behavior

- **Skip by default**: Files that already have output in the output directory are skipped. Use `--force` to reprocess.
- **Progress tracking**: Shows progress like `[3/25] Processing interview_003.mp4...`
- **Error handling**: Failed files are logged but processing continues with remaining files
- **Retry logic**: Connection errors retry up to 3 times with exponential backoff

## Troubleshooting

### "Connection refused" errors

Make sure Gentle is running:
```bash
# If using Docker
docker run -p 8765:8765 lowerquality/gentle

# Or check if the service is running
curl http://localhost:8765
```

### Timeouts on large files

Increase the timeout:
```bash
python gentle_batch_processor.py --input-dir ./interviews --output-dir ./aligned --timeout 7200
```

### No matching pairs found

- Ensure AV files and transcripts have the same base filename (e.g., `interview.mp4` and `interview.txt`)
- Check that transcript files have the `.txt` extension
- Use `--dry-run` to see what files are being detected

## License

This tool is provided as-is for oral history transcription workflows.
