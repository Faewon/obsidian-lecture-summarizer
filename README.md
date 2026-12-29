<div align="center">

<img src="assets/banner.png" alt="Obsidian Lecture Summarizer Banner" width="100%"/>

# Obsidian Lecture Summarizer

**Automated Multi-Agent Lecture & Slide Pipeline for Verified Obsidian Markdown Notes**

*Transform YouTube lectures, local MP4 videos, and PDF slide decks into structured Obsidian notes with curated slide screenshots, clickable timestamps, Mermaid diagrams, and deterministic validation.*

<br/>

<p align="center">
  <a href="https://github.com/Faewon/obsidian-lecture-summarizer"><img src="https://img.shields.io/badge/Agent%20Skill-Plugin%20Ready-7C3AED.svg?style=for-the-badge" alt="Agent Skill"/></a>
  <a href="https://obsidian.md/"><img src="https://img.shields.io/badge/Output-Obsidian%20Markdown-483699.svg?style=for-the-badge&logo=obsidian&logoColor=white" alt="Obsidian Markdown"/></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Runtime-Python%203.10%2B-3776AB.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+"/></a>
  <a href="https://ffmpeg.org/"><img src="https://img.shields.io/badge/Media-FFmpeg%20%2B%20Poppler-007808.svg?style=for-the-badge&logo=ffmpeg&logoColor=white" alt="FFmpeg and Poppler"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-059669.svg?style=for-the-badge" alt="MIT License"/></a>
</p>

[Feature Overview](#feature-overview) •
[Architecture](#system-architecture) •
[Pipeline Deep Dive](#pipeline-deep-dive) •
[Quick Start](#quick-start-guide) •
[CLI Reference](#cli--workflow-reference) •
[Repository Structure](#repository-structure)

</div>

---

> [!IMPORTANT]
> **WHY MULTI-AGENT LECTURE SUMMARIZATION?**
>
> Long lectures (1–3 hour videos or dense PDF slide decks) overwhelm single-pass summarization: visual diagrams on slides get missed, timestamps drift, and details from later chapters get dropped or hallucinated.
>
> **Obsidian Lecture Summarizer** splits media into bounded segments, dispatches isolated parallel readers over both video/slide frames and transcripts, curates deduplicated slide screenshots, and enforces an independent **Fresh Verifier Loop** followed by deterministic Markdown/link validation.

> [!NOTE]
> **Execution Scope & Runtime Compatibility**
> - `prepare_lecture.py` and `verify_note.py` are standalone Python CLI scripts that run in any Python 3.10+ environment with the listed media tools.
> - **Full automated mode (Antigravity)**: `summarize_workflow.py` uses `run_workflow` primitives (`args`, `phase`, `log`, `parallel`, `agent`) and native MP4 + image reading.
> - **Fallback mode (Claude Code, Cursor, Codex, etc.)**: Runtimes without `run_workflow` or native `.mp4` viewing can follow the manual 3-pass fallback in [`SKILL.md`](skills/obsidian-lecture-summarizer/SKILL.md#fallback-mode-runtimes-without-run_workflow-or-native-mp4-reading) using the extracted per-segment transcripts and deduplicated slide PNGs.
> - YouTube downloads invoke `uvx yt-dlp` with `--js-runtimes node:/usr/bin/node` and prefer original captions (`vi-orig`, `en-orig`, `vi`, `en`) to avoid auto-translate rate limits.

---

## Feature Overview

| Capability | What the code actually does |
| :--- | :--- |
| **Multi-source ingestion** | Accepts YouTube URLs, local `.mp4` files, and local `.pdf` slide decks through a single CLI entrypoint (`prepare_lecture.py`). |
| **Lossless video slicing** | Recursively splits videos via `ffmpeg -c copy` so every segment stays under `--max-seg-mb` (default `70 MB`, safely under 100 MB media read limits). |
| **Transcript cleanup** | Parses `.vtt` subtitles into deduplicated `[MM:SS]` / `[H:MM:SS]` cues and slices per-segment transcript files with a ±2 s overlap buffer. |
| **Slide deduplication** | Samples video frames every `--frame-interval` seconds (default `5 s`), compares the main 80% slide area (ignoring webcam corners), and saves only distinct PNGs. |
| **PDF rendering & chunking** | Renders PDF pages to 150 DPI PNGs (`pdftoppm`) and extracts layout-preserving text (`pdftotext -layout`) in configurable page chunks. |
| **Parallel segment reading** | Dispatches one isolated reader agent per segment/chunk returning schema-validated JSON (`topics`, `detailed_notes`, `case_studies`, `pitfalls_and_tips`, `selected_slides`). |
| **Fresh Verifier Loop** | Runs an independent verifier agent (never the note writer) up to 3 attempts against the segment notes, style guide, and `verify_note.py` until `approved: true`. |
| **Deterministic validation** | `verify_note.py` checks YAML frontmatter, local image existence, balanced code fences, Mermaid `<br>` tags, YouTube `&t=` math, `[[wikilinks]]`, and heading anchors. |

---

## Core Capabilities Grid

| Media Preparation | Parallel Multi-Agent Reading | Obsidian Styling | Deterministic Verification |
| :--- | :--- | :--- | :--- |
| • YouTube + VTT download (`yt-dlp`)<br/>• Lossless `<70 MB` MP4 slicing<br/>• Slide-area frame deduplication<br/>• 150 DPI PDF page rendering | • Isolated reader per segment<br/>• Strict JSON output schema<br/>• Slide curation & renaming<br/>• `vi` (default) or `en` output | • YAML frontmatter & TL;DR<br/>• Clickable `&t=XXs` timestamps<br/>• Collapsed `[!abstract]-` galleries<br/>• Mermaid flows & review table | • Fresh verifier audit (up to 3x)<br/>• Image & wikilink resolution<br/>• Heading anchor checking<br/>• Timestamp math verification |

---

## System Architecture

```mermaid
flowchart TD
    subgraph Input_Layer["1. INPUT SOURCES"]
        YT["YouTube URL<br/>(Video + VTT Captions)"]
        MP4["Local MP4 Video<br/>(+ Optional .vtt)"]
        PDF["Local PDF Slide Deck"]
    end

    subgraph Prep_Layer["2. PREPARATION (prepare_lecture.py)"]
        Slice["Lossless MP4 Slicer / PDF Chunker"]
        Dedup["Candidate Slide Frame Deduplicator"]
        Manifest[("manifest.json<br/>(Segments, Transcripts, Frames)")]
    end

    subgraph Agent_Swarm["3. MULTI-AGENT WORKFLOW (summarize_workflow.py)"]
        Readers["Parallel Segment Readers<br/>(1 Isolated Agent per Segment)"]
        Merger["Merge & Style Writer<br/>(obsidian-style.md + Slide Curation)"]
        Verifier["Independent Fresh Verifier<br/>(Up to 3 Audit / Fix Cycles)"]
    end

    subgraph Verify_Layer["4. DETERMINISTIC VALIDATION (verify_note.py)"]
        Checks["Frontmatter • Assets • Timestamps<br/>Mermaid • Wikilinks • Anchors"]
        Note[("Verified Obsidian Note (.md)<br/>+ assets/slide-XX.png")]
    end

    YT & MP4 & PDF --> Slice & Dedup
    Slice & Dedup --> Manifest
    Manifest --> Readers
    Readers -- "Structured Segment JSON" --> Merger
    Merger -- "Draft Note + Curated PNGs" --> Verifier
    Verifier -- "Issues Found -> Fix Agent" --> Merger
    Verifier -- "APPROVED" --> Checks
    Checks -- "ALL CHECKS PASSED" --> Note
```

---

## Pipeline Deep Dive

### 1. Preparation (`scripts/prepare_lecture.py`)
Prepares a deterministic `manifest.json` inside `--workdir`:
- **Video mode**: Probes duration/codec via `ffprobe`, slices into `--seg-minutes` (default `12`) chunks with recursive halving if any segment exceeds `--max-seg-mb` (default `70 MB`), cleans `.vtt` cues, and deduplicates candidate frames by computing mean absolute pixel difference (`> 4.5`) on the left 80% grayscale frame crop (`64×36`) so moving webcam overlays do not trigger duplicate captures.
- **PDF mode**: Reads total page count via `pdfinfo`, renders every page to PNG via `pdftoppm -png -r 150`, extracts layout text via `pdftotext -layout`, and groups pages into `--pdf-chunk-pages` chunks (default `8`).

### 2. Multi-Agent Orchestration (`scripts/summarize_workflow.py`)
Executes three explicit workflow phases:
1. **`Read Segments`**: Fans out `parallel(...)` across all segments in `manifest.json`, enforcing `SEG_SCHEMA` (`segment_id`, `time_or_page_range`, `topics`, `detailed_notes`, `case_studies`, `pitfalls_and_tips`, `mermaid_ideas`, `selected_slides`).
2. **`Merge, Curate Slides & Write Draft`**: Reads [`obsidian-style.md`](skills/obsidian-lecture-summarizer/references/obsidian-style.md), checks sibling notes for consistent frontmatter and `[[wikilink]]` chapter navigation, copies selected slides to `assets/` as sequential `slide-01-....png` files, and writes the Obsidian note.
3. **`Fresh Verification Loop`**: Launches a fresh verifier agent (up to 3 attempts) enforcing `VERIFY_SCHEMA` (`approved`, `missing_facts`, `style_or_script_issues`, `summary`). If not approved, a fix agent resolves every reported issue and re-runs `verify_note.py`.

### 3. Deterministic Validation (`scripts/verify_note.py`)
Runs offline, zero-LLM checks on the final Markdown file and exits non-zero on any failure:
- Opening and closing YAML frontmatter (`---`), auto-detecting the 11-character YouTube ID from `source:`.
- Every local image link (`![...](...)`) exists and is non-empty; warns if `assets/` exists with zero embedded images.
- Balanced triple-backtick code fences and zero HTML `<br>` tags inside `mermaid` blocks.
- Exact second-level match between every clickable YouTube link label (`[MM:SS]` / `[H:MM:SS]`) and its `&t=<seconds>s` query parameter, plus matching video ID.
- All `[[wikilinks]]` and `[[Note#Heading]]` anchors resolve inside the Obsidian vault (detected via `.obsidian/`).
- No raw LaTeX arrows (`$\rightarrow$`, `$\leftrightarrow$`) in prose.

---

## Quick Start Guide

### Prerequisites
- **Python 3.10+**
- **Python packages**: `numpy`, `Pillow` (see [`requirements.txt`](requirements.txt))
- **System CLI tools**:
  - Video: `ffmpeg`, `ffprobe`, `uvx` (for `yt-dlp`), and `node` at `/usr/bin/node`
  - PDF: `poppler-utils` (`pdfinfo`, `pdftoppm`, `pdftotext`)

### Installation

**Install as an Antigravity Plugin** (auto-discovered via [`plugin.json`](plugin.json)):

```bash
git clone https://github.com/Faewon/obsidian-lecture-summarizer.git \
  ~/.gemini/config/plugins/obsidian-lecture-summarizer
```

**Or install only the Skill folder:**

```bash
git clone https://github.com/Faewon/obsidian-lecture-summarizer.git /tmp/ols && \
  cp -r /tmp/ols/skills/obsidian-lecture-summarizer ~/.gemini/config/skills/obsidian-lecture-summarizer
```

**Install Python & system dependencies (Debian/Ubuntu):**

```bash
pip install -r requirements.txt
sudo apt install ffmpeg poppler-utils nodejs
```

### Running the Pipeline

Set `SKILL_DIR` to your installed `skills/obsidian-lecture-summarizer` path.

**Step 1 — Prepare manifest, segments, and candidate slides:**

```bash
python3 "$SKILL_DIR/scripts/prepare_lecture.py" \
  --source "https://www.youtube.com/watch?v=VIDEO_ID" \
  --target-md "/path/to/vault/Lecture-01.md" \
  --workdir "/tmp/lecture-work"
```

**Step 2 — Run the multi-agent workflow (`run_workflow`):**

Invoke `run_workflow` with `ScriptPath: "<SKILL_DIR>/scripts/summarize_workflow.py"` and `Args`:

```json
{
  "manifest_path": "/tmp/lecture-work/manifest.json",
  "style_path": "<SKILL_DIR>/references/obsidian-style.md",
  "verify_script": "<SKILL_DIR>/scripts/verify_note.py",
  "language": "vi"
}
```

**Step 3 — Run deterministic verification:**

```bash
python3 "$SKILL_DIR/scripts/verify_note.py" --md "/path/to/vault/Lecture-01.md"
```

### Verify Your Local Setup Immediately

Run `verify_note.py` against the bundled sample note to confirm everything works out of the box:

```bash
python3 skills/obsidian-lecture-summarizer/scripts/verify_note.py \
  --md skills/obsidian-lecture-summarizer/examples/sample-lecture-note.md
```

Expected output:

```text
ALL CHECKS PASSED: .../skills/obsidian-lecture-summarizer/examples/sample-lecture-note.md
```

---

## CLI & Workflow Reference

### `prepare_lecture.py`

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--source` | *(required)* | YouTube URL, local `.mp4` path, or local `.pdf` path |
| `--target-md` | *(required)* | Output Obsidian Markdown file path |
| `--workdir` | *(required)* | Scratch directory for segments, transcripts, frames, and `manifest.json` |
| `--slug` | Derived from note name | Asset subfolder slug |
| `--assets-dir` | `<target_dir>/assets` | Override directory for curated slide images |
| `--videos-dir` | `<target_dir>/videos` | Override directory for downloaded YouTube MP4s |
| `--max-seg-mb` | `70.0` | Maximum size in MB per video segment (`< 100 MB`) |
| `--seg-minutes` | `12.0` | Target duration in minutes per video segment |
| `--pdf-chunk-pages` | `8` | Pages per chunk when summarizing a PDF |
| `--frame-interval` | `5` | Seconds between sampled frames for slide deduplication |
| `--extract-frames` / `--no-extract-frames` | `True` | Toggle candidate slide frame extraction from video |

### `summarize_workflow.py` (`Args`)

| Key | Default | Description |
| :--- | :--- | :--- |
| `manifest_path` | *(required)* | Absolute path to `manifest.json` produced by `prepare_lecture.py` |
| `style_path` | *(required)* | Path to [`obsidian-style.md`](skills/obsidian-lecture-summarizer/references/obsidian-style.md) |
| `verify_script` | *(required)* | Path to [`verify_note.py`](skills/obsidian-lecture-summarizer/scripts/verify_note.py) |
| `language` | `"vi"` | Output language (`"vi"` for Vietnamese + English technical terms, `"en"` for English) |

### `verify_note.py`

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--md` | *(required)* | Path to the generated Obsidian Markdown note |
| `--youtube-id` | `""` | Optional expected 11-character YouTube video ID to enforce across links |

---

## Repository Structure

```text
obsidian-lecture-summarizer/
├── assets/
│   └── banner.png                                  # README hero banner
├── plugin.json                                     # Plugin manifest for auto-discovery
├── README.md                                       # Master documentation
├── LICENSE                                         # MIT License
├── requirements.txt                                # Python dependencies (numpy, Pillow)
└── skills/
    └── obsidian-lecture-summarizer/
        ├── SKILL.md                                # Skill manifest & agent runbook
        ├── scripts/
        │   ├── prepare_lecture.py                  # Download, slicing, frame dedup, manifest
        │   ├── summarize_workflow.py               # Multi-agent parallel reader + fresh verifier
        │   └── verify_note.py                      # Deterministic Obsidian note validator
        ├── references/
        │   └── obsidian-style.md                   # Frontmatter, callout, slide & Mermaid rules
        ├── resources/
        │   └── lecture-note-template.md            # Reusable Obsidian note template
        └── examples/
            ├── sample-lecture-note.md              # Verified example output note
            └── sample-manifest.json                # Example manifest.json output
```

---

## Supporting Files Hub

| Document | Read it for |
| :--- | :--- |
| [`SKILL.md`](skills/obsidian-lecture-summarizer/SKILL.md) | Agent entrypoint, trigger description, and 3-step execution runbook |
| [`obsidian-style.md`](skills/obsidian-lecture-summarizer/references/obsidian-style.md) | Formatting conventions for callouts, slide galleries, Mermaid, and review sheets |
| [`lecture-note-template.md`](skills/obsidian-lecture-summarizer/resources/lecture-note-template.md) | Copy-ready Markdown skeleton matching the style guide |
| [`sample-lecture-note.md`](skills/obsidian-lecture-summarizer/examples/sample-lecture-note.md) | Verified example note passing `verify_note.py` |
| [`sample-manifest.json`](skills/obsidian-lecture-summarizer/examples/sample-manifest.json) | Reference structure of `manifest.json` emitted by `prepare_lecture.py` |

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
