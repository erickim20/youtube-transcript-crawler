from __future__ import annotations

import re


def format_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS or MM:SS when under one hour."""
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def slugify(title: str, max_len: int = 72) -> str:
    raw = title.strip().lower()
    raw = re.sub(r"[^\w\s-]", "", raw, flags=re.UNICODE)
    raw = re.sub(r"[-\s]+", "-", raw).strip("-")
    if not raw:
        return "video"
    return raw[:max_len].rstrip("-")


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"
