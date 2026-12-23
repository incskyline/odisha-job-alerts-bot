"""
A small web page for every job in the feed: public/job/<id>.html
The app shares these links. The page opens the job in the app, or offers the
app to someone who doesn't have it. The source is named but not linked.
"""

import re
from datetime import date
from html import escape
from pathlib import Path

SITE_URL = "https://odisha-job-alerts.pages.dev"
APP_ID = "com.odishajobalerts.kddevz"
STORE = f"https://play.google.com/store/apps/details?id={APP_ID}"
JOB_ID = re.compile(r"[0-9a-f]{12}")

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} – Odisha Job Alerts</title>
<meta name="description" content="{about}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Odisha Job Alerts">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{about}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site}/icon.png">
<meta name="robots" content="noindex">
<link rel="icon" href="/icon.png">
<link rel="stylesheet" href="/page.css">
</head>
<body>
<header><div><img src="/icon.png" alt="" width="40" height="40"><span>Odisha Job Alerts</span></div></header>
<main>
<p class="tag">{kind}</p>
<h1>{title}</h1>
<p class="org">{org}</p>
{facts}
<a class="button" href="{intent}">Open in the app</a>
<a class="second" href="{store}">Get the app on Google Play</a>
<p class="note">Source: {source}. Always confirm details on the official notification. Odisha Job Alerts is not affiliated with any government body.</p>
</main>
</body>
</html>
"""


def _day(text) -> str:
    try:
        d = date.fromisoformat(text or "")
    except ValueError:
        return ""
    return f"{d.day} {d:%b %Y}"


def job_page(job: dict) -> str:
    facts = [(name, value) for name, value in (
        ("Posts", job.get("posts") or ""),
        ("Last date to apply", _day(job.get("last_date"))),
        ("Exam date", _day(job.get("exam_date"))),
        ("Qualification", ", ".join(q.lstrip("#") for q in job.get("quals") or [])),
    ) if value]
    url = f"{SITE_URL}/job/{job['id']}"
    about = " · ".join([job["org"]] + [f"{n}: {v}" for n, v in facts])
    rows = "".join(f"<div><dt>{escape(n)}</dt><dd>{escape(v)}</dd></div>" for n, v in facts)
    # Android opens the app, or Google Play when it isn't installed
    intent = (f"intent://{url.removeprefix('https://')}#Intent;scheme=https;package={APP_ID};"
              f"S.browser_fallback_url={STORE.replace(':', '%3A').replace('/', '%2F').replace('?', '%3F').replace('=', '%3D')};end")
    return TEMPLATE.format(
        title=escape(job["title"]), about=escape(about), url=url, site=SITE_URL, kind=escape(job["kind"]),
        org=escape(job["org"]), facts=f"<dl>{rows}</dl>" if rows else "", intent=escape(intent), store=escape(STORE),
        source=escape(job.get("source") or "public news"))


def write_pages(jobs: list, public: Path) -> int:
    folder = public / "job"
    folder.mkdir(parents=True, exist_ok=True)
    n = 0
    for job in jobs:
        if JOB_ID.fullmatch(job["id"]):
            (folder / f"{job['id']}.html").write_text(job_page(job), encoding="utf-8")
            n += 1
    return n
