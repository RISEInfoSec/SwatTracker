#!/usr/bin/env python3
"""
Sync incidents from data.json into the Google Sheet tracker.

What it does
  * Reads the sheet, works out which data.json incidents are not in it yet (by news link, with a
    date + name check as a backstop), and inserts each missing incident as a new row in DATE ORDER.
  * Never edits or deletes an existing row, so hand-written notes, quotes and archive marks are safe.
  * The sheet itself is the record of what has been synced, so the first run backfills everything
    that is missing and later runs only add the day's new incidents.

Environment
  GOOGLE_SERVICE_ACCOUNT_JSON  full contents of the service account key file
  SHEET_ID                     the long id in the sheet's URL (between /d/ and /edit)
  SHEET_TAB                    tab name (default "Sheet1")
  DRY_RUN=1                    print what would be added, change nothing
  MAX_INSERT                   safety cap per run (default 500)
"""
import bisect
import json
import os
import pathlib
import re
import sys
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data.json"

HEADER_ROW = 1          # 0-based index of the header row (row 2 in the sheet; row 1 is a title)
FIRST_DATA_ROW = 2      # 0-based index of the first data row (row 3 in the sheet)
EXPECTED_FIRST_HEADER = "Date of Incident"
NCOLS = 14
# column indexes
C_DATE, C_NAME, C_SHORT, C_DESC, C_LOC, C_STATE, C_COUNTRY, C_PARTY, C_SCHOOL, C_LINKS, C_TYPE, \
    C_QUOTES, C_PERP, C_NOARCH = range(14)

PEOPLE_SUBCATS = {"Official or political figure", "Political commentator / media"}
PEOPLE_CATS = {"Streamer / online creator", "Celebrity / public figure"}


def log(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- helpers
def norm_url(u):
    u = (u or "").strip().rstrip(".,;)")
    p = urlparse(u)
    if not p.netloc:
        return ""
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host + (p.path.rstrip("/") or "/") + (("?" + p.query) if p.query and "utm_" not in p.query else "")


URL_RE = re.compile(r"https?://[^\s,;<>\"')]+")


def urls_in(text):
    return [norm_url(u) for u in URL_RE.findall(text or "") if norm_url(u)]


def parse_sort_date(text):
    """First MM-DD-YYYY in a sheet date cell -> (y, m, d); '??' day or month counts as 1."""
    m = re.match(r"\s*(\d{1,2}|\?\?)-(\d{1,2}|\?\?)-(\d{4})", text or "")
    if not m:
        return None
    mo = int(m[1]) if m[1] != "??" else 1
    d = int(m[2]) if m[2] != "??" else 1
    return (int(m[3]), mo, d)


def iso_key(iso):
    y, m, d = (int(x) for x in str(iso)[:10].split("-"))  # tolerate "2026-01-05 to 2026-01-11"
    return (y, m, d)


def sorted_spine(keys):
    """Indexes (into keys) of a longest non-decreasing run, ignoring None entries.
    Rows outside the spine are stray out-of-order rows; they are ignored when choosing where to insert."""
    idx = [i for i, k in enumerate(keys) if k is not None]
    tails, tail_idx, prev = [], [], {}
    for i in idx:
        k = keys[i]
        pos = bisect.bisect_right(tails, k)
        if pos == len(tails):
            tails.append(k)
            tail_idx.append(i)
        else:
            tails[pos] = k
            tail_idx[pos] = i
        prev[i] = tail_idx[pos - 1] if pos else None
    out, cur = [], tail_idx[-1] if tail_idx else None
    while cur is not None:
        out.append(cur)
        cur = prev[cur]
    return out[::-1]


def row_for(inc):
    """Build one 14-cell sheet row from a data.json incident, following the sheet's conventions."""
    cat, sub = inc["category"], inc["subcategory"]
    is_person = cat in PEOPLE_CATS or sub in PEOPLE_SUBCATS
    private = cat == "Private individual"
    if is_person:
        name, short = inc["target"], inc["role"] if inc["role"] != inc["target"] else ""
    elif private:
        name, short = "", "Individual"
    else:
        name, short = "", inc["target"]

    types = []
    if cat == "Political / government":
        types.append("Political")
    elif private:
        types.append("Individual")
    elif cat == "Streamer / online creator":
        types.append("Streamer")
    elif cat == "Religious":
        types.append("Religious")
    types += [t for t in inc.get("tags", []) if t not in types]

    perp = ""
    if inc.get("perp_status") and inc["perp_status"] != "No arrest found":
        perp = inc.get("perp_note", "")
        extra = [l["url"] for l in inc.get("perp_links", []) if l["url"] not in perp]
        if extra:
            perp = (perp + "\n" if perp else "") + "\n".join(extra)

    country = "" if inc["country"] == "United States" else inc["country"].upper()
    row = [""] * NCOLS
    row[C_DATE] = inc["date_text"]
    row[C_NAME] = name
    row[C_SHORT] = short
    row[C_DESC] = inc.get("description", "")
    row[C_LOC] = inc.get("place", "")
    row[C_STATE] = inc.get("state", "")
    row[C_COUNTRY] = country
    row[C_PARTY] = inc.get("party", "")
    row[C_SCHOOL] = "y" if cat == "School" else ""
    row[C_LINKS] = "\n".join(l["url"] for l in inc.get("links", []))
    row[C_TYPE] = ", ".join(types)
    row[C_PERP] = perp
    return row


def find_missing(incidents, sheet_rows):
    """Incidents not yet in the sheet. sheet_rows = data rows only (header/title rows excluded)."""
    have = set()
    by_date = {}
    for r in sheet_rows:
        r = r + [""] * (NCOLS - len(r))
        have.update(urls_in(r[C_LINKS]))
        have.update(urls_in(r[C_PERP]))
        have.update(urls_in(r[C_NOARCH]))
        by_date.setdefault(r[C_DATE].strip(), []).append((r[C_NAME] + " " + r[C_SHORT]).lower())
    missing = []
    for inc in incidents:
        if any(norm_url(l["url"]) in have for l in inc.get("links", []) + inc.get("perp_links", [])):
            continue
        # backstop for incidents with no usable link: same date text and same name
        t = inc["target"].lower().strip()
        if t and any(t in s or (s.strip() and s.strip() in t) for s in by_date.get(inc["date_text"], [])):
            continue
        missing.append(inc)
    return missing


def plan_inserts(incidents, sheet_rows):
    """Return [(insert_before_index_in_sheet_rows, [rows...]), ...] sorted by position, rows by date.
    Index is into sheet_rows (0 = first data row)."""
    keys = [parse_sort_date(r[0]) if r else None for r in sheet_rows]
    spine = sorted_spine(keys)
    spine_keys = [keys[i] for i in spine]
    groups = {}
    for inc in sorted(incidents, key=lambda i: (iso_key(i["date"]), i["id"])):
        pos = bisect.bisect_right(spine_keys, iso_key(inc["date"]))
        at = spine[pos - 1] + 1 if pos else 0
        groups.setdefault(at, []).append(row_for(inc))
    return sorted(groups.items())


def build_requests(sheet_id, plan, base_row, n_data_rows, row_count):
    """Sheets API requests, applied bottom-up so earlier positions are not shifted by later inserts.
    Rows that belong after the last data row are written into blank rows (growing the grid if needed)
    instead of inserted, which avoids inserting at the very end of the sheet."""
    def cells(rows, start):
        return {"updateCells": {
            "start": {"sheetId": sheet_id, "rowIndex": start, "columnIndex": 0},
            "rows": [{"values": [{"userEnteredValue": {"stringValue": c}} for c in r]} for r in rows],
            "fields": "userEnteredValue"}}
    reqs = []
    for at, rows in sorted(plan, reverse=True):
        start = base_row + at
        if at >= n_data_rows:
            need = start + len(rows)
            if need > row_count:
                reqs.append({"appendDimension": {"sheetId": sheet_id, "dimension": "ROWS", "length": need - row_count}})
            reqs.append(cells(rows, start))
        else:
            reqs.append({"insertDimension": {
                "range": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": start, "endIndex": start + len(rows)},
                "inheritFromBefore": start > base_row}})
            reqs.append(cells(rows, start))
    return reqs


# ---------------------------------------------------------------- main
def main():
    dry = os.environ.get("DRY_RUN", "0") == "1"
    sheet_key = os.environ.get("SHEET_ID", "").strip()
    tab = os.environ.get("SHEET_TAB", "Sheet1").strip() or "Sheet1"
    cap = int(os.environ.get("MAX_INSERT", "500") or 500)
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not sheet_key or not raw:
        log("Sheet sync skipped: SHEET_ID or GOOGLE_SERVICE_ACCOUNT_JSON is not set.")
        return

    incidents = json.loads(DATA_PATH.read_text(encoding="utf-8"))["incidents"]
    if os.environ.get("SYNC_HISTORICAL", "0") != "1":
        incidents = [i for i in incidents if not i.get("historical")]  # historical backfill stays out of the sheet unless asked

    import gspread  # imported late so the pure helpers above can be tested without it
    gc = gspread.service_account_from_dict(json.loads(raw))
    sh = gc.open_by_key(sheet_key)
    ws = sh.worksheet(tab)
    values = ws.get_all_values()
    if len(values) <= HEADER_ROW or (values[HEADER_ROW][0] if values[HEADER_ROW] else "").strip() != EXPECTED_FIRST_HEADER:
        sys.exit(f"Stopping: row 2 of tab '{tab}' does not start with '{EXPECTED_FIRST_HEADER}'. "
                 "Wrong tab, or the sheet layout changed. Nothing was written.")
    data_rows = [r for r in values[FIRST_DATA_ROW:]]
    while data_rows and not any(c.strip() for c in data_rows[-1]):
        data_rows.pop()  # ignore blank rows at the very end

    missing = find_missing(incidents, data_rows)
    log(f"{len(data_rows)} rows in the sheet, {len(incidents)} incidents on the site, {len(missing)} not in the sheet yet.")
    if not missing:
        return
    if len(missing) > cap:
        log(f"Adding the oldest {cap} this run (MAX_INSERT); the rest follow on the next run.")
        missing = sorted(missing, key=lambda i: (iso_key(i["date"]), i["id"]))[:cap]

    plan = plan_inserts(missing, data_rows)
    for at, rows in plan[:8]:
        after = data_rows[at - 1][0] if at else "(top)"
        log(f"  {len(rows)} row(s) after sheet row dated {after}: " + "; ".join(f"{r[C_DATE]} {r[C_NAME] or r[C_SHORT]}" for r in rows[:3]))
    if len(plan) > 8:
        log(f"  ... and {len(plan) - 8} more positions")

    if dry:
        log("Dry run: the sheet was not changed.")
        return
    reqs = build_requests(ws.id, plan, FIRST_DATA_ROW, len(data_rows), ws.row_count)
    for i in range(0, len(reqs), 200):  # stay well inside request-size limits
        sh.batch_update({"requests": reqs[i:i + 200]})
    log(f"Inserted {len(missing)} row(s) into '{tab}'.")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(f"### Google Sheet sync\nInserted {len(missing)} row(s) into `{tab}`.\n")


if __name__ == "__main__":
    main()
