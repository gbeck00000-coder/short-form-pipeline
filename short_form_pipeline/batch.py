"""Generate videos for every script in scripts/*.txt.

Usage:
    python -m short_form_pipeline.batch --voice adam
    python -m short_form_pipeline.batch --voice adam --only aita_pizza_birthday
"""
import argparse
from datetime import datetime
from pathlib import Path
import subprocess
import sys

ROOT = Path.cwd()
SCRIPTS = ROOT / "scripts"
OUTPUT = ROOT / "output"
OUTPUT.mkdir(exist_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="adam", help="Voice name from voices.json (default: adam)")
    ap.add_argument("--only", help="Only render this script stem (without .txt)")
    args = ap.parse_args()

    scripts = sorted(SCRIPTS.glob("*.txt"))
    if args.only:
        scripts = [s for s in scripts if s.stem == args.only]
    if not scripts:
        sys.exit(f"No scripts found in {SCRIPTS}")

    print(f"[+] Rendering {len(scripts)} script(s) w/ voice '{args.voice}'")
    for script_path in scripts:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = OUTPUT / f"video_{script_path.stem}_{args.voice}_{stamp}.mp4"
        print(f"\n=== {script_path.name} ===")
        rc = subprocess.run([
            sys.executable, "-m", "short_form_pipeline.generate",
            "--voice", args.voice,
            "--script-file", str(script_path),
            "--out", str(out),
        ], cwd=ROOT)
        if rc.returncode != 0:
            print(f"!! failed on {script_path.name}, continuing")
            continue

    print(f"\n[+] Done. Output in {OUTPUT}")


if __name__ == "__main__":
    main()
