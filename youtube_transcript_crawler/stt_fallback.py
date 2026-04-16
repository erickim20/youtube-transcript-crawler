from __future__ import annotations

import os
from pathlib import Path

import requests
import yt_dlp

from youtube_transcript_crawler.transcripts import TranscriptResult
from youtube_transcript_crawler.util import video_url


def resolve_api_key(explicit_key: str | None) -> str | None:
    if explicit_key:
        return explicit_key
    return os.getenv("OPENAI_API_KEY")


def download_video_audio(video_id: str, temp_dir: Path) -> Path:
    temp_dir.mkdir(parents=True, exist_ok=True)
    outtmpl = str(temp_dir / f"{video_id}.%(ext)s")
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio[ext=m4a]/bestaudio",
        "outtmpl": outtmpl,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(video_url(video_id), download=True)
        filepath = Path(ydl.prepare_filename(info))
    return filepath


def fetch_transcript_with_openai(
    *,
    video_id: str,
    language_code: str,
    api_key: str,
    model: str,
    temp_dir: Path,
) -> TranscriptResult | None:
    audio_path = download_video_audio(video_id, temp_dir)
    try:
        with audio_path.open("rb") as f:
            files = {"file": (audio_path.name, f, "application/octet-stream")}
            data = {
                "model": model,
                "response_format": "verbose_json",
            }
            if language_code:
                data["language"] = language_code
            res = requests.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data=data,
                files=files,
                timeout=300,
            )
        if res.status_code >= 400:
            return None
        payload = res.json()
        segments = payload.get("segments") or []
        if segments:
            lines = [
                (float(seg.get("start", 0.0)), str(seg.get("text", "")).strip())
                for seg in segments
                if str(seg.get("text", "")).strip()
            ]
        else:
            text = str(payload.get("text", "")).strip()
            lines = [(0.0, text)] if text else []
        if not lines:
            return None
        detected_lang = str(payload.get("language") or language_code or "unknown")
        return TranscriptResult(
            lines=lines,
            language_code=detected_lang,
            language=detected_lang,
            is_generated=True,
            provider="openai",
        )
    finally:
        try:
            audio_path.unlink(missing_ok=True)
        except OSError:
            pass
