import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from bot import build_caption
from links import official_site, practice
from appdata import DISTRICTS, districts_of, enrich, job_id, summary_of
from pages import job_page
from publish import IST, build_feed
from push import CATEGORY_TOPIC, QUAL_TOPIC, condition_for, message_for, pick
from card import QUAL_LABEL
from config import CATEGORIES


def job(n=1, cat="Bank Jobs", quals=(), **kw):
    return {"title": f"Job {n}", "link": f"https://x.in/{n}", "category": cat, "kind": "Recruitment",
            "posts": "", "quals": list(quals), "posted_at": f"2026-12-23T08:{n % 60:02d}+05:30", **kw}


class Districts(unittest.TestCase):
    def test_all_30(self):
        self.assertEqual(len(DISTRICTS), 30)
        for d in DISTRICTS:
            self.assertEqual(districts_of(f"{d} district recruitment"), [d])

    def test_alternates_and_cities(self):
        for text, want in [("NIT Rourkela", "Sundargarh"), ("Baleswar Zilla", "Balasore"),
                           ("IISER Berhampur", "Ganjam"), ("AIIMS Bhubaneswar", "Khordha"),
                           ("Kendujhar", "Keonjhar"), ("Sonepur", "Subarnapur")]:
            self.assertEqual(districts_of(text), [want])

    def test_not_stated(self):
        for t in ("OSSC CGL Recruitment 2026", "Purified water plant", "Minister Hardeep Singh Puri on jobs",
                  "Jaipur Metro"):
            self.assertEqual(districts_of(t), [], t)

    def test_dateline_is_not_a_location(self):
        self.assertEqual(districts_of("OSSC jobs", "Bhubaneswar: The commission will hire"), [])
        self.assertEqual(districts_of("OSSC jobs", "Cuttack, Dec 22: Posts in Puri"), ["Puri"])
        self.assertEqual(districts_of("Nurse jobs", "Posts at Cuttack and Puri"), ["Cuttack", "Puri"])


class Records(unittest.TestCase):
    def test_id_stable_and_kept(self):
        self.assertEqual(job_id("https://a.in/1"), job_id(" https://a.in/1 "))
        self.assertEqual(enrich({**job(), "id": "old"})["id"], "old")

    def test_summary(self):
        self.assertEqual(summary_of("T", "<b>Apply</b> &amp; win  https://x.in/a now"), "Apply & win now")
        self.assertEqual(summary_of("Same", "Same..."), "")
        s = summary_of("T", "word " * 200)
        self.assertLessEqual(len(s), 300)
        self.assertTrue(s.endswith("word…"))


class Feed(unittest.TestCase):
    def test_newest_first_max_300_unique(self):
        jobs = [job(n, posted_at=f"2026-12-{1 + n // 60:02d}T08:{n % 60:02d}+05:30") for n in range(400)]
        feed = build_feed(jobs + [jobs[-1]], datetime(2026, 12, 23, tzinfo=IST))
        self.assertEqual(len(feed["jobs"]), 300)
        self.assertEqual(feed["jobs"][0]["title"], "Job 399")
        self.assertEqual(len({j["id"] for j in feed["jobs"]}), 300)
        self.assertIn("generated_at", feed)

    def test_year_is_not_posts(self):
        f = build_feed([job(posts="2026", title="RBI 2026 posts"), job(2, posts="58")], datetime.now(IST))
        self.assertEqual([j["posts"] for j in f["jobs"]], ["58", ""])


class Pages(unittest.TestCase):
    JOB = {"id": "8342e0cefb4b", "title": "A <b>&\"x\" Recruitment", "link": "https://news.example/a", "org": "OSSC", "kind": "Recruitment",
           "source": "Sambad", "posts": "450", "last_date": "2026-12-28", "quals": ["#Graduate"]}

    def test_page(self):
        page = job_page(self.JOB)
        self.assertIn("A &lt;b&gt;&amp;&quot;x&quot; Recruitment", page)
        self.assertIn("28 Dec 2026", page)
        self.assertIn("intent://odisha-job-alerts.pages.dev/job/8342e0cefb4b#Intent;", page)
        self.assertNotIn("news.example", page)

    def test_page_without_facts(self):
        self.assertNotIn("<dl>", job_page(self.JOB | {"posts": "", "last_date": None, "quals": []}))


class Push(unittest.TestCase):
    def test_every_category_and_qualification_has_a_topic(self):
        self.assertEqual({c["name"] for c in CATEGORIES}, set(CATEGORY_TOPIC))
        self.assertEqual(set(QUAL_LABEL), set(QUAL_TOPIC))

    def test_condition(self):
        self.assertEqual(condition_for(job()), "'cat_bank' in topics")
        self.assertEqual(condition_for(job(quals=["#ITI", "#Diploma"])),
                         "'cat_bank' in topics && ('qual_iti' in topics || 'qual_diploma' in topics)")
        for n in range(10):
            self.assertLessEqual(condition_for(job(quals=list(QUAL_TOPIC)[:n])).count("in topics"), 5)

    def test_payload(self):
        m = message_for(enrich(job()))
        self.assertEqual(set(m["data"]), {"job_id", "title", "kind"})
        self.assertTrue(all(isinstance(v, str) for v in m["data"].values()))

    def test_cap_is_shared_between_categories(self):
        jobs = [job(n, c) for c in CATEGORY_TOPIC for n in range(3)]
        got = pick(jobs, 5)
        self.assertEqual(len(got), 5)
        self.assertEqual({j["category"] for j in got}, set(CATEGORY_TOPIC))
        self.assertEqual(len(pick(jobs[:2], 5)), 2)


class Links(unittest.TestCase):
    def test_practice_pages(self):
        for title, want in [("OPSC OCS 2026 Notification Out for 200 posts", "OPSC OCS"),
                            ("Odisha Civil Services Exam 2026: Apply", "OPSC OCS"),
                            ("OPSC ASO Recruitment 2026", "OPSC ASO"),
                            ("UPSC CSE 2027 Notification", "UPSC Civil Services"),
                            ("UPSC NDA 2027", None), ("OPSC OCS Mains Admit Card", None),
                            ("OSSC CGL 2026", None), ("OPSC Assistant Professor", None)]:
            self.assertEqual(practice(title).get("exam"), want, title)

    def test_official_site_is_the_first_named(self):
        for title, want in [("ESIC MO Recruitment 2026 through UPSC CMSE", "https://esic.gov.in"),
                            ("OSSC CGL Specialist Answer Key", "https://www.ossc.gov.in"),
                            ("SSC steno grade C", "https://ssc.gov.in"),
                            ("RRB NTPC Admit Card", "https://www.rrbapply.gov.in"),
                            ("RRB PO Mains result", ""), ("IBPS RRB PO 2026", "https://www.ibps.in"),
                            ("Sarkari Naukri Year Ender: Top 5 Govt Departments With Highest Vacancies (IBPS)", ""),
                            ("TCS hiring freshers", "")]:
            self.assertEqual(official_site(title), want, title)

    def test_feed_and_caption(self):
        now = datetime(2026, 12, 23, tzinfo=IST)
        a, b = build_feed([job(1, title="OPSC ASO Recruitment 2026", org="OPSC"),
                           job(2, title="TCS hiring", org="TCS")], now)["jobs"]
        a, b = (a, b) if a["org"] == "OPSC" else (b, a)
        self.assertEqual(a["pyq_url"], "https://pyqsaathi.com/exam/opsc-opsc-aso?utm_source=jobapp")
        self.assertIsNone(b["pyq_url"])
        cat = {"name": "Odisha Govt Jobs", "hashtag": "#Odisha"}
        d = {"kind": "Recruitment", "org": "X", "posts": "", "last_date": ""}
        cap = lambda t: build_caption(cat, {"title": t, "link": "https://x.in", "source": "S"}, d)
        line = ("📝 Practise previous papers: https://pyqsaathi.com/exam/opsc-opsc-aso"
                "?utm_source=telegram&amp;utm_medium=post")
        self.assertIn(line, cap("OPSC ASO Recruitment 2026"))
        # every other post stays exactly as before
        self.assertEqual(cap("OPSC ASO Recruitment 2026").replace("\n" + line, ""),
                         cap("OPSC XYZ Recruitment 2026").replace("XYZ", "ASO"))


if __name__ == "__main__":
    unittest.main()
