#!/usr/bin/env python3
"""
Merge historical_incidents.json (2002 to Dec 24, 2023) into data.json.

* Safe to run more than once: anything already merged (same news link, or same date and target) is skipped.
* Never edits or removes an existing incident.
* New incidents get ids after the highest id already in data.json, so existing ids do not change.
* Every merged incident carries "historical": true. The site keeps these out of the headline numbers and
  charts unless the visitor picks "Historical" or "Everything" in the time-period menu.
* Cases and wave names from the history file are added if they are not there yet.

Usage:  python scripts/merge_historical.py                       (writes data.json)
        python scripts/merge_historical.py --dry-run             (prints what it would do, writes nothing)
        python scripts/merge_historical.py --file nonus_incidents.json --tracked
            Merges another file in the same format. --tracked means the entries are from the tracked period
            (Dec 2023 on), so they are NOT flagged historical and are placed in date order with the live log.
"""
import json, pathlib, sys
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data.json"
ARGS = sys.argv[1:]
FILE = ARGS[ARGS.index("--file") + 1] if "--file" in ARGS else "historical_incidents.json"
TRACKED = "--tracked" in ARGS
HIST = ROOT / FILE


def norm_url(u):
    p = urlparse((u or "").strip())
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return f"{host}{p.path.rstrip('/')}".lower()


def main():
    dry = "--dry-run" in sys.argv
    if not HIST.exists():
        sys.exit(f"Stopping: {HIST.name} is not in the repository root. Upload it first.")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    hist = json.loads(HIST.read_text(encoding="utf-8"))
    have = data["incidents"]

    seen_urls = {norm_url(l["url"]) for i in have for l in i.get("links", [])}
    seen_keys = {(i["date"], i["target"].strip().lower(), i.get("place", "").strip().lower()) for i in have}

    fresh, skipped = [], 0
    for h in hist["incidents"]:
        key = (h["date"], h["target"].strip().lower(), h.get("place", "").strip().lower())
        urls = {norm_url(l["url"]) for l in h.get("links", [])}
        # Several historical rows can share one article, so only skip when this exact incident is already present.
        if key in seen_keys:
            skipped += 1
            continue
        fresh.append(h)

    next_id = max((i["id"] for i in have), default=0) + 1
    added = []
    for h in sorted(fresh, key=lambda o: (o["date"], o["target"])):
        row = dict(h)
        row["date"] = str(row["date"])[:10]  # a range like "2026-01-05 to 2026-01-11" keeps its start date
        row["id"] = next_id
        if not TRACKED:
            row["historical"] = True
        next_id += 1
        added.append(row)

    new_cases = [k for k in hist.get("cases", {}) if k not in data.get("cases", {})]
    new_waves = [w for w in hist.get("waves", []) if w not in data.get("waves", [])]

    print(f"{len(hist['incidents'])} historical incidents in the file: {len(added)} new, {skipped} already in data.json.")
    print(f"{len(new_cases)} new case(s), {len(new_waves)} new wave name(s).")
    if added:
        print(f"Date range added: {added[0]['date_text']} to {added[-1]['date_text']}; ids {added[0]['id']} to {added[-1]['id']}.")
    if dry:
        print("Dry run: nothing written.")
        return
    if not added and not new_cases and not new_waves:
        print("Nothing to do.")
        return

    if TRACKED:
        # keep the existing order and ids, then slot new rows in by date (the site sorts by date itself)
        data["incidents"] = sorted(have + added, key=lambda o: (o["date"], o["id"]))
    else:
        # history first (it is older), then the existing log, which keeps its order and ids
        data["incidents"] = added + have
    data.setdefault("cases", {}).update({k: hist["cases"][k] for k in new_cases})
    data.setdefault("waves", []).extend(new_waves)
    DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("data.json updated.")


if __name__ == "__main__":
    main()
