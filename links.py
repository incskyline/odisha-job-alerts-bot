"""
Extra links for a job, found from its headline:
  official_site()  the recruiting body's own website   (official_sites.json)
  practice()       free previous papers on PYQ Saathi  (exam_links.json)

To add an exam or an organisation, add it to the json file. Only list practice
pages that are free and already have questions, never a payment page.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent


def _load(name: str) -> list:
    """A broken list must never stop the alerts."""
    try:
        return json.loads((ROOT / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"  ! {name}: {e}")
        return []


EXAMS = _load("exam_links.json")
SITES = _load("official_sites.json")


def practice(title: str) -> dict:
    """The matching exam_links.json entry, or {}."""
    t = title.lower()
    for e in EXAMS:
        if all(re.search(p, t) for p in e["all"]) and not any(re.search(p, t) for p in e["none"]):
            return e
    return {}


def official_site(title: str) -> str:
    """Website of the organisation named first in the headline, or ''.
    One named only near the end is an aside, as in a round-up of many jobs."""
    t = title.lower()[:60]
    found = [(m.start(), url) for rx, url in SITES if (m := re.search(rx, t))]
    return min(found)[1] if found else ""
