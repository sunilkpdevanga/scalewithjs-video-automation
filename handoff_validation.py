"""Read-only regression of the most recent failed publication handoff.

Never calls YouTube or changes a run. The audit trusts only byte-identical
artifacts from this repository and records original release-window checks.
An absent/expired candidate is explicitly reported, not treated as a replay.
"""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile

from daily_publish import CHANNEL, IST, datetime, validate_release, verify_source
from catalog_engine import verify_catalog_episode
from youtube_stage import REPO, api, extract_review
from audit_video import audit
from render import verify


def failed_handoff(run,jobs):
    if (run.get("path")!=".github/workflows/autonomous.yml"
            or run.get("head_repository",{}).get("full_name")!=REPO
            or run.get("head_branch")!="main" or run.get("run_attempt")!=1
            or run.get("conclusion")!="failure"
            or run.get("event") not in ("workflow_dispatch","schedule","push")):
        return False
    render=next((j for j in jobs if j["name"].split(" / ")[-1]=="3. Merge, encode and audit video"
                 and j.get("conclusion")=="success" and
                 (not j.get("steps") or any(s["name"]=="Render and audit candidate" and s.get("conclusion")=="success"
                                            for s in j["steps"]))),{})
    publish=next((j for j in jobs if j["name"]=="4. Public YouTube upload and email"),{})
    steps={s["name"]:s.get("conclusion") for s in publish.get("steps",[])}
    if (render.get("conclusion")=="success" and publish.get("conclusion")=="failure"
            and steps.get("Validate audited render from this run")=="failure"
            and steps.get("Publish the audited video on ScaleWithJS")=="skipped"):
        return publish
    return False


def find_candidate():
    runs=json.loads(api("actions/workflows/autonomous.yml/runs?branch=main&status=failure&per_page=10"))["workflow_runs"]
    for run in runs:
        jobs=json.loads(api(f"actions/runs/{run['id']}/jobs?per_page=100"))["jobs"]
        job=failed_handoff(run,jobs)
        if not job:continue
        artifacts=json.loads(api(f"actions/runs/{run['id']}/artifacts?per_page=100"))["artifacts"]
        good=[a for a in artifacts if not a["expired"] and a["name"]==f"ScaleWithJS-HD-{run['id']}-1" and 0<a["size_in_bytes"]<=400_000_000]
        if len(good)==1:
            return run,job,good[0]
    return None


def replay(run,job,artifact):
    data=api(f"actions/artifacts/{artifact['id']}/zip")
    if hashlib.sha256(data).hexdigest()!=artifact["digest"].removeprefix("sha256:"):
        raise ValueError("Artifact ZIP digest mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/"approved"
        with ZipFile(BytesIO(data)) as z:
            extract_review(z,folder,scheduled=True)
        review=json.loads((folder/"review.json").read_text())
        topic=review["topic"];digest=review["sha256"]
        # Identical release checks, but strictly no upload. Original time is
        # used because this is a historical regression, not authorization now.
        at=datetime.fromisoformat(job["completed_at"].replace("Z","+00:00")).astimezone(IST)
        record=dict(slot=topic["slot"],episode=topic,channel=CHANNEL,visibility="public",
                    title=topic["title"],description=topic["description"],sha256=digest,
                    source=run["head_sha"],artifact_id=str(artifact["id"]))
        validate_release(record,at)
        verify_source(run,record,folder,slot_request=run["event"]=="push")
        verify_catalog_episode(topic,json.loads((folder/"trend-evidence.json").read_text()),at.timestamp())
        audit(folder)
        if verify(folder)!=digest:raise ValueError("Artifact MP4 digest mismatch after replay")
        rows=json.loads((folder/"semantic-master.json").read_text())
        checked=[r for r in rows if not r.get("diagnostic_only")]
        return dict(status="passed",source_run=run["id"],artifact_id=artifact["id"],
                    sha256=digest,comparisons=len(checked),
                    review_required=sum(bool(r["review_required"]) for r in checked),publication=False)


def main():
    candidate=find_candidate()
    result=replay(*candidate) if candidate else dict(status="no_available_failed_handoff",publication=False)
    print(json.dumps(result,indent=2),flush=True)
    Path("handoff-validation.json").write_text(json.dumps(result,indent=2))


if __name__=="__main__":main()
