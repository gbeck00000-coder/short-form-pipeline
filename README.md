# viral-video-pipeline

Automated TikTok / YouTube Shorts pipeline. Script → published video in ~90 seconds, fully unattended.

Built for the brainrot / Reddit-storytime / AITA-narration format that dominates short-form right now.

**Demo:** [`examples/demo_output.mp4`](examples/demo_output.mp4) (8s clip from a real rendered video — hook card, word-by-word captions, gameplay background)

## What it does

1. **Reads a script** (plain `.txt`, with optional metadata header for hook card)
2. **Generates AI narration** via ElevenLabs with word-level timestamps
3. **Composites a 9:16 video** — gameplay background (Subway Surfers / Minecraft / GTA / ASMR) + audio + word-by-word captions, optionally overlaid with a hook card during the first ~6 seconds
4. **Uploads to YouTube Shorts** via the YouTube Data API v3 (OAuth one-time, then unattended)
5. **Batch mode** — render every script in `scripts/` overnight, then auto-upload via a manifest

```
script.txt ─┐
            │   ┌──────────────┐
voice_id  ──┼─→ │  ElevenLabs  │ ──→ audio.mp3 + word timestamps
            │   │      TTS     │
            │   └──────────────┘
            │           │
            │   ┌───────▼──────┐
gameplay ───┼─→ │    ffmpeg    │ ──→ output.mp4 (1080×1920)
            │   │   compose    │
            │   └──────────────┘
            │           │
            │   ┌───────▼──────┐
            └─→ │   YouTube    │ ──→ youtube.com/shorts/...
                │  Shorts API  │
                └──────────────┘
```

## Quickstart

```bash
# 1. Install
pip install -e .

# 2. Set your ElevenLabs API key
cp .env.example .env
# edit .env, paste your key

# 3. Drop gameplay clips into assets/brainrot/
#    (any vertical or landscape MP4 — pipeline center-crops landscape sources to 9:16)

# 4. Render one video from an inline script
python -m short_form_pipeline.generate \
    --voice <ELEVENLABS_VOICE_ID> \
    --script "AITA for telling my sister her wedding dress was hideous?" \
    --out output/demo.mp4
```

Or with a script file that has a hook-card metadata header:

```
TITLE: AITA for telling my sister her wedding dress was HIDEOUS?
HIGHLIGHT: HIDEOUS
USERNAME: RedditDino
PART: 1
---
So this happened last weekend. My sister Sarah is getting married in June, and...
```

The lines above `---` become a Twitter/Reddit-style hook card overlay; the lines below become the narration.

## Batch mode

```bash
# Render every script in scripts/*.txt
python -m short_form_pipeline.batch --voice <voice_id>

# Render one specific script
python -m short_form_pipeline.batch --voice <voice_id> --only aita_pizza_birthday
```

## YouTube auto-upload

One-time OAuth setup is documented in [`docs/YOUTUBE_SETUP.md`](docs/YOUTUBE_SETUP.md). After that:

```bash
# Single upload
python -m short_form_pipeline.youtube_upload output/demo.mp4 \
    --title "AITA for telling my sister her dress was HIDEOUS?" \
    --description "Reddit storytime. Comment yes or no! #Shorts" \
    --privacy public

# Batch from a JSON manifest (auto-skips already-uploaded files)
python -m short_form_pipeline.batch_upload --limit 5
```

The manifest format and quota notes are in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Why this exists

Three pain points the manual workflow has:

1. **TTS + caption sync is the hard part.** ElevenLabs returns character-level timestamps; turning those into bouncy word-by-word captions that don't drift requires careful walking of the character array (see `generate.py:tts_with_word_times`). Most no-code tools either fake it with fixed timing or charge per-video.
2. **ffmpeg filter graphs hit Windows command-line length limits.** A 200-word script blows past `CreateProcess`'s 32K char ceiling. This pipeline writes filter graphs to a temp file and uses `-filter_complex_script` / `-filter_script:v` to dodge that.
3. **YouTube Shorts API quotas are unforgiving.** ~1,600 units per upload, default 10,000/day = 6 uploads. The batch uploader sleeps between requests, deduplicates against an upload log CSV, and is idempotent on re-run.

## Stack

- **Python 3.10+**
- [ElevenLabs](https://elevenlabs.io/) for TTS with word-level timestamps
- [ffmpeg](https://ffmpeg.org/) for video composition (`drawtext`, `overlay`, `scale`, `crop`)
- [Pillow](https://pillow.readthedocs.io/) for hook-card rendering
- [google-api-python-client](https://github.com/googleapis/google-api-python-client) for YouTube Shorts uploads

## Configuration

| Variable | Required | What |
|---|---|---|
| `ELEVENLABS_API_KEY` | yes | ElevenLabs API key for TTS |
| OAuth client JSON | for upload | At `~/.short-form-pipeline/yt_client_secret.json`; see `docs/YOUTUBE_SETUP.md` |

A `voices.json` mapping file in repo root lets you alias voices: `{"adam": "21m00Tcm4TlvDq8ikWAM"}`. Then `--voice adam` works.

## License

MIT — see [LICENSE](LICENSE).

## Notes on the demo

`examples/demo_script.txt` is a sanitized example. The pipeline runs identically on any script of any length — though scripts under ~30s and over ~3min tend to underperform the algorithm.
