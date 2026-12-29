"""Automated run_workflow orchestration for obsidian-lecture-summarizer.

Pipeline:
  1. Read all video segments / PDF chunks in parallel with isolated agents.
  2. Merge segment findings, curate slide PNGs into assets/<slug>/, and write
     the styled Obsidian Markdown note.
  3. Fresh-verifier loop checks completeness, factual fidelity, and validation script
     until APPROVED.
"""

import json
from pathlib import Path

manifest_path = Path(args["manifest_path"])
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
style_path = args["style_path"]
verify_script = args["verify_script"]
language = args.get("language", "vi")

SEG_SCHEMA = {
    "type": "object",
    "properties": {
        "segment_id": {"type": "string"},
        "time_or_page_range": {"type": "string"},
        "topics": {"type": "array", "items": {"type": "string"}},
        "detailed_notes": {"type": "array", "items": {"type": "string"}},
        "case_studies": {"type": "array", "items": {"type": "string"}},
        "pitfalls_and_tips": {"type": "array", "items": {"type": "string"}},
        "mermaid_ideas": {"type": "array", "items": {"type": "string"}},
        "selected_slides": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source_path": {"type": "string"},
                    "suggested_filename": {"type": "string"},
                    "caption": {"type": "string"},
                    "timestamp_or_page": {"type": "string"},
                },
                "required": ["source_path", "suggested_filename", "caption"],
            },
        },
    },
    "required": ["segment_id", "time_or_page_range", "topics", "detailed_notes", "selected_slides"],
}

VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "approved": {"type": "boolean"},
        "missing_facts": {"type": "array", "items": {"type": "string"}},
        "style_or_script_issues": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["approved", "missing_facts", "style_or_script_issues", "summary"],
}


def build_reader_prompt(seg: dict) -> str:
    if manifest["source_type"] == "video":
        frames_preview = json.dumps(seg.get("candidate_frames", []), ensure_ascii=False)
        return (
            f"Read segment {seg['id']} ({seg['start_ts']} - {seg['end_ts']}) and extract complete technical notes.\n"
            f"- Video segment (<100MB, read via read_file): {seg['mp4_path']}\n"
            f"- Cleaned transcript (read via read_file if present): {seg.get('transcript_path')}\n"
            f"- Candidate slide frames in this window: {frames_preview}\n\n"
            "Instructions:\n"
            "1. Watch the MP4 segment with read_file (and check transcript for exact spellings/timestamps).\n"
            "2. Capture every definition, formula, rule, comparison, live demo outcome, homework, and example with exact MM:SS or H:MM:SS timestamps.\n"
            "3. Inspect relevant candidate_frames with read_file to verify on-slide text/tables and select only distinct, non-blurry slide frames worth keeping (suggest clean kebab-case filenames like slide-01-topic.png).\n"
            f"4. Return JSON via your finish tool matching the required schema (notes in language={language}, preserving original English technical terms)."
        )
    pages_preview = json.dumps(seg.get("page_images", []), ensure_ascii=False)
    return (
        f"Read PDF chunk {seg['id']} (pages {seg['start_page']} - {seg['end_page']}) and extract complete technical notes.\n"
        f"- Extracted page text (read via read_file): {seg['text_path']}\n"
        f"- Rendered page PNGs (inspect via read_file): {pages_preview}\n\n"
        "Instructions:\n"
        "1. Read both the text file and ALL page PNGs via read_file so diagrams, tables, and visual slides are not missed.\n"
        "2. Record every concept, framework, example, table, and diagram with page numbers.\n"
        "3. Select the key diagram/content pages worth embedding in Obsidian (`selected_slides`).\n"
        f"4. Return JSON via your finish tool matching the required schema (language={language})."
    )


phase("Read Segments")
log(f"Dispatching {len(manifest['segments'])} parallel segment readers for {manifest['title']}")
segment_notes = await parallel(
    manifest["segments"],
    lambda seg: agent(
        build_reader_prompt(seg),
        schema=SEG_SCHEMA,
        role=f"Read {seg['id']}",
        type_name="self",
    ),
)

phase("Merge, Curate Slides & Write Draft")
notes_json = json.dumps(segment_notes, ensure_ascii=False, indent=2)
manifest_summary = json.dumps({
    k: manifest[k]
    for k in ("source_type", "source", "youtube_id", "title", "uploader", "duration_ts", "total_pages", "target_md", "slug", "assets_dir", "assets_rel")
    if k in manifest
}, ensure_ascii=False, indent=2)

merge_prompt = (
    f"Merge all segment notes into a polished Obsidian note at {manifest['target_md']}.\n\n"
    f"1. Read the style guide first via read_file: {style_path}\n"
    f"2. Inspect the course index / sibling notes in `{Path(manifest['target_md']).parent}` and `{Path(manifest['target_md']).parent.parent}` (if any) for frontmatter and `[[wikilink]]` navigation consistency.\n"
    f"3. Copy each useful selected_slide from its `source_path` into `{manifest['assets_dir']}` using clean sequential filenames (`slide-01-....png`, `slide-02-....png`, etc.) and embed them using `{manifest['assets_rel']}/slide-XX-....png`. Delete stale unused PNGs in `{manifest['assets_dir']}` if regenerating.\n"
    f"4. Write the complete Obsidian Markdown note to `{manifest['target_md']}` using write_file, ensuring:\n"
    f"   - Zero invented facts.\n"
    f"   - Clickable YouTube timestamp links (`&t=XXs`) when youtube_id is present.\n"
    f"   - Collapsed `> [!abstract]-` callouts when stacking 2+ consecutive reference slides.\n"
    f"   - Distinct `> [!warning]`, `> [!tip]`, `> [!example]`, `> [!todo]` callouts, clean tables, valid Mermaid diagrams, and bottom review table.\n"
    f"5. Run: python3 {verify_script} --md \"{manifest['target_md']}\" to pre-check before finishing.\n\n"
    f"Manifest metadata:\n{manifest_summary}\n\n"
    f"Segment notes JSON:\n{notes_json}"
)

merge_status = await agent(
    merge_prompt,
    schema={"type": "string"},
    role="Merge & Style Obsidian Note",
    type_name="self",
)
log("Merge status:", merge_status)

phase("Fresh Verification Loop")
approved = False
for attempt in range(1, 4):
    verify_prompt = (
        f"You are an independent FRESH VERIFIER (attempt {attempt}). Never assume the writer followed instructions.\n"
        f"1. Read `{manifest['target_md']}` in full via read_file.\n"
        f"2. Read the style guide `{style_path}` via read_file.\n"
        f"3. Run `python3 {verify_script} --md \"{manifest['target_md']}\"` via run_command.\n"
        f"4. Cross-check `{manifest['target_md']}` against ALL segment notes below:\n"
        f"   - Were any key concepts, demos, homework, warnings, numbers, or slides dropped?\n"
        f"   - Are timestamps clickable and consistent with the segment notes?\n"
        f"   - Are Mermaid labels quoted cleanly with no `<br/>`?\n"
        f"5. Return JSON via finish: approved=true ONLY if verify_note.py passes AND zero substantive omissions/errors exist.\n\n"
        f"Segment notes:\n{notes_json}"
    )
    verdict = await agent(
        verify_prompt,
        schema=VERIFY_SCHEMA,
        role=f"Fresh Verifier #{attempt}",
        type_name="self",
    )
    log(f"Verifier #{attempt} verdict:", verdict)
    if verdict["approved"]:
        approved = True
        break

    if attempt < 3:
        fix_prompt = (
            f"Fix all issues reported by the fresh verifier in `{manifest['target_md']}`.\n"
            f"Style guide: {style_path}\n"
            f"Issues to resolve:\n{json.dumps(verdict, ensure_ascii=False, indent=2)}\n"
            f"Reference segment notes:\n{notes_json}\n"
            f"After editing `{manifest['target_md']}`, verify with `python3 {verify_script} --md \"{manifest['target_md']}\"`."
        )
        fix_res = await agent(
            fix_prompt,
            schema={"type": "string"},
            role=f"Fix Issues #{attempt}",
            type_name="self",
        )
        log(f"Fix #{attempt}:", fix_res)

if not approved:
    raise RuntimeError(f"Fresh verifier did not approve {manifest['target_md']} after 3 attempts.")

log(f"WORKFLOW_APPROVED: {manifest['target_md']}")
