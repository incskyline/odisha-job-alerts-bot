"""
Finds last dates, exam dates and age limits for the Android app by reading each job's
headline and the article it links to. Runs after bot.py has posted, and only
writes the app_* fields, so Telegram posts and the Sunday digest don't change.

A date is used only when the article states it plainly and never contradicts
itself. Unclear, "tentative" or conflicting dates are left out.

  python dates.py    updates jobs.json
"""

import html
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests

JOBS_FILE = Path(__file__).parent / "jobs.json"
IST = timezone(timedelta(hours=5, minutes=30))
BOT = "JobAlertBot"
UA = {"User-Agent": f"Mozilla/5.0 ({BOT}; +https://telegram.org)"}
READ = 2                  # raised when articles must be read again for something new
MAX_PAGES = 40            # per run; older jobs are filled in over a few runs
MAX_AGE_DAYS = 30
MAX_BYTES = 3_000_000
NO_TEXT = ("msn.com",)    # the article is loaded by script, so there's nothing to read

OPEN_KINDS = ("Recruitment", "Private Job")  # only these can be applied for

# ------------------------------------------------------------------ dates in text
_MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_M = (r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
      r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
_N = r"\b\d{1,2}(?:st|nd|rd|th)?(?!\d|:\d|\.\d|\s*(?:[ap]\.?m\b|hrs|hours))"  # not the 11 of "11:59 PM"
_LIST = rf"{_N}(?:\s*(?:,|and|&|to|-|–)\s*(?:and\s+)?{_N})*"  # "22, 23 and 24", "4 to 24"
_Y = r"(?:,?\s*(20\d\d))?(?!,?\s*\d{4})"  # "1 January 1962" is not next January
DATE = (rf"(?:(?P<d1>{_LIST})\s*(?:of\s+)?(?P<m1>{_M}){_Y.replace('(20', '(?P<y1>20')}"
        rf"|(?P<m2>{_M})\s*(?P<d2>{_LIST}){_Y.replace('(20', '(?P<y2>20')}"
        r"|(?P<d3>\d{1,2})[/.-](?P<m3>\d{1,2})[/.-](?P<y3>20\d\d))")

_UNSURE = re.compile(r"tentativ|likely|expected|about\s+(?:\d|[A-Z][a-z]+ \d)|approx|probabl|days from|may be|to be (?:announced|notified)", re.I)

_GAP = r"[^.\n]{0,60}?"
_LAST = [re.compile(p + DATE, re.I) for p in (
    r"\b(?:last|closing) date\b" + _GAP,
    r"\bdeadline\b(?:\s+(?:of|is|to|till|until|extended|has been|for|[:\-–]))*\s*",
    r"\b(?:apply|applications?|registrations?|registration window|vacancies|submitted|received|accepted|open)\b[^.\n]{0,45}?"
    r"\b(?:by|before|till|until|on or before|up to|upto)\s+(?:the\s+)?",
    r"\b(?:apply|applications?|registrations?)\b[^.\n]{0,60}?\b(?:from|between)\s+"
    + DATE.replace("?P<", "?P<x_") + r"[^.\n]{0,12}?\s*(?:to|and|till|until|-|–)\s*",
)]
_EXAM_WORD = r"\b(?:exams?|examinations?|cbt|test|mains|prelims)\b"
_EXAM = [re.compile(p + DATE, re.I) for p in (
    _EXAM_WORD + r"[^.\n;]{0,60}?\b(?:on|from|for|held|dates?\s*:)\s+(?:the\s+)?",
    r"\bexam(?:ination)? dates?\s*:?\s*",
)] + [re.compile(DATE + r"[ \t]+(?:exams?|examinations?|cbt)\b", re.I)]
# the date belongs to something other than sitting the exam
_NOT_EXAM = re.compile(
    r"admit card|hall ticket|city slip|intimation|notif|announce|releas|result|appl(?:y|ication)|"
    r"registration|last date|objection|answer key|syllabus|\b(?:was|were|had|began|after|appeared)\b", re.I)
_FEE = re.compile(r"\bfees?\b|payment", re.I)
_APPLY = re.compile(r"appl|submi|registr", re.I)
_NOT_LAST = re.compile(r"correction|edit|objection|interview|walk|exam(?:ination)?\b|"
                       r"counsell?ing|print|hard copy|start|begin|commence|admission", re.I)


def _dates(m: re.Match, posted: date, prefix: str = "") -> list:
    """All the days the match names, in order. Empty if it isn't a real date."""
    g = m.groupdict()
    if g.get(prefix + "d3"):
        days, month, year = [int(g["d3"])], int(g["m3"]), int(g["y3"])
    else:
        n = "1" if g.get(prefix + "d1") else "2"
        days = [int(x) for x in re.findall(r"\d+", g[prefix + "d" + n])]
        month = _MON.index(g[prefix + "m" + n][:3].lower()) + 1
        year = g[prefix + "y" + n] and int(g[prefix + "y" + n])
    try:
        if year:
            return [date(year, month, d) for d in days]
        out = [date(posted.year, month, d) for d in days]
        # no year given: "Jan 5" in a December article is next January
        return [d.replace(year=d.year + 1) if d < posted - timedelta(days=60) else d for d in out]
    except ValueError:
        return []


def _sentence(text: str, m: re.Match) -> str:
    """The sentence around a match. Dots inside 01.01.2027 or B.Sc don't end it."""
    start = max(text.rfind("\n", 0, m.start()), text.rfind(". ", 0, m.start())) + 1
    ends = [i for i in (text.find("\n", m.end()), text.find(". ", m.end())) if i >= 0]
    return text[start:min(ends) if ends else len(text)]


def last_date_in(text: str, posted: date):
    """The last date to apply, or None when the text gives none or disagrees."""
    # a labelled "Last date" beats other wording, which may be about documents
    return _last(text, posted, _LAST[:1]) or _last(text, posted, _LAST[1:])


def _last(text: str, posted: date, patterns: list):
    found = Counter()
    for rx in patterns:
        for m in rx.finditer(text):
            before = m.group(0)[: m.start(_first_group(m)) - m.start()]
            if _NOT_LAST.search(before) or (_FEE.search(before) and not _APPLY.search(before)):
                continue
            days = _dates(m, posted)
            if not days or days[-1] < posted - timedelta(days=60):
                continue
            if _UNSURE.search(_sentence(text, m)):
                return None
            found[days[-1]] += 1  # "4 to 24 December" closes on the 24th
    if not found:
        return None
    (best, times), *others = found.most_common()
    # One stray date is another job's card at the foot of the page. But when a
    # date was extended, the old one can be the more common one.
    if others and (times < 3 or sum(n for _, n in others) > 1 or "extend" in text.lower()):
        return None
    return best if posted - timedelta(days=1) <= best <= posted + timedelta(days=200) else None


def _first_group(m: re.Match) -> str:
    return next(k for k in ("d1", "m2", "d3") if m.group(k))


def exam_date_in(text: str, posted: date):
    """First and last day of the next exam, or None when unclear."""
    found = set()
    for rx in _EXAM:
        for m in rx.finditer(text):
            if _NOT_EXAM.search(m.group(0)[: m.start(_first_group(m)) - m.start()]):
                continue
            days = _dates(m, posted)
            if not days or days[-1] < posted:
                continue  # an exam that is over
            if _UNSURE.search(_sentence(text, m)):
                return None
            if not (m.group("y1") or m.group("y2") or m.group("y3")) and days[0] > posted + timedelta(days=200):
                continue  # no year given, so this was probably last year's exam
            found.update(days)
    ok = [d for d in found if d <= posted + timedelta(days=365)]
    if not ok or len(ok) != len(found):
        return None
    # several days of one exam are fine, different exams are not
    return (min(ok), max(ok)) if max(ok) - min(ok) <= timedelta(days=21) else None


# ------------------------------------------------------------------ age limits in text
_NUM = r"(\d{2})(?!\d|\s*%)"
_YRS = r"\s*(?:years?|yrs?)?\.?"
_AGE_RANGE = re.compile(
    rf"\bag(?:e|ed)\b[^.\n]{{0,60}}?\b{_NUM}{_YRS}\s*(?:to|and|-|–|—)\s*(?:(?:a\s+)?max(?:imum)?\s*(?:age)?\s*(?:of)?\s*:?\s*)?{_NUM}\s*(?:years?|yrs?)", re.I)
_AGE_MAX = [re.compile(p, re.I) for p in (
    rf"\b(?:maximum|max\.?|upper)\s+age(?:\s+limit)?\b[^.\n\d]{{0,40}}{_NUM}\s*(?:years?|yrs?)",
    rf"\bage(?:\s+limit)?\b[^.\n\d]{{0,40}}\b(?:not (?:be )?(?:more than|above|exceed(?:ing)?)|up ?to|below|under|maximum)\s+(?:of\s+)?{_NUM}\s*(?:years?|yrs?)",
)]
_AGE_MIN = [re.compile(p, re.I) for p in (
    rf"\bmin(?:imum|\.)?\s+age(?:\s+limit)?\b[^.\n\d]{{0,40}}{_NUM}\s*(?:years?|yrs?)",
)]
# someone else's limit, not the general one
_NOT_GENERAL = re.compile(r"relax|\bSC\b|\bST\b|\bOBC\b|\bSEBC\b|\bPwD\b|ex-?service|retire|superannuat|\bwomen\b|\bfemale\b", re.I)

_BY_POST = re.compile(r"\bage\b[^.\n]{0,80}(?:var(?:y|ies)|differ|post-?\s?wise|depend|different)|"
                      r"(?:post-?\s?wise|different)[^.\n]{0,30}\bage\b", re.I)


def ages_in(text: str):
    """(youngest, oldest) for the general category, either of them None. When a
    notice has several posts with different limits there is no single answer."""
    if _BY_POST.search(text):
        return None, None
    low, high = set(), set()
    for m in _AGE_RANGE.finditer(text):
        if not _NOT_GENERAL.search(m.group(0)):
            low.add(int(m.group(1)))
            high.add(int(m.group(2)))
    for found, patterns in ((high, _AGE_MAX), (low, _AGE_MIN)):
        for rx in patterns:
            for m in rx.finditer(text):
                if not _NOT_GENERAL.search(m.group(0)):
                    found.add(int(m.group(1)))
    if len(low) > 1 or len(high) > 1:
        return None, None
    oldest = high.pop() if high else None
    youngest = low.pop() if low else None
    if oldest is not None and not 20 <= oldest <= 65:
        oldest = None
    if youngest is not None and not 14 <= youngest <= 40:
        youngest = None
    if oldest and youngest and youngest >= oldest:
        return None, None
    return youngest, oldest


# ------------------------------------------------------------------ reading an article
_DROP = re.compile(r"<(script|style|nav|header|footer|aside|noscript|form|select)\b.*?</\1\s*>", re.I | re.S)
_LINK = re.compile(r"<a\b[^>]*>(.*?)</a\s*>", re.I | re.S)
_BREAK = re.compile(r"</(?:p|tr|li|h\d|div|table|ul|section|article)\s*>|<br[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")


def article_text(page: str) -> str:
    """Readable text, one paragraph or table row per line, without menus and
    without links to other articles (they carry other jobs' dates)."""
    page = _DROP.sub(" ", page)
    page = _LINK.sub(lambda m: m.group(1) if len(_TAG.sub(" ", m.group(1)).split()) <= 4 else " ", page)
    text = html.unescape(_TAG.sub(" ", _BREAK.sub("\n", page)))
    lines = (re.sub(r"\s+", " ", x).strip() for x in text.split("\n"))
    # "B.Sc · Diploma · Last Date: 06 Jan 2027" is a card for another job
    return "\n".join(x for x in lines if x and "·" not in x and not re.match(r"(?i)(?:also|must) read", x))


class Reader:
    """Downloads articles from sites whose robots.txt allows it."""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(UA)
        self.robots = {}

    def allowed(self, link: str) -> bool:
        host = urlparse(link).netloc
        if host not in self.robots:
            rp = RobotFileParser()
            try:
                r = self.session.get(f"https://{host}/robots.txt", timeout=10)
                if r.ok:
                    rp.parse(r.text.splitlines())
                elif r.status_code in (404, 410):
                    rp.allow_all = True
                else:
                    rp.disallow_all = True
            except requests.RequestException:
                rp.disallow_all = True
            rp.modified()
            self.robots[host] = rp
        return self.robots[host].can_fetch(BOT, link)

    def read(self, link: str) -> str:
        try:
            if not self.allowed(link):
                return ""
            with self.session.get(link, timeout=12, stream=True) as r:
                if not r.ok or "html" not in r.headers.get("Content-Type", ""):
                    return ""
                body = b""
                for chunk in r.iter_content(65536):
                    body += chunk
                    if len(body) > MAX_BYTES:
                        return ""
                return article_text(body.decode(r.encoding if r.encoding and r.encoding != "ISO-8859-1" else "utf-8",
                                                "replace"))
        except (requests.RequestException, LookupError):
            return ""


# ------------------------------------------------------------------ jobs.json
def fill(job: dict, text: str) -> None:
    """Sets app_last_date, app_exam_date, app_exam_end and the app_age_ limits from the headline, else the article."""
    posted = datetime.fromisoformat(job["posted_at"]).date()
    title = job["title"] + "."
    if job["kind"] in OPEN_KINDS and not job.get("last_date"):
        last = last_date_in(title, posted) or last_date_in(text, posted)
        if last:
            job["app_last_date"] = last.isoformat()
    exam = exam_date_in(title, posted) or exam_date_in(text, posted)
    if exam:
        job["app_exam_date"] = exam[0].isoformat()
        if exam[1] > exam[0]:  # held over several days
            job["app_exam_end"] = exam[1].isoformat()
    if job["kind"] in OPEN_KINDS:
        youngest, oldest = ages_in(text)
        if youngest:
            job["app_age_min"] = youngest
        if oldest:
            job["app_age_max"] = oldest


def readable(link: str) -> bool:
    host = urlparse(link).netloc
    return bool(host) and not any(host == h or host.endswith("." + h) for h in NO_TEXT)


def update(jobs: list, now: datetime, reader=None) -> int:
    """Reads each recent job once. Returns how many were looked at."""
    since = (now - timedelta(days=MAX_AGE_DAYS)).isoformat()
    todo = [j for j in reversed(jobs) if j.get("dates_read") != READ and j["posted_at"] >= since][:MAX_PAGES]
    reader = reader or Reader()
    sites = {}
    for j in todo:
        sites.setdefault(urlparse(j["link"]).netloc, []).append(j)

    def one_site(group):  # one request at a time per website
        return [(j, reader.read(j["link"]) if readable(j["link"]) else "") for j in group]

    with ThreadPoolExecutor(8) as pool:
        for group in pool.map(one_site, sites.values()):
            for job, text in group:
                fill(job, text)
                job["dates_read"] = READ
    return len(todo)


def main() -> None:
    jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
    n = update(jobs, datetime.now(IST))
    tmp = JOBS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(JOBS_FILE)  # never leaves half a file
    print(f"Read {n} jobs. {sum('app_last_date' in j for j in jobs)} last dates and "
          f"{sum('app_exam_date' in j for j in jobs)} exam dates found so far.")


if __name__ == "__main__":
    main()
