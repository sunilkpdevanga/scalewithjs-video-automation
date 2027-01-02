"""Flagship gate + pipeline self-review regressions.

Covers: the 8 criteria (any fail rejects), the latest Short/Long
checklist, ready_for_user_review vs publish_ready distinction,
approval derivation without workflow edits, promo Short awaiting
approval, caption exact-match, metadata disclosure/kids/playlist
rejection, IG derivative failure not failing YouTube, the bounded
self-review/repair loop with curated fallback, and pipeline
integration (dry-run state, publish block, publish pass) with heavy
render/publish mocked. No full renders run here.
"""

import copy
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from scalewithtech import flagship_gate as gate_mod
from scalewithtech import metadata as meta_mod
from scalewithtech import pipeline
from scalewithtech.captions import build_captions
from scalewithtech.script import build_long, build_short
from scalewithtech.topics import all_curiosity_topics, all_topics

DAY = date(2027, 1, 2)
CHAPTERS = [(0.0, "Introduction & roadmap"), (60.0, "The problem"),
            (180.0, "The mechanism"), (360.0, "Mistake & fix"),
            (540.0, "Practice & checklist"), (720.0, "Payoff & next")]
PASSING_SCRIPT_QA = {"passed": True, "checks": [
    {"name": "script_qa_fixture", "ok": True, "detail": "ok"}]}


def video_qa(fmt, **overrides):
    report = {
        "passed": True,
        "checks": [{"name": name, "ok": True, "detail": "ok"} for name in (
            "resolution", "frame_rate", "video_codec", "audio_stream",
            "file_exists", "duration", "no_frozen_sections",
            "flagship_motion_density", "no_long_black_frames",
            "caption_coverage")],
        "width": 2160 if fmt == "short" else 3840,
        "height": 3840 if fmt == "short" else 2160,
        "duration_seconds": 44.0 if fmt == "short" else 360.0,
        "size_mb": 80.0,
    }
    report.update(overrides)
    return report


class GateFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.topic = next(t for t in all_topics()
                         if t.slug == "react-state-immutability-updates")
        cls.short_script = build_short(cls.topic)
        cls.long_script = build_long(cls.topic)
        cls.short_meta = meta_mod.build_metadata(
            cls.short_script, cls.topic, DAY, mechanism_kind="typed_code")
        cls.long_meta = meta_mod.build_metadata(
            cls.long_script, cls.topic, DAY, chapters=CHAPTERS,
            mechanism_kind="typed_code")

    def captions_for(self, script):
        durations = [max(1.0, len(s.narration.split()) / 2.3)
                     for s in script.scenes]
        return build_captions(script.scenes, durations, fmt=script.format)

    def evaluate(self, fmt="short", script=None, metadata=None,
                 approval=True, **overrides):
        script = copy.deepcopy(
            script or (self.short_script if fmt == "short"
                       else self.long_script))
        metadata = copy.deepcopy(
            metadata or (self.short_meta if fmt == "short"
                         else self.long_meta))
        width, height = (2160, 3840) if fmt == "short" else (3840, 2160)
        kwargs = dict(
            fmt=fmt, script=script, topic=self.topic, metadata=metadata,
            chapters=CHAPTERS if fmt == "long" else None,
            video_qa=video_qa(fmt),
            thumbnail_qa={"passed": True, "checks": [],
                          "width": width, "height": height},
            thumbnail={"width": width, "height": height,
                       "thumbnail_text": metadata["thumbnail_text"],
                       "cover_words": len(
                           metadata["thumbnail_text"].split()),
                       "cover_elements": ["brand", "accent_bar", "hook",
                                          "mechanism:typed_code"],
                       "cover_mechanism": "typed_code"},
            captions=self.captions_for(script),
            script_qa=copy.deepcopy(PASSING_SCRIPT_QA),
            # Content QA is supplied passing so gate-logic tests do
            # not depend on script-generation quality churn; the
            # filler test overrides content_qa=None to recompute it.
            content_qa={"passed": True, "checks": []},
            approval_context=approval,
            voice={"choice": "kokoro", "voice": "kokoro:am_echo",
                   "engine": "kokoro", "kokoro_voice": "am_echo",
                   "kokoro_blend": {"am_echo": 1.0},
                   "kokoro_speed": 0.92 if fmt == "short" else 0.95},
            instagram_package={
                "caption": metadata.get("instagram_caption"),
                "cover": metadata.get("instagram_cover"),
                "cover_path": "reel-cover.jpg",
                "derivative": {"status": "rendered",
                               "qa": {"passed": True},
                               "width": 1080, "height": 1920}},
            mechanism_kind="typed_code", stage="post_render")
        kwargs.update(overrides)
        return gate_mod.evaluate_flagship_gate(**kwargs)

    def criterion(self, result, number):
        return next(c for c in result["criteria"] if c["id"] == number)

    def item(self, result, item_id):
        return next(i for i in result["checklist"] if i["id"] == item_id)


class TestAllPassAndApprovalDistinction(GateFixture):
    def test_short_all_pass_approved(self):
        result = self.evaluate("short", approval=True)
        self.assertEqual(result["state"], "ready_for_user_review",
                         result["blocking_reasons"])
        self.assertTrue(result["ready_for_user_review"])
        self.assertTrue(result["publish_ready"])
        self.assertTrue(result["youtube_publish_ready"])
        self.assertTrue(result["instagram_publish_ready"])
        self.assertFalse(result["needs_improvement"])
        self.assertEqual([c["status"] for c in result["criteria"]],
                         ["pass"] * 8)
        json.dumps(result)

    def test_long_all_pass_promo_awaiting_and_end_screen_plan(self):
        result = self.evaluate("long", approval=True)
        self.assertTrue(result["ready_for_user_review"],
                        result["blocking_reasons"])
        self.assertTrue(result["publish_ready"])
        self.assertEqual([c["status"] for c in result["criteria"]],
                         ["pass"] * 8, result["criteria"])
        # Promo stays awaiting approval in the package even though
        # approval holds; pipeline unlocks it only after publish.
        self.assertTrue(result["promo_short"]["awaiting_approval"])
        self.assertFalse(result["promo_short"]["eligible"])
        self.assertEqual(self.item(result, "promo_short_after_approval")
                         ["status"], "pass")
        # End screen is an acceptable plan, never claimed applied.
        self.assertEqual(result["end_screen"]["status"],
                         "planned_not_api_applied")
        self.assertFalse(result["end_screen"]["applied"])
        self.assertEqual(self.item(result, "long_end_screen_plan")
                         ["status"], "pass")
        for item_id in ("long_chapters_5_8", "long_roadmap",
                        "long_code_typing",
                        "long_before_after_mistake_fix",
                        "long_exercise_mid_hook", "thumbnail_hook_le5_bold"):
            self.assertEqual(self.item(result, item_id)["status"], "pass",
                             item_id)

    def test_approval_pending_blocks_publish_not_preview_ready(self):
        result = self.evaluate("short", approval=False)
        self.assertEqual(result["state"], "ready_for_user_review")
        self.assertTrue(result["ready_for_user_review"])
        self.assertFalse(result["publish_ready"])
        self.assertFalse(result["instagram_publish_ready"])
        self.assertEqual(self.criterion(result, 8)["status"], "pending")
        self.assertEqual(result["blocking_reasons"], [])
        self.assertTrue(any("user_approval" in r for r in
                            result["publish_blocking_reasons"]))

    def test_short_checklist_items_present(self):
        result = self.evaluate("short")
        for item_id in ("short_duration_30_45",
                        "short_one_idea_three_beats", "short_loop",
                        "instagram_cover", "instagram_caption",
                        "seo_title_description_tags", "playlist_plan",
                        "ai_disclosure_synthetic", "not_made_for_kids",
                        "watermark_brand", "master_thumbnail_4k",
                        "house_voice_am_echo",
                        "captions_exactly_match_narration",
                        "selectable_english_captions"):
            self.assertEqual(self.item(result, item_id)["status"], "pass",
                             item_id)


class TestEachCriterionRejects(GateFixture):
    def assert_rejects(self, result, criterion):
        self.assertEqual(result["state"], "needs_improvement", result)
        self.assertTrue(result["needs_improvement"])
        self.assertFalse(result["ready_for_user_review"])
        self.assertFalse(result["publish_ready"])
        self.assertEqual(self.criterion(result, criterion)["status"],
                         "fail", result["criteria"])
        self.assertTrue(result["remediation"])

    def test_criterion1_thumbnail_over_five_words(self):
        metadata = copy.deepcopy(self.short_meta)
        metadata["thumbnail_text"] = "ONE TWO THREE FOUR FIVE SIX"
        result = self.evaluate(
            "short", metadata=metadata,
            thumbnail={"width": 2160, "height": 3840,
                       "thumbnail_text": metadata["thumbnail_text"],
                       "cover_words": 6,
                       "cover_elements": ["brand", "hook"]})
        self.assert_rejects(result, 1)

    def test_criterion1_short_hook_delayed_by_welcome(self):
        script = copy.deepcopy(self.short_script)
        script.scenes[0].narration = (
            "Hi precious viewers. Welcome to ScaleWithTech. "
            + script.scenes[0].narration.split(". ", 1)[-1])
        result = self.evaluate("short", script=script)
        self.assert_rejects(result, 1)

    def test_criterion2_generic_mock_and_text_slide(self):
        result = self.evaluate("short", mechanism_kind="generic_mock")
        self.assert_rejects(result, 2)
        script = copy.deepcopy(self.short_script)
        script.scenes[1].kind = "text"
        result = self.evaluate("short", script=script)
        self.assert_rejects(result, 2)

    def test_criterion3_frozen_render(self):
        report = video_qa("short")
        for check in report["checks"]:
            if check["name"] in ("no_frozen_sections",
                                 "flagship_motion_density"):
                check["ok"] = False
                check["detail"] = "longest freeze 9.0s"
        report["passed"] = False
        result = self.evaluate("short", video_qa=report)
        self.assert_rejects(result, 3)

    def test_criterion3_repeated_labels(self):
        script = copy.deepcopy(self.short_script)
        labels = ("Alpha label here", "Beta label here",
                  "Gamma label here")
        for scene in script.scenes[:4]:
            scene.bullets = labels
        result = self.evaluate("short", script=script)
        self.assert_rejects(result, 3)

    def test_criterion4_filler_and_fake_metric(self):
        script = copy.deepcopy(self.short_script)
        script.scenes[1].narration += (
            " In today's fast-paced world, delve into this game changer.")
        result = self.evaluate("short", script=script, content_qa=None)
        self.assert_rejects(result, 4)

    def test_criterion5_outro_without_comment_question(self):
        script = copy.deepcopy(self.short_script)
        import re as _re
        script.scenes[-1].narration = _re.sub(
            r"[^.!?]*\?\s+", "", script.scenes[-1].narration, count=1)
        result = self.evaluate("short", script=script)
        self.assert_rejects(result, 5)

    def test_criterion6_not_4k_or_no_watermark(self):
        result = self.evaluate(
            "short", video_qa=video_qa("short", width=1080, height=1920))
        self.assert_rejects(result, 6)
        result = self.evaluate(
            "short",
            thumbnail={"width": 2160, "height": 3840,
                       "thumbnail_text": self.short_meta["thumbnail_text"],
                       "cover_words": 4, "cover_elements": ["hook"]})
        self.assert_rejects(result, 6)

    def test_criterion7_wrong_voice(self):
        result = self.evaluate(
            "short", voice={"choice": "eric", "voice": "eric",
                            "engine": "edge-tts"})
        self.assert_rejects(result, 7)

    def test_criterion8_promo_eligible_without_approval(self):
        metadata = copy.deepcopy(self.long_meta)
        metadata["flagship_package"]["promo_short"]["eligible"] = True
        metadata["promo_short"]["eligible"] = True
        result = self.evaluate("long", metadata=metadata, approval=False)
        self.assert_rejects(result, 8)
        self.assertFalse(result["promo_short"]["awaiting_approval"])


class TestMetadataAndCaptionRejection(GateFixture):
    def test_disclosure_kids_playlist_each_reject(self):
        cases = []
        metadata = copy.deepcopy(self.short_meta)
        metadata["ai_disclosure"] = "Made with some AI."
        metadata["flagship_package"]["ai_disclosure"] = "Made with some AI."
        cases.append((metadata, "ai_disclosure_synthetic"))
        metadata = copy.deepcopy(self.short_meta)
        metadata["self_declared_made_for_kids"] = True
        metadata["flagship_package"]["self_declared_made_for_kids"] = True
        metadata["audience"] = "made_for_kids"
        metadata["flagship_package"]["audience"] = "made_for_kids"
        cases.append((metadata, "not_made_for_kids"))
        metadata = copy.deepcopy(self.short_meta)
        metadata["playlist_titles"] = ["Random | ScaleWithTech"]
        metadata["flagship_package"]["playlist_titles"] = [
            "Random | ScaleWithTech"]
        cases.append((metadata, "playlist_plan"))
        for metadata, item_id in cases:
            with self.subTest(item=item_id):
                result = self.evaluate("short", metadata=metadata)
                self.assertEqual(result["state"], "needs_improvement")
                self.assertFalse(result["ready_for_user_review"])
                self.assertEqual(self.item(result, item_id)["status"],
                                 "fail")

    def test_caption_mismatch_rejects(self):
        captions = self.captions_for(self.short_script)
        captions[2].text = "completely different spoken words here"
        result = self.evaluate("short", captions=captions)
        self.assertEqual(result["state"], "needs_improvement")
        self.assertEqual(
            self.item(result, "captions_exactly_match_narration")
            ["status"], "fail")
        self.assertEqual(self.criterion(result, 7)["status"], "fail")

    def test_instagram_derivative_failure_blocks_ig_not_youtube(self):
        result = self.evaluate(
            "short", approval=True,
            instagram_package={
                "caption": self.short_meta["instagram_caption"],
                "cover": self.short_meta["instagram_cover"],
                "cover_path": "reel-cover.jpg",
                "derivative": {"status": "failed", "path": None,
                               "reason": "encode failed"}})
        self.assertTrue(result["ready_for_user_review"],
                        result["blocking_reasons"])
        self.assertTrue(result["publish_ready"])
        self.assertTrue(result["youtube_publish_ready"])
        self.assertFalse(result["instagram_publish_ready"])
        self.assertTrue(result["instagram_blocking_reasons"])


    def test_plain_dict_inputs(self):
        script = self.short_script.to_dict()
        topic = {"slug": self.topic.slug, "category": self.topic.category,
                 "title": self.topic.title, "points": list(self.topic.points),
                 "tags": list(self.topic.tags), "code": self.topic.code,
                 "content_kind": "coding", "diagram": []}
        captions = [{"start": c.start, "end": c.end, "text": c.text}
                    for c in self.captions_for(self.short_script)]
        result = gate_mod.evaluate_flagship_gate(
            fmt="short", script=script, topic=topic,
            metadata=copy.deepcopy(self.short_meta),
            video_qa=video_qa("short"),
            thumbnail_qa={"passed": True, "checks": [],
                          "width": 2160, "height": 3840},
            thumbnail={"width": 2160, "height": 3840,
                       "thumbnail_text": self.short_meta["thumbnail_text"],
                       "cover_words": 4,
                       "cover_elements": ["brand", "hook"]},
            captions=captions,
            script_qa=copy.deepcopy(PASSING_SCRIPT_QA),
            content_qa={"passed": True, "checks": []},
            approval_context=gate_mod.derive_approval(
                "public", env={"GITHUB_EVENT_NAME": "workflow_dispatch"}),
            voice={"choice": "kokoro", "voice": "kokoro:am_echo",
                   "engine": "kokoro", "kokoro_voice": "am_echo",
                   "kokoro_speed": 0.92},
            instagram_package={
                "caption": self.short_meta["instagram_caption"],
                "cover": self.short_meta["instagram_cover"],
                "cover_path": "reel-cover.jpg",
                "derivative": {"status": "rendered",
                               "qa": {"passed": True},
                               "width": 1080, "height": 1920}},
            mechanism_kind="typed_code", stage="post_render")
        self.assertTrue(result["ready_for_user_review"],
                        result["blocking_reasons"])
        self.assertTrue(result["publish_ready"])


class TestApprovalDerivation(unittest.TestCase):
    def test_manual_tick_is_approval_even_when_paused(self):
        approval = gate_mod.derive_approval(
            "public", env={"GITHUB_EVENT_NAME": "workflow_dispatch",
                           "PAUSE_PUBLISHING": "true"})
        self.assertTrue(approval["approved"])
        self.assertEqual(approval["source"],
                         "manual_workflow_publish_tick")

    def test_scheduled_paused_is_not_approved(self):
        approval = gate_mod.derive_approval(
            "public", env={"GITHUB_EVENT_NAME": "schedule",
                           "PAUSE_PUBLISHING": "true"})
        self.assertFalse(approval["approved"])
        self.assertEqual(approval["status"], "paused")

    def test_scheduled_resumed_is_approved(self):
        for pause in ("false", "", "False"):
            approval = gate_mod.derive_approval(
                "public", env={"GITHUB_EVENT_NAME": "schedule",
                               "PAUSE_PUBLISHING": pause})
            self.assertTrue(approval["approved"], pause)
            self.assertEqual(approval["source"], "scheduled_resumed")

    def test_preview_off_pending_and_local_publish_approved(self):
        approval = gate_mod.derive_approval(
            None, env={"GITHUB_EVENT_NAME": "workflow_dispatch",
                       "PAUSE_PUBLISHING": "true"})
        self.assertFalse(approval["approved"])
        self.assertEqual(approval["status"], "pending")
        approval = gate_mod.derive_approval("private", env={})
        self.assertTrue(approval["approved"])
        self.assertEqual(approval["source"], "local_cli_publish")

    def test_unknown_github_event_fails_closed(self):
        approval = gate_mod.derive_approval(
            "public", env={"GITHUB_EVENT_NAME": "push",
                           "GITHUB_ACTIONS": "true"})
        self.assertFalse(approval["approved"])


class TestSelfReviewLoop(unittest.TestCase):
    def test_bounded_repair_then_pass(self):
        calls = []

        def evaluate(script):
            passed = script["narration"] == "fixed"
            calls.append(script["narration"])
            return {"gate": {"pre_render_passed": passed,
                             "state": "pre_render_passed" if passed
                             else "needs_improvement",
                             "blocking_reasons": [] if passed
                             else ["broken"]}}

        def repair(script):
            return {**script, "narration": "fixed"}

        result = gate_mod.run_self_review(
            {"format": "short", "title": "t", "scenes": [],
             "narration": "broken"},
            evaluate=evaluate, repair=repair, max_repair_passes=2)
        self.assertTrue(result["pre_render_passed"])
        self.assertFalse(result["used_fallback"])
        self.assertEqual(calls, ["broken", "fixed"])

    def test_no_change_repair_falls_back_to_curated(self):
        def evaluate(script):
            passed = script.get("source") == "curated"
            return {"gate": {"pre_render_passed": passed,
                             "state": "pre_render_passed" if passed
                             else "needs_improvement",
                             "blocking_reasons": [] if passed
                             else ["broken"]}}

        result = gate_mod.run_self_review(
            {"format": "short", "title": "t", "scenes": [],
             "source": "llm"},
            evaluate=evaluate, repair=lambda s: s,
            fallback=lambda: {"format": "short", "title": "t",
                              "scenes": [], "source": "curated"},
            repair_first=True, initial_label="llm")
        self.assertTrue(result["used_fallback"])
        self.assertTrue(result["pre_render_passed"])
        self.assertEqual(result["script"]["source"], "curated")


class TestPipelineHelpers(GateFixture):
    def test_pre_render_helper_ready_and_needs_improvement(self):
        from scalewithtech import tts
        profile = tts.voice_profile("short", None)
        approval = gate_mod.derive_approval(None, env={})
        payload = pipeline._flagship_pre_render(
            copy.deepcopy(self.short_script), self.topic, "short", DAY, 0,
            "coding", approval, profile)
        self.assertEqual(payload["gate"]["state"], "pre_render_passed",
                         payload["gate"]["blocking_reasons"])
        self.assertTrue(payload["gate"]["pre_render_passed"])
        self.assertFalse(payload["gate"]["ready_for_user_review"])
        self.assertEqual(payload["mechanism_kind"], "typed_code")
        self.assertEqual(
            payload["metadata"]["instagram_cover"]["mechanism_kind"],
            "typed_code")

        curiosity = all_curiosity_topics()[0]
        script = build_short(curiosity)
        payload = pipeline._flagship_pre_render(
            script, curiosity, "short", DAY, 0, "curiosity", approval,
            profile)
        # Whatever the current script-QA verdicts, the helper state
        # must be one of the two honest states with reasons recorded.
        self.assertIn(payload["gate"]["state"],
                      ("pre_render_passed", "needs_improvement"))
        if payload["gate"]["state"] == "needs_improvement":
            self.assertTrue(payload["gate"]["blocking_reasons"])
            self.assertTrue(payload["gate"]["remediation"])

    def test_self_review_helper_llm_fallback(self):
        from scalewithtech import tts
        profile = tts.voice_profile("short", None)
        approval = gate_mod.derive_approval(None, env={})
        broken = copy.deepcopy(self.short_script)
        broken.source = "openai"
        broken.scenes[1].narration += (
            " In today's fast-paced world, delve into this.")
        # Repair cannot fix this LLM script (identity finaliser):
        # bounded passes exhaust and curated fallback must take over.
        with mock.patch.object(
                pipeline.script_mod, "finalise_flagship_script",
                side_effect=lambda script, topic: script):
            review = pipeline._flagship_self_review(
                broken, self.topic, "short", DAY, 0, "coding", approval,
                profile, is_llm=True,
                fallback_factory=lambda: build_short(self.topic))
        self.assertTrue(review["used_fallback"], review["history"])
        self.assertTrue(review["pre_render_passed"], review["history"])
        self.assertNotEqual(review["script"].source, "openai")


class TestPipelineRunIntegration(unittest.TestCase):
    def test_dry_run_records_gate_approval_and_promo_state(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {}, clear=True):
            result = pipeline.run(
                "short", DAY, Path(tmp),
                topic_slug="react-state-immutability-updates",
                publish=None, dry_run=True, use_llm=False, slot=0,
                source="backup")
            self.assertIn(result["flagship_state"],
                          ("pre_render_passed", "needs_improvement"))
            self.assertFalse(result["ready_for_user_review"])
            self.assertFalse(result["publish_ready"])
            self.assertEqual(result["approval"]["status"], "pending")
            self.assertTrue(result["self_review"])
            saved = json.loads((Path(tmp) / "result.json").read_text())
            self.assertEqual(saved["flagship_gate"]["state"],
                             result["flagship_state"])
            self.assertEqual(saved["approval"]["source"],
                             "preview_no_publish")

    def _run_mocked(self, tmp, *, gate_passes, derivative_status="rendered",
                    publish="public"):
        """pipeline.run with TTS/render/QA/publish mocked (no render)."""
        from PIL import Image
        topic = next(t for t in all_topics()
                     if t.slug == "react-state-immutability-updates")
        candidate = pipeline.Candidate(topic, "core", 0, "manual",
                                       content_kind="coding")
        report = video_qa("short")
        if not gate_passes:
            for check in report["checks"]:
                if check["name"] in ("duration", "no_frozen_sections",
                                     "flagship_motion_density"):
                    check["ok"] = False
                    check["detail"] = "mocked failure"
            report["passed"] = False
            report["duration_seconds"] = 62.0
        derivative = {"status": derivative_status,
                      "path": str(Path(tmp) / "instagram-reel.mp4")
                      if derivative_status == "rendered" else None,
                      "reason": "" if derivative_status == "rendered"
                      else "mocked derivative failure",
                      "qa": {"passed": derivative_status == "rendered"},
                      "width": 1080, "height": 1920}
        thumbnail = Image.new("RGB", (2160, 3840), (8, 8, 8))
        thumbnail.info["cover_hook"] = "CAPTURES VARIABLES"
        thumbnail.info["cover_words"] = 4
        thumbnail.info["cover_font_size"] = 220
        thumbnail.info["cover_elements"] = (
            "brand", "accent_bar", "hook", "category_chip",
            "mechanism:typed_code")
        thumbnail.info["cover_mechanism"] = "typed_code"

        def fake_synthesize(scenes, out, fmt, profile=None, silent=False):
            durations = [max(1.0, len(s.narration.split()) / 2.3)
                         for s in scenes]
            return ([Path(tmp) / f"{i}.wav" for i in range(len(scenes))],
                    durations, "kokoro", None)

        upload = mock.Mock(return_value={
            "url": "https://youtube.example/watch?v=mock",
            "video_id": "mock-id", "duplicate": False})
        patches = [
            mock.patch.object(pipeline, "_candidates",
                              return_value=[candidate]),
            mock.patch.object(
                pipeline, "_select_candidate",
                return_value=(candidate, {"pool_size": 1, "selected": {
                    "pool_rank": 1, "score": 100.0}})),
            mock.patch.object(pipeline.tts,
                              "synthesize_scenes_with_timings",
                              side_effect=fake_synthesize),
            mock.patch.object(pipeline.tts, "concat_audio",
                              return_value=Path(tmp) / "voice.wav"),
            mock.patch.object(pipeline.tts, "plan_sfx_events",
                              return_value=[]),
            mock.patch.object(pipeline.tts, "mix_final_audio",
                              return_value=Path(tmp) / "final.wav"),
            mock.patch.object(pipeline.visuals, "render_thumbnail",
                              return_value=thumbnail),
            mock.patch.object(pipeline.quality, "qa_thumbnail",
                              return_value={"passed": True, "checks": [],
                                            "width": 2160,
                                            "height": 3840}),
            mock.patch.object(pipeline.render, "render_video",
                              return_value=Path(tmp) / "video.mp4"),
            mock.patch.object(
                pipeline.quality, "qa_video",
                side_effect=lambda path, spec, captions, **kw: {
                    **report,
                    "duration_seconds": (
                        report["duration_seconds"] if not gate_passes
                        else min(44.0, max(
                            (c.end for c in captions), default=44.0)))}),
            mock.patch.object(pipeline, "instagram_derivative_step",
                              return_value=derivative),
            mock.patch.object(pipeline.notify, "notify_generated",
                              return_value={"event": "generated",
                                            "status": "sent"}),
            mock.patch.object(pipeline.notify, "notify_published",
                              return_value={"event": "published",
                                            "status": "sent"}),
            mock.patch.object(pipeline, "playlist_step",
                              return_value={"status": "added",
                                            "playlists": []}),
            mock.patch.object(pipeline, "instagram_step",
                              return_value={"platform": "instagram",
                                            "status": "published"}),
            mock.patch("scalewithtech.youtube.upload_video", upload),
            mock.patch.dict(os.environ, {}, clear=True),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        result = pipeline.run(
            "short", DAY, Path(tmp), topic_slug=topic.slug,
            publish=publish, use_llm=False, slot=0, source="backup")
        return result, upload

    def test_publish_pass_uploads_and_emails_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, upload = self._run_mocked(tmp, gate_passes=True)
            self.assertEqual(result["flagship_state"],
                             "ready_for_user_review",
                             result["flagship_gate"]["blocking_reasons"])
            self.assertTrue(result["publish_ready"])
            self.assertEqual(result["approval"]["source"],
                             "local_cli_publish")
            upload.assert_called_once()
            self.assertEqual(result["youtube"]["status"], "published")
            self.assertEqual(result["instagram"]["status"], "published")
            self.assertEqual(
                result["email_notifications"]["generated"]["status"],
                "sent")
            qa_report = json.loads(
                (Path(tmp) / "qa-report.json").read_text())
            self.assertTrue(
                qa_report["flagship_gate"]["ready_for_user_review"])
            self.assertIn("approval", qa_report)

    def test_gate_fail_blocks_publish_and_ready_email(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                self._run_mocked(tmp, gate_passes=False)
            saved = json.loads((Path(tmp) / "result.json").read_text())
            self.assertEqual(saved["flagship_state"],
                             "needs_improvement")
            self.assertFalse(saved["ready_for_user_review"])
            self.assertFalse(saved["publish_ready"])
            self.assertEqual(saved["youtube"]["status"],
                             "blocked_flagship_gate")
            self.assertEqual(saved["instagram"]["status"], "skipped")
            self.assertEqual(
                saved["email_notifications"]["generated"]["status"],
                "skipped")
            self.assertIn("needs_improvement",
                          saved["email_notifications"]["generated"]
                          ["reason"])
            self.assertTrue(
                saved["flagship_gate"]["remediation_reasons"])

    def test_derivative_failure_does_not_fail_youtube(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, upload = self._run_mocked(
                tmp, gate_passes=True, derivative_status="failed")
            self.assertTrue(result["publish_ready"])
            self.assertFalse(
                result["flagship_gate"]["instagram_publish_ready"])
            upload.assert_called_once()
            self.assertEqual(result["youtube"]["status"], "published")
            self.assertEqual(result["instagram"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
