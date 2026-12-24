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
    if (env["GITHUB_REPOSITORY"] != REPO or env["GITHUB_EVENT_NAME"] not in ("schedule", "workflow_dispatch")
            or env["GITHUB_REF"] != "refs/heads/main" or env["GITHUB_RUN_ATTEMPT"] != "1"):
        raise ValueError("Only first-attempt main runs can publish")
    return env["GITHUB_SHA"], env["ARTIFACT_ID"], env["GITHUB_RUN_ID"]


def approved(commit, source, artifact, now):
    if [p["sha"] for p in commit["parents"]] != [source] or len(commit["files"]) != 1:
        raise ValueError("Main changed before review")
    change = commit["files"][0]
    slot = os.environ["VIDEO_SLOT"]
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
            if run["event"] != env["GITHUB_EVENT_NAME"]:
                raise ValueError("Trigger mismatch")
            verify_source(run, record, FOLDER)
            RECORD.write_text(json.dumps(record))
            return
        time.sleep(15)
    raise TimeoutError("No review in ten minutes. No upload.")


def instructions(env):
    from daily_publish import CHANNEL
    source, artifact, run_id = context(env)
    review = json.loads(Path("output/review.json").read_text())
    topic = review["topic"]
    slot = topic["slot"]
    if not slot.endswith("-manual-" + run_id):
        raise ValueError("Wrong manual slot")
    record = dict(slot=slot, episode=topic, channel=CHANNEL, visibility="public",
                  title=topic["title"], description=topic["description"],
                  sha256=review["sha256"], source=source, artifact_id=artifact,
                  audio_reviewed=True, visuals_reviewed=True, rights_checked=True,
                  metadata_reviewed=True)
    validate(record, datetime.now(IST))
    body = json.dumps(record).replace(chr(96), r"\u0060")
    with open(env["GITHUB_STEP_SUMMARY"], "a") as out:
        out.write(f"### Manual release approval\n[Download video](https://github.com/{REPO}/actions/runs/{run_id}/artifacts/{artifact}). "
                  "Watch the full video and check narration, visuals, captions, rights and metadata. "
                  "Only if all checks pass, copy the JSON below and "
                  f"[create reviews/{slot}.json](https://github.com/{REPO}/new/main?filename=reviews/{slot}.json) "
                  "on main in one commit within ten minutes of job 2 starting. Otherwise leave it unpublished.\n"
                  f"\n```json\n{body}\n```\n")


if __name__ == "__main__":
    if sys.argv[1] == "instructions":
        instructions(os.environ)
    elif sys.argv[1] == "check":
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
