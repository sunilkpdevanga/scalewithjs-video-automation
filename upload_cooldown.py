"""Avoid CPU renders while YouTube has explicitly rejected channel uploads.

Only an authenticated production run may supply a cooldown marker. Its
GitHub-recorded creation time is the clock; never trust a timestamp from
an uploaded JSON file. No paid services or changes to publication gates.
"""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess

MARKER = "youtube-channel-upload-limit"
COOLDOWN = timedelta(hours=24)
# Incident 51918780638 predates structured markers. Its confirmed YouTube
# uploadLimitExceeded response was recorded by 08:13:17 UTC on Dec 26.
# This seed automatically expires; subsequent incidents use artifact metadata.
INITIAL_REJECTION = datetime(2026, 12, 26, 8, 13, 17, tzinfo=timezone.utc)


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("GitHub timestamp missing timezone")
    return parsed


def active_until(now, artifacts, repo, get_run, initial=INITIAL_REJECTION):
    """Return the latest active deadline or None. Ignore untrusted markers."""
    now = now.astimezone(timezone.utc)
    until = initial + COOLDOWN if initial and initial <= now < initial + COOLDOWN else None
    for artifact in artifacts:
        if artifact.get("name") != MARKER or artifact.get("expired") is not False:
            continue
        source = artifact.get("workflow_run") or {}
        if (source.get("head_branch") != "main" or not source.get("repository_id")
                or source.get("repository_id") != source.get("head_repository_id")
                or not source.get("id")):
            continue
        created = timestamp(artifact["created_at"])
        deadline = created + COOLDOWN
        if created > now or deadline <= now:
            continue
        run = get_run(source["id"])
        if (run.get("id") != source["id"] or run.get("path") != ".github/workflows/autonomous.yml"
                or run.get("head_branch") != "main" or run.get("run_attempt") != 1
                or run.get("event") not in {"schedule", "push", "workflow_dispatch"}
                or (run.get("head_repository") or {}).get("full_name") != repo
                or (run.get("repository") or {}).get("full_name") != repo):
            continue
        until = max(until, deadline) if until else deadline
    return until


def check(env, now=None):
    """Read production markers before dependency setup/inference.

    If the GitHub API fails, fail closed rather than spend CPU on a video
    whose upload eligibility is not known.
    """
    now = now or datetime.now(timezone.utc)
    repo = env["GITHUB_REPOSITORY"]
    base = f"repos/{repo}/actions"

    def api(route, paginate=False):
        args = ["gh", "api"]
        if paginate:
            args += ["--paginate", "--slurp"]
        return json.loads(subprocess.check_output([*args, route], text=True, timeout=45))

    if INITIAL_REJECTION <= now < INITIAL_REJECTION + COOLDOWN:
        until = INITIAL_REJECTION + COOLDOWN
    else:
        pages = api(f"{base}/artifacts?name={MARKER}&per_page=100", paginate=True)
        artifacts = [item for page in pages for item in page["artifacts"]]
        until = active_until(now, artifacts, repo, lambda i: api(f"{base}/runs/{i}"))
    if until:
        message = ("YouTube channel upload limit cooldown until "
                   f"{until.isoformat()} (UTC). Skipping generation; no video uploaded.")
        print(f"::notice::{message}")
        with open(env["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(f"### Upload cooldown\n{message}\n")
    with open(env["GITHUB_OUTPUT"], "a") as output:
        output.write(f"allowed={'false' if until else 'true'}\n")
    return until


def defer(env, record, now=None):
    """Persist a tiny diagnostic marker, not another copy of the video."""
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    deadline = now + COOLDOWN
    marker = dict(reason="uploadLimitExceeded", run_id=env["GITHUB_RUN_ID"],
                  artifact_id=record["artifact_id"], sha256=record["sha256"],
                  rejected_at=now.isoformat(), retry_after=deadline.isoformat())
    Path("youtube-upload-limit.json").write_text(json.dumps(marker, indent=2))
    message = ("YouTube declined the upload: channel daily upload limit. No video ID "
               f"was issued. Generation resumes on an eligible slot after {deadline.isoformat()} (UTC).")
    print(f"::warning::{message}")
    with open(env["GITHUB_STEP_SUMMARY"], "a") as summary:
        summary.write(f"### Publication deferred\n{message}\n"
                      f"[Audited video artifact](https://github.com/{env['GITHUB_REPOSITORY']}"
                      f"/actions/runs/{env['GITHUB_RUN_ID']}/artifacts/{record['artifact_id']})\n")
    with open(env["GITHUB_OUTPUT"], "a") as output:
        output.write("upload_deferred=true\n")


if __name__ == "__main__":
    check(os.environ)
