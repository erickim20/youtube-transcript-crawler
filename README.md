# youtube-transcript-crawler

Given a YouTube **channel** or **playlist** URL, this tool lists every video (via yt-dlp), downloads **captions as transcripts** with timestamps (via [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api)), and writes:

- One Markdown file per video (timeline + text)
- A **master** Markdown file that concatenates everything and links to each per-video file

Use the master file (or any single transcript) as input to Gemini or another LLM for long-form summaries, insight reports, or study guides.

## Install

```bash
cd youtube-transcript-crawler
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install .
```

## Usage

```bash
youtube-transcript-crawler "https://www.youtube.com/@SomeChannel/videos" -o ./out
```

Interactive wizard (recommended):

```bash
youtube-transcript-crawler --interactive
```

This asks in order: API key -> channel input -> video selection (arrow keys to move, space to toggle, enter to confirm, `a` to toggle all) -> language -> cost estimate -> `Proceed? (y/N)`.

Options:

- `-o`, `--output`: output directory (default: `./output`)
- `--languages`: comma-separated language codes, tried in order (default: `en`)
- `--delay`: seconds between transcript requests (default: `0.5`)
- `--no-master`: only write per-video files
- `--max-videos`: stop after N videos (for testing)
- `--stt-fallback openai`: if YouTube captions are missing, transcribe audio with OpenAI
- `--openai-model whisper-1`: model used for fallback transcription
- `--openai-api-key`: API key override (or set `OPENAI_API_KEY`)
- `--estimate-cost`: show fallback cost estimate and prompt `Proceed? (y/N)`
- `--price-per-minute 0.006`: cost assumption used by estimate
- `-y`, `--yes`: auto-confirm prompt
- `--interactive`: guided prompts and selection flow

`pip install .` here is the Python equivalent of `npm install` for this CLI.

## Notes

- By default, only videos with **available captions** (manual or auto-generated) produce transcript files.
- If you pass `--stt-fallback openai`, videos without captions are transcribed from audio via OpenAI and included.
- YouTube may rate-limit aggressive requests; use `--delay` if you hit errors.
- OpenAI fallback may increase runtime and API cost for long videos.
- For Gemini: upload `master.md` (or one `videos/*.md`) and ask for what you need, for example: _“From this channel corpus, produce (1) executive summary, (2) recurring themes and definitions, (3) contradictions or open questions, (4) a ranked list of videos to watch for topic X with [timestamp] citations, (5) a glossary of terms.”_ Adjust depth to fit the model’s context window; split by `videos/*.md` if the master file is too long.

Example with fallback:

```bash
youtube-transcript-crawler "https://www.youtube.com/@SomeChannel/videos" \
  -o ./out \
  --stt-fallback openai \
  --openai-model whisper-1 \
  --estimate-cost
```

## License

MIT
# youtube-transcript-crawler
