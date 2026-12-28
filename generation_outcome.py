"""Resolve a cinematic attempt from actual job results, not preparation success.

This is intentionally dependency-free: the status job never installs rendering
dependencies or accesses YouTube. The verified package still comes exclusively
from the existing render/audit and artifact steps.
"""
from dataclasses import dataclass
import os
import re


@dataclass(frozen=True)
class Outcome:
    status: str
    reason: str
    fallback_eligible: bool = False


def classify(e):
    prepare, world, generate = (e.get(key, "") for key in
                                ("PREPARE_RESULT", "WORLD_RESULT", "GENERATE_RESULT"))
    ready = e.get("READY") == "true"
    rejected = e.get("REJECTED") == "true"
    artifact = e.get("ARTIFACT_ID", "")
    auto = e.get("MODE") == "auto"
    source = e.get("TOPIC_SOURCE", "")
    eligible = (auto and (ready or rejected) and e.get("FALLBACK_CANDIDATE") == "true" and not artifact
                and source in {"trending", "catalog_random"}
                and bool(e.get("SLOT")) and bool(e.get("CATALOG_ID")))

    def failed(reason):
        return Outcome("FAILED", reason, eligible)

    if "cancelled" in (prepare, world, generate):
        return Outcome("SKIPPED", "cancelled")
    if not all(x in {"success", "failure", "skipped"} for x in
               (prepare, world, generate)):
        return Outcome("FAILED", "missing_job_result")
    if e.get("TEST_ONLY") == "true":
        if prepare == "success" and world == generate == "skipped" and not artifact and e.get("FIXTURE_ID"):
            return Outcome("SKIPPED", "test_only")
        return Outcome("FAILED", "test_fixture_missing_or_failed")
    if rejected and not ready and world == generate == "skipped" and not artifact:
        # Auto rejection is handled; reserve rejection still exits 78. Neither
        # case produced any native video.
        if prepare == "success" or (not auto and prepare == "failure"):
            return Outcome("REJECTED", "semantic_preflight", eligible)
    if "failure" in (prepare, world, generate):
        return failed("job_failed")
    if (prepare in {"success", "skipped"} and not ready and not rejected
            and e.get("CANDIDATE_READY") != "true"
            and world == generate == "skipped" and not artifact):
        return Outcome("SKIPPED", "no_eligible_candidate")
    if (prepare == generate == "success" and ready and not rejected
            and e.get("CANDIDATE_READY") == "true"
            and source in {"trending", "catalog_random"}
            and e.get("SLOT") and e.get("CATALOG_ID")
            and ((world == "success" and e.get("WORLD_REQUIRED") == "true")
                 or (world == "skipped" and e.get("WORLD_REQUIRED") == "false"))
            and re.fullmatch(r"[1-9][0-9]*", artifact)
            and all(re.fullmatch(r"[0-9a-f]{64}", e.get(key, ""))
                    for key in ("VIDEO_SHA256", "MEDIA_RUNTIME_SHA256"))):
        return Outcome("PASSED", "audited_artifact")
    return failed("incomplete_audited_artifact")


def summary(e, result):
    label = "Primary" if e.get("MODE") == "auto" else "Fallback"
    if result.status == "REJECTED":
        headline = (f"{label} candidate rejected — fallback required"
                    if result.fallback_eligible else f"{label} candidate rejected — no eligible fallback")
    elif result.status == "PASSED":
        headline = f"{label} video passed all quality audits — verified artifact available"
    elif result.status == "FAILED":
        headline = f"{label} generation failed — no publishable video"
    else:
        headline = f"{label} generation skipped — no verified production video"
    return (
        f"### {headline}\n\n"
        f"- Generation outcome: **{result.status}** ({result.reason})\n"
        f"- Preparation job: {e.get('PREPARE_RESULT', 'unknown')}\n"
        f"- Native rendering jobs: {e.get('WORLD_RESULT', 'unknown')}\n"
        f"- Assembly and audit job: {e.get('GENERATE_RESULT', 'unknown')}\n"
        f"- Verified video package: {'available' if result.status == 'PASSED' else 'not verified'}\n"
        f"- Eligible for catalog fallback: {'yes' if result.fallback_eligible else 'no'}\n"
    )


def main():
    e = os.environ
    result = classify(e)
    report = summary(e, result)
    print(report)
    with open(e["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
        f.write(report)
    with open(e["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"status={result.status}\nreason={result.reason}\n"
                f"fallback_eligible={str(result.fallback_eligible).lower()}\n")
    # Do not pretend a missing/unverified package succeeded. A handled rejection
    # is a reported content outcome, not an infrastructure error; the caller
    # can attempt fallback without permanently failing the whole workflow.
    return 1 if result.status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
