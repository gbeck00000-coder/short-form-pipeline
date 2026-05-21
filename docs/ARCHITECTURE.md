# Architecture

## Pipeline flow

```
                                   ┌─────────────────┐
                                   │  scripts/*.txt  │  (optional metadata header)
                                   └────────┬────────┘
                                            │
                                ┌───────────▼───────────┐
                                │     parse_script()    │  splits header from body
                                └───────────┬───────────┘
                                            │
                       ┌────────────────────┼──────────────────────┐
                       │                    │                      │
              ┌────────▼────────┐  ┌────────▼────────┐    ┌────────▼────────┐
              │  ElevenLabs TTS │  │   cards.py      │    │  background     │
              │  + char-level   │  │   render_card() │    │  random slice   │
              │  timestamps     │  │   (Pillow)      │    │  (ffmpeg)       │
              └────────┬────────┘  └────────┬────────┘    └────────┬────────┘
                       │                    │                      │
                  audio.mp3            card.png              background.mp4
                  + word times                               (9:16, 1080×1920)
                       │                    │                      │
                       └──────────┬─────────┴──────────────────────┘
                                  │
                       ┌──────────▼──────────┐
                       │   composite()       │
                       │   ffmpeg            │
                       │   -filter_complex   │
                       │   -filter_script    │   (writes graph to temp file
                       │                     │    to dodge Windows 32K limit)
                       └──────────┬──────────┘
                                  │
                          ┌───────▼───────┐
                          │  output.mp4   │
                          └───────┬───────┘
                                  │
                       ┌──────────▼──────────┐
                       │  YouTube Data API   │
                       │  v3 resumable       │
                       │  upload (1.6K units │
                       │  per upload)        │
                       └──────────┬──────────┘
                                  │
                       ┌──────────▼──────────┐
                       │  yt_upload_log.csv  │   (idempotent on re-run)
                       └─────────────────────┘
```

## Caching

Two cache layers keep iteration fast:

1. **Audio cache** (`cache/brainrot/<hash>.mp3`) — TTS output keyed by `md5(narration + voice_id)`. Changing the voice or even one word reruns TTS; otherwise reused.
2. **Background slice cache** (`cache/brainrot/<hash>_bg.mp4`) — the randomly-chosen background slice keyed by the same hash. Lets you re-composite faster after caption/card iteration.

## Caption sync

ElevenLabs `convert_with_timestamps` returns alignment at the **character** level. The pipeline walks the character array to produce word-level windows:

```python
for ch, start, end in zip(chars, starts, ends):
    if ch.isspace():
        if cur_word:
            words.append((cur_word, cur_start, end))
            cur_word = ""
            cur_start = None
    else:
        if cur_start is None:
            cur_start = start
        cur_word += ch
```

This avoids fixed-duration estimates and keeps captions locked to the audio even when ElevenLabs varies pace within a sentence.

## Filter graph size

A 200-word script produces ~200 `drawtext` filter nodes. Inlined with `-vf`, the resulting ffmpeg command exceeds Windows `CreateProcess`'s 32,768-character argument limit and fails with `WinError 206`. Solution: write the graph to a temp file and use `-filter_complex_script` / `-filter_script:v`. ffmpeg reads the graph from disk so the command-line stays small.

## YouTube quota math

| Action | Cost (units) |
|---|---|
| Upload | 1,600 |
| Update metadata | 50 |
| List videos | 1 |
| Daily project quota (default) | 10,000 |

→ ~6 uploads/day default. Batches over 6 should split across days or request a quota raise.

## Manifest format

```json
[
  {
    "filename": "video_1.mp4",
    "title": "Hook (max 100 chars)",
    "description": "Caption body\n\n#hashtags",
    "tags": ["tag1", "tag2"]
  }
]
```

The batch uploader appends `#Shorts` automatically if missing, truncates titles >100 chars, and treats `made_for_kids=False` as default (correct for most AITA/storytime content).
