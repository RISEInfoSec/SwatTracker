#!/usr/bin/env python3
"""Tell Bing and other IndexNow search engines that the site changed. Best effort: never fails the run.
The key is the name of the 32-character .txt file in the repo root (it must be public; that is how IndexNow works)."""
import pathlib, re, sys
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
SITE = "https://swattracker.riseinfosec.org"
try:
    keys = [p for p in ROOT.glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", p.stem)]
    if not keys:
        print("No IndexNow key file found; skipped."); sys.exit(0)
    key = keys[0].stem
    r = requests.get("https://api.indexnow.org/indexnow",
                     params={"url": SITE + "/", "key": key, "keyLocation": f"{SITE}/{key}.txt"}, timeout=20)
    print("IndexNow response:", r.status_code)
except Exception as e:
    print("IndexNow ping skipped:", type(e).__name__)
sys.exit(0)
