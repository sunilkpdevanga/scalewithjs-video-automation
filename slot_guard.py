"""Resolve a trigger without expiring delayed work. The channel upload check owns deduplication."""
import json
import os
import re
from datetime import datetime
from pathlib import Path
import subprocess

from episode_generator import IST, run_slot, scheduled_slot, SLOTS


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def validate_request(env, slot):
    if env["GITHUB_REF"] != "refs/heads/main" or env["GITHUB_RUN_ATTEMPT"] != "1":
        raise ValueError("Request must run once on main")
    before = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())["before"]
    path = f"queue/slots/{slot}.txt"
    # Protected main may receive either a squash or a two-parent PR merge.
    # Compare the entire resulting tree against the previous main tip.
    head = git("rev-parse", "HEAD")
    lineage = git("rev-list", "--parents", "-n", "1", "HEAD").split()
    if (head != env["GITHUB_SHA"] or len(lineage) not in (2, 3)
            or lineage[:2] != [head, before]
            or git("diff", "--name-status", before, "HEAD") != "A\t"+path
            or Path(path).read_text().strip() != slot):
        raise ValueError("Expected one new slot request and no other changes")


def request_slot(now,env):
    # Read the requested slot from the exact commit, never from the runner clock.
    path=git("diff","--name-only","HEAD^1","HEAD")
    match=re.fullmatch(r"queue/slots/(\d{4}-\d{2}-\d{2}-\d{2})[.]txt",path)
    if not match:
        raise ValueError("Expected a single dated slot request")
    slot=match[1]
    start=datetime.strptime(slot,"%Y-%m-%d-%H").replace(tzinfo=IST)
    if start.hour not in SLOTS.values() or start>now:
        raise ValueError("Invalid or future backup slot")
    validate_request(env,slot)
    return slot


def trigger_time(now,env):
    # Use creation time even when the run waits behind another production run.
    if not env.get("GH_TOKEN"):
        return now
    route=f"repos/{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}"
    value=subprocess.check_output(["gh","api",route,"--jq",".created_at"],text=True,timeout=30)
    return datetime.fromisoformat(value.strip().replace("Z","+00:00"))


def backup_blocker(slot, current, runs, jobs):
    """A backup may replace a missing trigger or one confirmed pre-upload failure."""
    for run in runs:
        if run["id"]==current["id"] or run.get("head_branch")!="main":
            continue
        if run.get("event")!="schedule":
            continue
        cron=(run.get("display_title") or "").removeprefix("IST slot ")
        created=datetime.fromisoformat(run["created_at"].replace("Z","+00:00"))
        if cron not in SLOTS or scheduled_slot(created,cron)!=slot:
            continue
        # Production runs are serialized. A successful workflow may have
        # produced nothing. The channel check handles confirmed publications.
        if run.get("status")!="completed" or run.get("conclusion")=="success":
            continue
        report=jobs(run["id"])
        if not report["jobs"] or report["total_count"]!=len(report["jobs"]):
            return run["id"]
        for job in report["jobs"]:
            if "Public YouTube upload" in job["name"] and job["conclusion"]!="skipped":
                steps=[s for s in job.get("steps") or [] if s["name"]=="Publish the audited video on ScaleWithJS"]
                if not steps or any(s["conclusion"]!="skipped" for s in steps):
                    return run["id"]
    return None


def uncertain_upload(env,slot):
    if env["GITHUB_EVENT_NAME"]!="push" or env.get("CHECK_ONLY")=="true" or not env.get("GH_TOKEN"):
        return None
    base=f"repos/{env['GITHUB_REPOSITORY']}/actions"
    def api(route):
        return json.loads(subprocess.check_output(["gh","api",route],text=True,timeout=30))
    current=api(f"{base}/runs/{env['GITHUB_RUN_ID']}")
    runs=api(f"{base}/workflows/autonomous.yml/runs?branch=main&per_page=100")["workflow_runs"]
    if len(runs)>=100 and all(datetime.fromisoformat(r["created_at"].replace("Z","+00:00"))>=datetime.strptime(slot,"%Y-%m-%d-%H").replace(tzinfo=IST) for r in runs):
        raise ValueError("Incomplete slot history")
    return backup_blocker(slot,current,runs,lambda rid: api(f"{base}/runs/{rid}/jobs?per_page=100"))


def identify(now, env):
    event = env["GITHUB_EVENT_NAME"]
    if event=="push" and env.get("CHECK_ONLY")=="true":
        # This is a test artifact. The publish job blocks all render-check pushes.
        return run_slot(now,dict(env,GITHUB_EVENT_NAME="workflow_dispatch"))
    if event == "workflow_dispatch":
        return run_slot(now,env)
    if event == "schedule":
        if env.get("CRON") not in SLOTS:
            raise ValueError("Unknown schedule")
        slot=run_slot(trigger_time(now,env),env)
    elif event == "push":
        slot=request_slot(now,env)
    else:
        raise ValueError("Unsupported trigger")
    return slot


if __name__ == "__main__":
    slot=identify(datetime.now(IST),os.environ)
    busy=slot and uncertain_upload(os.environ,slot)
    if busy:
        print(f"::notice::Check possible publication by run {busy} before retrying this slot.")
        slot=""
    print("Selected slot",slot or "none")
    with open(os.environ["GITHUB_OUTPUT"],"a") as output:
        print("slot="+slot,file=output)
