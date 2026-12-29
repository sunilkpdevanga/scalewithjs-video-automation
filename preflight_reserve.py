"""Bounded authored reserve search using actual native Blender preflight.

No full render or publication here. Never retry arbitrary program failures,
reuse a rejected catalog ID, or extend the hosted preparation deadline.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

MAX_CANDIDATES=3
TOTAL_SECONDS=1200
CANDIDATE_SECONDS=720
MIN_REMAINING=120
REJECTED=78

def prepare(slot,excluded,*,run=None,generate=None,clock=time.monotonic,eligible=None):
    from episode_generator import NoFreshStory, IST
    from datetime import datetime
    from fallback_slot import retry_slot
    if run is None:
        run=lambda seconds:subprocess.run(["timeout","--kill-after=15s",str(seconds)+"s",
            sys.executable,"-u","progress_runner.py","director.py","--topic","candidate.json",
            "--prepare-only"],check=False).returncode
    if generate is None:
        from episode_generator import generate
    if eligible is None:eligible=lambda:bool(retry_slot(slot,datetime.now(IST)))
    failed=list(dict.fromkeys(excluded))
    deadline=clock()+TOTAL_SECONDS
    ledger=[]
    rejected_dir=Path("rejected-preflights")
    if Path("output").exists() or rejected_dir.exists():
        raise ValueError("Reserve preparation requires a fresh output directory")
    def record():
        rejected_dir.mkdir(exist_ok=True)
        (rejected_dir/"attempts.json").write_text(json.dumps(ledger,indent=2))
    for attempt in range(MAX_CANDIDATES):
        remaining=int(deadline-clock())
        if remaining<MIN_REMAINING or not eligible():break
        if attempt:
            # Use the authored reserve only; no model inference or paid service.
            os.environ["CATALOG_AUTHORED_ONLY"]="true"
            try:generate(slot,failed,mode="random")
            except NoFreshStory:
                break
        candidate=json.loads(Path("candidate.json").read_text())
        cid=candidate["catalog_id"]
        if (candidate.get("slot")!=slot or not re.fullmatch(r"cat-[0-9]{7}",cid)
                or cid in failed or candidate.get("narration_source")!="authored_catalog"
                or candidate.get("topic_source")!="catalog_random"):
            raise ValueError("Invalid or repeated reserve candidate identity")
        if deadline-clock()<MIN_REMAINING or not eligible():break
        seconds=min(CANDIDATE_SECONDS,int(deadline-clock())-15)
        status=run(seconds)
        ledger.append(dict(catalog_id=cid,status=status))
        record()
        if status==0:
            if not (Path("output")/"prepared-state.json").is_file():
                raise ValueError("Successful preflight missing prepared state")
            state=json.loads((Path("output")/"prepared-state.json").read_text())
            if state["topic"]["catalog_id"]!=cid or state["topic"]["slot"]!=slot:
                raise ValueError("Prepared candidate identity mismatch")
            return 0,candidate
        # GNU timeout returns 124 when the candidate exceeds its allowance.
        if status not in (REJECTED,124):
            return status,None
        failed.append(cid)
        if Path("output").exists():
            Path("output").rename(rejected_dir/cid)
        print("::notice::Rejected or timed out reserve candidate "+cid+"; excluding it from this run.",flush=True)
    record()
    return REJECTED,None

if __name__=="__main__":
    slot=os.environ["VIDEO_SLOT"]
    excluded=json.loads(os.environ.get("FAILED_VISUAL_TOPICS","[]"))
    status,candidate=prepare(slot,excluded)
    if candidate:
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            print("catalog_id="+candidate["catalog_id"],file=f)
            print("topic_source="+candidate["topic_source"],file=f)
    sys.exit(status)
