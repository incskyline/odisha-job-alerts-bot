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
TOP, BOTTOM = 150, 560  # middle panel runs between these

# Colour theme per kind of post: (band colour, accent colour)
THEMES = {
    "Recruitment": ("#0A2FD8", "#0A2FD8"),
    "Result": ("#B3171D", "#B3171D"),
    "Admit Card": ("#0E7A3B", "#0E7A3B"),
    "Answer Key": ("#6A1B9A", "#6A1B9A"),
    "Exam Date": ("#D35400", "#D35400"),
    "Private Job": ("#00796B", "#00796B"),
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
    }


# ------------------------------------------------------------------ drawing
def _font(name: str, size: int):
    return ImageFont.truetype(str(FONTS / name), size)


def _fit(draw, text, name, size, max_w, min_size=28):
    """Largest font size (down to min_size) at which text fits max_w."""
    while size > min_size:
        f = _font(name, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return _font(name, min_size)


def _initials(org: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9 ]", "", org).strip()
    first = clean.split()[0] if clean else ""
    if 2 <= len(first) <= 6 and first.isupper():
        return first  # an acronym like OSSC, SBI, TCIL
    if 2 <= len(clean) <= 5 and " " not in clean:
        return clean.upper()
    letters = "".join(w[0] for w in clean.split() if w)[:3]
    return letters.upper() or "JOB"


def make_card(d: dict, watermark: str) -> bytes:
    band, accent = THEMES.get(d["kind"], THEMES["Recruitment"])
    img = Image.new("RGB", (W, H), "#F2F6FF")
    dr = ImageDraw.Draw(img)

    # top band: organization
    dr.rectangle([0, 0, W, TOP], fill=band)
    org = d["org"].upper()
    f = _fit(dr, org, "Anton-Regular.ttf", 104, W - 120)
    dr.text((W / 2, TOP / 2), org, font=f, fill="white", anchor="mm")

    # bottom band: kind + year
    dr.rectangle([0, BOTTOM, W, H], fill=band)
    label = "Job Opening" if d["kind"] == "Private Job" else d["kind"]
    f = _fit(dr, f"{label} {d['year']}", "Anton-Regular.ttf", 112, W - 120)
    dr.text((W / 2, (BOTTOM + H) / 2), f"{label} {d['year']}", font=f,
            fill="white", anchor="mm")

    # emblem circle with initials
    cx, cy, r = 250, (TOP + BOTTOM) / 2, 140
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill="white",
               outline=accent, width=10)
    ini = _initials(d["org"])
    f = _fit(dr, ini, "Anton-Regular.ttf", 120, 2 * r - 50, 40)
    dr.text((cx, cy), ini, font=f, fill=accent, anchor="mm")

    # right side lines
    is_job = d["kind"] in ("Recruitment", "Private Job")
    if is_job:
        line1 = f"{d['posts']} Posts" if d["posts"] else "Various Vacancies"
        line2 = f"Last Date: {d['last_date']}" if d["last_date"] else "Apply Online Now"
        line3 = "Don't Miss It !!!"
    else:
        line1 = {"Result": "Result Declared", "Admit Card": "Admit Card Out",
                 "Answer Key": "Answer Key Out", "Exam Date": "Exam Date Out"}[d["kind"]]
        line2 = {"Result": "Check Your Result", "Admit Card": "Download Now",
                 "Answer Key": "Check Answers", "Exam Date": "Check Schedule"}[d["kind"]]
        line3 = "Direct Link Inside"

    x0, maxw = 450, W - 450 - 50
    rows = [(line1, "#0B1F66", 76), (line2, "#0E7A3B", 60), (line3, "#D3121A", 60)]
    ys = [TOP + 95, TOP + 205, TOP + 305]
    for (text, color, size), y in zip(rows, ys):
        f = _fit(dr, text, "Poppins-Bold.ttf", size, maxw, 30)
        tw = dr.textlength(text, font=f)
        x = x0 + (maxw - tw) / 2
        dr.text((x, y), text, font=f, fill=color, anchor="lm")
        if text is line1:  # underline the main line
            dr.line([x, y + size * 0.62, x + tw, y + size * 0.62], fill=color, width=4)

    if watermark:
        f = _font("Poppins-Medium.ttf", 26)
        dr.text((W - 24, BOTTOM - 14), watermark, font=f, fill="#8A94B0", anchor="rd")

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
