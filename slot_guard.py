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
    if (git("rev-parse", "HEAD") != env["GITHUB_SHA"]
            or git("rev-list", "--parents", "-n", "1", "HEAD") != env["GITHUB_SHA"]+" "+before
            or git("diff", "--name-status", before, "HEAD") != "A\t"+path
            or Path(path).read_text().strip() != slot):
        raise ValueError("Expected one new slot request and no other changes")


def current_slot(now):
    local = now.astimezone(IST)
    for hour in range(0,24,2):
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

def queued_while_busy(env):
    if not env.get("GH_TOKEN"):return None
    base=f"repos/{env['GITHUB_REPOSITORY']}/actions"
    def api(route):
        return json.loads(subprocess.check_output(["gh","api",route],text=True,timeout=30))
    current=api(f"{base}/runs/{env['GITHUB_RUN_ID']}")
    runs=api(f"{base}/workflows/autonomous.yml/runs?branch=main&per_page=100")["workflow_runs"]
    return overlapping_run(current,runs)


def identify(now, env):
    event = env["GITHUB_EVENT_NAME"]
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
            # GitHub may deliver a cron several hours late. Claim only the
            # currently open two-hour slot; never render a backlog. The
            # serialized workflow checks the channel for this slot before
            # inference/rendering and checks it again before publication.
            slot=current_slot(now)
            print(f"::notice::Delayed GitHub schedule {env['CRON']} at "
                  f"{now.astimezone(IST).isoformat()}; using current IST slot {slot}")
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
    busy=queued_while_busy(os.environ)
    if busy:
        print(f"::notice::Previous production run {busy} was active at trigger time. Skipping queued run without generating.")
        slot=""
    else:
        slot = identify(datetime.now(IST),os.environ)
    print("Selected slot",slot or "none")
    with open(os.environ["GITHUB_OUTPUT"],"a") as output:
        print("slot="+slot,file=output)
