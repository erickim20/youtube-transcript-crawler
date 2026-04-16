from __future__ import annotations

import argparse
import json
import tempfile
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import questionary

from youtube_transcript_crawler.channel import VideoEntry, list_channel_videos
from youtube_transcript_crawler.markdown import render_master_preamble, render_video_markdown
from youtube_transcript_crawler.stt_fallback import fetch_transcript_with_openai, resolve_api_key
from youtube_transcript_crawler.transcripts import fetch_transcript
from youtube_transcript_crawler.util import format_timestamp, slugify, video_url


def _parse_languages(raw: str) -> tuple[str, ...]:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    return tuple(parts) if parts else ("en",)


def _estimate_fallback_cost_usd(total_minutes: float, price_per_minute: float) -> float:
    return total_minutes * price_per_minute


@dataclass(frozen=True)
class InteractiveAnswers:
    openai_key: str
    languages: tuple[str, ...]
    selected_entries: list[VideoEntry]
    proceed: bool


def _normalize_channel_input(raw: str) -> str:
    text = raw.strip()
    if text.startswith("http://") or text.startswith("https://"):
        return text
    if text.startswith("@"):
        return f"https://www.youtube.com/{text}/videos"
    return f"https://www.youtube.com/channel/{text}/videos"


def _interactive_select_entries(entries: list[VideoEntry]) -> list[VideoEntry]:
    choices = [
        questionary.Choice(
            title=f"[{i}] {entry.title[:90]} ({format_timestamp(entry.duration_seconds) if entry.duration_seconds else 'unknown'})",
            value=i - 1,
            checked=False,
        )
        for i, entry in enumerate(entries, start=1)
    ]
    selected = questionary.checkbox(
        "Select videos (arrow keys to move, space to toggle, enter to confirm):",
        choices=choices,
        instruction="Press 'a' to toggle all",
        validate=lambda x: True if len(x) > 0 else "Select at least one video.",
    ).ask()
    if not selected:
        return []
    return [entries[i] for i in selected]


def _run_interactive_wizard(
    *,
    price_per_minute: float,
    openai_key: str,
    entries: list[VideoEntry],
) -> InteractiveAnswers:
    print("")
    print("Interactive mode")
    print("----------------")
    selected_entries = _interactive_select_entries(entries)
    if not selected_entries:
        return InteractiveAnswers(
            openai_key=openai_key,
            languages=("en",),
            selected_entries=[],
            proceed=False,
        )

    lang_raw = questionary.text("Language code (default en):", default="en").ask() or "en"
    languages = _parse_languages(lang_raw)

    known_durations = [e.duration_seconds for e in selected_entries if e.duration_seconds is not None]
    unknown_count = len(selected_entries) - len(known_durations)
    total_minutes = sum(known_durations) / 60.0
    est_usd = _estimate_fallback_cost_usd(total_minutes, price_per_minute)

    print("")
    print("Fallback STT cost estimate (upper bound if all selected videos need fallback):")
    print(f"  Videos selected: {len(selected_entries)} (unknown duration: {unknown_count})")
    print(f"  Known audio minutes: {total_minutes:.2f}")
    print(f"  Price per minute: ${price_per_minute:.6f}")
    print(f"  Estimated cost: ${est_usd:.2f}")
    if unknown_count > 0:
        print("  Note: Actual may be higher because some video durations were unavailable.")
    proceed = questionary.confirm("Proceed?", default=False).ask() is True

    return InteractiveAnswers(
        openai_key=openai_key,
        languages=languages,
        selected_entries=selected_entries,
        proceed=proceed,
    )


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Download all transcripts from a YouTube channel or playlist into Markdown files.",
    )
    p.add_argument(
        "channel_url",
        nargs="?",
        help="Channel URL/ID (or @handle); if omitted, interactive mode asks for it",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output"),
        help="Output directory (default: ./output)",
    )
    p.add_argument(
        "--languages",
        default="en",
        help="Comma-separated language codes, tried in order (default: en)",
    )
    p.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Seconds to sleep between transcript requests (default: 0.5)",
    )
    p.add_argument(
        "--no-master",
        action="store_true",
        help="Do not write master.md",
    )
    p.add_argument(
        "--max-videos",
        type=int,
        default=None,
        help="Stop after N videos (for testing)",
    )
    p.add_argument(
        "--stt-fallback",
        choices=["none", "openai"],
        default="none",
        help="Fallback for videos without captions (default: none)",
    )
    p.add_argument(
        "--openai-model",
        default="whisper-1",
        help="OpenAI transcription model for fallback (default: whisper-1)",
    )
    p.add_argument(
        "--openai-api-key",
        default=None,
        help="OpenAI API key (defaults to OPENAI_API_KEY env var)",
    )
    p.add_argument(
        "--estimate-cost",
        action="store_true",
        help="Estimate fallback transcription cost and ask for confirmation",
    )
    p.add_argument(
        "--price-per-minute",
        type=float,
        default=0.006,
        help="Estimated fallback price per audio minute in USD (default: 0.006)",
    )
    p.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Auto-confirm prompts (including cost confirmation)",
    )
    p.add_argument(
        "--interactive",
        action="store_true",
        help="Run interactive wizard prompts",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    use_interactive = args.interactive or args.channel_url is None

    if use_interactive:
        openai_key = ""
        while not openai_key:
            openai_key = (questionary.password("OpenAI API key (required for fallback):").ask() or "").strip()
            if not openai_key:
                print("API key is required.")
        raw = (questionary.text("YouTube channel URL / @handle / channelId:").ask() or "").strip()
        args.channel_url = _normalize_channel_input(raw)
        fallback_mode = "openai"
    else:
        fallback_mode = args.stt_fallback
        openai_key = resolve_api_key(args.openai_api_key) if fallback_mode == "openai" else None

    out: Path = args.output
    videos_dir = out / "videos"
    videos_dir.mkdir(parents=True, exist_ok=True)

    print("Listing videos…", file=sys.stderr)
    entries = list_channel_videos(args.channel_url, max_videos=args.max_videos)

    if not entries:
        print("No videos found for that URL.", file=sys.stderr)
        return 1

    if use_interactive:
        answers = _run_interactive_wizard(
            price_per_minute=args.price_per_minute,
            openai_key=openai_key,
            entries=entries,
        )
        if not answers.proceed:
            print("Cancelled by user.", file=sys.stderr)
            return 0
        langs = answers.languages
        selected_entries = answers.selected_entries
        openai_key = answers.openai_key
        out_selection = out / "selection.json"
        out_selection.write_text(
            json.dumps(
                {
                    "channel_url": args.channel_url,
                    "selected_video_ids": [x.video_id for x in selected_entries],
                    "selected_titles": [x.title for x in selected_entries],
                    "languages": list(langs),
                    "stt_fallback": fallback_mode,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Wrote selection file: {out_selection}", file=sys.stderr)
    else:
        langs = _parse_languages(args.languages)
        selected_entries = entries
        if fallback_mode == "openai" and not openai_key:
            print("OpenAI fallback selected but no API key provided (use --openai-api-key or OPENAI_API_KEY).", file=sys.stderr)
            return 1
        if args.estimate_cost and fallback_mode != "openai":
            print("Cost estimate currently applies to --stt-fallback openai only.", file=sys.stderr)
        if args.estimate_cost and fallback_mode == "openai":
            known_durations = [e.duration_seconds for e in selected_entries if e.duration_seconds is not None]
            total_minutes = sum(known_durations) / 60.0
            unknown_count = len(selected_entries) - len(known_durations)
            est_usd = _estimate_fallback_cost_usd(total_minutes, args.price_per_minute)
            print("", file=sys.stderr)
            print("Fallback STT cost estimate (upper bound if all videos need fallback):", file=sys.stderr)
            print(f"  Videos: {len(selected_entries)} (unknown duration: {unknown_count})", file=sys.stderr)
            print(f"  Known audio minutes: {total_minutes:.2f}", file=sys.stderr)
            print(f"  Price per minute: ${args.price_per_minute:.6f}", file=sys.stderr)
            print(f"  Estimated cost: ${est_usd:.2f}", file=sys.stderr)
            if unknown_count > 0:
                print("  Note: Actual may be higher because some video durations were unavailable.", file=sys.stderr)
            if not args.yes:
                answer = input("Proceed? (y/N): ").strip().lower()
                if answer not in {"y", "yes"}:
                    print("Cancelled by user.", file=sys.stderr)
                    return 0

    print(f"Found {len(selected_entries)} selected video(s). Fetching transcripts…", file=sys.stderr)

    relative_paths: list[str] = []
    master_sections: list[str] = []
    skipped: list[tuple[str, str]] = []
    fallback_used = 0

    with tempfile.TemporaryDirectory(prefix="ytc-audio-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        for i, entry in enumerate(selected_entries, start=1):
            slug = slugify(entry.title)
            fname = f"{i:04d}_{slug}_{entry.video_id}.md"
            rel = f"videos/{fname}"
            path = videos_dir / fname

            tr = fetch_transcript(entry.video_id, langs)
            if tr is None and fallback_mode == "openai" and openai_key:
                tr = fetch_transcript_with_openai(
                    video_id=entry.video_id,
                    language_code=langs[0] if langs else "en",
                    api_key=openai_key,
                    model=args.openai_model,
                    temp_dir=tmp_path,
                )
                if tr is not None:
                    fallback_used += 1

            if tr is None:
                skipped.append((entry.video_id, entry.title))
                print(f"  skip (no transcript): {entry.title[:60]}…", file=sys.stderr)
                continue

            body = render_video_markdown(entry.title, entry.video_id, i, tr)
            path.write_text(body, encoding="utf-8")
            relative_paths.append(rel)
            transcript_block = "\n".join(
                f"[{format_timestamp(t)}] {txt}" for t, txt in tr.lines if txt
            )
            master_sections.append(
                "\n".join(
                    [
                        f"## {i}. {entry.title}",
                        "",
                        f"- **Video ID:** `{entry.video_id}`",
                        f"- **URL:** {video_url(entry.video_id)}",
                        f"- **Per-file:** [{fname}]({rel})",
                        "",
                        "### Transcript",
                        "",
                        transcript_block,
                        "",
                        "---",
                        "",
                    ]
                )
            )
            print(f"  ok {i}/{len(selected_entries)}: {entry.title[:70]}", file=sys.stderr)

            if args.delay > 0 and i < len(selected_entries):
                time.sleep(args.delay)

    if not relative_paths:
        print("No transcripts could be downloaded.", file=sys.stderr)
        return 1

    if not args.no_master:
        preamble = render_master_preamble(args.channel_url, len(relative_paths), relative_paths)
        master_path = out / "master.md"
        master_path.write_text(preamble + "\n".join(master_sections), encoding="utf-8")
        print(f"Wrote {master_path}", file=sys.stderr)

    print(
        f"Done. {len(relative_paths)} transcript file(s) in {videos_dir}; "
        f"{len(skipped)} skipped; fallback used for {fallback_used}.",
        file=sys.stderr,
    )
    if skipped:
        print("Skipped (no captions):", file=sys.stderr)
        for vid, title in skipped:
            print(f"  - {vid}: {title[:80]}", file=sys.stderr)
    return 0
