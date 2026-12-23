"""
Extra job details for the Android app: a stable id, Odisha districts and a
short summary. Telegram posts do not use anything from this file.
"""

import hashlib
import html
import re

SUMMARY_LIMIT = 300

# District name shown in the app -> spellings, main towns and cities.
# Spaces match any run of spaces or hyphens. Whole words only.
DISTRICTS = {
    "Angul": ["angul", "anugul", "talcher"],
    "Balangir": ["balangir", "bolangir", "titilagarh", "titlagarh"],
    "Balasore": ["balasore", "baleswar", "baleshwar"],
    "Bargarh": ["bargarh", "baragarh"],
    "Bhadrak": ["bhadrak"],
    "Boudh": ["boudh", "baudh"],
    "Cuttack": ["cuttack", "kataka", "choudwar"],
    "Deogarh": ["deogarh", "debagarh"],
    "Dhenkanal": ["dhenkanal"],
    "Gajapati": ["gajapati", "paralakhemundi", "parlakhemundi"],
    "Ganjam": ["ganjam", "berhampur", "brahmapur", "chhatrapur"],
    "Jagatsinghpur": ["jagatsinghpur", "jagatsinghapur", "paradip", "paradeep"],
    "Jajpur": ["jajpur"],
    "Jharsuguda": ["jharsuguda", "brajrajnagar", "belpahar"],
    "Kalahandi": ["kalahandi", "bhawanipatna"],
    "Kandhamal": ["kandhamal", "phulbani"],
    "Kendrapara": ["kendrapara", "kendrapada"],
    "Keonjhar": ["keonjhar", "kendujhar", "barbil"],
    "Khordha": ["khordha", "khurda", "khurdha", "bhubaneswar", "bhubaneshwar"],
    "Koraput": ["koraput", "jeypore", "sunabeda"],
    "Malkangiri": ["malkangiri", "malkanagiri"],
    "Mayurbhanj": ["mayurbhanj", "baripada", "rairangpur"],
    "Nabarangpur": ["nabarangpur", "nabarangapur", "nawarangpur", "nowrangpur"],
    "Nayagarh": ["nayagarh"],
    "Nuapada": ["nuapada"],
    "Puri": ["puri"],
    "Rayagada": ["rayagada", "gunupur"],
    "Sambalpur": ["sambalpur", "burla", "hirakud"],
    "Subarnapur": ["subarnapur", "sonepur", "sonpur"],
    "Sundargarh": ["sundargarh", "sundergarh", "rourkela", "raurkela", "rajgangpur"],
}
_RX = {
    name: re.compile(
        r"(?<![a-z])(?:" + "|".join(w.replace(" ", r"[\s-]+") for w in words) + r")(?![a-z])")
    for name, words in DISTRICTS.items()
}
_ANY = "|".join(w for words in DISTRICTS.values() for w in words)
# "Bhubaneswar: The commission has..." / "Cuttack, Dec 22: ..." only says where
# the reporter sat, not where the job is
_DATELINE = re.compile(r"^\W*(?:" + _ANY + r")\b(?:[^:.–—-]{0,40})(?::|\s[–—-])\s")
# Puri is also a surname
_SURNAME = re.compile(r"\b(?:singh|hardeep|om|amrish|minister|mr|shri|dr)\.?\s+puri\b")


def job_id(link: str) -> str:
    """12-character id made from the job's link. The same link always gives
    the same id, so saved jobs and notifications keep pointing at it."""
    return hashlib.sha1(link.strip().encode("utf-8")).hexdigest()[:12]


def _find(text: str) -> list:
    t = _SURNAME.sub(" ", text.lower())
    return [name for name, rx in _RX.items() if rx.search(t)]


def districts_of(title: str, desc: str = "") -> list:
    """Districts named in the headline, else in the description.
    Empty list = all Odisha, or not stated."""
    return _find(title) or _find(_DATELINE.sub(" ", desc.lower()))


def summary_of(title: str, desc: str) -> str:
    """The RSS description as clean plain text, at most 300 characters."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", desc or ""))
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if s.lower().rstrip(". …") == title.lower().rstrip(". …"):
        return ""
    if len(s) > SUMMARY_LIMIT:
        s = s[: SUMMARY_LIMIT - 1].rsplit(" ", 1)[0].rstrip(" ,;:-–—.") + "…"
    return s


def enrich(job: dict, desc: str = "") -> dict:
    """Adds id, districts and summary to a jobs.json record. Fields that are
    already there are kept, so an id never changes."""
    job.setdefault("id", job_id(job["link"]))
    if "districts" not in job:
        job["districts"] = districts_of(job["title"], desc)
    if "summary" not in job:
        job["summary"] = summary_of(job["title"], desc)
    return job
