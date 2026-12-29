# Obsidian Lecture Summarizer

An Agent Skill & Plugin package that turns a **YouTube lecture URL**, **local MP4 video**, or **PDF slide deck** into a structured, verified **Obsidian Markdown note** with embedded slide screenshots, clickable timestamps, Mermaid diagrams, and deterministic validation.

## How It Works

```mermaid
flowchart LR
    A["YouTube URL / MP4 / PDF"] --> B["prepare_lecture.py"]
    B --> C["manifest.json + Segments + Candidate Slides"]
    C --> D["summarize_workflow.py (Parallel Segment Readers)"]
    D --> E["Merge & Style (obsidian-style.md)"]
    E --> F["Fresh Verifier Loop"]
    F --> G["verify_note.py (Deterministic Checks)"]
    G --> H["Verified Obsidian Note (.md)"]
```

1. **Prepare (`prepare_lecture.py`)**: Downloads YouTube video and original VTT captions (if applicable), slices videos losslessly into `< 100 MB` segments (or renders PDF pages to PNGs and extracts per-page text), deduplicates candidate slide frames, and writes `manifest.json`.
2. **Orchestrate (`summarize_workflow.py`)**: Runs a multi-agent workflow via `run_workflow`:
   - Reads all video segments or PDF chunks in parallel with isolated agents.
   - Merges findings, curates selected slide PNGs into `assets/`, and writes a styled Obsidian note following [`obsidian-style.md`](skills/obsidian-lecture-summarizer/references/obsidian-style.md).
   - Audits the draft with an independent fresh verifier agent (up to 3 iterations) until approved.
3. **Validate (`verify_note.py`)**: Checks YAML frontmatter, embedded local image assets, balanced code fences, Mermaid `<br>` tags, YouTube `&t=` timestamp math, Obsidian `[[wikilinks]]` and heading anchors, and prose arrow formatting.

## Requirements

- **Python 3.10+** with packages in [`requirements.txt`](requirements.txt) (`numpy`, `Pillow`)
- **Video support**: `ffmpeg`, `ffprobe`, `uvx` (for `yt-dlp`), and `node` at `/usr/bin/node` (used by `yt-dlp` JS runtime for YouTube)
- **PDF support**: `poppler-utils` (`pdfinfo`, `pdftoppm`, `pdftotext`)
- **Agent runtime**: Supports Agent Skills (`skills/<name>/SKILL.md`) and `run_workflow`

## Installation

### Option 1: Install as a Plugin / Skill Repository

Clone into your workspace `.agents/plugins/` or global `~/.gemini/config/plugins/` directory (discovered automatically via `plugin.json`):

```bash
git clone https://github.com/Faewon/obsidian-lecture-summarizer.git \
  ~/.gemini/config/plugins/obsidian-lecture-summarizer
```

Or copy only the skill folder into your `skills/` directory:

```bash
git clone https://github.com/Faewon/obsidian-lecture-summarizer.git /tmp/ols && \
  cp -r /tmp/ols/skills/obsidian-lecture-summarizer ~/.gemini/config/skills/obsidian-lecture-summarizer
```

### Option 2: Install Dependencies

```bash
pip install -r requirements.txt
sudo apt install ffmpeg poppler-utils nodejs
```

## Quick Start

Let `SKILL_DIR` point to your installed `skills/obsidian-lecture-summarizer` folder.

### 1. Prepare segments and manifest

```bash
python3 "$SKILL_DIR/scripts/prepare_lecture.py" \
  --source "https://www.youtube.com/watch?v=VIDEO_ID" \
  --target-md "/path/to/vault/Lecture-01.md" \
  --workdir "/tmp/lecture-work"
```

Key options for `prepare_lecture.py`:

| Flag | Default | Description |
| --- | --- | --- |
| `--source` | *(required)* | YouTube URL, local `.mp4` path, or `.pdf` path |
| `--target-md` | *(required)* | Output Obsidian Markdown file path |
| `--workdir` | *(required)* | Scratch directory for segments, transcripts, and `manifest.json` |
| `--slug` | Derived from note name | Asset subfolder slug |
| `--assets-dir` | `<target_dir>/assets` | Override directory for curated slide images |
| `--videos-dir` | `<target_dir>/videos` | Override directory for downloaded YouTube MP4s |
| `--max-seg-mb` | `70.0` | Maximum size (MB) per video segment |
| `--seg-minutes` | `12.0` | Target duration (minutes) per video segment |
| `--pdf-chunk-pages` | `8` | Pages per chunk when summarizing a PDF |
| `--frame-interval` | `5` | Seconds between sampled frames for slide deduplication |
| `--no-extract-frames` | `False` | Skip extracting candidate frames from video |

### 2. Run the multi-agent summarization workflow

Invoke `run_workflow` with `ScriptPath` set to `$SKILL_DIR/scripts/summarize_workflow.py` and `Args`:

```json
{
  "manifest_path": "/tmp/lecture-work/manifest.json",
  "style_path": "<SKILL_DIR>/references/obsidian-style.md",
  "verify_script": "<SKILL_DIR>/scripts/verify_note.py",
  "language": "vi"
}
```

Set `"language": "en"` for English notes; `"vi"` (default) writes Vietnamese main text with original English technical terms in parentheses.

### 3. Run deterministic verification

```bash
python3 "$SKILL_DIR/scripts/verify_note.py" --md "/path/to/vault/Lecture-01.md"
```

You can test the validator right away on the included example note:

```bash
python3 skills/obsidian-lecture-summarizer/scripts/verify_note.py \
  --md skills/obsidian-lecture-summarizer/examples/sample-lecture-note.md
```

## Repository Structure

```text
obsidian-lecture-summarizer/
├── plugin.json                                     # Plugin manifest
├── README.md                                       # Project overview and usage
├── LICENSE                                         # MIT License
├── requirements.txt                                # Python dependencies
└── skills/
    └── obsidian-lecture-summarizer/
        ├── SKILL.md                                # Skill manifest & agent instructions
        ├── scripts/
        │   ├── prepare_lecture.py                  # Media download, slicing, frame dedup
        │   ├── summarize_workflow.py               # Multi-agent workflow orchestration
        │   └── verify_note.py                      # Deterministic Obsidian note validator
        ├── references/
        │   └── obsidian-style.md                   # Note style, callout, slide & Mermaid rules
        ├── resources/
        │   └── lecture-note-template.md            # Reusable Obsidian Markdown template
        └── examples/
            ├── sample-lecture-note.md              # Verified example output note
            └── sample-manifest.json                # Example manifest.json produced by Step 1
```

## License

[MIT](LICENSE)
