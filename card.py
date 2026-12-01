"""
Makes the image card and the details (organization, posts, last date)
for one job alert.
"""

import io
import re
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).parent / "fonts"
W, H = 1280, 720

# Brand colours (same on every card) ...
GOLD, IVORY, INK = "#D9B46C", "#F6EFE0", "#1B1B1B"
# ... plus one deep colour per kind of post, so readers can tell them apart
THEMES = {
    "Recruitment": "#0E3B2E",   # emerald
    "Private Job": "#1E3A34",   # deep pine
    "Result": "#5B1A2B",        # burgundy
    "Admit Card": "#14234B",    # midnight navy
    "Answer Key": "#3B1F4A",    # plum
    "Exam Date": "#0F4652",     # deep teal
}

MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
DATE_RX = re.compile(
    r"last\s+date[^.\n]{0,30}?("
    r"\d{1,2}(?:st|nd|rd|th)?\s+" + MONTHS + r",?\s*(?:20\d\d)?"
    r"|" + MONTHS + r"\s+\d{1,2}(?:st|nd|rd|th)?,?\s*(?:20\d\d)?"
    r"|\d{1,2}[/.-]\d{1,2}[/.-]20\d\d)",
    re.I,
)
POSTS_RX = re.compile(
    r"\b(\d[\d,]*)\+?\s+(?:[A-Za-z-]+,?\s+){0,7}?(?:posts?|vacanc(?:y|ies)|seats|openings)\b",
    re.I,
)
SPLIT_RX = re.compile(
    r"\b(recruitment|result|results|admit|answer|notification|vacancy|"
    r"vacancies|exam|hall|bharti|hiring|apply|jobs?|walk|merit|cut\s?off|"
    r"time\s?table|schedule|reserve|declared|out|released|to|soon|over|"
    r"invites?|announces?|begins?|starts?|20\d\d)\b|\b\d|[:|–—(]|,(?!\d)",
    re.I,
)


# ------------------------------------------------------------------ details
def kind_of(text: str, private: bool = False) -> str:
    t = text.lower()
    if "admit card" in t or "hall ticket" in t or "call letter" in t:
        return "Admit Card"
    if "answer key" in t:
        return "Answer Key"
    if any(k in t for k in ("result", "merit list", "cut off", "cutoff",
                            "scorecard", "reserve list", "selection list")):
        return "Result"
    if any(k in t for k in ("exam date", "time table", "timetable",
                            "exam schedule", "exam calendar")):
        return "Exam Date"
    return "Private Job" if private else "Recruitment"


NOT_ORGS = {"OUT", "PDF", "NEW", "LIVE", "NOW", "THE", "FOR", "AND", "TO",
            "OF", "IN", "AT", "ON", "DATE", "LINK", "CBT"}


def org_of(title: str, fallback: str) -> str:
    m = SPLIT_RX.search(title)
    org = title[: m.start()] if m else title
    org = re.sub(r"\s+", " ", org).strip(" -–—:|,")
    words = org.split()
    if len(words) > 4 or len(org) < 2:
        # a sentence-style headline: use the first acronym (OSSC, SBI...)
        acr = [w for w in re.findall(r"\b[A-Z][A-Z&]{1,6}\b", title) if w not in NOT_ORGS]
        if acr:
            return acr[0]
        return "Odisha Govt" if "odisha" in title.lower() else fallback
    if len(org) > 28:
        org = " ".join(words[:3])
    return org


# ------------------------------------------------------------------ qualifications
# (tag, label, words that mean it). Word matches are whole-word.
QUALS = [
    ("#10thPass", "10th Pass", [r"10th", r"class\s*10", r"matric(?:ulation)?", r"sslc",
                                r"hsc\s*pass", r"high school"]),
    ("#12thPass", "12th Pass", [r"12th", r"class\s*12", r"intermediate", r"\+2", r"plus\s*two",
                                r"higher secondary", r"chse"]),
    ("#ITI", "ITI", [r"iti"]),
    ("#Diploma", "Diploma", [r"diploma", r"polytechnic"]),
    ("#Graduate", "Graduate", [r"graduates?", r"graduation", r"any degree", r"bachelor'?s?",
                               r"b\.?\s?a", r"b\.?\s?sc(?!\s*nursing)", r"b\.?\s?com"]),
    ("#BTech", "B.Tech / B.E.", [r"b\.?\s?tech", r"b\.e\.?", r"engineering graduates?"]),
    ("#PostGraduate", "Post Graduate", [r"post\s*graduat\w*", r"masters?", r"m\.?\s?sc", r"m\.?\s?com",
                                        r"mba", r"m\.?\s?tech", r"pg degree"]),
    ("#Nursing", "Nursing", [r"nursing", r"gnm", r"anm", r"staff nurse"]),
    ("#Medical", "MBBS / Medical", [r"mbbs", r"medical officer", r"bds"]),
]
# Well-known exams whose minimum qualification is fixed
EXAM_QUALS = [
    (r"ssc\s*cgl|ossc\s*cgl|ossc\s*cre|upsc\s*cse|civil services|ibps\s*(?:po|clerk|so)|"
     r"sbi\s*(?:po|clerk|so)|rbi\s*(?:grade\s*b|grade\s*a|assistant)|ibps\s*rrb|lic\s*(?:aao|ado)|"
     r"ctet|osstet|otet", ["#Graduate"]),
    (r"ssc\s*chsl|ossc\s*chsl|rrb\s*ntpc\s*(?:ug|undergraduate)", ["#12thPass"]),
    (r"ssc\s*mts|ssc\s*gd|rrb\s*group\s*d|rrb\s*level\s*1", ["#10thPass"]),
    (r"agniveer", ["#10thPass", "#12thPass"]),
    (r"rrb\s*alp|assistant loco pilot", ["#ITI", "#Diploma"]),
    (r"junior engineer|\bje\b|ssc\s*je", ["#Diploma", "#BTech"]),
]
QUAL_LABEL = {t: l for t, l, _ in QUALS}


def quals_of(text: str) -> list:
    t = text.lower()
    found = []
    for tag, _, words in QUALS:
        if any(re.search(r"(?<![a-z0-9])" + w + r"(?![a-z0-9])", t) for w in words):
            found.append(tag)
    for rx, tags in EXAM_QUALS:
        if re.search(rx, t):
            found += [x for x in tags if x not in found]
    order = [q[0] for q in QUALS]
    return sorted(set(found), key=order.index)


def details(title: str, desc: str, category: str, private: bool) -> dict:
    text = f"{title}. {desc}"
    posts = POSTS_RX.search(text)
    date = DATE_RX.search(text)
    year = re.search(r"\b20\d\d\b", title)
    return {
        "kind": kind_of(title, private),
        "org": org_of(title, category),
        "posts": posts.group(1) if posts else "",
        "last_date": date.group(1).strip(" ,") if date else "",
        "year": year.group(0) if year else str(datetime.now().year),
        "quals": quals_of(text),
    }


# ------------------------------------------------------------------ drawing
SERIF = "PlayfairDisplay-Bold.woff"
SANS, SANS_SEMI, SANS_BLACK = "Inter-500.woff", "Inter-600.woff", "Inter-800.woff"

LABEL = {"Recruitment": "Recruitment", "Private Job": "Job Opening",
         "Result": "Result", "Admit Card": "Admit Card",
         "Answer Key": "Answer Key", "Exam Date": "Exam Date"}
CTA = {"Recruitment": "Apply Online Now", "Private Job": "Apply Now",
       "Result": "Check Your Result", "Admit Card": "Download Hall Ticket",
       "Answer Key": "Check Answers", "Exam Date": "Check Schedule"}
HEADLINE = {"Result": "Result Declared", "Admit Card": "Admit Card Out",
            "Answer Key": "Answer Key Out", "Exam Date": "Exam Dates Out"}


def _font(name: str, size: int):
    return ImageFont.truetype(str(FONTS / name), size)


def _fit_lines(dr, text, name, size, max_w, max_lines=2, min_size=40):
    """Biggest size at which text fits in max_lines lines of max_w."""
    words = text.split()
    while True:
        f = _font(name, size)
        lines, cur = [], ""
        for w in words:
            t = f"{cur} {w}".strip()
            if dr.textlength(t, font=f) <= max_w or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        ok = len(lines) <= max_lines and all(dr.textlength(l, font=f) <= max_w for l in lines)
        if ok or size <= min_size:
            return f, lines[:max_lines], size
        size -= 6


def _spaced(dr, xy, text, font, fill, spacing=6, anchor="l"):
    """Letter-spaced small caps line. anchor: l (left) or m (centre)."""
    width = sum(dr.textlength(c, font=font) for c in text) + spacing * (len(text) - 1)
    x, y = xy
    if anchor == "m":
        x -= width / 2
    for c in text:
        dr.text((x, y), c, font=font, fill=fill, anchor="lm")
        x += dr.textlength(c, font=font) + spacing
    return width


def _mark(dr, cx, cy, size, color, bg):
    """The brand mark: a ring with a 'j' whose dot is the alert."""
    k = size / 200
    ring = 66 * k
    dr.ellipse([cx - ring, cy - ring, cx + ring, cy + ring], outline=color, width=max(2, int(7 * k)))
    sw = max(3, int(17 * k))
    x = cx + 10 * k
    dr.line([x, cy - 16 * k, x, cy + 22 * k], fill=color, width=sw)
    box = [cx - 30 * k - sw / 2, cy + 2 * k - sw / 2, cx + 10 * k + sw / 2, cy + 42 * k + sw / 2]
    dr.arc(box, 0, 180, fill=color, width=sw)
    for px, py in ((x, cy - 16 * k), (cx - 30 * k, cy + 22 * k)):
        dr.ellipse([px - sw / 2, py - sw / 2, px + sw / 2, py + sw / 2], fill=color)
    dot = 11 * k
    dr.ellipse([x - dot, cy - 42 * k - dot, x + dot, cy - 42 * k + dot], fill=color)


def _brand_row(dr, x, y, color, bg, anchor="l"):
    f = _font(SANS_SEMI, 22)
    text = "ODISHA JOB ALERTS"
    w = sum(dr.textlength(c, font=f) for c in text) + 5 * (len(text) - 1)
    total = 52 + 14 + w
    x0 = x - total / 2 if anchor == "m" else x
    _mark(dr, x0 + 26, y, 52, color, bg)
    _spaced(dr, (x0 + 66, y), text, f, color, 5)


def _facts(d):
    """Up to two short fact lines for the card."""
    if d["kind"] in ("Recruitment", "Private Job"):
        a = f"{d['posts']} Posts" if d["posts"] else "Various Posts"
        b = f"Last Date: {d['last_date']}" if d["last_date"] else CTA[d["kind"]]
    else:
        a, b = HEADLINE[d["kind"]], CTA[d["kind"]]
    return a, b


def _pill(dr, x, y, text, font, fg, border, fill=None):
    w = dr.textlength(text, font=font)
    dr.rounded_rectangle([x, y - 30, x + w + 48, y + 30], radius=30, outline=border,
                         width=3, fill=fill)
    dr.text((x + 24, y), text, font=font, fill=fg, anchor="lm")
    return w + 48


# Layout 1: deep colour, centred, gold rule, pills
def _layout_classic(img, dr, d, deep, handle):
    _brand_row(dr, W / 2, 70, GOLD, deep, "m")
    f, lines, size = _fit_lines(dr, d["org"].upper() if len(d["org"]) <= 12 else d["org"],
                                SERIF, 150, W - 200)
    y = 250 if len(lines) == 1 else 205
    for l in lines:
        dr.text((W / 2, y), l, font=f, fill=IVORY, anchor="mm")
        y += size * 1.05
    dr.line([W / 2 - 90, y - size * 0.35, W / 2 + 90, y - size * 0.35], fill=GOLD, width=4)
    _spaced(dr, (W / 2, y + 30), f"{LABEL[d['kind']]} {d['year']}".upper(),
            _font(SANS_BLACK, 44), GOLD, 8, "m")
    a, b = _facts(d)
    pf = _font(SANS_SEMI, 32)
    wa, wb = dr.textlength(a, font=pf) + 48, dr.textlength(b, font=pf) + 48
    x = (W - wa - wb - 24) / 2
    _pill(dr, x, 600, a, pf, deep, GOLD, GOLD)
    _pill(dr, x + wa + 24, 600, b, pf, IVORY, GOLD)
    dr.text((W - 30, H - 24), handle, font=_font(SANS, 22), fill=GOLD, anchor="rs")


# Layout 2: split — deep panel with a big number, ivory panel with details
def _layout_split(img, dr, d, deep, handle):
    img.paste(IVORY, [0, 0, W, H])
    dr.rectangle([0, 0, 500, H], fill=deep)
    big = d["posts"] if d["kind"] in ("Recruitment", "Private Job") and d["posts"] else d["year"]
    f, _, _ = _fit_lines(dr, big, SERIF, 190, 400, 1, 60)
    dr.text((250, 320), big, font=f, fill=GOLD, anchor="mm")
    under = "POSTS" if big == d["posts"] else LABEL[d["kind"]].upper()
    _spaced(dr, (250, 450), under, _font(SANS_BLACK, 34), IVORY, 8, "m")
    _mark(dr, 250, 610, 90, GOLD, deep)
    x = 570
    f = _font(SANS_BLACK, 26)
    tag = f"{LABEL[d['kind']]} {d['year']}".upper()
    tw = sum(dr.textlength(c, font=f) for c in tag) + 5 * (len(tag) - 1)
    dr.rounded_rectangle([x, 110, x + tw + 40, 160], radius=25, fill=deep)
    _spaced(dr, (x + 20, 135), tag, f, GOLD, 5)
    f, lines, size = _fit_lines(dr, d["org"], SERIF, 120, W - x - 60, 2, 48)
    y = 250 if len(lines) == 1 else 230
    for l in lines:
        dr.text((x, y), l, font=f, fill=deep, anchor="lm")
        y += size * 1.08
    a, b = _facts(d)
    y = max(y + 30, 430)
    dr.line([x, y - 30, x + 120, y - 30], fill=GOLD, width=5)
    dr.text((x, y + 10), a, font=_font(SANS_BLACK, 46), fill=INK, anchor="lm")
    fb = _font(SANS_SEMI, 36)
    dr.text((x, y + 80), b, font=fb, fill="#7A5A1E", anchor="lm")
    ax = x + dr.textlength(b, font=fb) + 22  # small drawn arrow
    dr.line([ax, y + 82, ax + 30, y + 82], fill="#7A5A1E", width=4)
    dr.polygon([(ax + 30, y + 72), (ax + 44, y + 82), (ax + 30, y + 92)], fill="#7A5A1E")
    dr.text((W - 30, H - 24), handle, font=_font(SANS, 22), fill="#6B6255", anchor="rs")


# Layout 3: notice — ivory paper, gold double frame, colour strip at the bottom
def _layout_notice(img, dr, d, deep, handle):
    img.paste(IVORY, [0, 0, W, H])
    dr.rectangle([28, 28, W - 28, H - 120], outline=GOLD, width=4)
    dr.rectangle([42, 42, W - 42, H - 134], outline=GOLD, width=1)
    _mark(dr, W / 2, 120, 110, deep, IVORY)
    _spaced(dr, (W / 2, 210), f"NOTICE  ·  {LABEL[d['kind']]} {d['year']}".upper(),
            _font(SANS_BLACK, 28), "#7A5A1E", 7, "m")
    f, lines, size = _fit_lines(dr, d["org"], SERIF, 130, W - 220, 2, 48)
    y = 320 if len(lines) == 1 else 290
    for l in lines:
        dr.text((W / 2, y), l, font=f, fill=deep, anchor="mm")
        y += size * 1.05
    a, b = _facts(d)
    dr.text((W / 2, max(y + 10, 470)), f"{a}   ·   {b}", font=_font(SANS_SEMI, 38),
            fill=INK, anchor="mm")
    dr.rectangle([0, H - 92, W, H], fill=deep)
    _spaced(dr, (60, H - 46), "ODISHA JOB ALERTS", _font(SANS_SEMI, 24), GOLD, 5)
    dr.text((W - 60, H - 46), handle, font=_font(SANS, 24), fill=IVORY, anchor="rm")


# Layout 4: bold — huge faint year behind, left-aligned big type
def _layout_bold(img, dr, d, deep, handle):
    ghost = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(ghost)
    gd.text((W + 40, H + 70), d["year"], font=_font(SERIF, 520), fill=(217, 180, 108, 34), anchor="rs")
    img.paste(ghost, (0, 0), ghost)
    _brand_row(dr, 80, 80, GOLD, deep)
    _spaced(dr, (80, 200), LABEL[d["kind"]].upper(), _font(SANS_BLACK, 34), GOLD, 10)
    f, lines, size = _fit_lines(dr, d["org"], SERIF, 150, W - 260, 1, 96)
    if dr.textlength(lines[0], font=f) > W - 260:  # too long for one line
        f, lines, size = _fit_lines(dr, d["org"], SERIF, 112, W - 260, 2, 52)
    y = 310 if len(lines) == 1 else 275
    for l in lines:
        dr.text((80, y), l, font=f, fill=IVORY, anchor="lm")
        y += size * 1.05
    a, b = _facts(d)
    y = min(max(y + 10, 450), H - 160)
    dr.rectangle([80, y - 4, 88, y + 92], fill=GOLD)
    dr.text((112, y + 18), a, font=_font(SANS_BLACK, 44), fill=IVORY, anchor="lm")
    dr.text((112, y + 72), b, font=_font(SANS_SEMI, 32), fill=GOLD, anchor="lm")
    dr.text((W - 40, H - 30), handle, font=_font(SANS, 22), fill=GOLD, anchor="rs")


# Approved layout: coloured top band (organisation), ivory centre with
# emblem + three lines, coloured bottom band (type of post + year)
PAPER, BROWN, RED = "#FBF7EE", "#7A5A1E", "#A3243B"
LINE3 = {"Result": "Direct Link Inside", "Admit Card": "Exam Soon · Don't Miss It!",
         "Answer Key": "Direct Link Inside", "Exam Date": "Mark Your Calendar"}


def _initials(org: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9 ]", "", org).strip()
    first = clean.split()[0] if clean else ""
    if 2 <= len(first) <= 6 and first.isupper():
        return first  # an acronym like OSSC, SBI, TCIL
    words = clean.split()
    if len(words) == 1 and len(first) <= 8:
        return first  # a single word like Odisha
    return "".join(w[0] for w in words)[:3].upper() or "JOB"


def _layout_band(img, dr, d, deep, handle):
    top, bot = 150, 566
    img.paste(PAPER, [0, 0, W, H])
    # top band: organisation
    dr.rectangle([0, 0, W, top], fill=deep)
    _mark(dr, 70, top / 2, 70, GOLD, deep)
    f, lines, _ = _fit_lines(dr, d["org"], SERIF, 104, W - 300, 1, 50)
    dr.text((W / 2, top / 2 - 4), lines[0], font=f, fill=IVORY, anchor="mm")
    dr.rectangle([0, top, W, top + 6], fill=GOLD)
    # bottom band: type of post + year
    dr.rectangle([0, bot - 6, W, bot], fill=GOLD)
    dr.rectangle([0, bot, W, H], fill=deep)
    label = f"{LABEL[d['kind']]} {d['year']}"
    f, lines, _ = _fit_lines(dr, label, SERIF, 104, W - 160, 1, 50)
    dr.text((W / 2, (bot + H) / 2 - 6), lines[0], font=f, fill=GOLD, anchor="mm")
    # emblem
    cx, cy, r = 270, (top + bot) / 2 + 3, 138
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#FFFFFF", outline=GOLD, width=10)
    dr.ellipse([cx - r + 18, cy - r + 18, cx + r - 18, cy + r - 18], outline=deep, width=3)
    ini = _initials(d["org"])
    f, _, _ = _fit_lines(dr, ini, SERIF, 110, 2 * r - 80, 1, 40)
    dr.text((cx, cy - 4), ini, font=f, fill=deep, anchor="mm")
    # three lines
    if d["kind"] in ("Recruitment", "Private Job"):
        l1 = f"{d['posts']} Posts" if d["posts"] else "Various Posts"
        l3 = f"Last Date: {d['last_date']}" if d["last_date"] else "Don't Miss It !!!"
    else:
        l1, l3 = HEADLINE[d["kind"]], LINE3[d["kind"]]
    l2 = CTA[d["kind"]]
    x0, x1 = 470, W - 40
    mid, y = (x0 + x1) / 2, top + 105
    f1 = _fit_lines(dr, l1, SANS_BLACK, 84, x1 - x0, 1, 40)[0]
    dr.text((mid, y), l1, font=f1, fill=deep, anchor="mm")
    tw = dr.textlength(l1, font=f1)
    dr.rectangle([mid - tw / 2, y + 50, mid + tw / 2, y + 56], fill=GOLD)
    f2 = _fit_lines(dr, l2, SANS_BLACK, 54, x1 - x0, 1, 30)[0]
    dr.text((mid, y + 135), l2, font=f2, fill=BROWN, anchor="mm")
    f3 = _fit_lines(dr, l3, SANS_BLACK, 46, x1 - x0, 1, 28)[0]
    dr.text((mid, y + 220), l3, font=f3, fill=RED, anchor="mm")
    dr.text((W - 28, bot - 22), handle, font=_font(SANS, 22), fill="#8A7A5C", anchor="rs")


LAYOUTS = [_layout_band]


def make_card(d: dict, watermark: str, layout: int = 0) -> bytes:
    deep = THEMES.get(d["kind"], THEMES["Recruitment"])
    img = Image.new("RGB", (W, H), deep)
    dr = ImageDraw.Draw(img)
    LAYOUTS[layout % len(LAYOUTS)](img, dr, d, deep, watermark)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ------------------------------------------------------------------ dates
MONTH_NUM = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(text: str, today):
    """'15 December 2026', 'Dec 15', '07/01/2027' -> a date (or None).
    Numeric dates are read the Indian way: day/month/year."""
    from datetime import date
    if not text:
        return None
    t = text.lower().replace(",", " ")
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d)", t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        day = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", t)
        mon = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", t)
        yr = re.search(r"\b(20\d\d)\b", t)
        if not (day and mon):
            return None
        d, mo = int(day.group(1)), MONTH_NUM[mon.group(1)]
        y = int(yr.group(1)) if yr else today.year
        if not yr and (mo, d) < (today.month, today.day) and today.month - mo > 6:
            y += 1  # "5 Jan" seen in December means next January
    try:
        return date(y, mo, d)
    except ValueError:
        return None


# ------------------------------------------------------------------ weekly card
def make_digest_card(count: int, start, end, handle: str) -> bytes:
    """'Closing This Week' card in the approved band layout."""
    deep = "#5B1A2B"  # burgundy: urgency, still on brand
    top, bot = 150, 566
    img = Image.new("RGB", (W, H), PAPER)
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, W, top], fill=deep)
    _mark(dr, 70, top / 2, 70, GOLD, deep)
    dr.text((W / 2, top / 2 - 4), "Closing This Week", font=_font(SERIF, 96), fill=IVORY, anchor="mm")
    dr.rectangle([0, top, W, top + 6], fill=GOLD)
    dr.rectangle([0, bot - 6, W, bot], fill=GOLD)
    dr.rectangle([0, bot, W, H], fill=deep)
    dr.text((W / 2, (bot + H) / 2 - 6), "Don't Miss the Last Date", font=_font(SERIF, 86),
            fill=GOLD, anchor="mm")
    # emblem: a simple calendar page
    cx, cy, r = 270, (top + bot) / 2 + 3, 138
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#FFFFFF", outline=GOLD, width=10)
    dr.ellipse([cx - r + 18, cy - r + 18, cx + r - 18, cy + r - 18], outline=deep, width=3)
    dr.rounded_rectangle([cx - 62, cy - 52, cx + 62, cy + 62], radius=12, outline=deep, width=8)
    dr.rectangle([cx - 62, cy - 52, cx + 62, cy - 22], fill=deep)
    for x in (cx - 32, cx + 32):
        dr.line([x, cy - 70, x, cy - 40], fill=deep, width=9)
    dr.text((cx, cy + 22), str(end.day), font=_font(SANS_BLACK, 58), fill=deep, anchor="mm")
    # lines
    mid, y = (470 + W - 40) / 2, top + 105
    l1 = f"{count} Job{'s' if count != 1 else ''}"
    f1 = _font(SANS_BLACK, 84)
    dr.text((mid, y), l1, font=f1, fill=deep, anchor="mm")
    tw = dr.textlength(l1, font=f1)
    dr.rectangle([mid - tw / 2, y + 50, mid + tw / 2, y + 56], fill=GOLD)
    rng = f"Last Dates {start.day} {start:%b} – {end.day} {end:%b}"
    dr.text((mid, y + 135), rng, font=_fit_lines(dr, rng, SANS_BLACK, 54, W - 510, 1, 30)[0],
            fill=BROWN, anchor="mm")
    dr.text((mid, y + 220), "Apply Before It's Too Late", font=_font(SANS_BLACK, 44), fill=RED, anchor="mm")
    dr.text((W - 28, bot - 22), handle, font=_font(SANS, 22), fill="#8A7A5C", anchor="rs")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
