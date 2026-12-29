# Obsidian Lecture Note Style Guide

Follow these formatting and quality rules when writing or reviewing any generated lecture note.

## 1. YAML Frontmatter & Header
- Include YAML frontmatter at the top:
  - `title`, `source` (URL or local filename), `duration` (or `pages` for PDF), `tags` (lowercase hyphenated list)
  - Optional metadata present in sibling notes (`course`, `instructor`) — **only include metadata verified from the source or sibling notes; never invent**.
- Below the `# Title`, include a compact metadata line and Obsidian chapter navigation (`← [[Previous Note|...]] | **Current** | Next → [[Next Note|...]]`) when sibling chapters exist in the folder.
- Follow immediately with a `> [!summary] Trọng tâm buổi học (TL;DR)` callout (3–5 concise bullets).

## 2. Language & Typography
- **Vietnamese main text + original English technical terms in parentheses** on first mention: e.g. **Phân tích khoảng cách** (*GAP Analysis*). *(If `language == "en"`, write clean English prose instead.)*
- Use clean Unicode arrows and math symbols in prose: `→`, `↔`, `≥`, `≤` (avoid inline LaTeX `$\\rightarrow$` inside prose).
- Reserve `` `backticks` `` strictly for CLI commands, shortcuts, file paths/extensions, UI field/ID names, code tokens, and URLs — **never** wrap ordinary Vietnamese nouns in backticks.
- Keep bullets short (1–2 lines) under `###` subheadings. Never create 5-line wall-of-text bullets.

## 3. Clickable Timestamps & Callouts
- For YouTube sources, turn every timestamp or timestamp range into a clickable link pointing to the start second:
  - Example: `[30:46 – 32:21](https://www.youtube.com/watch?v=VIDEO_ID&t=1846s)`
- Use distinct Obsidian callouts so pitfalls, examples, tips, and action items stand out:
  - `> [!warning]` — common mistakes, security rules, interview traps
  - `> [!tip]` — practical heuristics, workflow advice
  - `> [!example]` — case studies, live demos, worked exercises
  - `> [!todo]` — homework or hands-on setup checklist (`- [ ] ...`)

## 4. Slide Galleries & Diagrams
- Only keep key overview or diagram slides inline with descriptive alt text (`![Slide 01 - Mô tả ngắn](assets/<slug>/slide-01-....png)`).
- Whenever 2 or more consecutive reference slides belong to a single section, group them inside a **collapsed Obsidian callout**:
  ```markdown
  > [!abstract]- Bộ Slide minh họa: <Tên phần> (N slides)
  > ![Slide 02 - ...](assets/<slug>/slide-02-....png)
  > ![Slide 03 - ...](assets/<slug>/slide-03-....png)
  ```
- Convert structured lists, tool comparisons, field templates, and Q&A pairs into clean Markdown **tables**.
- Add **Mermaid diagrams** for multi-step lifecycles, decision trees, or flows taught in the lecture:
  - Double-quote any node label containing parentheses, slashes, brackets, or special characters: `A["Label (Detail)"]`.
  - Never use HTML `<br/>` tags inside Mermaid node labels.

## 5. Bottom Review Sheet & Source Fidelity
- End every lecture note with an **`## Ôn tập nhanh & Câu hỏi phỏng vấn`** table summarizing the core takeaways and interview traps taught in the lecture.
- **Zero invention:** Every concept, number, example, proper noun, and diagram detail must trace directly to the watched video segments / PDF pages / cleaned captions. Mark any clarified correction clearly.
