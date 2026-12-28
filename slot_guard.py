"""Check the trigger window. The channel upload check owns deduplication."""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
import subprocess

from episode_generator import IST, run_slot, SLOTS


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


def current_slot(now):
    local = now.astimezone(IST)
    for hour in SLOTS.values():
        start = local.replace(hour=hour, minute=0, second=0, microsecond=0)
        if start <= local < start + timedelta(hours=2):
            return start.strftime("%Y-%m-%d-%H")
    raise ValueError("No open IST slot")


def overlapping_run(current,runs):
    """Return the earlier production run that was active when this was created."""
    def stamp(value):
        return datetime.fromisoformat(value.replace("Z","+00:00"))
    trigger=stamp(current["created_at"])
    for run in runs:
        if (run.get("id")==current["id"] or run.get("head_branch")!="main"
                or run.get("event") not in {"schedule","push","workflow_dispatch"}
                or not run.get("run_started_at") or stamp(run["created_at"])>=trigger):
            continue
        # Regression pushes have a separate concurrency group and cannot publish.
        if run["event"]=="push" and (run.get("display_title") or "").lower().startswith("[render-check]"):
            continue
        # Concurrency serializes the two runs. A prior run may now be completed,
        # but if it was active at the new trigger time, don't render a backlog.
        if stamp(run["run_started_at"])<=trigger and (
                run.get("status")!="completed" or stamp(run["updated_at"])>trigger):
            return run["id"]
    return None

def backup_blocker(slot, current, runs, jobs):
    """A backup may replace a missing trigger or one confirmed pre-upload failure."""
    start=datetime.strptime(slot,"%Y-%m-%d-%H").replace(tzinfo=IST)
    for run in runs:
        if run["id"]==current["id"] or run.get("head_branch")!="main":
            continue
        if run.get("event") not in {"schedule","push","workflow_dispatch"}:
            continue
        if run["event"]=="push" and (run.get("display_title") or "").lower().startswith("[render-check]"):
            continue
        created=datetime.fromisoformat(run["created_at"].replace("Z","+00:00"))
        if not start<=created<start+timedelta(hours=2):
            continue
        if (run["event"]!="schedule" or run.get("status")!="completed"
                or run.get("conclusion") not in {"failure","timed_out"}):
            return run["id"]
        report=jobs(run["id"])
        if not report["jobs"] or report["total_count"]!=len(report["jobs"]):
            return run["id"]
        for job in report["jobs"]:
            if "Public YouTube upload" in job["name"] and job["conclusion"]!="skipped":
                steps=[s for s in job.get("steps") or [] if s["name"]=="Publish the audited video on ScaleWithJS"]
                if not steps or any(s["conclusion"]!="skipped" for s in steps):
                    return run["id"]
    return None


def queued_while_busy(env,slot=None):
    if not env.get("GH_TOKEN"):return None
    base=f"repos/{env['GITHUB_REPOSITORY']}/actions"
    def api(route):
        return json.loads(subprocess.check_output(["gh","api",route],text=True,timeout=30))
    current=api(f"{base}/runs/{env['GITHUB_RUN_ID']}")
    runs=api(f"{base}/workflows/autonomous.yml/runs?branch=main&per_page=100")["workflow_runs"]
    if slot and env["GITHUB_EVENT_NAME"]=="push" and env.get("CHECK_ONLY")!="true":
        if len(runs)>=100 and all(datetime.fromisoformat(r["created_at"].replace("Z","+00:00"))>=datetime.strptime(slot,"%Y-%m-%d-%H").replace(tzinfo=IST) for r in runs):
            raise ValueError("Incomplete slot history")
        blocked=backup_blocker(slot,current,runs,lambda rid: api(f"{base}/runs/{rid}/jobs?per_page=100"))
        if blocked:
            return blocked
    return overlapping_run(current,runs)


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
        try:
            slot=run_slot(now,env)
        except ValueError as error:
            if str(error)!="Missed slot":
                raise
            print("Skipping expired schedule")
            return ""
        if Path(f"queue/slots/{slot}.txt").exists():
            print("Backup already requested for this slot. Skipping delayed schedule.")
            return ""
    elif event == "push":
        try:
            slot=current_slot(now)
        except ValueError:
            print("Skipping expired backup request")
            return ""
        validate_request(env,slot)
    else:
        raise ValueError("Unsupported trigger")
    return slot


if __name__ == "__main__":
    slot=identify(datetime.now(IST),os.environ)
    busy=slot and queued_while_busy(os.environ,slot)
    if busy:
        print(f"::notice::Production run {busy} blocks this trigger. Skipping queued run without generating.")
        slot=""
    print("Selected slot",slot or "none")
    with open(os.environ["GITHUB_OUTPUT"],"a") as output:
        print("slot="+slot,file=output)
