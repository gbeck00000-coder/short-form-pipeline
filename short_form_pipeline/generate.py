"""Short-form video generator.

Inputs: a script + an ElevenLabs voice ID. Outputs a 9:16 MP4 with:
  - Gameplay background (random slice of a randomly-chosen source clip)
  - ElevenLabs TTS narration on top
  - Bold white word-by-word captions synced to TTS

Usage:
    python -m short_form_pipeline.generate --voice <id> --script "Story text" --out output/story.mp4
    python -m short_form_pipeline.generate --voice <id> --script-file scripts/story.txt
"""

import argparse
import base64
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
ASSETS = ROOT / "assets"
BACKGROUNDS = ASSETS / "brainrot"
OUTPUT = ROOT / "output"
OUTPUT.mkdir(exist_ok=True)
CACHE = ROOT / "cache" / "brainrot"
CACHE.mkdir(parents=True, exist_ok=True)

# Load API key from .env in cwd if present
env_path = ROOT / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


# ----------------------------------------------------------- TTS + word timestamps
def tts_with_word_times(text, voice_id, out_mp3):
    """Generate TTS audio and return [(word, start_sec, end_sec), ...]."""
    from elevenlabs.client import ElevenLabs
    from elevenlabs import VoiceSettings

    client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
    print(f"[+] TTS via voice {voice_id}...")
    result = client.text_to_speech.convert_with_timestamps(
        voice_id=voice_id,
        text=text,
        model_id="eleven_multilingual_v2",
        output_format="mp3_44100_128",
        voice_settings=VoiceSettings(
            stability=0.40,
            similarity_boost=0.95,
            style=0.30,
            use_speaker_boost=True,
        ),
    )

    audio_b64 = result.audio_base_64
    alignment = result.alignment
    chars = list(alignment.characters)
    starts = list(alignment.character_start_times_seconds)
    ends = list(alignment.character_end_times_seconds)

    audio_bytes = base64.b64decode(audio_b64)
    out_mp3.write_bytes(audio_bytes)

    words = []
    cur_word = ""
    cur_start = None
    for ch, s, e in zip(chars, starts, ends):
        if ch.isspace():
            if cur_word:
                words.append((cur_word, cur_start, e))
                cur_word = ""
                cur_start = None
        else:
            if cur_start is None:
                cur_start = s
            cur_word += ch
    if cur_word:
        words.append((cur_word, cur_start, ends[-1]))

    print(f"    {len(words)} words, {ends[-1]:.2f}s total")
    return words, ends[-1]


# ----------------------------------------------------------- background slicing
def pick_random_background():
    pool = sorted(BACKGROUNDS.glob("*.mp4"))
    if not pool:
        raise FileNotFoundError(f"No background sources in {BACKGROUNDS}")
    pick = random.choice(pool)
    print(f"[+] Background: {pick.name} (from pool of {len(pool)})")
    return pick


def random_background_slice(duration_sec, out_path, background_src=None):
    """Pick a random start in a randomly-chosen background video, slice, adjust to 9:16."""
    if background_src is None:
        background_src = pick_random_background()
    if not background_src.exists():
        raise FileNotFoundError(f"Background source missing: {background_src}")

    probe = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(background_src),
    ], text=True).strip()
    src_dur = float(probe)
    max_start = max(0, src_dur - duration_sec - 2)
    start = random.uniform(0, max_start)
    print(f"[+] Slicing {duration_sec:.1f}s from t={start:.1f}s (src {src_dur:.0f}s)")

    probe_dim = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0", str(background_src),
    ], text=True).strip()
    sw, sh = (int(x) for x in probe_dim.split(","))
    if sh > sw:
        vf = "scale=1080:1920:flags=lanczos,setsar=1"
    else:
        vf = "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos,setsar=1"
    print(f"    source {sw}x{sh} -> {vf}")

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", str(start), "-i", str(background_src),
        "-t", str(duration_sec + 0.5),
        "-vf", vf,
        "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        str(out_path),
    ], check=True)
    return out_path


# ----------------------------------------------------------- captions
def render_captions_filter(words, hide_until=0.0):
    """Build an ffmpeg drawtext filter chain — one drawtext per word, time-gated."""
    def esc(s):
        return (s.replace("\\", "\\\\")
                 .replace(":", "\\:")
                 .replace("'", "")
                 .replace(",", "")
                 .replace("%", "")
                 .upper())

    font = r"C\:/Windows/Fonts/impact.ttf"

    filters = []
    for word, start, end in words:
        txt = esc(word)
        if not txt:
            continue
        if end < hide_until:
            continue
        actual_start = max(start, hide_until)
        f = (
            f"drawtext=fontfile='{font}':"
            f"text='{txt}':"
            f"fontsize=110:fontcolor=white:"
            f"borderw=8:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.72:"
            f"enable='between(t,{actual_start:.3f},{end:.3f})'"
        )
        filters.append(f)

    return ",".join(filters) if filters else "null"


# ----------------------------------------------------------- composite
def composite(background_mp4, audio_mp3, words, out_mp4, card_png=None, card_duration=6.0):
    """Burn captions over background + mix in TTS audio.

    Long scripts produce filter graphs that blow past Windows' CreateProcess
    command-line length limit (WinError 206). We write the filter graph to a
    temp file and use ffmpeg's -filter_complex_script / -filter_script:v.
    """
    caption_filter = render_captions_filter(words, hide_until=0.0)
    print("[+] Compositing final video...")

    if card_png and os.path.exists(card_png):
        complex_filter = (
            f"[0:v]{caption_filter}[bg];"
            f"[bg][1:v]overlay=(W-w)/2:180:enable='lt(t,{card_duration})'[out]"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".filter", delete=False, encoding="utf-8") as f:
            filter_path = f.name
            f.write(complex_filter)
        try:
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(background_mp4),
                "-i", str(card_png),
                "-i", str(audio_mp3),
                "-filter_complex_script", filter_path,
                "-map", "[out]", "-map", "2:a",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(out_mp4),
            ], check=True)
        finally:
            try:
                os.unlink(filter_path)
            except OSError:
                pass
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".filter", delete=False, encoding="utf-8") as f:
            filter_path = f.name
            f.write(caption_filter)
        try:
            subprocess.run([
                "ffmpeg", "-y", "-v", "error",
                "-i", str(background_mp4),
                "-i", str(audio_mp3),
                "-filter_script:v", filter_path,
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                "-shortest",
                str(out_mp4),
            ], check=True)
        finally:
            try:
                os.unlink(filter_path)
            except OSError:
                pass
    print(f"    wrote {out_mp4}")


def parse_script(text):
    """Parse a script with optional metadata header. Returns (meta dict, narration str).

    Header keys: TITLE, HIGHLIGHT, PART, USERNAME. The body follows after a `---` line.
    """
    meta = {}
    narration = text
    if "---" in text:
        head, narration = text.split("---", 1)
        for line in head.splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            k, v = line.split(":", 1)
            meta[k.strip().upper()] = v.strip()
    return meta, narration.strip()


def make_video(script_text, voice_id, out_mp4, background_src=None, card_duration=6.0):
    """Generate one video end-to-end."""
    meta, narration = parse_script(script_text)

    script_hash = hashlib.md5((narration + voice_id).encode()).hexdigest()[:10]
    audio_mp3 = CACHE / f"{script_hash}.mp3"
    background_mp4 = CACHE / f"{script_hash}_bg.mp4"
    card_png = None

    if meta.get("TITLE"):
        from short_form_pipeline.cards import render_card
        card_png = CACHE / f"{script_hash}_card.png"
        if not card_png.exists():
            part_str = meta.get("PART")
            part_num = int(part_str) if part_str and part_str.isdigit() else None
            render_card(
                tweet_text=meta["TITLE"],
                username=meta.get("USERNAME", "RedditDino"),
                highlight_word=meta.get("HIGHLIGHT"),
                part_number=part_num,
                out_path=str(card_png),
            )
            print(f"[+] Card rendered to {card_png.name}")

    words, total_dur = tts_with_word_times(narration, voice_id, audio_mp3)
    random_background_slice(total_dur, background_mp4, background_src=background_src)
    composite(background_mp4, audio_mp3, words, out_mp4,
              card_png=card_png, card_duration=card_duration)
    return out_mp4


def resolve_voice(name_or_id):
    """If `name_or_id` matches a key in voices.json, return that voice_id. Else return as-is."""
    vmap_path = ROOT / "voices.json"
    if vmap_path.exists():
        catalog = json.loads(vmap_path.read_text())
        if name_or_id in catalog:
            return catalog[name_or_id]
    return name_or_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True, help="Voice name (per voices.json) or raw voice_id")
    ap.add_argument("--script", help="Inline script text")
    ap.add_argument("--script-file", help="Path to script .txt")
    ap.add_argument("--out", help="Output MP4 path")
    ap.add_argument("--background", help="Override background source path")
    args = ap.parse_args()

    if not args.script and not args.script_file:
        ap.error("Provide --script or --script-file")
    script = args.script or Path(args.script_file).read_text(encoding="utf-8")

    voice_id = resolve_voice(args.voice)
    if voice_id != args.voice:
        print(f"[+] Voice '{args.voice}' -> {voice_id}")

    if not args.out:
        from datetime import datetime
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.out = str(OUTPUT / f"video_{args.voice}_{stamp}.mp4")

    background_src = Path(args.background) if args.background else None
    make_video(script, voice_id, Path(args.out), background_src=background_src)


if __name__ == "__main__":
    main()
