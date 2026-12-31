#!/usr/bin/env python3
"""Remove street names / block addresses from the free text of "Private individual" incidents.

Keeps the town or city (in `place`) and everything else, including ages.
Rows are matched by id, so it is safe to re-run: once scrubbed, nothing is left to change.

  python scripts/scrub_private_streets.py --dry-run     # show what would change
  python scripts/scrub_private_streets.py               # write data.json
"""
import json, re, sys

SUFFIX = r"(?:Street|Avenue|Road|Drive|Lane|Court|Boulevard|Circle|Way|Place|Terrace|Trail|Parkway)"
NAME = r"(?:(?:North|South|East|West|[NSEW]\.?)\s+)?(?:[A-Z][A-Za-z']+\s+){1,3}" + SUFFIX + r"(?:\s+(?:[NSEW]{1,2})\b)?"
BLOCK = r"(?:the\s+)?\d{2,5}\s+block\s+of\s+" + NAME
ONE = rf"(?:{BLOCK}|(?:the\s+)?{NAME})"
# "<prep> [the area of] <street> [and <street>] [off of <street>] [/ <street>]"
PHRASE = re.compile(
    rf"\s+(?i:on|in|at|near|off|to)\s+(?:the\s+area\s+of\s+)?{ONE}(?:\s*(?:and|/|off of)\s*{ONE})?")

# Phrasings the generic rule can't handle cleanly: exact replacements, keyed by incident id.
MANUAL = {
    207: [("received a call in the Toliver Lake Road area of a possible", "received a call about a possible")],
    399: [("in the 5900 block of Greenwood Drive at", "at"), ("a falsely reported", "A falsely reported")],
    393: [("a person on South Second Street in", "a person in")],
    435: [("in the area of Wedgewood Drive in Cedar Falls", "in the Cedar Falls area"),
          ("at an address on Sarah Drive in Waterloo", "at an address in Waterloo")],
    607: [("A woman at a home on Hinckley’s Main Street had", "A woman at a home in Hinckley had")],
    696: [("Police were called to Cherry Street on", "Police were called to a home on")],
    711: [("responded to Cherry Hill Road on", "responded to a home on")],
    740: [("responded to Winterberry Lane after", "responded to a home after")],
    798: [("a Nice Court address", "a home in the area")],
    565: [("an address for the woman on Clough Street", "an address for the woman")],
    763: [("a home on Brook Drive off of Gull Road Tuesday", "a home Tuesday")],
    788: [("a home near Grainger Parkway and Katrina Lane", "a home")],
    611: [("at Turf Lane/Colwell Lane in", "in")],
}
FIELDS = ("description", "perp_note")


DETECT = re.compile(r"\b(?:[A-Z][a-z]+\.?\s+){1,3}(?:Street|Avenue|Road|Drive|Lane|Court|Boulevard|Circle|Way|Place|Terrace|Trail)\b"
                    r"|\b\d{2,5}\s+block of\b")


def scrub_text(i, text):
    if not DETECT.search(text):
        return text          # nothing to remove: leave the text byte-for-byte unchanged
    for old, new in MANUAL.get(i, []):
        text = text.replace(old, new)
    text = PHRASE.sub("", text)
    return re.sub(r"\s{2,}", " ", text).replace(" ,", ",").replace(" .", ".")


def main():
    dry = "--dry-run" in sys.argv
    path = "data.json"
    d = json.load(open(path, encoding="utf-8"))
    n = 0
    for o in d["incidents"]:
        if o.get("category") != "Private individual":
            continue
        for f in FIELDS:
            t = o.get(f) or ""
            new = scrub_text(o["id"], t)
            if new != t:
                n += 1
                print(f"id {o['id']} ({o.get('place')}) {f}:\n   - {t}\n   + {new}")
                o[f] = new
                if DETECT.search(new):
                    print("   !! still contains a street-like phrase: review by hand")
    print(f"\n{n} field(s) {'would change' if dry else 'changed'}.")
    if n and not dry:
        open(path, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
