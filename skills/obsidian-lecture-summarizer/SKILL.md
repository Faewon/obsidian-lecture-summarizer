---
name: obsidian-lecture-summarizer
description: Automated end-to-end lecture and slide summarizer into verified Obsidian Markdown notes for Antigravity and OpenAI Codex. Use when the user asks to summarize a YouTube lecture video, local MP4 video, or PDF slide deck into an Obsidian vault note, or asks to run the automated lecture summarization workflow.
---

# Obsidian Lecture Summarizer

Automatically transforms a **YouTube URL**, **local MP4 video**, or **PDF slide deck** into a verified, human-readable **Obsidian Markdown note** using isolated parallel segment reading, fresh-agent verification, automatic slide frame extraction, and deterministic link/asset checks.

> **Path resolution:** Let `SKILL_DIR` be the directory containing this `SKILL.md` file (for example `~/.gemini/config/skills/obsidian-lecture-summarizer`, `~/.agents/skills/obsidian-lecture-summarizer`, or `.agents/skills/obsidian-lecture-summarizer`). Always resolve `scripts/`, `references/`, `resources/`, and `examples/` relative to `SKILL_DIR`.

## Pipeline Overview

1. **Prepare ([`prepare_lecture.py`](./scripts/prepare_lecture.py))**: Download video + original captions (if YouTube), extract clean timestamped transcript or PDF text, slice video losslessly into `<70 MB` segments (or chunk PDF pages into 150 DPI PNGs), and extract deduplicated candidate slide screenshots. Outputs `manifest.json` (see [sample-manifest.json](./examples/sample-manifest.json)).
2. **Orchestrate (Choose Path A or Path B based on your runtime)**:
   - **Path A — Antigravity (`run_workflow` available)**: Run [`summarize_workflow.py`](./scripts/summarize_workflow.py) via `run_workflow` for parallel MP4 + transcript reading, slide curation, and fresh verification.
   - **Path B — OpenAI Codex / Claude Code / Cursor (no `run_workflow` or native MP4 viewing)**: Run the 3-pass multi-agent pipeline directly using parallel subagents + image inspection (`view_image`) on deduplicated PNGs + transcripts and [`references/schemas.json`](./references/schemas.json).
3. **Final Deterministic Check ([`verify_note.py`](./scripts/verify_note.py))**: Verifies YAML frontmatter, asset paths, YouTube `&t=` timestamp math, Mermaid syntax, and `[[wikilinks]]`.

## Execution Steps

### Step 1: Prepare the Manifest & Segments
Choose a scratch work directory (for example, inside `scratch/<slug>` or `/tmp/lecture-work/<slug>`) and run:

```bash
python3 "$SKILL_DIR/scripts/prepare_lecture.py" \
  --source "<YOUTUBE_URL_OR_LOCAL_MP4_OR_PDF>" \
  --target-md "<ABS_PATH_TO_TARGET_NOTE.md>" \
  --workdir "<ABS_SCRATCH_WORKDIR>"
```

Useful flags:
- `--slug <slug>`: Slug metadata for the lecture (auto-derived from note filename if omitted).
- `--assets-dir <dir>`: Override asset folder (defaults to `<target_dir>/assets`).
- `--videos-dir <dir>`: Override directory for downloaded YouTube MP4s (defaults to `<target_dir>/videos`).
- `--cookies <file>` / `--cookies-from-browser <browser>`: Pass cookies to `yt-dlp` if YouTube requires sign-in / anti-bot cookies.
- `--max-seg-mb 70`: Max segment size in MB (kept safely under 100 MB media read limits).
- `--seg-minutes 12`: Target minutes per video segment.
- `--pdf-chunk-pages 8`: Pages per chunk when summarizing a PDF.
- `--frame-interval 5`: Seconds between sampled frames for slide deduplication.
- `--no-extract-frames`: Skip video frame extraction if `assets/` already contains curated slides.

> **Codex Sandbox / Network Note:** If `--source` is a YouTube URL and Codex runs with outbound network disabled (`CODEX_SANDBOX_NETWORK_DISABLED=1`), `prepare_lecture.py` fails fast with fix instructions. Either enable `network_access = true` under `[sandbox_workspace_write]` in `~/.codex/config.toml` (or request escalated command execution), or download the `.mp4` locally on the host terminal and re-run with `--source "/path/to/video.mp4"`.

Inspect `<workdir>/manifest.json` briefly to confirm all segments, transcripts/text files, and extracted candidate frames exist.

### Step 2: Run the Multi-Agent Summarization Pipeline

Check whether your runtime provides the `run_workflow` tool:

#### Path A — Antigravity (`run_workflow` available)
Invoke `run_workflow` with:
- `ScriptPath`: `<SKILL_DIR>/scripts/summarize_workflow.py`
- `Args`:
  ```json
  {
    "manifest_path": "<ABS_SCRATCH_WORKDIR>/manifest.json",
    "style_path": "<SKILL_DIR>/references/obsidian-style.md",
    "verify_script": "<SKILL_DIR>/scripts/verify_note.py",
    "language": "vi"
  }
  ```

Pass `"language": "en"` if the user requests English notes; default `"vi"` follows the vault style (Vietnamese main text with English technical terms in parentheses).

#### Path B — OpenAI Codex & Other Runtimes (No `run_workflow` or Native MP4 Reading)
Do **not** execute `summarize_workflow.py` with `python3` (it uses Antigravity workflow primitives). Instead, read [`references/schemas.json`](./references/schemas.json) and run the 3 passes below, saving intermediate JSONs in `<workdir>/notes/`:

1. **Pass 1 — Parallel Segment Readers**: For each entry `seg` in `manifest.json["segments"]`, spawn an isolated reader subagent in parallel (or process segment-by-segment in clean passes if subagents are unavailable):
   - Read `seg["transcript_path"]` (or `seg["text_path"]` for PDFs) and visually inspect the deduplicated PNGs in `seg["candidate_frames"]` (or `seg["page_images"]`) via `view_image`.
   - Record every definition, formula, rule, comparison, demo, warning, homework, and exact timestamp/page, and select sharp, distinct slides for `selected_slides`.
   - Write JSON conforming to `segment_notes_schema` in `references/schemas.json` to `<workdir>/notes/<seg_id>.json`.
2. **Pass 2 — Merge, Curate Slides & Write Draft**:
   - Read [`references/obsidian-style.md`](./references/obsidian-style.md) and [`resources/lecture-note-template.md`](./resources/lecture-note-template.md), and check sibling notes in `target_md`'s folder for frontmatter/`[[wikilink]]` consistency.
   - Copy selected slide PNGs into `manifest["assets_dir"]` as sequential `slide-01-....png` files (cleaning stale unused PNGs if regenerating) and embed them via `manifest["assets_rel"]/slide-XX-....png`.
   - Write `manifest["target_md"]` and pre-check with `verify_note.py`.
3. **Pass 3 — Independent Fresh Verifier Loop (up to 3 attempts)**:
   - Spawn a fresh verifier subagent (never the note writer) to read `manifest["target_md"]`, `references/obsidian-style.md`, and all `<workdir>/notes/*.json`, run `verify_note.py`, and return JSON conforming to `verifier_verdict_schema` (`approved: true` only when `verify_note.py` passes and zero substantive omissions/errors exist).
   - If not approved, fix every reported issue and re-verify until approved (up to 3 attempts).

### Step 3: Run Final Verification
Run the standalone validator on the target `.md` file:

```bash
python3 "$SKILL_DIR/scripts/verify_note.py" \
  --md "<ABS_PATH_TO_TARGET_NOTE.md>"
```

If any check fails, fix the reported line/asset and re-run `verify_note.py` until it prints `ALL CHECKS PASSED`.

## Supporting Files

- **Style guide:** [`references/obsidian-style.md`](./references/obsidian-style.md)
- **JSON schemas (Codex / non-Antigravity):** [`references/schemas.json`](./references/schemas.json)
- **Codex UI metadata:** [`agents/openai.yaml`](./agents/openai.yaml)
- **Note template:** [`resources/lecture-note-template.md`](./resources/lecture-note-template.md)
- **Sample output note:** [`examples/sample-lecture-note.md`](./examples/sample-lecture-note.md)
- **Sample manifest:** [`examples/sample-manifest.json`](./examples/sample-manifest.json)
