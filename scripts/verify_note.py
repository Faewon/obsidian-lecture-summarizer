#!/usr/bin/env python3
"""Deterministic validator for generated Obsidian lecture notes."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def to_secs(ts: str) -> int:
    parts = [int(p) for p in ts.split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Invalid timestamp: {ts}")


def find_vault_root(start: Path) -> Path:
    cur = start.resolve()
    for candidate in [cur, *cur.parents]:
        if (candidate / ".obsidian").is_dir():
            return candidate
    return start.resolve()


def resolve_wikilink(target: str, note_dir: Path, vault_root: Path) -> Path | None:
    target = target.strip()
    for cand in (note_dir / f"{target}.md", vault_root / f"{target}.md"):
        if cand.exists():
            return cand
    matches = list(vault_root.rglob(f"{Path(target).name}.md"))
    return matches[0] if matches else None


def validate_note(md_path: Path, expected_vid: str | None = None) -> list[str]:
    if not md_path.exists():
        return [f"Missing file: {md_path}"]

    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    base = md_path.parent
    vault_root = find_vault_root(base)
    errors: list[str] = []

    # 1. YAML frontmatter
    if not lines or lines[0].strip() != "---":
        errors.append("Missing opening YAML frontmatter '---'")
    else:
        closing = next((i for i in range(1, min(len(lines), 40)) if lines[i].strip() == "---"), None)
        if closing is None:
            errors.append("Missing closing YAML frontmatter '---'")
        else:
            fm = "\n".join(lines[1:closing])
            if expected_vid is None:
                m_src = re.search(r"source:\s*https?://[^\s]*(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", fm)
                if m_src:
                    expected_vid = m_src.group(1)

    # 2. Local image links (relative to note folder or assets/)
    imgs = re.findall(r"!\[[^\]]*\]\(([^)]+\.(?:png|jpg|jpeg|webp|gif))\)", text, flags=re.I)
    if (base / "assets").is_dir() and not imgs:
        errors.append("assets/ directory exists but no images are embedded in note")
    for rel in imgs:
        if rel.startswith(("http://", "https://")):
            continue
        p = base / rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty image asset: {rel}")

    # 3. Code fences & Mermaid sanity
    fences = re.findall(r"^```", text, flags=re.M)
    if len(fences) % 2 != 0:
        errors.append(f"Unbalanced code fences ({len(fences)})")
    mermaids = re.findall(r"```mermaid\n(.*?)```", text, flags=re.S)
    for idx, mb in enumerate(mermaids, 1):
        if "<br" in mb.lower():
            errors.append(f"HTML <br> tag in Mermaid block #{idx}")

    # 4. YouTube clickable timestamp links
    ts_links = re.findall(
        r"\[([^\]]+)\]\((https://www\.youtube\.com/watch\?v=([^&\)]+)&t=(\d+)s)\)",
        text,
    )
    for label, url, link_vid, secs_str in ts_links:
        if expected_vid and link_vid != expected_vid:
            errors.append(f"Wrong video ID {link_vid} (expected {expected_vid}) in {url}")
        m = re.search(r"(\d+:\d{2}(?::\d{2})?)", label)
        if not m:
            errors.append(f"Timestamp link missing MM:SS in label [{label}]")
        elif to_secs(m.group(1)) != int(secs_str):
            errors.append(f"Timestamp mismatch [{label}] -> &t={secs_str}s")

    # 5. Obsidian wikilinks (outside code blocks, across vault root)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    for target in re.findall(r"\[\[([^\]|#\\]+)(?:#[^\]|\\]+)?(?:\\?\|[^\]]+)?\]\]", prose):
        if resolve_wikilink(target, base, vault_root) is None:
            errors.append(f"Broken wikilink [[{target}]]")

    for target, anchor in re.findall(r"\[\[([^\]|#\\]+)#([^\]|\\]+)(?:\\?\|[^\]]+)?\]\]", prose):
        tpath = resolve_wikilink(target, base, vault_root)
        if tpath and tpath.exists():
            ttext = tpath.read_text(encoding="utf-8")
            headings = [re.sub(r"^#+\s+", "", h).strip() for h in re.findall(r"^#+\s+.+$", ttext, flags=re.M)]
            clean_headings = [re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", h) for h in headings]
            if anchor not in headings and anchor not in clean_headings:
                errors.append(f"Broken heading anchor #{anchor} in [[{target}]]")

    # 6. Summary callout (lecture/project notes) & clean prose arrows
    if (base / "assets").is_dir() and "> [!summary]" not in text and "## 1." in text:
        pass  # Optional for exercise notes
    if "$\\rightarrow$" in prose or "$\\leftrightarrow$" in prose:
        errors.append("Use Unicode arrows (→ / ↔) instead of LaTeX arrows in prose")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate an Obsidian lecture summary note")
    parser.add_argument("--md", required=True, help="Path to Markdown note")
    parser.add_argument("--youtube-id", default="", help="Optional expected 11-char YouTube ID")
    args = parser.parse_args()

    md_path = Path(args.md).resolve()
    vid = args.youtube_id.strip() or None
    errors = validate_note(md_path, vid)
    if errors:
        print(f"VALIDATION_FAILED: {md_path}")
        for err in errors:
            print(f" - {err}")
        sys.exit(1)

    print(f"ALL CHECKS PASSED: {md_path}")


if __name__ == "__main__":
    main()
