"""
Job Alert Bot for Telegram channels.

Fetches fresh job alerts from public RSS feeds (Bing News search feeds +
optional Adzuna API for private jobs), removes duplicates, and posts them to
a Telegram channel grouped by category.

Environment variables:
  BOT_TOKEN        Telegram bot token from @BotFather            (required)
  CHANNEL_ID       Channel username like @MyJobsChannel          (required)
  ADZUNA_APP_ID    Free Adzuna API id  (optional, better private jobs)
  ADZUNA_APP_KEY   Free Adzuna API key (optional)
  DRY_RUN=1        Print messages instead of posting (for testing)
"""

import html
import json
import os
import re
import sys
import time
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import feedparser
import requests

from appdata import enrich
from card import QUAL_LABEL, details, make_card, make_digest_card, parse_date
from links import practice
from config import (CATEGORIES, CHANNEL_FOOTER, CHANNEL_USERNAME, MAX_AGE_HOURS,
                    MAX_PER_CATEGORY, MAX_POSTS_PER_RUN)

STATE_FILE = Path(__file__).parent / "posted.json"
JOBS_FILE = Path(__file__).parent / "jobs.json"  # record of posted jobs (also for the app)
NEW_JOBS_FILE = Path(__file__).parent / "new_jobs.json"  # this run only, for push.py
JOBS_LIMIT = 1000
STATE_LIMIT = 1500  # how many posted headlines to remember
IST = timezone(timedelta(hours=5, minutes=30))
UA = {"User-Agent": "Mozilla/5.0 (JobAlertBot; +https://telegram.org)"}
TG_LIMIT = 4000  # Telegram max is 4096 chars per message


# ---------------------------------------------------------------- helpers
def news_url(query: str) -> str:
    """Bing News RSS search. Its links carry the real article URL,
    unlike Google News links, which open a Google redirect page."""
    return (
        "https://www.bing.com/news/search?q="
        + quote_plus(query)
        + "&format=rss&cc=IN&setlang=en-IN"
    )


def clean_link(link: str) -> str:
    """Turn a Bing click-tracking link into the direct article link."""
    parsed = urlparse(link)
    if "bing.com" in parsed.netloc:
        real = parse_qs(parsed.query).get("url")
        if real:
            return unquote(real[0])
    return link


def site_name(link: str) -> str:
    host = urlparse(link).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def normalize(title: str) -> str:
    """Lower-case title without punctuation, so the same job reported
    by two sites is posted only once."""
    title = re.sub(r"[^a-z0-9 ]+", " ", title.lower())
    return re.sub(r"\s+", " ", title).strip()


def similar(a: str, b: str) -> bool:
    m = SequenceMatcher(None, a, b)
    return m.real_quick_ratio() > 0.8 and m.quick_ratio() > 0.8 and m.ratio() > 0.8


def load_state() -> list:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return []


def save_state(ids: list) -> None:
    STATE_FILE.write_text(json.dumps(ids[-STATE_LIMIT:], indent=0))


def has_word(text: str, words: list) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(w.strip()) + r"(?![a-z])", text)
               for w in words)


def matches(text: str, include: list, exclude: list) -> bool:
    t = text.lower()
    if include and not any(k in t for k in include):
        return False
    return not has_word(t, exclude)


# ---------------------------------------------------------------- sources
def fetch_rss(url: str) -> list:
    try:
        r = requests.get(url, headers=UA, timeout=25)
        r.raise_for_status()
    except requests.RequestException as e:
        print(f"  ! feed failed: {url[:80]} ({e})")
        return []
    feed = feedparser.parse(r.content)
    out = []
    for e in feed.entries:
        published = None
        if getattr(e, "published_parsed", None):
            published = datetime(*e.published_parsed[:6], tzinfo=timezone.utc)
        link = clean_link(e.get("link", ""))
        if not link.startswith("http") or "news.google.com" in link:
            continue  # only post direct links that open the real page
        source = e.get("news_source") or ""
        if not source and hasattr(e, "source") and getattr(e.source, "title", None):
            source = e.source.title
        source = source or site_name(link)
        title = html.unescape(e.get("title", "")).strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].strip()
        desc = html.unescape(re.sub("<[^>]+>", " ", e.get("summary", "")))
        out.append(
            {"title": title, "link": link, "source": source,
             "published": published, "desc": re.sub(r"\s+", " ", desc).strip()}
        )
    return out


def fetch_adzuna(what: str, where: str) -> list:
    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        return []
    url = "https://api.adzuna.com/v1/api/jobs/in/search/1"
    params = {
        "app_id": app_id, "app_key": app_key, "what": what, "where": where,
        "results_per_page": 20, "max_days_old": 2, "sort_by": "date",
        "content-type": "application/json",
    }
    try:
        r = requests.get(url, params=params, headers=UA, timeout=25)
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        print(f"  ! adzuna failed: {e}")
        return []
    out = []
    for j in data.get("results", []):
        company = (j.get("company") or {}).get("display_name", "")
        loc = (j.get("location") or {}).get("display_name", "")
        title = j.get("title", "").strip()
        if company:
            title += f" at {company}"
        try:
            published = datetime.fromisoformat(j["created"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            published = None
        out.append({"title": html.unescape(re.sub("<[^>]+>", "", title)),
                    "link": j.get("redirect_url", ""), "source": loc,
                    "published": published, "trusted": True})
    return out


def collect(cat: dict, seen: set, recent: list) -> list:
    items = []
    for q in cat.get("queries", []):
        items += fetch_rss(news_url(q))
        time.sleep(2)  # be polite, avoids "429 Too Many Requests"
    for url in cat.get("feeds", []):
        items += fetch_rss(url)
    for what, where in cat.get("adzuna", []):
        items += fetch_adzuna(what, where)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS)
    items.sort(key=lambda x: x["published"] or cutoff, reverse=True)
    fresh, batch_ids, batch_norms = [], set(), []
    for it in items:
        if not it["title"] or not it["link"]:
            continue
        if it["published"] and it["published"] < cutoff:
            continue
        include = [] if it.get("trusted") else cat.get("include", [])
        if not matches(it["title"], include, cat.get("exclude", [])):
            continue
        must = cat.get("must", [])
        full = f"{it['title']} {it.get('desc', '')}".lower()
        if must and not it.get("trusted") and not any(m in full for m in must):
            continue  # not about Odisha / the exams this category covers
        norm = normalize(it["title"])
        if norm in seen or norm in batch_ids:
            continue
        if any(similar(norm, n) for n in batch_norms + recent):
            continue  # same job reported by another site, or reworded repeat
        batch_ids.add(norm)
        batch_norms.append(norm)
        it["id"] = norm
        fresh.append(it)

    return fresh[:MAX_PER_CATEGORY]


# ---------------------------------------------------------------- telegram
CTA = {"Recruitment": "Full Details & Apply", "Private Job": "Full Details & Apply",
       "Result": "Check Result", "Admit Card": "Download Admit Card",
       "Answer Key": "Check Answer Key", "Exam Date": "Check Exam Schedule"}
EMOJI = {"Recruitment": "🔔", "Private Job": "💼", "Result": "🏆",
         "Admit Card": "🎫", "Answer Key": "🔑", "Exam Date": "🗓️"}


def tag(text: str) -> str:
    words = re.sub(r"[^A-Za-z0-9 ]", "", text).split()
    return "#" + "".join(w if w.isupper() else w.capitalize() for w in words)[:30]


def build_caption(cat: dict, it: dict, d: dict) -> str:
    e = html.escape
    lines = [f"{EMOJI[d['kind']]} <b>{e(it['title'])}</b>", ""]
    lines.append(f"🏢 <b>Organization:</b> {e(d['org'])}")
    if d["posts"]:
        lines.append(f"📊 <b>Posts:</b> {e(d['posts'])}")
    if d["last_date"]:
        lines.append(f"📅 <b>Last Date:</b> {e(d['last_date'])}")
    if d.get("quals"):
        lines.append("🎓 <b>Qualification:</b> " + ", ".join(QUAL_LABEL[q] for q in d["quals"]))
    lines.append(f"📁 <b>Category:</b> {e(cat['name'])}")
    if it.get("source"):
        lines.append(f"📰 <b>Source:</b> {e(it['source'])}")
    lines += ["", f"🔗 <a href=\"{e(it['link'])}\">{CTA[d['kind']]}</a>"]
    exam = practice(it["title"])
    if exam:
        lines.append("📝 Practise previous papers: " + e(f"{exam['url']}?utm_source=telegram&utm_medium=post"))
    lines.append("")
    lines.append(" ".join([cat["hashtag"], *d.get("quals", []), tag(d["org"])]))
    lines.append(CHANNEL_FOOTER)
    caption = "\n".join(lines)
    if len(caption) > 1024:  # Telegram's limit for photo captions
        extra = len(caption) - 1020
        short = it["title"][: max(40, len(it["title"]) - extra)] + "…"
        caption = caption.replace(e(it["title"]), e(short), 1)
    return caption


def telegram(method: str, data: dict, files: dict = None) -> bool:
    token = os.environ["BOT_TOKEN"]
    url = f"https://api.telegram.org/bot{token}/{method}"
    for _ in range(3):
        r = requests.post(url, data=data, files=files, timeout=60)
        if r.ok:
            return True
        if r.status_code == 429:  # rate limited
            wait = r.json().get("parameters", {}).get("retry_after", 5)
            time.sleep(wait + 1)
            continue
        print(f"  ! telegram error {r.status_code}: {r.text[:200]}")
        return False
    return False


def job_key(d: dict) -> str:
    """Same job from different websites -> same key.
    Built from organisation + type + number of posts + year. When the
    number of posts is unknown, the key also carries the week, so a
    later, different notice from the same organisation can still post."""
    org = re.sub(r"[^a-z0-9]", "", d["org"].lower())
    extra = d["posts"].replace(",", "") if d["posts"] else datetime.now(IST).strftime("w%V")
    return f"key:{org}|{d['kind']}|{extra}|{d['year']}"


def post(cat: dict, it: dict, d: dict, layout: int = 0) -> bool:
    caption = build_caption(cat, it, d)
    image = make_card(d, CHANNEL_USERNAME, layout)

    if os.getenv("DRY_RUN") == "1":
        out = Path(__file__).parent / "preview"
        out.mkdir(exist_ok=True)
        name = re.sub(r"[^a-z0-9]+", "-", it["title"].lower())[:50]
        (out / f"{name}.png").write_bytes(image)
        print("-" * 60 + "\n" + caption)
        return True

    chat = os.environ["CHANNEL_ID"]
    ok = telegram("sendPhoto",
                  {"chat_id": chat, "caption": caption, "parse_mode": "HTML"},
                  {"photo": ("card.png", image, "image/png")})
    if not ok:  # fall back to a text post so the alert isn't lost
        ok = telegram("sendMessage", {"chat_id": chat, "text": caption,
                                      "parse_mode": "HTML",
                                      "disable_web_page_preview": "true"})
    return ok


# ---------------------------------------------------------------- jobs record
def load_jobs() -> list:
    if JOBS_FILE.exists():
        try:
            return json.loads(JOBS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return []


def save_jobs(jobs: list) -> None:
    JOBS_FILE.write_text(json.dumps(jobs[-JOBS_LIMIT:], ensure_ascii=False, indent=1),
                         encoding="utf-8")


def job_record(cat: dict, it: dict, d: dict) -> dict:
    today = datetime.now(IST).date()
    last = parse_date(d["last_date"], today)
    return enrich({
        "title": it["title"], "link": it["link"], "source": it.get("source", ""),
        "category": cat["name"], "org": d["org"], "kind": d["kind"],
        "posts": d["posts"], "last_date": last.isoformat() if last else None,
        "quals": d.get("quals", []),
        "posted_at": datetime.now(IST).isoformat(timespec="minutes"),
    }, it.get("desc", ""))


# ---------------------------------------------------------------- weekly digest
def digest_due(state: set) -> str:
    """Sunday evening run (after 6 PM IST), once per week."""
    now = datetime.now(IST)
    marker = now.strftime("digest:%G-w%V")
    if os.getenv("FORCE_DIGEST") == "1":
        return marker
    if now.weekday() == 6 and now.hour >= 18 and marker not in state:
        return marker
    return ""


def post_digest(jobs: list) -> bool:
    today = datetime.now(IST).date()
    end = today + timedelta(days=7)
    closing = {}
    for j in jobs:
        if not j.get("last_date"):
            continue
        day = datetime.fromisoformat(j["last_date"]).date()
        if today <= day <= end:
            key = (j["org"].lower(), j["kind"], j["posts"])
            closing.setdefault(key, (day, j))  # one line per job
    items = sorted(closing.values(), key=lambda x: x[0])
    if not items:
        print("  digest: no jobs closing this week")
        return True

    e = html.escape
    lines = [f"⏰ <b>Closing This Week</b> ({today.day} {today:%b} – {end.day} {end:%b})", ""]
    current = None
    for day, j in items:
        if day != current:
            current = day
            label = "Today" if day == today else ("Tomorrow" if day == today + timedelta(days=1)
                                                  else f"{day:%a}, {day.day} {day:%b}")
            lines += ["", f"📅 <b>{label}</b>"]
        name = j["org"] + (f" – {j['posts']} Posts" if j["posts"] else f" {j['kind']}")
        lines.append(f"• <a href=\"{e(j['link'])}\">{e(name)}</a>")
    lines += ["", "🔔 Share with friends who are applying!", CHANNEL_FOOTER]
    text = "\n".join(lines).replace("\n\n\n", "\n\n")
    first, last_day = items[0][0], items[-1][0]
    image = make_digest_card(len(items), first, last_day, CHANNEL_USERNAME)

    if os.getenv("DRY_RUN") == "1":
        out = Path(__file__).parent / "preview"
        out.mkdir(exist_ok=True)
        (out / "closing-this-week.png").write_bytes(image)
        print("-" * 60 + "\n" + text)
        return True
    chat = os.environ["CHANNEL_ID"]
    caption = f"⏰ <b>{len(items)} jobs close this week.</b> Full list below 👇"
    telegram("sendPhoto", {"chat_id": chat, "caption": caption, "parse_mode": "HTML"},
             {"photo": ("closing.png", image, "image/png")})
    return telegram("sendMessage", {"chat_id": chat, "text": text[:4090], "parse_mode": "HTML",
                                    "disable_web_page_preview": "true"})


# ---------------------------------------------------------------- main
def main() -> int:
    if os.getenv("DRY_RUN") != "1":
        for var in ("BOT_TOKEN", "CHANNEL_ID"):
            if not os.getenv(var):
                print(f"Missing {var} secret.")
                return 1

    state = load_state()
    seen = set(state)
    jobs = [enrich(j) for j in load_jobs()]  # older records get an id too
    new_jobs = []
    total = 0
    # rotate layouts so two posts in a row never look the same;
    # start from a different layout every run
    layout = int(time.time() // 3600) % 4
    for cat in CATEGORIES:
        if total >= MAX_POSTS_PER_RUN:
            break
        print(f"[{cat['name']}]")
        items = collect(cat, seen, state[-800:])
        print(f"  {len(items)} new")
        for it in items:
            if total >= MAX_POSTS_PER_RUN:
                break
            d = details(it["title"], it.get("desc", ""), cat["name"],
                        private=cat.get("private", False))
            key = job_key(d)
            if key in seen:  # same job already posted from another website
                print(f"  skip duplicate: {it['title'][:70]}")
                state.append(it["id"])
                seen.add(it["id"])
                continue
            if post(cat, it, d, layout):
                layout += 1
                state += [it["id"], key]
                seen.update([it["id"], key])
                new_jobs.append(job_record(cat, it, d))
                jobs.append(new_jobs[-1])
                total += 1
                time.sleep(4)  # keeps the channel within Telegram's limits

    marker = digest_due(seen)
    if marker:
        print("[Closing This Week]")
        if post_digest(jobs):
            state.append(marker)

    NEW_JOBS_FILE.write_text(json.dumps(new_jobs, ensure_ascii=False), encoding="utf-8")
    if os.getenv("DRY_RUN") != "1":
        save_state(state)
        save_jobs(jobs)
    print(f"Done. Posted {total} alerts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
