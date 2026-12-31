#!/usr/bin/env python3
"""
Copy the review queue (_tracker/pending_review.json) into a private tab of the Google Sheet,
so it no longer has to be published in the public repository.

  * Creates the tab "Pending review" if it is missing.
  * Appends only articles whose link is not already in the tab. Never edits or deletes rows,
    so you can add your own notes next to them.
  * Values are written as plain text (RAW), so nothing in an article title can run as a formula.

Environment: GOOGLE_SERVICE_ACCOUNT_JSON, SHEET_ID, PENDING_TAB (default "Pending review"), DRY_RUN=1
Exit code 0 only if the queue is safely in the Sheet (or empty); the workflow uses that to decide
whether the public copy may be removed.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATH = ROOT / "_tracker" / "pending_review.json"
HEADER = ["Seen", "Why held", "Confidence", "Incident date", "Target", "Category", "City", "State",
          "Country", "Description", "Article title", "Article link", "Model's reasoning"]


def rows_from(pending):
    out = []
    for p in pending:
        m = p.get("model_output") or {}
        out.append([str(x) if x is not None else "" for x in (
            p.get("seen"), p.get("why"), m.get("confidence"), m.get("date"), m.get("target"),
            m.get("category"), m.get("city"), m.get("state"), m.get("country"),
            m.get("description"), p.get("title"), p.get("url"), m.get("reason"))])
    return out


def new_rows(rows, existing_urls):
    seen, out = set(existing_urls), []
    for r in rows:
        u = r[11]
        if u and u not in seen:
            seen.add(u)
            out.append(r)
    return out


def main():
    dry = os.environ.get("DRY_RUN", "0") == "1"
    key = os.environ.get("SHEET_ID", "").strip()
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    tab = os.environ.get("PENDING_TAB", "Pending review").strip() or "Pending review"
    if not PATH.exists():
        print("No review queue file; nothing to copy.")
        return 0
    rows = rows_from(json.loads(PATH.read_text(encoding="utf-8")))
    if not key or not raw:
        print("Review queue NOT copied: SHEET_ID or GOOGLE_SERVICE_ACCOUNT_JSON is not set.")
        return 1
    import gspread
    sh = gspread.service_account_from_dict(json.loads(raw)).open_by_key(key)
    try:
        ws = sh.worksheet(tab)
    except gspread.WorksheetNotFound:
        if dry:
            print(f"Would create tab '{tab}' and add {len(rows)} row(s).")
            return 0
        ws = sh.add_worksheet(title=tab, rows=max(500, len(rows) + 50), cols=len(HEADER))
        ws.append_row(HEADER, value_input_option="RAW")
    existing = {r[11] for r in ws.get_all_values()[1:] if len(r) > 11}
    add = new_rows(rows, existing)
    print(f"{len(rows)} in the queue, {len(add)} not in the '{tab}' tab yet.")
    if add and not dry:
        ws.append_rows(add, value_input_option="RAW")
        print(f"Added {len(add)} row(s).")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # never crash the run; the exit code tells the workflow it did not work
        print(f"Review queue NOT copied: {type(e).__name__}: {e}")
        sys.exit(1)
