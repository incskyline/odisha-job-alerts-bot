import sys
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from dates import Reader, ages_in, article_text, exam_date_in, fill, last_date_in, readable, update
from publish import IST, build_feed

DAY = date(2026, 12, 9)


def last(text, day=DAY):
    d = last_date_in(text, day)
    return d and d.isoformat()


def exam(text, day=DAY):
    d = exam_date_in(text, day)
    return d and tuple(x.isoformat() for x in d)


def job(**kw):
    return {"title": "OSSC Recruitment 2026", "link": "https://a.in/1", "category": "Odisha Govt Jobs",
            "kind": "Recruitment", "posts": "", "quals": [], "last_date": None,
            "posted_at": "2026-12-09T08:00+05:30", **kw}


class LastDate(unittest.TestCase):
    def test_wordings(self):
        for text, want in [
            ("Last Date to Apply 15 January 2027, 05:00 PM", "2027-01-15"),
            ("Last Date 01.01.2027 (17.00 Hrs)", "2027-01-01"),
            ("Eligible candidates can apply online from 8 December to 28 December 2026.", "2026-12-28"),
            ("Applications open for 394 vacancies till December 22; exam on April 22", "2026-12-22"),
            ("Last date for submission of application and payment of fees 28.12.2026", "2026-12-28"),
            ("The online application deadline has been extended to December 12, 2026.", "2026-12-12"),
            ("Apply on or before 5th January", "2027-01-05"),
        ]:
            self.assertEqual(last(text), want, text)

    def test_time_is_not_a_day(self):
        self.assertEqual(last("The window is open until December 11, 11:59 PM"), "2026-12-11")

    def test_label_beats_document_dates(self):
        self.assertEqual(last("Last date to apply is 5 January 2027.\nApplications must reach UPSC by 11 February 2027."),
                         "2027-01-05")

    def test_unclear_is_left_out(self):
        for text in ("Last Date 30 days from the date of issue (about 7 January 2027)",
                     "Last date: 20 December 2026\nLast date: 28 December 2026",
                     "Last date to pay the fee: 24 December 2026", "Walk-in interview on 18 December 2026",
                     "Last date was 1 January 1962", "Last date 31 February 2027", "No dates here"):
            self.assertIsNone(last(text), text)

    def test_one_stray_card_is_ignored_unless_extended(self):
        page = "Last date: 31.12.2026\n" * 3 + "Last date: 01 Jan 2027"
        self.assertEqual(last(page), "2026-12-31")
        self.assertIsNone(last(page + "\nThe date was extended."))


class ExamDate(unittest.TestCase):
    def test_wordings(self):
        for text, want in [
            ("Mains exam on December 27", ("2026-12-27", "2026-12-27")),
            ("OUSSC Reviews Preparations For Sub-Inspector Recruitment Exam On Dec 26-27", ("2026-12-26", "2026-12-27")),
            ("The CBT will be conducted on 22, 23, 24, 29 and 30 December 2026 at", ("2026-12-22", "2026-12-30")),
            ("Admit Card Shortly for December 23 Exam", ("2026-12-23", "2026-12-23")),
            ("Exams From Jan 2", ("2027-01-02", "2027-01-02")),
        ]:
            self.assertEqual(exam(text), want, text)

    def test_unclear_is_left_out(self):
        for text in ("recruitment exam, which was conducted through computer-based test on September 22 and 23",
                     "The exam will be tentatively scheduled for February 21, 2027",
                     "The exam is likely on 18 January 2027", "exam in Feb–Mar 2027", "Each question carries 3 Mark\nExam",
                     "Exam on 5 January 2027. Exam on 20 March 2027.", "exam admit card released on 12 December 2026"):
            self.assertIsNone(exam(text), text)


class AgeLimits(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(ages_in("Age limit is 18 to 33 years as on 1 January 2027."), (18, 33))
        self.assertEqual(ages_in("Age Limit Minimum 18 years and maximum 24 years as on 30.11.2026"), (18, 24))
        self.assertEqual(ages_in("Maximum age is 50 years."), (None, 50))
        self.assertEqual(ages_in("Age: 21-38 years. Age limit: 21 to 38 years"), (21, 38))

    def test_no_single_answer(self):
        for text in ("Clerk age limit: 18 to 28 years.\nOfficer age limit: 21 to 35 years.",
                     "Age Limit Varies by post\nManager age 23 to 33 years",
                     "Age Limit 20 to 35 Years (Post-wise)",
                     "Upper age limit for SC candidates is 43 years", "Retirement age is 60 years",
                     "Select your Age Range Under 18"):
            self.assertEqual(ages_in(text), (None, None), text)

    def test_reaches_the_feed(self):
        j = job(kind="Recruitment")
        fill(j, "Age limit is 21 to 38 years.")
        out = build_feed([j], datetime(2026, 12, 23, tzinfo=IST))["jobs"][0]
        self.assertEqual((out["age_min"], out["age_max"]), (21, 38))
        self.assertFalse([k for k in out if k.startswith("app_")])


class Articles(unittest.TestCase):
    def test_other_jobs_are_removed(self):
        page = ("<nav>Last date 1 Jan 2027</nav><p>Last date: <b>20 December 2026</b></p>"
                "<li>B.Sc · Diploma · Last Date: 06 Jan 2027</li>"
                "<a href='/x'>Another job, last date is 9 January 2027, apply now</a><script>var a='<p>'</script>")
        self.assertEqual(last(article_text(page)), "2026-12-20")

    def test_msn_has_no_text(self):
        self.assertFalse(readable("https://www.msn.com/en-in/x"))
        self.assertTrue(readable("https://notmsn.com.in/x"))

    def test_robots_is_respected(self):
        class Session:
            headers = {}
            def get(self, url, **kw):
                assert url.endswith("/robots.txt"), "opened a page it may not read"
                return type("R", (), {"ok": True, "status_code": 200, "text": "User-agent: *\nDisallow: /"})
        r = Reader()
        r.session = Session()
        self.assertEqual(r.read("https://a.in/job"), "")


class Records(unittest.TestCase):
    def test_reads_once_and_keeps_telegram_fields(self):
        calls = []
        reader = type("R", (), {"read": lambda self, link: calls.append(link) or "Last date: 20 December 2026"})()
        jobs = [job(), job(link="https://b.in/1", kind="Result"), job(link="https://c.in/1", posted_at="2026-10-01T08:00+05:30")]
        now = datetime(2026, 12, 10, tzinfo=IST)
        self.assertEqual(update(jobs, now, reader), 2)
        self.assertEqual(update(jobs, now, reader), 0)
        self.assertEqual(len(calls), 2)
        self.assertIsNone(jobs[0]["last_date"])  # the Sunday digest reads this one
        self.assertEqual(jobs[0]["app_last_date"], "2026-12-20")
        self.assertNotIn("app_last_date", jobs[1])  # a result can't be applied for

    def test_feed(self):
        a = job(app_last_date="2026-12-20", app_exam_date="2027-01-04", app_exam_end="2027-01-06", dates_read=True)
        b = job(link="https://b.in/1", last_date="2026-12-18", app_last_date="2026-12-20")
        fa, fb = build_feed([a, b], datetime(2026, 12, 10, tzinfo=IST))["jobs"]
        self.assertEqual((fa["last_date"], fa["exam_date"], fa["exam_end"]), ("2026-12-20", "2027-01-04", "2027-01-06"))
        self.assertEqual((fb["last_date"], fb["exam_date"]), ("2026-12-18", None))
        self.assertFalse([k for k in {**fa, **fb} if k.startswith("app_") or k == "dates_read"])

    def test_headline_wins(self):
        j = job(title="SSC steno: Apply by Dec 22, exam on Jan 9")
        fill(j, "Last date: 30 December 2026")
        self.assertEqual((j["app_last_date"], j["app_exam_date"]), ("2026-12-22", "2027-01-09"))


if __name__ == "__main__":
    unittest.main()
