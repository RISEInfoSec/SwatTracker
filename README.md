# Swatting Incident Tracker: auto-update setup

Every day a GitHub Action reads the Google Alerts emails in a dedicated Gmail inbox, asks Claude which
articles report a real swatting incident, and commits new incidents straight to `data.json`.
GitHub Pages then republishes the site.

## One-time setup

1. **Point the alerts at the new Gmail account.** In Google Alerts, edit each alert and set
   *Deliver to* to the new address (frequency: "once a day" is fine).
2. **Create a Gmail app password** for that account: turn on 2-Step Verification, then
   Google Account > Security > App passwords. Copy the 16-character password.
3. **Add three repository secrets** (Settings > Secrets and variables > Actions):
   - `GMAIL_ADDRESS`: the new Gmail address
   - `GMAIL_APP_PASSWORD`: the app password from step 2
   - `ANTHROPIC_API_KEY`: from console.anthropic.com
4. **Allow the Action to push:** Settings > Actions > General > Workflow permissions >
   *Read and write permissions*.
5. **Test it:** Actions tab > "Update swatting tracker" > Run workflow, with *dry run* ticked.
   Read the log, then run it again with dry run off.

After that it runs daily at 11:17 UTC, adds new incidents to `data.json`, and then adds the same incidents to the Google Sheet (see below). A failed run (bad password, API outage) shows up in the
Actions tab and GitHub emails you.

## What it will and won't publish

- Publishes only incidents Claude rates **high** confidence that pass code checks
  (known category, valid US state or Canadian province, plausible date, not an older incident).
- **Private homes** are always saved as "Private residence", with no description and city-level places only.
- **Suspect notes** use fixed wording ("name withheld"), so names never reach the site.
- A second article about an incident already logged is added as an extra link. An article reporting an
  arrest upgrades the existing incident's status.
- Everything uncertain goes to `_tracker/pending_review.json` instead of the site. Check it now and then.
- Waves and prosecuted cases are never created automatically; add those by hand in `data.json`.

## Tuning (environment variables in the workflow)

`MIN_CONFIDENCE` (`high` or `medium`), `MAX_ADDED` (default 40 per run), `MODEL`,
`LOOKBACK_DAYS`, `ALERT_SENDER` (change if alerts are forwarded from another address).

## Good to know

- The mailbox is opened **read-only**; nothing is marked, moved or deleted.
- `_tracker/` holds state and the review queue. It starts with an underscore so Jekyll-built GitHub
  Pages skips it. Do **not** add a `.nojekyll` file, or those files become public.
- The Action commits `_tracker/state.json` every day, which also stops GitHub from pausing the
  schedule after 60 quiet days.
- Undo a bad update: revert the commit (`git revert <sha>`) and Pages republishes the old data.
- If the site doesn't refresh after a bot commit, set Pages to deploy from the branch (not from
  "GitHub Actions"), or give the workflow a personal access token instead of `github.token`.

## Google Sheet sync

After each update, `scripts/sync_sheet.py` adds any incident that is not in the Google Sheet yet as a new row,
inserted in date order. It never edits or deletes an existing row, so hand-written notes, quotes and archive
marks are safe. The sheet itself is the record of what has been synced: the first run adds every incident that is
missing, and later runs add only the day's new ones. Rows are matched by news link, then by date and name.

One-time setup:

1. In Google Cloud Console, create a project, enable the **Google Sheets API**, create a **service account** and
   download its **JSON key**. This is free.
2. **Share the sheet** with the service account's email address (Editor).
3. Add two repository secrets: `GOOGLE_SERVICE_ACCOUNT_JSON` (the whole key file) and `SHEET_ID`
   (the id between `/d/` and `/edit` in the sheet's URL).
4. The tab name is set in the workflow (`SHEET_TAB: Sheet1`). Change it there if the tab is renamed.

Run the workflow with *dry run* ticked first. The log says how many rows it would add and where, and changes nothing.
The script stops without writing if row 2 of the tab does not start with "Date of Incident".

Columns it fills: date, victim name (people only), short description, incident description, location, state,
country (non-US only), party, school, links, type, perpetrator note. Quotes and the "not archived" column are left
blank for you. Rows are written as plain text.

## Filters and tags

The map section has two extra filters: **how the threat was made** (phone, email, online message) and **what was
claimed** (shooting, bomb, hostage, suicide). New incidents are tagged by Claude when the article states it.

To tag older incidents, run **Actions > Backfill incident tags**. With "Also read articles with Claude" off it
uses keyword rules only (free, conservative, never changes an incident that already has tags). With it on, Claude
reads the article for incidents still untagged; this uses API credits, so start with a small batch.

## Look and feel

The page uses the RISE Information Security Foundation branding: the logo in the top bar and footer
(`assets/rise-logo.png`), the RISE navy (`#0b3046`, the `--nav` colour at the top of `index.html`), uppercase
navigation and serif headings. The page is always dark, whatever the visitor's system setting. To change the colours,
edit the variables in the `:root{...}` line near the top of `index.html`.

## Searching by date

The map section has **From** and **To** date fields. Fill in one or both to see only incidents in that period, and
click **Clear dates** to reset. They combine with every other filter. Incidents with only a month known, or a stated
date range, are included when they overlap the dates you pick. The search box also understands dates, for example
`december 2023`, `dec 25, 2023`, `12/25/2023` or `2024-03-15`.

## Arrests tab

The arrests table and the prosecutions now live on their own tab (`#caught`). That tab always shows everything
and ignores the filters on the main page.

## Fuller descriptions

Many older descriptions are short or blank. **Actions > Backfill incident descriptions** reads each incident's news
article and writes a short factual summary (one or two sentences, about 220 characters) into `description`. Your original text is kept in
`description_original`. It uses API credits, so start with a small batch (the default is 25 articles) and check the
cost in the Console, then raise the number.

- It only touches non-private incidents with a link and a description shorter than 120 characters (change this in the
  run form, or tick "redo every non-private incident").
- Private-residence incidents are never changed.
- The summary never names private people, minors or suspects, and gives no street addresses. If the article is not
  clearly about that incident, the description is left as it was.
- Progress is saved in `_tracker/description_backfill.json`, so repeated runs continue where the last one stopped.
- New incidents found by the daily updater get the same kind of short, informative description automatically.
- Descriptions stay short on purpose, so the site cards do not get crowded.
- The Google Sheet sync only adds new rows. Rows already in the sheet keep your own text; rows it adds later use the
  site's description.

## Historical backfill (2002 to Dec 2023)

`historical_incidents.json` (and a spreadsheet-friendly `historical_incidents.csv`) hold 83 documented swatting incidents from 2002 to Dec 24, 2023, in the same format as `data.json`.
It is a curated sample, not a full count. Each entry has at least one news, court or government link.

To add them to the live site:
1. Upload `historical_incidents.json`, `scripts/merge_historical.py`, `.github/workflows/merge-historical.yml` and the new `index.html` (plus the patched scripts) to the repo. Do **not** upload `data.json`.
2. Actions tab, **Merge historical incidents**, Run workflow, leave **Dry run** ticked, read the log.
3. Run it again with Dry run unticked. It commits `data.json`. Running it again is harmless.

How it behaves:
- Entries are flagged `"historical": true`. The site shows the tracked period (Dec 2023 on) by default, so existing counts and charts do not change. A "Time period" menu switches to Historical or Everything.
- The Arrests tab lists the historical arrests too, but its percentage stays on the tracked period.
- The Google Sheet sync skips historical entries unless the workflow sets `SYNC_HISTORICAL=1`.
- The tag and description backfills skip historical entries (they were written by hand from the sources).
- Dates known only to the year or month use the first of that period internally and display as `??-??-2013` or `04-??-2013`.

## Non-US additions (2024 to 2026)

`nonus_incidents.json` (and `nonus_incidents.csv`) hold 18 incidents outside the US found in a Dec 21, 2026 sweep (UK, Ireland, Netherlands, Hungary, Poland, South Korea, Italy, Spain, Germany, Denmark, plus three Ontario incidents). They belong to the tracked period, so they are not flagged historical:

    python scripts/merge_historical.py --file nonus_incidents.json --tracked --dry-run
    python scripts/merge_historical.py --file nonus_incidents.json --tracked

Four rows are the Nov 2026 European school bomb-threat email wave (wave name "European school bomb-threat email wave (Nov 2026)"). They are mass hoax emails rather than armed-response swattings, so drop them if you want a stricter definition.
The Google Sheet sync will add these rows to the sheet on its next run, like any other new incident.

## World map view

The map has a "North America / World" switch. World view plots every incident that has coordinates. Outside the US and Canada the dots sit at the middle of the country. Country outlines load from the world-atlas file on cdn.jsdelivr.net; if that fails the map still shows the dots on a plain grid.

## Filling in missing locations

Incidents shown as "no location recorded" can be fixed by hand. In Actions, run "Location fixes" with "refresh the list" to put them in location_fixes.csv. Edit that file on GitHub (fill in city, state_or_province and/or country), then run "Location fixes" with "apply my fixes" (dry run first). Do not overwrite location_fixes.csv when uploading a zip, or your entries will be lost.

## Research notes: additions and corrections

additional_incidents.json holds extra incidents found from your notes (Texas party-line, Coquitlam teen, Atomwaffen-linked swatting, Stream Queens and others). corrections.json fixes dates, places and links on existing rows. Both go in through Actions, "Merge historical incidents", choosing "my research notes" (dry run first).
