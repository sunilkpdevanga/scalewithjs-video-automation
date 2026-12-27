"""Generate 100 technology scripts and audit native Blender render frames."""
import argparse
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture import TAGS
from director import timeline, tokens
from episode_generator import KEYS, NAMES, compile_episode, validate
from world_plates import motion_plan, render_world_clip

SCRIPT_COUNT = 100
# Thirteen substantive products/workloads crossed with eight actual mechanisms.
# This avoids the old pattern of changing only a synthetic case identifier.
DOMAINS = (
    ("photo sharing", "smartphone", "photo", "image preview", "followers"),
    ("video conferencing", "laptop", "call", "meeting room", "participants"),
    ("online learning", "tablet", "lesson", "course page", "students"),
    ("game streaming", "processor", "game", "player session", "players"),
    ("inventory service", "database", "stock", "product quantity", "shoppers"),
    ("home networking", "router", "network", "configuration", "households"),
    ("security monitoring", "camera", "event", "motion alert", "operators"),
    ("wearable navigation", "smart glasses", "map", "route update", "travelers"),
    ("cloud computing", "server rack", "compute", "task result", "developers"),
    ("assistant application", "ai model", "query", "answer", "readers"),
    ("appointment booking", "smartphone", "appointment", "available time", "patients"),
    ("music catalog", "tablet", "catalog", "track metadata", "listeners"),
    ("document editing", "laptop", "document", "saved revision", "writers"),
)
MECHANISMS = {
    "jobs": ("The queue stores each task until a worker is free.",
             "A worker receives the message and processes it independently.",
             "The server records completion after the work succeeds.",
             "A failed job can return to the queue for retry."),
    "balance": ("The balancer compares available servers before forwarding incoming traffic.",
                "The router sends the request to a healthy server.",
                "The server returns a response through the same service.",
                "Health checks prevent requests from reaching unavailable servers."),
    "edge": ("The edge server stores content close to the requesting client.",
             "The router sends a request to the nearby edge cache.",
             "The cache returns a copy when its entry is valid.",
             "An expired entry requires a fetch from the origin."),
    "lock": ("A distributed lock coordinates requests that modify shared state.",
             "The server acquires the lock before modifying the shared record.",
             "Other workers wait until the lock holder releases access.",
             "A timeout protects the system from a lost lock holder."),
    "hit": ("The cache stores a copy of a previously requested result.",
            "The server checks the cache before querying the database.",
            "A valid cache entry returns data without another database read.",
            "Expiration prevents the service from retaining stale entries indefinitely."),
    "retry": ("The server detects a temporary failure and schedules a retry.",
              "The client waits longer after each successive failed attempt.",
              "The server returns a response when the dependency recovers.",
              "Random jitter spreads retry traffic across different time windows."),
    "replica": ("The primary database records changes and sends them to replicas.",
                "A read replica receives updates from the primary database.",
                "The server reads from a replica when stale results are acceptable.",
                "Recent writes may require a read from the primary database."),
    "limit": ("A rate limiter checks the number of requests per client.",
              "The server accepts traffic only within the configured allowance.",
              "Excess requests are rejected while accepted requests continue.",
              "The allowance restores gradually as the rate window advances."),
}
FPS = 24
SHOT_SECONDS = 3.2


def build_case(index):
    if type(index) is not int or not 0 <= index < SCRIPT_COUNT:
        raise ValueError("Regression case index must be between 0 and 99")
    variant = f"{index:03}"
    topology = tuple(NAMES)[index % len(NAMES)]
    concept = TAGS[topology][0]
    domain, subject, request, result, users = DOMAINS[index // len(NAMES)]
    if topology == "replica":
        subject = "database"
    mechanism = MECHANISMS[topology]
    fragment = f"The {subject} sends a {request} request through the {concept} service."
    lines = (
        fragment,
        f"The {domain} application must return each {result} to its users.",
        f"Many {users} access the service together during periods of heavy traffic.",
        mechanism[0], mechanism[1],
        f"The server checks each {request} request and protects the shared resources.",
        mechanism[2], mechanism[3],
        f"The {subject} receives the {result} when the server returns a response.",
        f"The {domain} service keeps {users} informed when a request needs more time.",
    )
    draft = dict(zip(KEYS, lines), title=f"{NAMES[topology]} for {domain}")
    episode = compile_episode(draft, topology, f"regression-{index:03}")
    validate(episode, [])

    words = tokens(fragment)
    step = (SHOT_SECONDS - 0.12) / max(1, len(words) - 1)
    cues = [(0, SHOT_SECONDS, [(i * step, i * step + 0.05, word)
                               for i, word in enumerate(words)])]
    rules = [dict(when=[" ".join(words)], shot="real_world", prop=subject,
                  active_prop=subject, subjects=[subject])]
    events = timeline(cues, SHOT_SECONDS, rules)
    if len(events) != 1 or events[0]["shot"] != "real_world":
        raise ValueError(f"Generated script {episode['id']} has no single grounded shot")
    offset = index * (SHOT_SECONDS + 0.1)
    event = events[0]
    event["continuity_id"]=f"regression-{index:03}"
    event["start"] += offset
    event["end"] += offset
    event["at"] += offset
    event["spoken"] = [[word, at + offset] for word, at in event["spoken"]]
    return dict(index=index, variant=variant, topology=topology, subject=subject,
                episode=episode, script=" ".join(beat[2] for beat in episode["scenes"]),
                narration=fragment, event=event)


def full_events(cases):
    """Time every sentence in all scripts for a complete render rehearsal.
    Uses explicit synthetic speech timing; no claim of synthesized TTS.
    """
    import re
    from tech_scenes import SETS
    offset=0.
    for case in cases:
        for line in re.split(r"(?<=[.!?])\s+",case["script"]):
            words=tokens(line)
            if not words:
                continue
            duration=max(.75,len(words)*.23)
            terms=[term for term in SETS if " "+term+" " in " "+" ".join(words)+" "]
            active=terms[0] if terms else case["subject"]
            yield dict(shot="real_world",prop="media:"+active,subjects=list(set(terms+[active])),
                       start=offset,end=offset+duration,at=offset,continuity_id=case["event"]["continuity_id"],
                       spoken=[[w,offset+j*.23] for j,w in enumerate(words)])
            offset+=duration
        offset+=.1


def representative_events(cases):
    # Each independent episode takes the production adaptive storyboard path.
    # Never allow reaction state from a previous script to select its subject.
    from adaptive_storyboard import compile_episode as direct,validate_events
    for case in cases:
        events=direct([case["event"]],case["episode"])
        validate_events(events)
        yield events[0]

def run_regression(out, *, full=False, report_path=None):
    cases = [build_case(i) for i in range(SCRIPT_COUNT)]
    scripts = {case["script"] for case in cases}
    if len(scripts) != SCRIPT_COUNT:
        raise ValueError(f"Expected {SCRIPT_COUNT} distinct scripts, got {len(scripts)}")

    events = list(representative_events(cases)) if not full else list(full_events(cases))
    plan = list(motion_plan(events, FPS))
    for case in cases:
        phrase = " " + case["narration"].casefold() + " "
        if not any(" " + tag.casefold() + " " in phrase for tag in TAGS[case["topology"]]):
            raise ValueError(f"Narration does not describe {case['topology']}")
        cuts = [shot for shot in plan if shot.get("continuity_id")==case["event"]["continuity_id"]]
        if not cuts or not any(shot.get("words") for shot in cuts):
            raise ValueError(f"Narration did not map to a Blender shot: {case['episode']['id']}")
    if len({case["episode"]["id"] for case in cases}) != SCRIPT_COUNT:
        raise ValueError("Script identifiers are not unique")

    if full:
        render_world_clip(out,events,fps=FPS,records={})
    else:
        render_world_clip(out, events, fps=FPS, records={},
                          native_preview="midpoint", native_preview_only=True)
    audit_path = out / "world-plates" / "semantic-audit.json"
    comparisons = json.loads(audit_path.read_text())
    if not full and len(comparisons) != len(plan):
        raise ValueError(f"Expected {len(plan)} rendered-frame comparisons, got {len(comparisons)}")
    flagged = sum(row["review_required"] for row in comparisons)
    if report_path:
        import shutil
        report_path.parent.mkdir(parents=True,exist_ok=True)
        report_path.write_text(json.dumps(dict(scripts=len(scripts),rendered=len(plan),review_required=flagged,cases=comparisons),indent=2))
        if not full:
            shutil.copyfile(out/"world-plates"/"native-preview.mp4",report_path.with_suffix(".mp4"))
    if flagged > max(1,len(comparisons)//10):
        raise ValueError(f"{flagged} rendered frames failed narration-semantic checks")
    return dict(scripts=len(scripts), mode="full-script" if full else "representative-midpoint",
                distinct_workloads=len({case["episode"]["title"] for case in cases}),
                rendered=len(plan), evaluated=len(comparisons),
                review_required=flagged, cases=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Optional JSON report destination")
    parser.add_argument("--full", action="store_true", help="Render every sentence of all 100 scripts (expensive)")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="video-regression-100-") as folder:
        report = run_regression(Path(folder),full=args.full,report_path=args.report)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2))
        print(f"100 distinct scripts, {report['mode']} render and narration comparison; "
              f"{report['review_required']} frames flagged for review across {len(NAMES)} topologies.")


if __name__ == "__main__":
    main()
