"""Offline workflow checks. Run before downloading models or installing Blender."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent
WORKFLOW = ROOT / ".github/workflows/cinematic-attempt.yml"


def steps(source):
    return re.split(r"(?m)(?=^      - (?:name|uses): )", source)


def only(blocks, marker):
    found = [i for i, block in enumerate(blocks) if marker in block]
    if len(found) != 1:
        raise ValueError(f"Expected one step containing {marker!r}, found {len(found)}")
    return found[0]


def verify(source):
    blocks = steps(source)
    plan = only(blocks, "- name: Prepare single narrated timeline")
    commands = blocks[plan]
    export = commands.index("export CHANNEL_UPLOADS=channel-uploads.json")
    for command in ("progress_runner.py director.py --topic candidate.json --prepare-only",
                    "progress_runner.py preflight_reserve.py"):
        if commands.index(command) <= export:
            raise ValueError("Channel history must be exported before either preparation path")
    uploads = [b if "uses: actions/upload-artifact@" in b else "" for b in blocks]
    prepared = only(uploads, "name: prepared-")
    finish = only(blocks, 'parallel_render.py finish --count "${{ needs.prepare.outputs.worker_count }}"')
    package = only(blocks, 'name: ScaleWithJS-HD-')
    if not plan < prepared < finish < package:
        raise ValueError("Invalid preparation, merge or package order")
    for index, gate in ((prepared, "steps.plan.outputs.ready == 'true'"),
                        (package, "steps.render.outputs.sha256 != ''")):
        if "uses: actions/upload-artifact@" not in blocks[index] or gate not in blocks[index]:
            raise ValueError("Missing successful artifact gate")
    if "actions/cache" in source or "if: steps.artifact.outputs.artifact-id != ''" not in source:
        raise ValueError("Unexpected history cache or missing receipt gate")


class WorkflowContract(unittest.TestCase):
    def test_channel_and_artifact_order(self):
        verify(WORKFLOW.read_text())

    def test_reject_missing_prerequisites(self):
        source = WORKFLOW.read_text()
        for token in ("export CHANNEL_UPLOADS=channel-uploads.json", "preflight_reserve.py",
                      "director.py --topic candidate.json --prepare-only",
                      "steps.plan.outputs.ready == 'true'", "steps.render.outputs.sha256 != ''"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                verify(source.replace(token, "removed"))
