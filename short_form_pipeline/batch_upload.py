"""Batch-upload videos to YouTube Shorts from a manifest.

Reads yt_shorts_manifest.json (per-video metadata), uploads each, appends to
yt_upload_log.csv. Skips files already in the log (idempotent — safe to re-run).

Usage:
    python -m short_form_pipeline.batch_upload               # upload everything pending
    python -m short_form_pipeline.batch_upload --limit 3     # only first 3 pending
    python -m short_form_pipeline.batch_upload --privacy private
    python -m short_form_pipeline.batch_upload --dry-run     # plan, no uploads

Quota: each upload = ~1,600 units. Default project quota = 10,000/day = ~6 uploads/day.
Request a quota raise in Google Cloud Console if you need higher throughput.
"""

import argparse
import csv
import json
import sys
import time
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from short_form_pipeline.youtube_upload import upload

ROOT = Path.cwd()
MANIFEST = ROOT / "yt_shorts_manifest.json"
LOG = ROOT / "yt_upload_log.csv"
TO_POST = ROOT / "to_post"


def load_uploaded() -> set[str]:
    if not LOG.exists():
        return set()
    done = set()
    with open(LOG, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            done.add(row["filename"])
    return done


def append_log(filename: str, video_id: str, privacy: str):
    new_file = not LOG.exists()
    with open(LOG, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["filename", "video_id", "privacy", "uploaded_at"])
        w.writerow([filename, video_id, privacy, datetime.utcnow().isoformat() + "Z"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--privacy", choices=["public", "private", "unlisted"], default="public")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--sleep", type=int, default=30,
                   help="seconds between uploads (default 30, lets API breathe)")
    args = p.parse_args()

    if not MANIFEST.exists():
        sys.exit(f"manifest not found: {MANIFEST}")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    done = load_uploaded()

    pending = [item for item in manifest if item["filename"] not in done]
    if args.limit is not None:
        pending = pending[: args.limit]

    print(f"manifest: {len(manifest)}  uploaded: {len(done)}  pending: {len(pending)}")
    if not pending:
        return

    for i, item in enumerate(pending, 1):
        path = TO_POST / item["filename"]
        print(f"\n[{i}/{len(pending)}] {item['filename']}")
        print(f"  title: {item['title']}")
        if not path.exists():
            print(f"  SKIP — file missing: {path}")
            continue
        if args.dry_run:
            print("  (dry-run)")
            continue
        try:
            vid = upload(
                str(path),
                title=item["title"],
                description=item["description"],
                tags=item["tags"],
                privacy=args.privacy,
                made_for_kids=False,
            )
            append_log(item["filename"], vid, args.privacy)
        except SystemExit:
            raise
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        if i < len(pending):
            time.sleep(args.sleep)


if __name__ == "__main__":
    main()
