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

from config import CATEGORIES, CHANNEL_FOOTER, MAX_AGE_HOURS, MAX_PER_CATEGORY

STATE_FILE = Path(__file__).parent / "posted.json"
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


def matches(text: str, include: list, exclude: list) -> bool:
    t = text.lower()
    if include and not any(k in t for k in include):
        return False
    return not any(k in t for k in exclude)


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
        out.append(
            {"title": title, "link": link,
             "source": source, "published": published}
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
def build_messages(cat: dict, items: list) -> list:
    date = datetime.now(IST).strftime("%d %b %Y")
    header = f"{cat['emoji']} <b>{html.escape(cat['name'])}</b> | {date}\n"
    lines = []
    for i, it in enumerate(items, 1):
        t = html.escape(it["title"])
        src = f" <i>({html.escape(it['source'])})</i>" if it["source"] else ""
        lines.append(f"{i}. <a href=\"{html.escape(it['link'])}\">{t}</a>{src}")
    footer = f"\n{cat['hashtag']}\n{CHANNEL_FOOTER}"

    messages, current = [], header
    for line in lines:
        if len(current) + len(line) + len(footer) + 2 > TG_LIMIT:
            messages.append(current)
            current = header
        current += "\n" + line + "\n"
    messages.append(current + footer)
    return messages


def send(text: str) -> bool:
    if os.getenv("DRY_RUN") == "1":
        print("-" * 60 + "\n" + text)
        return True
    token, chat = os.environ["BOT_TOKEN"], os.environ["CHANNEL_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    for attempt in range(3):
        r = requests.post(url, json=payload, timeout=30)
        if r.ok:
            return True
        if r.status_code == 429:  # rate limited
            wait = r.json().get("parameters", {}).get("retry_after", 5)
            time.sleep(wait + 1)
            continue
        print(f"  ! telegram error {r.status_code}: {r.text[:200]}")
        return False
    return False


# ---------------------------------------------------------------- main
def main() -> int:
    if os.getenv("DRY_RUN") != "1":
        for var in ("BOT_TOKEN", "CHANNEL_ID"):
            if not os.getenv(var):
                print(f"Missing {var} secret.")
                return 1

    state = load_state()
    seen = set(state)
    total = 0
    for cat in CATEGORIES:
        print(f"[{cat['name']}]")
        items = collect(cat, seen, state[-800:])
        print(f"  {len(items)} new")
        if not items:
            continue
        if all(send(m) for m in build_messages(cat, items)):
            for it in items:
                state.append(it["id"])
                seen.add(it["id"])
            total += len(items)
        time.sleep(3)

    if os.getenv("DRY_RUN") != "1":
        save_state(state)
    print(f"Done. Posted {total} alerts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
