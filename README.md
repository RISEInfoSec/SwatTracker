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

After that it runs daily at 11:17 UTC. A failed run (bad password, API outage) shows up in the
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
