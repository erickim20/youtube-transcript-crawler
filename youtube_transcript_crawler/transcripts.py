from __future__ import annotations

from dataclasses import dataclass

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import YouTubeTranscriptApiException


@dataclass(frozen=True)
class TranscriptResult:
    lines: list[tuple[float, str]]
    language_code: str
    language: str
    is_generated: bool
    provider: str = "youtube"


def fetch_transcript(video_id: str, languages: tuple[str, ...]) -> TranscriptResult | None:
    """Fetch timed transcript using preferred language order."""
    api = YouTubeTranscriptApi()
    try:
        ft = api.fetch(video_id, languages=languages)
    except YouTubeTranscriptApiException:
        return None
    lines = [(s.start, s.text.strip()) for s in ft.snippets]
    return TranscriptResult(
        lines=lines,
        language_code=ft.language_code,
        language=ft.language,
        is_generated=ft.is_generated,
    )
