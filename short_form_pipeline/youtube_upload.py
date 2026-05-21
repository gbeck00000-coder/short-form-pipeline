"""Upload a single MP4 to YouTube as a Short via the YouTube Data API v3.

First run does an OAuth flow in the browser and caches the refresh token at
~/.short-form-pipeline/yt_token.json. Subsequent runs are non-interactive.

Usage:
    python -m short_form_pipeline.youtube_upload <path_to_mp4> \
        --title "punchy hook here" \
        --description "full caption text + #hashtags" \
        [--tags "reddit stories,aita,storytime"] \
        [--privacy public|private|unlisted]   # default: public
        [--made-for-kids]

Setup:
    See docs/YOUTUBE_SETUP.md for one-time Google Cloud Console + OAuth client steps.
    Place the downloaded OAuth client JSON at ~/.short-form-pipeline/yt_client_secret.json.

A video is treated as a Short by YouTube if its aspect ratio is vertical (9:16)
AND duration is <= 60s. We also append " #Shorts" to the description as a
belt-and-suspenders signal.
"""

import argparse
import json
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CONFIG_DIR = Path.home() / ".short-form-pipeline"
CLIENT_SECRET_PATH = CONFIG_DIR / "yt_client_secret.json"
TOKEN_PATH = CONFIG_DIR / "yt_token.json"


def get_credentials():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        return creds
    if not CLIENT_SECRET_PATH.exists():
        sys.exit(
            f"Missing {CLIENT_SECRET_PATH}. See docs/YOUTUBE_SETUP.md to create an "
            "OAuth client in Google Cloud Console and download the JSON."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
    creds = flow.run_local_server(port=0, open_browser=True)
    TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
    return creds


def upload(video_path: str, title: str, description: str, tags: list[str],
           privacy: str, made_for_kids: bool) -> str:
    if " #Shorts" not in description and "#Shorts" not in description:
        description = description.rstrip() + "\n\n#Shorts"
    if len(title) > 100:
        title = title[:97] + "..."

    creds = get_credentials()
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": made_for_kids,
            "embeddable": True,
        },
    }

    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True,
                            mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    last_pct = -1
    while response is None:
        try:
            status, response = req.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                if pct - last_pct >= 10:
                    print(f"  upload {pct}%")
                    last_pct = pct
        except HttpError as e:
            sys.exit(f"upload failed: {e}")
    vid = response["id"]
    print(f"OK https://youtube.com/shorts/{vid}")
    return vid


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video")
    p.add_argument("--title", required=True)
    p.add_argument("--description", required=True)
    p.add_argument("--tags", default="reddit stories,aita,redditstories,storytime,reddit drama")
    p.add_argument("--privacy", choices=["public", "private", "unlisted"], default="public")
    p.add_argument("--made-for-kids", action="store_true")
    args = p.parse_args()

    if not os.path.isfile(args.video):
        sys.exit(f"not found: {args.video}")
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    upload(args.video, args.title, args.description, tags, args.privacy,
           args.made_for_kids)


if __name__ == "__main__":
    main()
