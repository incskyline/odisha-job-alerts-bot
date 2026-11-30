"""
Edit this file to change categories, search terms and the footer.
Each category posts as its own message with its own hashtag.

  queries : Google News searches (free, no key needed)
  feeds   : any extra RSS feed URLs you trust
  adzuna  : (what, where) searches on Adzuna, used only if API keys are set
  include : a headline must contain at least one of these words
  exclude : headlines containing any of these words are skipped
"""

CHANNEL_FOOTER = "📢 Join for daily job alerts: @odishajobalertsfree"

MAX_AGE_HOURS = 30      # ignore anything older than this
MAX_PER_CATEGORY = 10   # max alerts per category per run

JOB_WORDS = [
    "recruitment", "vacancy", "vacancies", "notification", "apply",
    "posts", "hiring", "jobs", "bharti", "walk-in", "walk in",
    "online form", "application", "openings",
]
RESULT_WORDS = [
    "result", "admit card", "answer key", "hall ticket", "merit list",
    "cut off", "cutoff", "exam date", "exam schedule", "scorecard",
]
NOISE = ["layoff", "laid off", "protest", "scam", "arrested", "fake"]

CATEGORIES = [
    {
        "name": "Odisha Govt Jobs",
        "emoji": "🏛️",
        "hashtag": "#OdishaJobs #OdishaGovtJobs",
        "queries": [
            "OSSC recruitment", "OPSC recruitment", "OSSSC recruitment",
            "Odisha Police recruitment", "Odisha govt jobs notification",
            "Odisha recruitment 2026", "OTET OR OSSTET notification",
            "Odisha district recruitment apply",
        ],
        "include": JOB_WORDS,
        "exclude": RESULT_WORDS + NOISE,
    },
    {
        "name": "Central Govt Jobs",
        "emoji": "🇮🇳",
        "hashtag": "#CentralGovtJobs #SarkariNaukri",
        "queries": [
            "SSC recruitment notification", "UPSC recruitment notification",
            "RRB railway recruitment", "Indian Army OR Navy OR Air Force recruitment",
            "PSU recruitment apply online", "central government jobs notification",
        ],
        "include": JOB_WORDS,
        "exclude": RESULT_WORDS + NOISE,
    },
    {
        "name": "Bank Jobs",
        "emoji": "🏦",
        "hashtag": "#BankJobs",
        "queries": [
            "IBPS recruitment", "SBI recruitment notification",
            "RBI recruitment", "bank recruitment apply online",
        ],
        "include": JOB_WORDS,
        "exclude": RESULT_WORDS + NOISE,
    },
    {
        "name": "Private Jobs",
        "emoji": "💼",
        "hashtag": "#PrivateJobs #FresherJobs",
        "queries": [
            "Bhubaneswar hiring freshers", "Odisha walk-in interview",
            "off campus drive freshers", "IT company hiring freshers India",
        ],
        "adzuna": [
            ("fresher", "Odisha"), ("developer", "Bhubaneswar"),
            ("", "Bhubaneswar"),
        ],
        "include": JOB_WORDS + ["drive", "fresher"],
        "exclude": NOISE,
    },
    {
        "name": "Results & Admit Cards",
        "emoji": "📝",
        "hashtag": "#Results #AdmitCard",
        "queries": [
            "OSSC OR OPSC OR OSSSC result", "OSSC OR OPSC OR OSSSC admit card",
            "SSC result OR admit card", "UPSC result OR admit card",
            "RRB result OR admit card", "IBPS result OR admit card",
            "Odisha exam answer key",
        ],
        "include": RESULT_WORDS,
        "exclude": NOISE,
    },
]
