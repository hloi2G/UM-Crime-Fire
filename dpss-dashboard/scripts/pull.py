"""Pull new days of the U-M DPSS Daily Crime and Fire Log into data/dpss_log.csv.

Uses the JSON endpoint the DPSS website itself uses:
    https://dpss.umich.edu/api/GetCrimeLogCache?date=MM/DD/YYYY

Each run:
  * fetches every day from START_DATE through yesterday (Ann Arbor time) that
    has not been fetched before, and
  * re-fetches the most recent REFRESH_DAYS days, because DPSS updates
    dispositions and narratives after the first posting.

Progress is kept in data/pull_status.json. The first run on an empty status
backfills everything since START_DATE (about one request per second).

Run from the repository root:   python scripts/pull.py
Optional date range:            python scripts/pull.py 2026-01-01 2026-01-31
"""
import csv, json, os, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "dpss_log.csv"
STATUS = ROOT / "data" / "pull_status.json"
API = "https://dpss.umich.edu/api/GetCrimeLogCache?date={}"
FIELDS = ["id", "date", "description", "location", "address",
          "disposition", "narrative", "latitude", "longitude", "log_date"]
START_DATE = date(2025, 1, 1)
REFRESH_DAYS = 14
PAUSE = 1.0  # seconds between requests
MAX_FAILS = 3
LOCAL = ZoneInfo("America/Detroit")
# Set CONTACT_EMAIL as a repository variable (Settings > Secrets and variables >
# Actions > Variables) so DPSS can reach you if the traffic is ever a problem.
CONTACT = os.environ.get("CONTACT_EMAIL", "").strip() or "no contact set"
HEADERS = {"User-Agent": f"dpss-incident-dashboard (GitHub Actions; contact: {CONTACT})"}


def gh(level, msg):
    """Print a message that GitHub Actions shows as an annotation."""
    prefix = f"::{level}::" if os.environ.get("GITHUB_ACTIONS") else f"{level.upper()}: "
    print(prefix + msg, flush=True)


def fetch_day(d):
    url = API.format(d.strftime("%m/%d/%Y"))
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                payload = json.load(r)
            rows = payload.get("data") or []
            out = []
            for row in rows:
                row = {k: ("" if row.get(k) is None else str(row.get(k))) for k in FIELDS[:-1]}
                row["disposition"] = row["disposition"].replace("<br>", " ").strip()
                row["location"] = row["location"].strip()
                row["log_date"] = d.isoformat()
                out.append(row)
            return out
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def load_rows():
    if not OUT.exists():
        return {}
    with OUT.open(newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def save_rows(rows):
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows.values(), key=lambda r: (r["date"], r["id"])))
    tmp.replace(OUT)


def load_status():
    if STATUS.exists():
        return json.loads(STATUS.read_text(encoding="utf-8"))
    return {}


def main():
    now = datetime.now(LOCAL)
    yesterday = now.date() - timedelta(days=1)
    status = load_status()
    rows = load_rows()

    # Infer progress from the CSV the first time (the repo ships with all of 2025).
    if "complete_through" in status:
        complete = date.fromisoformat(status["complete_through"])
    elif rows:
        complete = max(date.fromisoformat(r["log_date"]) for r in rows.values())
    else:
        complete = START_DATE - timedelta(days=1)

    if len(sys.argv) == 3:
        start = date.fromisoformat(sys.argv[1]); end = date.fromisoformat(sys.argv[2])
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    else:
        refresh_from = max(START_DATE, yesterday - timedelta(days=REFRESH_DAYS - 1))
        first = min(complete + timedelta(days=1), refresh_from)
        days = [first + timedelta(days=i) for i in range((yesterday - first).days + 1)]

    print(f"Fetching {len(days)} day(s): {days[0] if days else '-'} to {days[-1] if days else '-'}", flush=True)
    by_day = {}
    for r in rows.values():
        by_day.setdefault(r["log_date"], []).append(r["id"])

    ok, failed, added, changed = [], [], 0, 0
    for d in days:
        try:
            got = fetch_day(d)
        except Exception as e:
            failed.append(d); gh("warning", f"{d}: request failed ({e})")
            time.sleep(PAUSE); continue
        old_ids = by_day.get(d.isoformat(), [])
        if not got and old_ids:
            # An empty answer for a day we already have is more likely a glitch than a deletion.
            gh("warning", f"{d}: DPSS returned no entries; keeping the {len(old_ids)} already saved")
        else:
            new_ids = {r["id"] for r in got}
            for i in old_ids:
                # Removed by DPSS. An entry can be listed on more than one day, so only drop it
                # if no other day fetched in this run has claimed it.
                if i not in new_ids and i in rows and rows[i]["log_date"] == d.isoformat():
                    rows.pop(i); changed += 1
            for r in got:
                if r["id"] not in rows:
                    added += 1
                elif rows[r["id"]] != r:
                    changed += 1
                rows[r["id"]] = r
        ok.append(d)
        if len(days) > 20 and len(ok) % 30 == 0:
            print(f"  ...{d}", flush=True)
        time.sleep(PAUSE)

    # Advance the "fetched every day through" marker past contiguous successes. A day that
    # has failed on MAX_FAILS separate runs is skipped so one bad day can't stall the page.
    fails = status.get("fail_counts", {})
    for d in failed:
        fails[d.isoformat()] = fails.get(d.isoformat(), 0) + 1
    for d in ok:
        fails.pop(d.isoformat(), None)
    okset = set(ok) | {date.fromisoformat(k) for k, n in fails.items() if n >= MAX_FAILS}
    while complete + timedelta(days=1) in okset:
        complete += timedelta(days=1)
        if fails.get(complete.isoformat(), 0) >= MAX_FAILS:
            gh("warning", f"{complete}: skipped after {MAX_FAILS} failed runs; it is retried while it is within the last {REFRESH_DAYS} days")
    status["fail_counts"] = {k: n for k, n in fails.items() if date.fromisoformat(k) > complete or n < MAX_FAILS}

    save_rows(rows)
    status.update({
        "complete_through": complete.isoformat(),
        "last_run": now.isoformat(timespec="minutes"),
        "last_run_fetched_days": len(ok),
        "last_run_failed_days": [d.isoformat() for d in failed],
    })
    if ok:
        status["last_success"] = now.isoformat(timespec="minutes")
    STATUS.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
    print(f"Done: {len(ok)} day(s) fetched, {len(failed)} failed, {added} new entries, "
          f"{changed} updated or removed. {len(rows)} entries saved. Complete through {complete}.")
    if days and not ok:
        gh("error", "Every request to DPSS failed. The page will be rebuilt from the data already saved.")
        sys.exit(1)


if __name__ == "__main__":
    main()
