"""
Builds the public website folder for Cloudflare Pages:
  public/feed.json      newest jobs, read by the Android app
  public/job/<id>.html  the page behind each link shared from the app
  public/privacy.html   privacy policy (from site/)
  public/_headers       caching rules (from site/)
  public/.well-known/assetlinks.json  opens job links in the app (from site/)
The workflow then uploads the folder with wrangler.
"""

import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from appdata import enrich
from links import official_site, practice
from pages import write_pages

ROOT = Path(__file__).parent
SITE, PUBLIC = ROOT / "site", ROOT / "public"
FEED_LIMIT = 300
IST = timezone(timedelta(hours=5, minutes=30))


def feed_job(job: dict) -> dict:
    job = enrich(dict(job))
    # "Notification 2026 for ... posts" can be misread as 2026 posts
    if re.fullmatch(r"20\d\d", job.get("posts") or "") and job["posts"] in job["title"]:
        job["posts"] = ""
    # found by dates.py; kept apart in jobs.json so Telegram doesn't use them
    job["last_date"] = job.get("last_date") or job.pop("app_last_date", None)
    job["exam_date"] = job.pop("app_exam_date", None)
    job["exam_end"] = job.pop("app_exam_end", None)
    job["age_min"] = job.pop("app_age_min", None)
    job["age_max"] = job.pop("app_age_max", None)
    for key in ("app_last_date", "dates_read"):
        job.pop(key, None)
    job["official_url"] = official_site(job["title"]) or None
    exam = practice(job["title"])
    job["pyq_url"] = f"{exam['url']}?utm_source=jobapp" if exam else None
    job["pyq_exam"] = exam["exam"] if exam else None
    return job


def build_feed(jobs: list, now: datetime) -> dict:
    newest = sorted(jobs, key=lambda j: j["posted_at"], reverse=True)
    out, seen = [], set()
    for j in map(feed_job, newest):
        if j["id"] not in seen:
            seen.add(j["id"])
            out.append(j)
    return {"generated_at": now.isoformat(timespec="seconds"), "jobs": out[:FEED_LIMIT]}


def main() -> None:
    jobs = json.loads((ROOT / "jobs.json").read_text(encoding="utf-8"))
    feed = build_feed(jobs, datetime.now(IST))
    shutil.copytree(SITE, PUBLIC, dirs_exist_ok=True)
    (PUBLIC / "feed.json").write_text(
        json.dumps(feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"feed.json: {len(feed['jobs'])} jobs, {write_pages(feed['jobs'], PUBLIC)} pages")


if __name__ == "__main__":
    main()
