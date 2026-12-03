# U-M Campus Incident Log

A daily-updated dashboard of the University of Michigan DPSS Daily Crime and Fire Log, from January 1, 2025 onward. Each morning a GitHub Action pulls the newest days from the DPSS public feed, rebuilds the data, saves it to this repository and publishes the page on GitHub Pages.

The page opens on the last 30 days and compares every figure with the same dates a year earlier. Other views: last 90 days, year to date, and each full calendar year. Everything can be filtered by campus area and offense group.

## Setup (one time)

1. **Create a new public repository** on GitHub. Leave it empty (no README, no .gitignore).
2. **Upload the files.** On the new repository's page, click *uploading an existing file*. Open this folder on your computer, select everything inside it (Ctrl+A), drag it onto the upload area, and click *Commit changes*.
3. **Turn on Pages.** Go to *Settings → Pages*. Under *Build and deployment → Source*, choose **GitHub Actions**.
4. **Add the workflow.** In the repository, click *Add file → Create new file*. For the name, type `.github/workflows/update.yml` (the slashes create the folders). Paste in the contents of `update.yml` (in the `workflow_for_github` folder next to this one), then click *Commit changes*. This starts the first run. If `.github/workflows/update.yml` already came through with the upload, skip this step and instead go to the *Actions* tab, open *Update data and publish*, and click *Run workflow*.
5. **Wait for the first run.** Watch it on the *Actions* tab. It fills in every day since the last day in `data/dpss_log.csv`, about one request per second, so it takes several minutes. Later runs take a minute or two.
6. **Open the page** at `https://<your-username>.github.io/<repository-name>/`. The address is also shown under *Settings → Pages* and on each finished run.

Optional: add your email so DPSS can reach you about the automated requests. Go to *Settings → Secrets and variables → Actions → Variables → New repository variable*, name it `CONTACT_EMAIL`, and enter your address. It is sent in the request's User-Agent header.

After that, nothing needs to be done. The workflow runs every day at about 6:20 AM Eastern (GitHub sometimes starts scheduled runs late) and also whenever you push a change.

## How it works

```
DPSS JSON feed ──► scripts/pull.py ──► data/dpss_log.csv ──► scripts/build.py ──► site/data/*.json ──► GitHub Pages
```

- **`scripts/pull.py`** fetches each day not fetched before, plus the last 14 days again, because DPSS revises dispositions and narratives after an entry is first posted. Progress is kept in `data/pull_status.json`. If a request fails, that day is retried on the next run, and the page's "data through" date waits for it. A day that fails on 3 separate runs is skipped.
- **`scripts/build.py`** runs the processing steps:
  - `clean.py`: decodes text, parses dates, removes entries DPSS marked as duplicates.
  - `classify.py`: offense group and plain-language label, setting (building or grounds, parking or parked vehicle, roadway, open space) and outcome.
  - `geo.py`: places entries that have no coordinates (from other entries at the same address, or on the road network by intersection or address range), assigns campus areas, and snaps roadway incidents to roads.
  - `export.py`: writes `site/data/incidents.json`, `site/data/roads.json` and the downloadable `site/data/dpss_incidents.csv`.
- **`site/index.html`** is the page. It loads the JSON and does all filtering and comparisons in the browser. It needs d3 from cdnjs.

If DPSS can't be reached, the pull step is marked as failed but the run continues: the page is rebuilt and republished from the data already saved, and it shows a "No new data for N days" flag once the data is more than 3 days old.

## Files

| Path | What it is |
|---|---|
| `data/dpss_log.csv` | The raw log, one row per DPSS entry. Updated by the workflow. |
| `data/pull_status.json` | Which days have been fetched. Updated by the workflow. |
| `data/ann_arbor_roads.geojson` | Michigan Geographic Framework roads for Washtenaw County, clipped to Ann Arbor. Static. |
| `scripts/` | The pull and build scripts. |
| `site/` | Everything that gets published. `site/data/` is regenerated on every run. |
| `.github/workflows/update.yml` | The daily workflow (added in setup step 4). |

## Maintaining it

- **New DPSS offense descriptions.** When DPSS uses a description that isn't in `GROUPS` in `scripts/classify.py`, it is counted under *Other incidents* and listed in the page's notes. The run also shows a yellow warning on the Actions tab. To fix it, add the description to the right group (and optionally a plain-language name in `LABEL`), then commit. The next run applies it to all past data.
- **Unmapped entries.** If entries without coordinates start going unmapped, add the street to `STREET` in `scripts/geo.py`.
- **Campus areas** are rectangles in `area()` in `scripts/geo.py`, not official boundaries.
- **Failed runs.** GitHub emails the repository owner when a scheduled run fails. Open the run on the Actions tab to see which step failed.
- **Scheduled runs and inactivity.** GitHub pauses scheduled workflows in public repositories after 60 days without activity. The daily data commit counts as activity, so this shouldn't happen. If it does, the Actions tab shows a banner with a button to turn the schedule back on.

## Running it on your own computer

Requires Python 3.11 or newer.

```
pip install -r requirements.txt
python scripts/pull.py      # optional: fetch new days
python scripts/build.py
cd site
python -m http.server 8000
```

Then open http://localhost:8000. The page loads its data with `fetch`, so opening `index.html` directly from disk won't work. If you run `pull.py` locally, commit the changed files in `data/` and `site/data/` (or let the workflow fetch them instead) so the two copies don't diverge.

## Notes

This is an independent summary of public records. It is not published or endorsed by the University of Michigan or its Division of Public Safety and Security. Counts reflect what was reported to and logged by DPSS. They are not crime rates, and they are not comparable with Ann Arbor Police Department figures or with the university's Clery Act statistics.
