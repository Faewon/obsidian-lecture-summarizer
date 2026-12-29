---
name: obsidian-lecture-summarizer
description: >-
  Automated end-to-end lecture and slide summarizer into Obsidian Markdown notes.
  Use when the user asks to summarize a YouTube lecture video, local MP4 video,
  or PDF slide deck into an Obsidian vault note, or asks to run the automated
  lecture summarization workflow.
---

# Obsidian Lecture Summarizer

Automatically transforms a **YouTube URL**, **local MP4 video**, or **PDF slide deck** into a verified, human-readable **Obsidian Markdown note** using isolated parallel segment reading, fresh-agent verification, automatic slide frame extraction, and deterministic link/asset checks.

## Pipeline Overview

1. **Prepare ([`prepare_lecture.py`](./scripts/prepare_lecture.py))**: Download video + original captions (if YouTube), extract clean timestamped transcript or PDF text, slice video losslessly into `<100 MB` segments (or chunk PDF pages into PNGs), and extract deduplicated candidate slide screenshots. Outputs `manifest.json` (see [sample-manifest.json](./examples/sample-manifest.json)).
2. **Orchestrate ([`summarize_workflow.py`](./scripts/summarize_workflow.py) via `run_workflow`)**:
   - **Read Segments (`parallel`)**: One isolated agent per video segment / PDF chunk reads its media + transcript, picks clean slide frames, and outputs structured JSON.
   - **Merge & Style**: Copies chosen slides into `assets/<slug>/` and synthesizes an Obsidian note following [obsidian-style.md](./references/obsidian-style.md) and [lecture-note-template.md](./resources/lecture-note-template.md) (see [sample-lecture-note.md](./examples/sample-lecture-note.md)).
   - **Fresh Verify**: A fresh verifier agent (never the writer) audits completeness, facts/timestamps, and formatting rules until `APPROVED`.
3. **Final Deterministic Check ([`verify_note.py`](./scripts/verify_note.py))**: Verifies YAML frontmatter, asset paths, YouTube `&t=` timestamp math, Mermaid syntax, and `[[wikilinks]]`.

## Execution Steps

### Step 1: Prepare the Manifest & Segments
Choose a scratch work directory (for example, inside the conversation `scratch/<slug>` directory) and run:

```bash
python3 <SKILL_DIR>/scripts/prepare_lecture.py \
  --source "<YOUTUBE_URL_OR_LOCAL_MP4_OR_PDF>" \
  --target-md "<ABS_PATH_TO_TARGET_NOTE.md>" \
  --workdir "<ABS_SCRATCH_WORKDIR>"
```

Useful flags:
- `--slug <slug>`: Asset folder name under `<target_dir>/assets/<slug>` (auto-derived if omitted).
- `--max-seg-mb 70`: Max segment size in MB (kept safely under `read_file`'s 100 MB video limit).
- `--seg-minutes 12`: Target minutes per video segment.
- `--pdf-chunk-pages 8`: Pages per chunk when summarizing a PDF.
- `--no-extract-frames`: Skip video frame extraction if `assets/<slug>/` already contains curated slides.

Inspect `<workdir>/manifest.json` briefly (line count / summary) to confirm all segments and extracted frames exist.

### Step 2: Run the Automated Multi-Agent Workflow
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

### Step 3: Run Final Verification
After `run_workflow` finishes, run the standalone validator on the target `.md` file:

```bash
python3 <SKILL_DIR>/scripts/verify_note.py \
  --md "<ABS_PATH_TO_TARGET_NOTE.md>"
```

If any check fails, fix the reported line/asset and re-run `verify_note.py` until it prints `ALL CHECKS PASSED`.

## Supporting Files

- **Style guide:** [`references/obsidian-style.md`](./references/obsidian-style.md)
- **Note template:** [`resources/lecture-note-template.md`](./resources/lecture-note-template.md)
- **Sample output note:** [`examples/sample-lecture-note.md`](./examples/sample-lecture-note.md)
- **Sample manifest:** [`examples/sample-manifest.json`](./examples/sample-manifest.json)
