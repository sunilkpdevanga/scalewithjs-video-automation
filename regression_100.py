"""Generate 100 technology scripts and audit native Blender render frames."""
import argparse
import json
import math
import string
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture import TAGS
from director import timeline, tokens
from episode_generator import KEYS, NAMES, compile_episode, validate
from world_plates import motion_plan, render_world_clip

SCRIPT_COUNT = 100
VARIANTS = tuple(a + b for a in string.ascii_lowercase for b in string.ascii_lowercase)
VISUAL_SUBJECTS = (
    "smartphone", "laptop", "tablet", "processor", "database",
    "router", "camera", "smart glasses", "server rack", "ai model",
)
FPS = 24
SHOT_SECONDS = 1.2


def build_case(index):
    if type(index) is not int or not 0 <= index < SCRIPT_COUNT:
        raise ValueError("Regression case index must be between 0 and 99")
    variant = VARIANTS[index]
    topology = tuple(NAMES)[index % len(NAMES)]
    concept = TAGS[topology][0]
    subject = VISUAL_SUBJECTS[(index // 10) % len(VISUAL_SUBJECTS)]
    if topology == "replica":
        subject = "database"
    draft = {
        key: f"{key} case{variant} begins when a user sends a request to the {concept} service."
        for key in KEYS
    }
    fragment = f"The {subject} shows case {variant} as {concept} moves data and changes its status."
    draft["hook"] = fragment
    draft["title"] = f"System design case {variant}"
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
    event["start"] += offset
    event["end"] += offset
    event["at"] += offset
    event["spoken"] = [[word, at + offset] for word, at in event["spoken"]]
    return dict(index=index, variant=variant, topology=topology, subject=subject,
                episode=episode, script=" ".join(beat[2] for beat in episode["scenes"]),
                narration=fragment, event=event)


def run_regression(out):
    cases = [build_case(i) for i in range(SCRIPT_COUNT)]
    scripts = {case["script"] for case in cases}
    if len(scripts) != SCRIPT_COUNT:
        raise ValueError(f"Expected {SCRIPT_COUNT} distinct scripts, got {len(scripts)}")

    events = [case["event"] for case in cases]
    plan = list(motion_plan(events, FPS))
    for case in cases:
        phrase = " " + case["narration"].casefold() + " "
        if not any(" " + tag.casefold() + " " in phrase for tag in TAGS[case["topology"]]):
            raise ValueError(f"Narration does not describe {case['topology']}")
        first = math.ceil(case["event"]["start"] * FPS)
        stop = math.ceil(case["event"]["end"] * FPS)
        cuts = [shot for shot in plan if first <= shot["first"] < stop]
        if not cuts or not any(shot.get("words") for shot in cuts):
            raise ValueError(f"Narration did not map to a Blender shot: {case['episode']['id']}")
    if len({case["episode"]["id"] for case in cases}) != SCRIPT_COUNT:
        raise ValueError("Script identifiers are not unique")

    render_world_clip(out, events, fps=FPS, records={},
                      native_preview="midpoint", native_preview_only=True)
    audit_path = out / "world-plates" / "semantic-audit.json"
    comparisons = json.loads(audit_path.read_text())
    if len(comparisons) != len(plan):
        raise ValueError(f"Expected {len(plan)} rendered-frame comparisons, got {len(comparisons)}")
    flagged = sum(row["review_required"] for row in comparisons)
    if flagged > SCRIPT_COUNT // 10:
        raise ValueError(f"{flagged} rendered frames failed narration-semantic checks")
    return dict(scripts=len(scripts), rendered=len(plan), evaluated=len(comparisons),
                review_required=flagged, cases=comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Optional JSON report destination")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="video-regression-100-") as folder:
        report = run_regression(Path(folder))
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2))
        print("100 distinct scripts rendered by Blender and compared with spoken narration; "
              f"{report['review_required']} frames flagged for review across {len(NAMES)} topologies.")


if __name__ == "__main__":
    main()
