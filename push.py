"""
Sends app notifications for newly posted jobs through Firebase Cloud
Messaging (HTTP v1). Reads new_jobs.json, written by bot.py in the same run.

  FCM_SERVICE_ACCOUNT_JSON   whole service account key file (GitHub secret)
  python push.py             send
  python push.py --check     ask Firebase to validate a message, send nothing
  DRY_RUN=1                  print the messages, contact nobody

Who gets a job: phones following the job's category topic AND at least one of
its qualification topics. A job that names no qualification goes to everyone
following its category. So the app must follow ALL qual_ topics when the user
skipped the qualification step or turned "Jobs for my qualification" off.
"""

import json
import os
import sys
from pathlib import Path

import requests

from config import MAX_PUSH_PER_RUN

NEW_JOBS = Path(__file__).parent / "new_jobs.json"
SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

CATEGORY_TOPIC = {
    "Odisha Govt Jobs": "cat_odisha", "Central Govt Jobs": "cat_central",
    "Bank Jobs": "cat_bank", "Private Jobs": "cat_private",
    "Results & Admit Cards": "cat_results",
}
QUAL_TOPIC = {
    "#10thPass": "qual_10th", "#12thPass": "qual_12th", "#ITI": "qual_iti",
    "#Diploma": "qual_diploma", "#Graduate": "qual_graduate", "#BTech": "qual_btech",
    "#PostGraduate": "qual_pg", "#Nursing": "qual_nursing", "#Medical": "qual_medical",
}


def condition_for(job: dict) -> str:
    cat = f"'{CATEGORY_TOPIC[job['category']]}' in topics"
    quals = [QUAL_TOPIC[q] for q in job.get("quals", [])]
    # FCM allows 5 topics in a condition: the category + 4 qualifications.
    # A job open to more than 4 is open to nearly all, so send it to the category.
    if not quals or len(quals) > 4:
        return cat
    return f"{cat} && (" + " || ".join(f"'{q}' in topics" for q in quals) + ")"


def message_for(job: dict) -> dict:
    # Data-only, so the app decides how to show it (quiet hours, language)
    return {
        "condition": condition_for(job),
        "data": {"job_id": job["id"], "title": job["title"][:200], "kind": job["kind"]},
        "android": {"priority": "HIGH", "ttl": "86400s"},
    }


def pick(jobs: list, cap: int) -> list:
    """At most cap jobs, taking one from each category in turn so that the
    first categories don't use up the whole allowance."""
    groups = {}
    for j in jobs:
        groups.setdefault(j["category"], []).append(j)
    out = []
    while groups and len(out) < cap:
        for cat in list(groups):
            if len(out) < cap:
                out.append(groups[cat].pop(0))
            if not groups[cat]:
                del groups[cat]
    return out


def send(session, project: str, message: dict, check: bool = False) -> bool:
    url = f"https://fcm.googleapis.com/v1/projects/{project}/messages:send"
    try:
        r = session.post(url, json={"message": message, "validate_only": check}, timeout=30)
    except requests.RequestException as e:
        print(f"  ! FCM request failed: {type(e).__name__}")
        return False
    if not r.ok:
        print(f"  ! FCM error {r.status_code}: {r.text[:300]}")
    return r.ok


def main() -> int:
    check = "--check" in sys.argv
    if check:
        jobs = [{"id": "test", "title": "Test", "kind": "Recruitment",
                 "category": "Odisha Govt Jobs", "quals": ["#Graduate"]}]
    else:
        jobs = json.loads(NEW_JOBS.read_text(encoding="utf-8")) if NEW_JOBS.exists() else []
    chosen = pick(jobs, MAX_PUSH_PER_RUN)
    print(f"{len(jobs)} new jobs, {len(chosen)} to push (limit {MAX_PUSH_PER_RUN})")

    if os.getenv("DRY_RUN") == "1":
        for j in chosen:
            print(json.dumps(message_for(j), ensure_ascii=False))
        return 0
    raw = os.getenv("FCM_SERVICE_ACCOUNT_JSON")
    if not raw:
        print("FCM_SERVICE_ACCOUNT_JSON is not set, so no push was sent.")
        return 1 if check else 0  # a test must not look fine without the key
    if not chosen:
        return 0

    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    try:
        info = json.loads(raw)
        creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
        session = AuthorizedSession(creds)
        results = [send(session, info["project_id"], message_for(j), check) for j in chosen]
    except (ValueError, KeyError):  # don't print details: they could hold the key
        print("FCM_SERVICE_ACCOUNT_JSON is not a valid service account key file.")
        return 1
    except GoogleAuthError as e:
        print(f"Google refused the service account key: {type(e).__name__}")
        return 1
    print(f"{'Validated' if check else 'Sent'} {sum(results)} of {len(results)}.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
