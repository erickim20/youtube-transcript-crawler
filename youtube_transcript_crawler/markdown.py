from __future__ import annotations

from datetime import datetime, timezone

from youtube_transcript_crawler.transcripts import TranscriptResult
from youtube_transcript_crawler.util import format_timestamp, video_url


def render_video_markdown(
    title: str,
    video_id: str,
    order: int,
    tr: TranscriptResult,
) -> str:
    kind = "auto-generated" if tr.is_generated else "manual"
    source = tr.provider
    header = "\n".join(
        [
            f"# {title}",
            "",
            f"- **Order:** {order}",
            f"- **Video ID:** `{video_id}`",
            f"- **URL:** {video_url(video_id)}",
            f"- **Transcript:** {tr.language} (`{tr.language_code}`, {kind}, source: {source})",
            "",
            "## Transcript",
            "",
        ]
    )
    body_lines = [f"[{format_timestamp(t)}] {text}" for t, text in tr.lines if text]
    return header + "\n".join(body_lines) + "\n"


def render_master_preamble(channel_url: str, video_count: int, generated_files: list[str]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    toc = "\n".join(f"- [{i + 1}. transcript file]({path})" for i, path in enumerate(generated_files))
    return "\n".join(
        [
            "# Channel transcript bundle",
            "",
            f"- **Source:** {channel_url}",
            f"- **Videos with transcripts:** {video_count}",
            f"- **Generated:** {now}",
            "",
            "## Table of contents",
            "",
            toc,
            "",
            "---",
            "",
        ]
    )
