# YouTube Shorts uploader — one-time setup

The upload module uses the YouTube Data API v3. You need an OAuth client once. ~10 min total.

## 1. Google Cloud project + API enable

1. Open https://console.cloud.google.com/ — sign in with the Google account that owns the YouTube channel you're uploading to.
2. Top bar → project dropdown → **New Project**. Name it anything (e.g. `short-form-pipeline`).
3. Sidebar → **APIs & Services → Library** → search "YouTube Data API v3" → **Enable**.

## 2. OAuth consent screen

1. Sidebar → **APIs & Services → OAuth consent screen**.
2. User type: **External** → Create.
3. App name: anything. User support email + developer email: your address.
4. Scopes: skip — added at runtime.
5. **Test users:** add your own Google address. (Only test users can OAuth while the app is in "Testing" status. That's fine — no need to publish.)
6. Save.

## 3. OAuth client credentials

1. Sidebar → **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
2. Application type: **Desktop app**. Name: `short-form-pipeline-uploader`.
3. After create → **Download JSON** → save it as:
   ```
   ~/.short-form-pipeline/yt_client_secret.json
   ```
   (Create the folder if missing — the uploader auto-creates it on first run too.)

## 4. First-run OAuth flow

Run any single upload — a browser tab opens, you pick the YouTube account, accept the warning ("Google hasn't verified this app" → Advanced → Go to app), and grant the upload scope. Token is cached at `~/.short-form-pipeline/yt_token.json` and refreshes automatically thereafter.

```bash
python -m short_form_pipeline.youtube_upload output/demo.mp4 \
    --title "Hook here" \
    --description "Storytime caption #Shorts" \
    --privacy private
```

Use `private` for the test, delete in YT Studio after confirming it appeared, then publish for real.

## 5. Daily batch

Build a `yt_shorts_manifest.json` next to your `to_post/` directory:

```json
[
  {
    "filename": "video_1.mp4",
    "title": "She hired a PI on me",
    "description": "Reddit storytime",
    "tags": ["reddit", "aita", "storytime"]
  }
]
```

Then:

```bash
python -m short_form_pipeline.batch_upload --dry-run
python -m short_form_pipeline.batch_upload --limit 1 --privacy private
python -m short_form_pipeline.batch_upload --privacy public
```

The script writes `yt_upload_log.csv` next to the manifest and skips anything already in it on re-run (idempotent).

## Quota

Default project quota = **10,000 units/day**. Each upload ≈ **1,600 units** → about **6 uploads/day**. Spread larger batches across days, or request a quota increase at https://console.cloud.google.com → IAM → Quotas.

## Known caveats

- **"Altered content / AI-generated" toggle** isn't exposed via the API for unverified apps. After each upload, open in YT Studio → Details → Show more → "Altered content" → "Yes, altered or synthetic". Until YouTube exposes this in the API, this is the only manual step.
- **First-100-subs throttle:** YouTube limits unverified accounts to 15 uploads/day until phone-verified. Verify at studio.youtube.com → Settings → Channel → Feature eligibility.
