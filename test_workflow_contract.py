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


class GenerationOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.base = dict(
            MODE="auto", PREPARE_RESULT="success", WORLD_RESULT="success",
            GENERATE_RESULT="success", READY="true", CANDIDATE_READY="true",
            REJECTED="false", WORLD_REQUIRED="true", FALLBACK_CANDIDATE="true",
            SLOT="2026-12-28-08", CATALOG_ID="cat-0000001", TOPIC_SOURCE="trending",
            ARTIFACT_ID="123", VIDEO_SHA256="a"*64, MEDIA_RUNTIME_SHA256="b"*64,
        )

    def state(self, **changes):
        from generation_outcome import classify
        return classify(dict(self.base, **changes))

    def rejection(self, **changes):
        state = dict(READY="", REJECTED="true", WORLD_RESULT="skipped",
                     GENERATE_RESULT="skipped", ARTIFACT_ID="", VIDEO_SHA256="",
                     MEDIA_RUNTIME_SHA256="")
        state.update(changes)
        return self.state(**state)

    def test_audited_artifact_is_only_pass(self):
        self.assertEqual(self.state().status, "PASSED")
        self.assertFalse(self.state().fallback_eligible)
        self.assertEqual(self.state(WORLD_REQUIRED="false", WORLD_RESULT="skipped").status, "PASSED")
        for field, value in (
            ("ARTIFACT_ID", ""), ("ARTIFACT_ID", "bad"), ("VIDEO_SHA256", ""),
            ("VIDEO_SHA256", "bad"), ("MEDIA_RUNTIME_SHA256", ""),
            ("READY", ""), ("REJECTED", "true"), ("WORLD_RESULT", "skipped"),
            ("CANDIDATE_READY", ""), ("SLOT", ""), ("CATALOG_ID", ""), ("TOPIC_SOURCE", "unknown"),
            ("WORLD_REQUIRED", ""), ("GENERATE_RESULT", "skipped"),
            ("GENERATE_RESULT", "failure"), ("PREPARE_RESULT", "failure"),
        ):
            with self.subTest(field=field, value=value):
                self.assertEqual(self.state(**{field: value}).status, "FAILED")

    def test_actual_52257325779_rejection_and_summary(self):
        from generation_outcome import summary
        result = self.rejection()
        self.assertEqual(result.status, "REJECTED")
        self.assertTrue(result.fallback_eligible)
        report = summary(self.base, result)
        self.assertIn("Primary candidate rejected — fallback required", report)
        self.assertIn("Verified video package: not verified", report)

    def test_rejection_cannot_start_unbound_or_nested_fallback(self):
        for field, value in (("FALLBACK_CANDIDATE", ""), ("CATALOG_ID", ""),
                             ("TOPIC_SOURCE", "unknown"), ("SLOT", ""),
                             ("MODE", "random")):
            with self.subTest(field=field):
                self.assertFalse(self.rejection(**{field: value}).fallback_eligible)
        reserve = self.rejection(MODE="random", PREPARE_RESULT="failure")
        self.assertEqual(reserve.status, "REJECTED")
        self.assertFalse(reserve.fallback_eligible)

    def test_native_or_final_audit_failure_can_recover_once(self):
        for field in ("WORLD_RESULT", "GENERATE_RESULT"):
            with self.subTest(field=field):
                result = self.state(ARTIFACT_ID="", **{field: "failure"})
                self.assertEqual(result.status, "FAILED")
                self.assertTrue(result.fallback_eligible)
        self.assertFalse(self.state(ARTIFACT_ID="", READY="", FALLBACK_CANDIDATE="",
                                    PREPARE_RESULT="failure").fallback_eligible)
        self.assertFalse(self.state(GENERATE_RESULT="failure").fallback_eligible)
        self.assertFalse(self.state(GENERATE_RESULT="").fallback_eligible)

    def test_intentional_skips_and_cancel_never_fallback(self):
        skipped = dict(READY="", CANDIDATE_READY="", FALLBACK_CANDIDATE="",
                       WORLD_RESULT="skipped", GENERATE_RESULT="skipped", ARTIFACT_ID="")
        self.assertEqual(self.state(**skipped).status, "SKIPPED")
        self.assertFalse(self.state(**skipped).fallback_eligible)
        self.assertEqual(self.state(**dict(skipped, CANDIDATE_READY="true")).status, "FAILED")
        self.assertEqual(self.state(WORLD_RESULT="cancelled", ARTIFACT_ID="").status, "SKIPPED")
        self.assertFalse(self.state(WORLD_RESULT="cancelled", ARTIFACT_ID="").fallback_eligible)

    def test_test_only_fixture_never_reports_production_pass(self):
        fixture = dict(TEST_ONLY="true", WORLD_RESULT="skipped", GENERATE_RESULT="skipped",
                       ARTIFACT_ID="", FIXTURE_ID="789")
        self.assertEqual(self.state(**fixture).reason, "test_only")
        self.assertEqual(self.state(**fixture).status, "SKIPPED")
        self.assertFalse(self.state(**fixture).fallback_eligible)
        self.assertEqual(self.state(**dict(fixture, FIXTURE_ID="")).status, "FAILED")

    def test_status_cli_writes_outputs_even_on_failure(self):
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        import os
        cases = [
            (dict(self.base), 0, "PASSED", False),
            (dict(self.base, ARTIFACT_ID=""), 1, "FAILED", True),
            (dict(self.base, READY="", REJECTED="true", WORLD_RESULT="skipped",
                  GENERATE_RESULT="skipped", ARTIFACT_ID=""), 0, "REJECTED", True),
        ]
        for env, code, status, eligible in cases:
            with self.subTest(status=status), TemporaryDirectory() as temp:
                env = dict(os.environ, **env)
                env.update(GITHUB_OUTPUT=str(Path(temp)/"output"), GITHUB_STEP_SUMMARY=str(Path(temp)/"summary"))
                process = subprocess.run([sys.executable, str(ROOT/"generation_outcome.py")],
                                         env=env, capture_output=True, text=True, check=False)
                self.assertEqual(process.returncode, code, process.stderr)
                self.assertIn("status="+status, Path(env["GITHUB_OUTPUT"]).read_text())
                self.assertIn("fallback_eligible="+str(eligible).lower(), Path(env["GITHUB_OUTPUT"]).read_text())
                self.assertIn("**"+status+"**", Path(env["GITHUB_STEP_SUMMARY"]).read_text())


class CallerOutcomeContract(unittest.TestCase):
    """Evaluate the actual checked-in caller conditions with synthetic GH contexts.

    The small expression subset here is only used for these trusted workflow
    expressions, not for scripts or user-provided text in production.
    """
    def setUp(self):
        self.caller = (ROOT/".github/workflows/autonomous.yml").read_text()

    def condition(self, job, primary="REJECTED", fallback="SKIPPED", **changes):
        from types import SimpleNamespace as NS

        def attempt(status, **extra):
            base = dict(generation_outcome=status, generation_reason="",
                        artifact="123" if status == "PASSED" else "",
                        fallback_eligible="true" if status in ("REJECTED", "FAILED") else "false",
                        topic_source="catalog_random", slot="slot", catalog_id="cat-1")
            base.update(extra)
            return NS(outputs=NS(**base), result="failure" if status == "FAILED" else "success")

        needs = NS(primary=attempt(primary, **changes.get("primary_outputs", {})),
                   fallback=attempt(fallback, **changes.get("fallback_outputs", {})))
        if "primary_result" in changes:
            needs.primary.result = changes["primary_result"]
        if "fallback_result" in changes:
            needs.fallback.result = changes["fallback_result"]
        inputs = NS(validate_only=changes.get("validate_only", False))
        github = NS(event_name=changes.get("event", "workflow_dispatch"),
                    run_attempt=changes.get("run_attempt", 1),
                    event=NS(head_commit=NS(message=changes.get("message", ""))))
        vars = NS(ZERO_SPEND_BUDGET_CONFIRMED=changes.get("zero_spend", "true"),
                  FREE_ACTIONS_CONFIRMED=changes.get("free_actions", "true"),
                  PAUSE_PUBLIC_SHORTS=changes.get("pause", "false"))
        block = self.caller.split("\n  "+job+":\n", 1)[1]
        expression = next(line.strip()[4:] for line in block.splitlines()
                          if line.strip().startswith("if: "))
        expression = re.sub(r"!(?!=)", " not ", expression.replace("&&", " and ").replace("||", " or ")).strip()
        return bool(eval(expression, {"__builtins__": {}},
                         dict(needs=needs, inputs=inputs, github=github, vars=vars,
                              always=lambda: True, cancelled=lambda: changes.get("cancelled", False),
                              startsWith=lambda a,b: a.casefold().startswith(b.casefold()))))

    def test_fallback_only_rejected_or_failed_with_bound_identity(self):
        for status in ("PASSED", "SKIPPED", "", "REJECTED", "FAILED"):
            with self.subTest(status=status):
                self.assertEqual(self.condition("fallback", primary=status), status in ("REJECTED", "FAILED"))
        for output in ("slot", "catalog_id", "topic_source", "fallback_eligible"):
            self.assertFalse(self.condition("fallback", primary_outputs={output: ""}))
        self.assertFalse(self.condition("fallback", primary_outputs={"artifact": "123"}))

    def test_publish_requires_audited_success_and_no_extra_fallback(self):
        for primary in ("PASSED", "REJECTED", "FAILED", "SKIPPED", ""):
            for fallback in ("PASSED", "REJECTED", "FAILED", "SKIPPED", ""):
                with self.subTest(primary=primary, fallback=fallback):
                    self.assertEqual(self.condition("publish", primary=primary, fallback=fallback),
                                     "PASSED" in (primary, fallback))
        self.assertFalse(self.condition("publish", primary="PASSED", primary_result="failure"))
        self.assertFalse(self.condition("publish", primary="PASSED", primary_outputs={"artifact": ""}))
        self.assertFalse(self.condition("publish", primary="REJECTED", primary_outputs={"artifact": "123"}))
        self.assertFalse(self.condition("publish", fallback="PASSED", fallback_result="failure"))
        self.assertFalse(self.condition("fallback", primary="PASSED"))

    def test_guards_and_validation_only(self):
        for guard in (dict(zero_spend="false"), dict(free_actions="false"), dict(pause="true"),
                      dict(run_attempt=2), dict(cancelled=True)):
            with self.subTest(guard=guard):
                self.assertFalse(self.condition("fallback", **guard))
                self.assertFalse(self.condition("publish", primary="PASSED", **guard))
        self.assertFalse(self.condition("fallback", event="pull_request"))
        self.assertFalse(self.condition("publish", primary="PASSED", validate_only=True))
        self.assertFalse(self.condition("publish", primary="PASSED", event="push", message="[render-check] full test"))
        self.assertTrue(self.condition("fallback", event="push", message="[render-check] full test"))
        self.assertFalse(self.condition("fallback", event="push", message="[render-check] offline"))
        self.assertTrue(self.condition("publish", primary="SKIPPED", event="pull_request",
                                       primary_outputs={"generation_reason": "test_only"}))
        self.assertFalse(self.condition("publish", primary="SKIPPED", event="pull_request"))

    def test_exhaustion_blocks_unverified_video_not_intentional_skip(self):
        self.assertTrue(self.condition("exhausted", primary="REJECTED", fallback="REJECTED"))
        self.assertFalse(self.condition("exhausted", primary="REJECTED", fallback="PASSED"))
        self.assertFalse(self.condition("exhausted", primary="SKIPPED"))
        self.assertTrue(self.condition("exhausted", primary="SKIPPED", validate_only=True))

    def test_reusable_job_reports_actual_results_and_preserves_evidence(self):
        attempt=WORKFLOW.read_text()
        self.assertIn("value: ${{ jobs.outcome.outputs.status }}", attempt)
        self.assertIn("needs: [prepare, world, generate]", attempt)
        self.assertIn("READY: ${{ needs.prepare.outputs.ready }}", attempt)
        self.assertIn("ARTIFACT_ID: ${{ needs.generate.outputs.artifact }}", attempt)
        self.assertIn("VIDEO_SHA256: ${{ needs.generate.outputs.sha256 }}", attempt)
        self.assertIn("rejected-preflight-${{ inputs.mode }}", attempt)
        self.assertIn("rejected-diagnostics-${{ inputs.mode }}", attempt)
        self.assertIn("steps.render.outcome == 'success' && steps.render.outputs.sha256 != ''", attempt)
        self.assertIn("scheduled_release.py check", self.caller)
