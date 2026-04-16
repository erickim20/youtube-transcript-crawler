from __future__ import annotations

from dataclasses import dataclass

import yt_dlp


@dataclass(frozen=True)
class VideoEntry:
    video_id: str
    title: str
    index: int
    duration_seconds: float | None = None


def list_channel_videos(channel_url: str, max_videos: int | None = None) -> list[VideoEntry]:
    """Return all video ids and titles from a channel or playlist URL (flat, no download)."""
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    if max_videos is not None:
        opts["playlistend"] = max_videos
    out: list[VideoEntry] = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(channel_url, download=False)

    entries = info.get("entries") or []
    for i, e in enumerate(entries):
        if not e:
            continue
        vid = e.get("id")
        if not vid:
            continue
        title = (e.get("title") or "untitled").strip() or "untitled"
        dur_raw = e.get("duration")
        duration_seconds = float(dur_raw) if isinstance(dur_raw, (int, float)) else None
        out.append(
            VideoEntry(
                video_id=vid,
                title=title,
                index=i,
                duration_seconds=duration_seconds,
            )
        )

    return out
