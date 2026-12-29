"""Validate and publish the audited artifact from the active daily Short run."""
import json
import os
from pathlib import Path
import sys

from daily_publish import CHANNEL, IST, datetime, validate_release, verify_source, publish, YouTube
from catalog_engine import verify_catalog_episode as verify_evidence
from youtube_stage import REPO, download
from release import UploadLimitExceeded
from upload_cooldown import defer

FOLDER = Path("approved")
RECORD = Path("verified-record.json")


def context(env):
    if (env["GITHUB_REPOSITORY"] != REPO or env["GITHUB_EVENT_NAME"] not in ("schedule", "workflow_dispatch", "push")
            or env["GITHUB_REF"] != "refs/heads/main" or env["GITHUB_RUN_ATTEMPT"] != "1"):
        raise ValueError("Only first-attempt main runs can publish")
    if env["GITHUB_EVENT_NAME"] == "push":
        from slot_guard import validate_request
        validate_request(env,env["VIDEO_SLOT"])
    return env["GITHUB_SHA"], env["ARTIFACT_ID"], env["GITHUB_RUN_ID"]


def require_topic_source(topic,evidence):
    # Every newly produced upload must have a known provenance. Legacy review
    # fixtures can still be inspected via the historical verifier, not uploaded.
    if topic.get("topic_source") not in {"trending","catalog_random"} or topic["topic_source"]!=evidence.get("topic_source"):
        raise ValueError("Missing or inconsistent uploaded topic source")


def prepare(env):
    source, artifact, run_id = context(env)
    digest = env["RENDER_SHA256"]
    run = download(artifact, digest, FOLDER, scheduled=True, active_id=run_id)
    from cinematic_policy import verify_folder
    verify_folder(FOLDER)
    if run["event"] != env["GITHUB_EVENT_NAME"]:
        raise ValueError("Trigger mismatch")
    topic = json.loads((FOLDER / "review.json").read_text())["topic"]
    record = dict(slot=env["VIDEO_SLOT"], episode=topic, channel=CHANNEL,
                  visibility="public", title=topic["title"], description=topic["description"],
                  sha256=digest, source=source, artifact_id=artifact)
    validate_release(record, datetime.now(IST), active_run=True)
    verify_source(run, record, FOLDER, slot_request=run["event"]=="push")
    evidence = json.loads((FOLDER / "trend-evidence.json").read_text())
    require_topic_source(topic,evidence)
    verify_evidence(topic, evidence, datetime.now(IST).timestamp())
    RECORD.write_text(json.dumps(record))


def publish_verified(env):
    source, artifact, _ = context(env)
    record = validate_release(json.loads(RECORD.read_text()), datetime.now(IST), active_run=True)
    if (record["source"] != source or record["artifact_id"] != artifact
            or record["sha256"] != env["RENDER_SHA256"]
            or record["slot"] != env["VIDEO_SLOT"]):
        raise ValueError("Artifact changed")
    from cinematic_policy import verify_folder
    verify_folder(FOLDER)
    evidence=json.loads((FOLDER/"trend-evidence.json").read_text())
    require_topic_source(record["episode"],evidence)
    verify_evidence(record["episode"],evidence,datetime.now(IST).timestamp())
    try:
        video = publish(FOLDER, record, YouTube())
    except UploadLimitExceeded:
        defer(env, record)
        return None
    from episode_policy import watch_url
    kind=record["episode"].get("format","short")
    url=watch_url(video,kind)
    thumb_path=FOLDER/"thumbnail-upload.json"
    thumbnail=json.loads(thumb_path.read_text()).get("status","unconfirmed") if thumb_path.is_file() else "unconfirmed"
    print("Public visibility confirmed", url)
    with open(env["GITHUB_OUTPUT"], "a") as output:
        output.write(f"video_id={video}\nvideo_format={kind}\nthumbnail_status={thumbnail}\n")
    with open(env["GITHUB_STEP_SUMMARY"], "a") as summary:
        summary.write(f"[Public {kind}]({url})\nCustom thumbnail: {thumbnail}.\n")
        if thumbnail!="accepted":
            summary.write("Use thumbnail.jpg from the verified artifact to update this existing video in Studio. Do not reupload.\n")
    return video


if __name__ == "__main__":
    if sys.argv[1] == "check":
        prepare(os.environ)
    elif sys.argv[1] == "publish":
        publish_verified(os.environ)
    else:
        raise ValueError("Unknown command")
