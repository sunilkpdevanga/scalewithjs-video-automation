"""Bounded same-run retry: don't start an expensive fallback near release expiry."""
import os
import re
from datetime import datetime,timedelta
from episode_generator import IST

def retry_slot(slot,now):
    match=re.fullmatch(r"(\d{4}-\d{2}-\d{2}-\d{2})(?:-manual-[1-9][0-9]*)?",slot)
    if not match:raise ValueError("Missing original slot")
    start=datetime.strptime(match[1],"%Y-%m-%d-%H").replace(tzinfo=IST)
    # The existing 4-hour release window remains unchanged. Leave at least
    # 90 minutes for another CPU render, final audit and upload.
    return slot if start<=now<start+timedelta(hours=2,minutes=30) else ""

def retry_identity(env,receipt):
    slot=env["ORIGINAL_SLOT"]
    excluded=env["EXCLUDED_ID"]
    if not slot or not excluded:
        import json
        data=json.loads(receipt.read_text())
        if (data["run"]!=env["GITHUB_RUN_ID"] or data["sha"]!=env["GITHUB_SHA"]
                or (slot and slot!=data["slot"]) or (excluded and excluded!=data["id"])):
            raise ValueError("Inconsistent primary retry evidence")
        slot,excluded=data["slot"],data["id"]
    if not re.fullmatch(r"cat-[0-9]{7}",excluded):
        raise ValueError("Missing original catalog ID")
    return slot,excluded

if __name__=="__main__":
    from pathlib import Path
    original,excluded=retry_identity(os.environ,Path("retry-input/retry.json"))
    slot=retry_slot(original,datetime.now(IST))
    if not slot:print("::notice::No time for a bounded fallback in the original release window.")
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        print("slot="+slot,file=f)
        print("excluded_id="+excluded,file=f)
