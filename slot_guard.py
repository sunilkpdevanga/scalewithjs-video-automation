"""Only the first automatic run in a live IST window may render."""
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
    for hour in (8,13,20):
        start = local.replace(hour=hour, minute=0, second=0, microsecond=0)
        if start <= local < start + timedelta(hours=2):
            return start.strftime("%Y-%m-%d-%H")
    raise ValueError("No open IST slot")


def prior_run(runs, current, slot):
    start = datetime.strptime(slot,"%Y-%m-%d-%H").replace(tzinfo=IST)
    for run in runs:
        if str(run["id"]) == str(current) or run["event"] not in ("schedule","push"):
            continue
        title=run.get("display_title","")
        if run["event"]=="schedule" and title.startswith("IST slot "):
            if SLOTS.get(title[len("IST slot "):]) != start.hour:
                continue
        created = datetime.fromisoformat(run["created_at"].replace("Z","+00:00"))
        if (run["head_branch"] == "main" and start <= created < start+timedelta(hours=2)
                and run["status"] == "completed"):
            return run["id"]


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
            print("Skipping expired IST schedule",env["CRON"],now.astimezone(IST).isoformat())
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
    # Workflow concurrency serializes main runs, including the publication stage.
    url = f"repos/{env['GITHUB_REPOSITORY']}/actions/workflows/autonomous.yml/runs?branch=main&per_page=100"
    runs = json.loads(subprocess.check_output(["gh","api",url]))["workflow_runs"]
    if not any(str(r["id"]) == env["GITHUB_RUN_ID"] for r in runs):
        raise ValueError("Cannot confirm this run in Actions history")
    previous = prior_run(runs, env["GITHUB_RUN_ID"], slot)
    if previous:
        print(f"Skipping {slot}, already handled by run {previous}")
        return ""
    return slot


if __name__ == "__main__":
    slot = identify(datetime.now(IST),os.environ)
    print("Selected slot",slot or "none")
    with open(os.environ["GITHUB_OUTPUT"],"a") as output:
        print("slot="+slot,file=output)
