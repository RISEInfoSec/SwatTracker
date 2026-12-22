#!/usr/bin/env python3
"""Apply hand-checked corrections from corrections.json to data.json.

Each entry finds ONE incident by its date_text + target and changes only the fields listed:
  {"match": {"date_text": "04-27-2013", "target": "Wolf Blitzer"},
   "set": {"place": "Bethesda, Maryland", "lat": 38.98, ...},
   "replace_links": ["https://..."],   (optional: swap the news links for these)
   "add_links": ["https://..."]}       (optional: add links that aren't there yet)
Safe to run again: a correction that is already applied changes nothing. Use --dry-run to preview.
"""
import argparse, json, pathlib
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA, CORR = ROOT / "data.json", ROOT / "corrections.json"
ALLOWED = {"date", "date_text", "date_approx", "target", "role", "description", "tags", "place", "state", "region",
           "country", "lat", "lon", "geo_precision", "wave", "perp_status", "perp_note"}


def link(u):
    h = urlparse(u).netloc.lower()
    return {"url": u, "source": h[4:] if h.startswith("www.") else h}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    dry = ap.parse_args().dry_run
    data = json.loads(DATA.read_text(encoding="utf-8"))
    corr = json.loads(CORR.read_text(encoding="utf-8"))
    changed = problems = 0
    for c in corr:
        m = c["match"]
        hits = [o for o in data["incidents"] if o["date_text"] == m["date_text"] and o["target"] == m["target"]]
        tag = f"{m['date_text']} {m['target']}"
        if len(hits) != 1:
            # already corrected? look for the new date/target instead
            new = c.get("set", {})
            done = [o for o in data["incidents"] if o["date_text"] == new.get("date_text", m["date_text"]) and o["target"] == new.get("target", m["target"])]
            if len(done) == 1 and done != hits:
                print(f"  already applied: {tag}")
            else:
                print(f"  SKIPPED {tag}: found {len(hits)} matching incidents")
                problems += 1
            continue
        o = hits[0]
        before = json.dumps(o, sort_keys=True)
        for k, v in c.get("set", {}).items():
            if k not in ALLOWED:
                print(f"  SKIPPED field '{k}' for {tag}: not allowed")
                problems += 1
                continue
            o[k] = v
        if "replace_links" in c:
            o["links"] = [link(u) for u in c["replace_links"]]
        have = {l["url"] for l in o["links"]}
        for u in c.get("add_links", []):
            if u not in have and len(o["links"]) < 6:
                o["links"].append(link(u))
        if json.dumps(o, sort_keys=True) != before:
            print(f"  corrected: {tag}")
            changed += 1
        else:
            print(f"  already applied: {tag}")
        if len(o.get("description", "")) > 230:
            print(f"  WARNING: description for {tag} is over 230 characters")
    print(f"{changed} incident(s) {'would be ' if dry else ''}corrected, {problems} problem(s).")
    if dry:
        print("Dry run: nothing written.")
    elif changed:
        DATA.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("data.json updated.")


if __name__ == "__main__":
    main()
