"""
Edit this file to change categories, search terms and the footer.
Each category posts as its own message with its own hashtag.

  queries : Bing News searches (free, no key needed)
  feeds   : any extra RSS feed URLs you trust
  adzuna  : (what, where) searches on Adzuna, used only if API keys are set
  include : a headline must contain at least one of these words
  exclude : headlines containing any of these words are skipped
  must    : headline or summary must mention one of these (keeps the
            channel focused on Odisha + the exams your readers write)
"""

CHANNEL_USERNAME = "@odishajobalertsfree"   # printed on every image
CHANNEL_FOOTER = "📢 Join for daily job alerts: @odishajobalertsfree"

MAX_AGE_HOURS = 30      # ignore anything older than this
MAX_PER_CATEGORY = 3    # max posts per category per run
MAX_POSTS_PER_RUN = 12  # max posts per run (3 runs a day = up to 36 posts)
MAX_PUSH_PER_RUN = 5    # max app notifications per run (Telegram is not affected)

JOB_WORDS = [
    "recruitment", "vacancy", "vacancies", "notification", "apply",
    "posts", "hiring", "jobs", "bharti", "walk-in", "walk in",
    "online form", "application", "openings",
]
RESULT_WORDS = [
    "result", "admit card", "answer key", "hall ticket", "merit list",
    "cut off", "cutoff", "exam date", "exam schedule", "scorecard",
]
NOISE = ["layoff", "laid off", "protest", "scam", "arrested", "fake",
         "lottery", "bhagyathara", "satta", "matka", "dream11", "teer"]

# Exams of other states: skipped so the channel stays useful for Odisha
OTHER_STATES = [
    "rajasthan", "rssb", "rpsc", "rsmssb", "kerala", "kpsc", "bihar", "bpsc",
    "bssc", "uttar pradesh", "up police", "upsssc", "uppsc", "upessc", "up prt",
    "telangana", "tg ssc", "tspsc", "ts ", "andhra", "appsc", "ap ssc",
    "karnataka", "tamil nadu", "tnpsc", "maharashtra", "mpsc", "gujarat",
    "gpsc", "gsssb", "punjab", "ppsc", "haryana", "hssc", "hpsc",
    "west bengal", "wbpsc", "wbssc", "jharkhand", "jssc", "jpsc",
    "chhattisgarh", "cgpsc", "madhya pradesh", "mppsc", "mpesb",
    "dsssb", "du sol", "himachal", "hpsc", "uttarakhand", "ukssc", "assam police",
]

ODISHA = ["odisha", "odia", "ossc", "opsc", "osssc", "otet", "osstet",
          "bhubaneswar", "cuttack", "rourkela", "berhampur", "sambalpur",
          "balasore", "puri", "ohpc", "opgc", "omc ", "ocac", "aiims bhubaneswar",
          "odisha police", "chse", "bse odisha", "utkal", "ravenshaw"]
CENTRAL = ["ssc", "upsc", "rrb", "railway", "indian army", "agniveer", "navy",
           "air force", "drdo", "isro", "bel ", "bhel", "ntpc", "ongc", "iocl",
           "gail", "sail", "coal india", "nhpc", "aiims", "esic", "epfo",
           "cisf", "crpf", "bsf", "itbp", "ssb", "assam rifles", "india post",
           "fci", "kvs", "nvs", "ctet", "nta", "psu", "central government"]
BANKS = ["ibps", "sbi", "rbi", "nabard", "sebi", "lic ", "bank of", "bank recruitment",
         "union bank", "canara", "indian bank", "uco bank", "odisha gramya"]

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
        "must": ODISHA,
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
        "exclude": RESULT_WORDS + NOISE + OTHER_STATES,
        "must": CENTRAL,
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
        "exclude": RESULT_WORDS + NOISE + OTHER_STATES,
        "must": BANKS,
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
        "exclude": RESULT_WORDS + NOISE,
        "must": ODISHA + ["fresher", "off campus", "walk-in", "walk in", "pan india"],
        "private": True,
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
        "exclude": NOISE + OTHER_STATES,
        "must": ODISHA + CENTRAL + BANKS,
    },
]
