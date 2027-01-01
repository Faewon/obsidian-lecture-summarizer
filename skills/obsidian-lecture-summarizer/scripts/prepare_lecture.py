#!/usr/bin/env python3
"""Prepare a YouTube lecture, local MP4, or PDF deck for multi-agent summarization.

Creates <70MB video segments (or PNG page chunks for PDFs), extracts cleaned
timestamped transcripts, optionally extracts deduplicated candidate slide frames,
and emits manifest.json.

Codex-hardened behavior:
- Detects CODEX_SANDBOX_NETWORK_DISABLED=1 early with actionable fix instructions.
- Auto-resolves yt-dlp (PATH -> python -m yt_dlp -> uvx with writable UV_CACHE_DIR).
- Auto-resolves JS runtime (node/deno/bun) instead of hardcoding /usr/bin/node.
- Retries cleanly if --remote-components ejs:github is unsupported or unreachable.
- Supports optional --cookies / --cookies-from-browser for YouTube auth challenges.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


def run_cmd(
    cmd: list[str],
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, text=True, capture_output=True, env=env)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout[-2000:]}\nSTDERR:\n{proc.stderr[-2000:]}"
        )
    return proc


def require_binaries(names: list[str], install_hint: str) -> None:
    missing = [name for name in names if shutil.which(name) is None]
    if missing:
        raise RuntimeError(
            f"Missing required system tools: {', '.join(missing)}.\n"
            f"Install them first (e.g. {install_hint})."
        )


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.U)
    text = re.sub(r"[\s_]+", "-", text).strip("-")
    return text or "lecture"


def extract_youtube_id(url: str) -> str | None:
    patterns = [
        r"(?:v=|/v/|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{11})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def fmt_ts(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def parse_vtt_ts(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    return 0.0


def clean_vtt(vtt_path: Path) -> list[tuple[float, str]]:
    """Parse VTT into deduplicated (start_seconds, text) cues."""
    raw = vtt_path.read_text(encoding="utf-8", errors="replace")
    cues: list[tuple[float, str]] = []
    cur_start: float | None = None
    buf: list[str] = []

    def flush() -> None:
        nonlocal cur_start, buf
        if cur_start is not None and buf:
            text = " ".join(buf)
            text = re.sub(r"<[^>]+>", "", text)
            text = re.sub(r"\s+", " ", text).strip()
            if text and (not cues or cues[-1][1] != text):
                if cues and text.startswith(cues[-1][1]):
                    cues[-1] = (cues[-1][0], text)
                elif not (cues and cues[-1][1].endswith(text)):
                    cues.append((cur_start, text))
        cur_start = None
        buf = []

    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("WEBVTT") or s.startswith("Kind:") or s.startswith("Language:"):
            if not s:
                flush()
            continue
        m = re.match(r"^(\d{1,2}:\d{2}:\d{2}[.,]\d+|\d{2}:\d{2}[.,]\d+)\s+-->\s+", s)
        if m:
            flush()
            cur_start = parse_vtt_ts(m.group(1))
        elif re.match(r"^\d+$", s) and cur_start is None:
            continue
        elif cur_start is not None:
            buf.append(s)
    flush()
    return cues


def ffprobe_info(mp4_path: Path) -> dict[str, Any]:
    proc = run_cmd([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json",
        str(mp4_path),
    ])
    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    vstream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "duration": float(fmt.get("duration", 0.0)),
        "size_bytes": int(fmt.get("size", mp4_path.stat().st_size)),
        "width": vstream.get("width"),
        "height": vstream.get("height"),
        "fps": vstream.get("r_frame_rate"),
        "codec": vstream.get("codec_name"),
    }


def resolve_ytdlp(workdir: Path) -> tuple[list[str], dict[str, str]]:
    """Resolve yt-dlp command without assuming uvx or writable ~/.cache/uv."""
    env = os.environ.copy()
    ytdlp_bin = shutil.which("yt-dlp")
    if ytdlp_bin:
        return [ytdlp_bin], env
    if importlib.util.find_spec("yt_dlp") is not None:
        return [sys.executable, "-m", "yt_dlp"], env
    uvx_bin = shutil.which("uvx")
    if uvx_bin:
        uv_cache = workdir / ".uv-cache"
        xdg_cache = workdir / ".xdg-cache"
        uv_cache.mkdir(parents=True, exist_ok=True)
        xdg_cache.mkdir(parents=True, exist_ok=True)
        env["UV_CACHE_DIR"] = str(uv_cache)
        env["XDG_CACHE_HOME"] = str(xdg_cache)
        return [uvx_bin, "yt-dlp"], env
    raise RuntimeError(
        "yt-dlp not found. Install it with `pip install yt-dlp`, `brew install yt-dlp`, "
        "or install `uv` so `uvx yt-dlp` is available."
    )


def resolve_js_runtime_args() -> list[str]:
    """Auto-detect an available JS runtime for yt-dlp instead of hardcoding /usr/bin/node."""
    for runtime in ("node", "deno", "bun"):
        found = shutil.which(runtime)
        if found:
            return ["--js-runtimes", f"{runtime}:{found}"]
    return []


def run_ytdlp(
    base_cmd: list[str],
    js_args: list[str],
    extra_args: list[str],
    env: dict[str, str],
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run yt-dlp, retrying cleanly without --remote-components/--js-runtimes if unsupported."""
    attempts: list[list[str]] = []
    if js_args:
        attempts.append([*base_cmd, *js_args, "--remote-components", "ejs:github", *extra_args])
        attempts.append([*base_cmd, *js_args, *extra_args])
    attempts.append([*base_cmd, *extra_args])

    last_proc: subprocess.CompletedProcess[str] | None = None
    for idx, cmd in enumerate(attempts):
        proc = run_cmd(cmd, check=False, env=env)
        last_proc = proc
        if proc.returncode == 0:
            return proc
        stderr_lower = proc.stderr.lower()
        # Only fall back on option/remote-component errors; stop early on fatal network/auth blocks
        retriable = any(
            token in stderr_lower
            for token in (
                "no such option",
                "unrecognized arguments",
                "remote-components",
                "ejs",
                "js-runtimes",
            )
        )
        if not retriable or idx == len(attempts) - 1:
            break

    assert last_proc is not None
    if check and last_proc.returncode != 0:
        raise RuntimeError(
            f"yt-dlp failed ({last_proc.returncode}).\n"
            f"STDOUT:\n{last_proc.stdout[-2000:]}\nSTDERR:\n{last_proc.stderr[-2000:]}"
        )
    return last_proc


def download_youtube(
    url: str,
    videos_dir: Path,
    workdir: Path,
    cookies: str = "",
    cookies_from_browser: str = "",
) -> tuple[Path, Path | None, dict[str, Any]]:
    if os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") == "1":
        raise RuntimeError(
            "Codex sandbox has outbound network disabled (CODEX_SANDBOX_NETWORK_DISABLED=1), "
            "so YouTube download cannot run inside this sandbox.\n"
            "Fix options:\n"
            "  1. Enable network access in ~/.codex/config.toml:\n"
            "       sandbox_mode = \"workspace-write\"\n"
            "       [sandbox_workspace_write]\n"
            "       network_access = true\n"
            "     (or run Codex with --sandbox danger-full-access / approve escalated execution)\n"
            "  2. Or download the video on your host terminal and pass the local file:\n"
            "       prepare_lecture.py --source /path/to/video.mp4 --target-md ... --workdir ..."
        )

    videos_dir.mkdir(parents=True, exist_ok=True)
    vid = extract_youtube_id(url)
    base_cmd, env = resolve_ytdlp(workdir)
    js_args = resolve_js_runtime_args()

    auth_args: list[str] = []
    if cookies:
        auth_args.extend(["--cookies", cookies])
    elif cookies_from_browser:
        auth_args.extend(["--cookies-from-browser", cookies_from_browser])

    # Fetch metadata first
    meta_proc = run_ytdlp(
        base_cmd,
        js_args,
        [*auth_args, "--dump-single-json", "--no-playlist", url],
        env=env,
        check=True,
    )
    meta = json.loads(meta_proc.stdout)
    vid = meta.get("id") or vid or "video"

    # Check if already downloaded
    existing_mp4 = sorted(videos_dir.glob(f"*{vid}*.mp4"))
    if existing_mp4:
        mp4_path = existing_mp4[0]
    else:
        out_tpl = str(videos_dir / "%(title).120s [%(id)s].%(ext)s")
        run_ytdlp(
            base_cmd,
            js_args,
            [
                *auth_args,
                "--no-playlist",
                "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "--merge-output-format", "mp4",
                "-o", out_tpl,
                url,
            ],
            env=env,
            check=True,
        )
        matches = sorted(videos_dir.glob(f"*{vid}*.mp4"))
        if not matches:
            raise RuntimeError(f"Downloaded MP4 not found for video ID {vid} in {videos_dir}")
        mp4_path = matches[0]

    # Download original subtitles (avoid wildcard auto-translate 429 errors)
    existing_vtt = sorted(videos_dir.glob(f"*{vid}*.vtt"))
    if not existing_vtt:
        for sub_lang in ("vi-orig", "en-orig", "vi", "en"):
            proc = run_ytdlp(
                base_cmd,
                js_args,
                [
                    *auth_args,
                    "--skip-download",
                    "--write-auto-subs",
                    "--write-subs",
                    "--sub-langs", sub_lang,
                    "--sub-format", "vtt",
                    "-o", str(mp4_path.with_suffix("")),
                    url,
                ],
                env=env,
                check=False,
            )
            existing_vtt = sorted(videos_dir.glob(f"*{vid}*.vtt"))
            if existing_vtt or proc.returncode == 0:
                if existing_vtt:
                    break
    vtt_path = existing_vtt[0] if existing_vtt else None
    return mp4_path, vtt_path, {
        "title": meta.get("title"),
        "uploader": meta.get("uploader") or meta.get("channel"),
        "youtube_id": vid,
        "webpage_url": meta.get("webpage_url") or url,
    }


def slice_video_recursive(
    src_mp4: Path,
    seg_dir: Path,
    start: float,
    end: float,
    max_bytes: int,
    counter: list[int],
    out_segments: list[dict[str, Any]],
) -> None:
    duration = end - start
    if duration <= 1.0:
        return
    idx = counter[0]
    tmp_path = seg_dir / f"_tmp_seg_{idx:03d}_{int(start)}.mp4"
    run_cmd([
        "ffmpeg", "-y",
        "-ss", f"{start:.3f}",
        "-i", str(src_mp4),
        "-t", f"{duration:.3f}",
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        str(tmp_path),
    ])
    size = tmp_path.stat().st_size
    if size > max_bytes and duration > 60.0:
        tmp_path.unlink(missing_ok=True)
        mid = start + duration / 2.0
        slice_video_recursive(src_mp4, seg_dir, start, mid, max_bytes, counter, out_segments)
        slice_video_recursive(src_mp4, seg_dir, mid, end, max_bytes, counter, out_segments)
        return

    counter[0] += 1
    seg_id = f"seg_{counter[0]:02d}"
    final_path = seg_dir / f"{seg_id}.mp4"
    tmp_path.rename(final_path)
    out_segments.append({
        "id": seg_id,
        "mp4_path": str(final_path),
        "start_sec": round(start, 2),
        "end_sec": round(end, 2),
        "start_ts": fmt_ts(start),
        "end_ts": fmt_ts(end),
        "size_mb": round(size / (1024 * 1024), 2),
    })


def extract_candidate_frames(src_mp4: Path, frames_dir: Path, interval_sec: int = 5) -> list[dict[str, Any]]:
    """Sample frames every N seconds and deduplicate near-identical slides."""
    raw_dir = frames_dir / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    run_cmd([
        "ffmpeg", "-y",
        "-i", str(src_mp4),
        "-vf", f"fps=1/{interval_sec},scale=1280:-1",
        "-q:v", "2",
        str(raw_dir / "frame_%05d.jpg"),
    ])

    raw_files = sorted(raw_dir.glob("frame_*.jpg"))
    prev_vec: np.ndarray | None = None
    kept: list[dict[str, Any]] = []

    for i, rf in enumerate(raw_files):
        ts_sec = i * interval_sec
        with Image.open(rf) as img:
            # Focus comparison on left/main 80% slide area to ignore small webcam overlays
            w, h = img.size
            crop = img.convert("L").crop((0, 0, int(w * 0.8), h)).resize((64, 36))
            vec = np.asarray(crop, dtype=np.float32)

        is_new = prev_vec is None or float(np.mean(np.abs(vec - prev_vec))) > 4.5
        if is_new:
            prev_vec = vec
            idx = len(kept) + 1
            m, s = divmod(ts_sec, 60)
            h_part, m_part = divmod(m, 60)
            tag = f"{h_part:02d}h{m_part:02d}m{s:02d}s" if h_part else f"{m_part:02d}m{s:02d}s"
            out_name = f"cand_{idx:03d}_{tag}.png"
            out_path = frames_dir / out_name
            with Image.open(rf) as full_img:
                full_img.save(out_path, format="PNG")
            kept.append({
                "index": idx,
                "timestamp_sec": ts_sec,
                "timestamp": fmt_ts(ts_sec),
                "path": str(out_path),
            })

    shutil.rmtree(raw_dir, ignore_errors=True)
    return kept


def prepare_video(args: argparse.Namespace) -> dict[str, Any]:
    require_binaries(["ffmpeg", "ffprobe"], "sudo apt install ffmpeg  OR  brew install ffmpeg")

    target_md = Path(args.target_md).resolve()
    target_dir = target_md.parent
    workdir = Path(args.workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)

    source = args.source
    yt_meta: dict[str, Any] = {}
    if source.startswith(("http://", "https://")):
        videos_dir = Path(args.videos_dir).resolve() if args.videos_dir else (target_dir / "videos")
        mp4_path, vtt_path, yt_meta = download_youtube(
            source,
            videos_dir,
            workdir=workdir,
            cookies=args.cookies,
            cookies_from_browser=args.cookies_from_browser,
        )
    else:
        mp4_path = Path(source).resolve()
        if not mp4_path.exists():
            raise FileNotFoundError(f"Video file not found: {mp4_path}")
        vtt_candidates = sorted(mp4_path.parent.glob(f"{mp4_path.stem}*.vtt"))
        vtt_path = vtt_candidates[0] if vtt_candidates else None

    slug = args.slug or slugify(target_md.stem)
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else (target_dir / "assets")
    assets_dir.mkdir(parents=True, exist_ok=True)
    try:
        assets_rel = assets_dir.relative_to(target_dir).as_posix()
    except ValueError:
        assets_rel = f"assets/{slug}"

    info = ffprobe_info(mp4_path)
    duration = info["duration"]
    seg_dir = workdir / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)

    target_seg_sec = max(120.0, args.seg_minutes * 60.0)
    n_init = max(1, math.ceil(duration / target_seg_sec))
    max_bytes = int(args.max_seg_mb * 1024 * 1024)

    segments: list[dict[str, Any]] = []
    counter = [0]
    for i in range(n_init):
        s_t = i * (duration / n_init)
        e_t = (i + 1) * (duration / n_init)
        slice_video_recursive(mp4_path, seg_dir, s_t, e_t, max_bytes, counter, segments)

    # Clean transcript and slice per segment
    cues: list[tuple[float, str]] = clean_vtt(vtt_path) if vtt_path else []
    transcript_dir = workdir / "transcripts"
    transcript_dir.mkdir(parents=True, exist_ok=True)
    if cues:
        full_lines = [f"[{fmt_ts(ts)}] {txt}" for ts, txt in cues]
        (transcript_dir / "full_transcript.txt").write_text("\n".join(full_lines), encoding="utf-8")

    # Candidate frames
    frames: list[dict[str, Any]] = []
    if args.extract_frames:
        frames_dir = workdir / "candidate_frames"
        frames = extract_candidate_frames(mp4_path, frames_dir, interval_sec=args.frame_interval)

    for seg in segments:
        s_t, e_t = seg["start_sec"], seg["end_sec"]
        seg_cues = [f"[{fmt_ts(ts)}] {txt}" for ts, txt in cues if s_t - 2 <= ts <= e_t + 2]
        t_file = transcript_dir / f"{seg['id']}.txt"
        t_file.write_text("\n".join(seg_cues), encoding="utf-8")
        seg["transcript_path"] = str(t_file) if seg_cues else None
        seg["candidate_frames"] = [
            f for f in frames if s_t <= f["timestamp_sec"] <= e_t
        ]

    return {
        "source_type": "video",
        "source": source,
        "video_path": str(mp4_path),
        "vtt_path": str(vtt_path) if vtt_path else None,
        "has_transcript": bool(cues),
        "youtube_id": yt_meta.get("youtube_id") or extract_youtube_id(source),
        "title": yt_meta.get("title") or mp4_path.stem,
        "uploader": yt_meta.get("uploader"),
        "duration_sec": round(duration, 2),
        "duration_ts": fmt_ts(duration),
        "video_info": info,
        "target_md": str(target_md),
        "slug": slug,
        "assets_dir": str(assets_dir),
        "assets_rel": assets_rel,
        "segments": segments,
        "candidate_frames_count": len(frames),
    }


def prepare_pdf(args: argparse.Namespace) -> dict[str, Any]:
    require_binaries(
        ["pdfinfo", "pdftoppm", "pdftotext"],
        "sudo apt install poppler-utils  OR  brew install poppler",
    )

    pdf_path = Path(args.source).resolve()
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    target_md = Path(args.target_md).resolve()
    target_dir = target_md.parent
    workdir = Path(args.workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)

    slug = args.slug or slugify(target_md.stem)
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else (target_dir / "assets")
    assets_dir.mkdir(parents=True, exist_ok=True)
    try:
        assets_rel = assets_dir.relative_to(target_dir).as_posix()
    except ValueError:
        assets_rel = f"assets/{slug}"

    info_proc = run_cmd(["pdfinfo", str(pdf_path)])
    pages_m = re.search(r"^Pages:\s+(\d+)", info_proc.stdout, flags=re.M)
    title_m = re.search(r"^Title:\s+(.+)$", info_proc.stdout, flags=re.M)
    total_pages = int(pages_m.group(1)) if pages_m else 0
    if total_pages <= 0:
        raise RuntimeError(f"Could not determine page count for {pdf_path}")

    # Render all pages as PNGs in workdir/candidate_frames
    frames_dir = workdir / "candidate_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    run_cmd([
        "pdftoppm", "-png", "-r", "150",
        str(pdf_path),
        str(frames_dir / "page"),
    ])
    rendered = sorted(frames_dir.glob("page-*.png"))

    # Extract per-page text
    text_dir = workdir / "pdf_text"
    text_dir.mkdir(parents=True, exist_ok=True)

    chunk_size = max(1, args.pdf_chunk_pages)
    segments: list[dict[str, Any]] = []
    for idx, start_p in enumerate(range(1, total_pages + 1, chunk_size), 1):
        end_p = min(total_pages, start_p + chunk_size - 1)
        seg_id = f"chunk_{idx:02d}"
        txt_proc = run_cmd([
            "pdftotext", "-layout",
            "-f", str(start_p), "-l", str(end_p),
            str(pdf_path), "-",
        ])
        txt_file = text_dir / f"{seg_id}.txt"
        txt_file.write_text(txt_proc.stdout, encoding="utf-8")

        chunk_frames = []
        for p_no in range(start_p, end_p + 1):
            # pdftoppm zero-pads according to total_pages digits
            matches = [r for r in rendered if re.search(rf"-0*{p_no}\.png$", r.name)]
            if matches:
                chunk_frames.append({"page": p_no, "path": str(matches[0])})

        segments.append({
            "id": seg_id,
            "start_page": start_p,
            "end_page": end_p,
            "text_path": str(txt_file),
            "page_images": chunk_frames,
        })

    return {
        "source_type": "pdf",
        "source": str(pdf_path),
        "title": title_m.group(1).strip() if title_m else pdf_path.stem,
        "total_pages": total_pages,
        "target_md": str(target_md),
        "slug": slug,
        "assets_dir": str(assets_dir),
        "assets_rel": assets_rel,
        "segments": segments,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare lecture video/PDF into manifest.json (Codex-compatible)")
    parser.add_argument("--source", required=True, help="YouTube URL, local MP4 path, or PDF path")
    parser.add_argument("--target-md", required=True, help="Output Obsidian Markdown file path")
    parser.add_argument("--workdir", required=True, help="Scratch working directory")
    parser.add_argument("--slug", default="", help="Asset subfolder slug (defaults to slugified note title)")
    parser.add_argument("--assets-dir", default="", help="Override assets directory")
    parser.add_argument("--videos-dir", default="", help="Override directory for downloaded YouTube MP4s")
    parser.add_argument("--cookies", default="", help="Optional Netscape cookies.txt file for yt-dlp")
    parser.add_argument("--cookies-from-browser", default="", help="Optional browser name for yt-dlp cookies (e.g. chrome, firefox)")
    parser.add_argument("--max-seg-mb", type=float, default=70.0, help="Max MB per video segment (<100MB)")
    parser.add_argument("--seg-minutes", type=float, default=12.0, help="Target minutes per video segment")
    parser.add_argument("--pdf-chunk-pages", type=int, default=8, help="Pages per PDF chunk")
    parser.add_argument("--frame-interval", type=int, default=5, help="Seconds between frame samples for slide dedup")
    parser.add_argument("--extract-frames", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    is_pdf = args.source.lower().endswith(".pdf") and not args.source.startswith(("http://", "https://"))
    manifest = prepare_pdf(args) if is_pdf else prepare_video(args)

    manifest_path = Path(args.workdir).resolve() / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"MANIFEST_READY: {manifest_path}")
    print(f"TYPE: {manifest['source_type']} | SEGMENTS: {len(manifest['segments'])} | ASSETS: {manifest['assets_dir']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
