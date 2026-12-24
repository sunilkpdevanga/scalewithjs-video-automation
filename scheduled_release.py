"""Release a reviewed artifact while its own Actions run is still open."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from daily_publish import IST, datetime, validate, verify_source, publish, YouTube
from youtube_stage import REPO, api, download

FOLDER = Path("approved")
RECORD = Path("verified-record.json")


def context(env):
    if (env["GITHUB_REPOSITORY"] != REPO or env["GITHUB_EVENT_NAME"] != "schedule"
            or env["GITHUB_REF"] != "refs/heads/main" or env["GITHUB_RUN_ATTEMPT"] != "1"):
        raise ValueError("Only first-attempt main schedules can publish")
    return env["GITHUB_SHA"], env["ARTIFACT_ID"], env["GITHUB_RUN_ID"]


def approved(commit, source, artifact, now):
    if [p["sha"] for p in commit["parents"]] != [source] or len(commit["files"]) != 1:
        raise ValueError("Main changed before review")
    change = commit["files"][0]
    slot = now.strftime("%Y-%m-%d-") + os.environ["SLOT_HOUR"]
    name = "reviews/" + slot + ".json"
    if change["filename"] != name or change["status"] != "added":
        raise ValueError("Expected one new review for this slot")
    if subprocess.check_output(["git", "log", "-1", "--format=%H", source, "--", name]):
        raise ValueError("Slot previously used")
    blob = json.loads(api("git/blobs/" + change["sha"]))
    record = validate(json.loads(base64.b64decode(blob["content"])), now)
    if (record["source"] != source or record["artifact_id"] != artifact
            or record["slot"] != slot or "episode" not in record):
        raise ValueError("Wrong review")
    return record


def review(env):
    source, artifact, run_id = context(env)
    for _ in range(40):
        commit = json.loads(api("commits/main"))
        if commit["sha"] != source:
            record = approved(commit, source, artifact, datetime.now(IST))
            run = download(artifact, record["sha256"], FOLDER, scheduled=True, active_id=run_id)
            verify_source(run, record, FOLDER)
            RECORD.write_text(json.dumps(record))
            return
        time.sleep(15)
    raise TimeoutError("No review in ten minutes. No upload.")


if __name__ == "__main__":
    if sys.argv[1] == "check":
        review(os.environ)
    elif sys.argv[1] == "publish":
        source, artifact, _ = context(os.environ)
        record = validate(json.loads(RECORD.read_text()), datetime.now(IST))
        if record["source"] != source or record["artifact_id"] != artifact:
            raise ValueError("Artifact changed")
        video = publish(FOLDER, record, YouTube())
        url = "https://www.youtube.com/shorts/" + video
        print("Public visibility confirmed", url)
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"video_id={video}\n")
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(f"[Public Short]({url})\n")
