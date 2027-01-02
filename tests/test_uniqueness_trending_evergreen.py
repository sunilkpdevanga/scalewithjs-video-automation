import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from scalewithtech import evergreen, llm, metadata as meta, pipeline, trending, youtube
from scalewithtech.config import ANGLE_IDS, PALETTES, variant_for_seed, variant_seed
from scalewithtech.script import build_long, build_script, build_short, qa_script
from scalewithtech.topics import all_topics, rotation_pick

DAY = date(2026, 12, 31)


def trending_module_threshold():
    return trending.SCORE_THRESHOLD
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def upload(video_id="v1", title="Closures Explained", tags=()):
    return {"video_id": video_id, "title": title, "tags": list(tags)}


class TestFingerprintAndTags(unittest.TestCase):
    def setUp(self):
        self.topic = all_topics()[0]

    def test_fingerprint_stable_and_angle_sensitive(self):
        a = build_short(self.topic, angle="core", cycle=0)
        b = build_short(self.topic, angle="core", cycle=0)
        c = build_short(self.topic, angle="interview", cycle=1)
        self.assertEqual(meta.content_fingerprint(a), meta.content_fingerprint(b))
        self.assertNotEqual(meta.content_fingerprint(a), meta.content_fingerprint(c))
        self.assertEqual(len(meta.content_fingerprint(a)), 12)

    def test_metadata_carries_uniqueness_tags(self):
        script = build_short(self.topic, angle="checklist", cycle=2)
        data = meta.build_metadata(script, self.topic, DAY, slot=1)
        self.assertIn(data["marker"], data["tags"])
        self.assertIn(data["fingerprint_tag"], data["tags"])
        self.assertIn(data["topic_tag"], data["tags"])
        self.assertTrue(data["marker"].endswith("-s1-checklist"))
        self.assertEqual(data["angle"], "checklist")
        self.assertEqual(data["topic_source"], "curated")


class TestCheckUniqueness(unittest.TestCase):
    def setUp(self):
        self.topic = all_topics()[0]
        self.script = build_short(self.topic, angle="core", cycle=0)
        self.meta = meta.build_metadata(self.script, self.topic, DAY)

    def test_unique_when_no_history(self):
        verdict = youtube.check_uniqueness([], self.meta, script=self.script)
        self.assertTrue(verdict["unique"])

    def test_same_marker_flagged(self):
        verdict = youtube.check_uniqueness(
            [upload(tags=[self.meta["marker"]])], self.meta)
        self.assertFalse(verdict["unique"])
        self.assertEqual(verdict["reasons"][0]["code"], "same_marker")

    def test_same_fingerprint_flagged(self):
        verdict = youtube.check_uniqueness(
            [upload(tags=[self.meta["fingerprint_tag"]])], self.meta)
        self.assertEqual(verdict["reasons"][0]["code"], "same_fingerprint")

    def test_same_topic_format_angle_flagged_but_new_angle_allowed(self):
        history = [upload(tags=[self.meta["topic_tag"],
                                f"swt-short-{self.topic.slug}-20261201-s0-core"])]
        verdict = youtube.check_uniqueness(history, self.meta)
        self.assertFalse(verdict["unique"])
        self.assertEqual(verdict["reasons"][0]["code"], "same_topic_format")

        # Same topic returning from a NEW angle is a new episode.
        script2 = build_short(self.topic, angle="interview", cycle=1)
        meta2 = meta.build_metadata(script2, self.topic, DAY)
        verdict2 = youtube.check_uniqueness(history, meta2)
        self.assertTrue(verdict2["unique"], verdict2)

        # ...but the same topic as long-form is also a different episode.
        script3 = build_long(self.topic, angle="core", cycle=0)
        meta3 = meta.build_metadata(script3, self.topic, DAY)
        self.assertTrue(youtube.check_uniqueness(history, meta3)["unique"])

    def test_similar_title_flagged(self):
        verdict = youtube.check_uniqueness(
            [upload(title=self.meta["title"])], self.meta)
        self.assertFalse(verdict["unique"])
        self.assertIn("similar_title", [r["code"] for r in verdict["reasons"]])

    def test_title_similarity_bounds(self):
        self.assertEqual(youtube.title_similarity("A B C", "A B C"), 1.0)
        self.assertLess(youtube.title_similarity("React Hooks Guide",
                                                 "Postgres Indexing Deep Dive"), 0.5)


class TestAnglesAndCycles(unittest.TestCase):
    def test_same_topic_different_cycle_differs(self):
        topic = all_topics()[0]
        first = build_script(topic, "short", angle="core", cycle=0)
        later = build_script(topic, "short", angle="common-mistake", cycle=1)
        self.assertNotEqual(first.title, later.title)
        self.assertNotEqual(first.narration, later.narration)
        self.assertNotEqual(meta.content_fingerprint(first),
                            meta.content_fingerprint(later))

    def test_all_angles_pass_qa_sample(self):
        for topic in all_topics()[:6]:
            for cycle, angle in enumerate(ANGLE_IDS):
                for fmt in ("short", "long"):
                    script = build_script(topic, fmt, angle=angle, cycle=cycle)
                    qa = qa_script(script, topic)
                    self.assertTrue(qa["passed"], (topic.slug, angle, fmt, qa))

    def test_rotation_cycle_advances_angle(self):
        first = rotation_pick("short", DAY, slot=0)
        self.assertEqual((first.cycle, first.angle), (0, "core"))
        # Same topic returns after a full catalogue cycle with a new angle.
        for offset in range(1, 120):
            for slot in range(3):
                pick = rotation_pick("short", DAY + timedelta(days=offset), slot=slot)
                if pick.topic.slug == first.topic.slug:
                    self.assertEqual(pick.cycle, 1)
                    self.assertNotEqual(pick.angle, first.angle)
                    return
        self.fail("topic never returned")


class TestVisualVariant(unittest.TestCase):
    def test_same_seed_stable_different_seed_differs(self):
        seed = variant_seed("short", "event-loop", "2026-12-31", 0, "core")
        self.assertEqual(variant_for_seed(seed), variant_for_seed(seed))
        variants = [variant_for_seed(variant_seed("short", f"topic-{i}",
                                                  "2027-01-01", i % 3, "core"))
                    for i in range(60)]
        self.assertGreaterEqual(len({v.palette.name for v in variants}), 5)
        self.assertGreaterEqual(len({v.pattern for v in variants}), 3)
        self.assertGreaterEqual(len({v.progress_style for v in variants}), 3)
        self.assertGreaterEqual(len(PALETTES), 5)


class TestPaidLlmOffByDefault(unittest.TestCase):
    def test_key_alone_never_spends(self):
        topic = all_topics()[0]
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"},
                             clear=False):
            os.environ.pop("ENABLE_PAID_LLM", None)
            self.assertFalse(llm.paid_llm_enabled())
            self.assertIsNone(llm.maybe_llm_script(topic, "short"))

    def test_enabled_without_key_still_curated(self):
        topic = all_topics()[0]
        env = {"ENABLE_PAID_LLM": "true"}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop("GEMINI_API_KEY", None)
            self.assertTrue(llm.paid_llm_enabled())
            self.assertIsNone(llm.maybe_llm_script(topic, "short"))


def candidate(title, summary="", source="Hacker News", engagement=200,
              age_hours=5, tags=()):
    return trending.Candidate(
        title=title, summary=summary, url="https://example.com/story",
        source=source, published_at=NOW - timedelta(hours=age_hours),
        engagement=engagement, tags=tags)


class TestTrending(unittest.TestCase):
    def test_scoring_and_threshold(self):
        good = candidate(
            "React Server Components explained: a practical guide",
            "How React server components change data fetching in Next.js apps today")
        ranked = trending.rank_candidates([good], now=NOW)
        self.assertEqual(ranked, [good])
        self.assertGreaterEqual(good.score, trending.SCORE_THRESHOLD)

        irrelevant = candidate("Local bakery wins regional award for sourdough",
                               "The bakery was praised by judges this week",
                               engagement=5)
        self.assertEqual(trending.rank_candidates([irrelevant], now=NOW), [])

    def test_blocklist_and_stale_filtered(self):
        blocked = candidate("Bitcoin crypto secret trick you won't believe",
                            "javascript react node", engagement=9999)
        stale = candidate("JavaScript runtime release explained in detail",
                          "A deep dive into the new JavaScript runtime features",
                          age_hours=24 * 90)
        self.assertEqual(trending.rank_candidates([blocked, stale], now=NOW), [])
        self.assertFalse(trending.is_brand_safe(blocked))

    def test_dedupe_similar_titles(self):
        a = candidate("TypeScript 6 release: what developers need to know",
                      "TypeScript brings faster builds and stricter checks for teams")
        b = candidate("TypeScript 6 release what developers need to know",
                      "TypeScript brings faster builds and stricter checks",
                      source="dev.to")
        ranked = trending.rank_candidates([a, b], now=NOW)
        self.assertEqual(len(ranked), 1)

    def test_parse_feed_fixture(self):
        rss = b"""<?xml version="1.0"?><rss version="2.0"><channel>
        <item><title>Node.js performance release</title>
        <link>https://nodejs.org/en/blog/release</link>
        <description>Faster startup and lower memory for Node.js servers.</description>
        <pubDate>Thu, 31 Dec 2026 10:00:00 GMT</pubDate></item>
        </channel></rss>"""
        found = trending.parse_feed(rss, "Node.js Blog")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].source, "Node.js Blog")
        self.assertIsNotNone(found[0].published_at)

    def test_topic_from_candidate_grounded(self):
        cand = candidate(
            "React compiler release explained for developers",
            "The React compiler automatically memoizes components, reducing "
            "manual useMemo work in large applications")
        topic = trending.topic_from_candidate(cand)
        self.assertEqual(topic.origin, "trending")
        self.assertEqual(topic.source_name, "Hacker News")
        self.assertEqual(topic.sources, (cand.url,))
        self.assertEqual(topic.code, "")
        script = build_short(topic)
        self.assertTrue(qa_script(script, topic)["passed"], script.word_count)
        data = meta.build_metadata(script, topic, DAY)
        self.assertEqual(data["topic_source"], "trending")
        self.assertIn(cand.url, data["description"])

    def test_trending_failure_falls_back_to_empty(self):
        def boom():
            raise RuntimeError("network down")
        self.assertEqual(trending.trending_topics(fetcher=boom), [])
        self.assertEqual(trending.trending_topics(fetcher=lambda: []), [])


class TestTrendingQualityGates(unittest.TestCase):
    """Short #7 regression: Portuguese zapflow repo became a Short."""

    ZAPFLOW_TITLE = ("zapflow: \U0001f916 Seu WhatsApp virou CRM. "
                     "Gr\u00e1tis e open source: atendimento, funil "
                     "Kanban, Pix, age")
    ZAPFLOW_SUMMARY = ("Seu WhatsApp virou CRM. Gr\u00e1tis e open "
                       "source: atendimento, funil Kanban, Pix, "
                       "agendamento")

    def _zapflow(self):
        cand = candidate(self.ZAPFLOW_TITLE, self.ZAPFLOW_SUMMARY,
                         source="GitHub", engagement=5000,
                         tags=("javascript",))
        cand.url = "https://github.com/matheusmongarde/zapflow"
        return cand

    def test_zapflow_portuguese_repo_rejected_everywhere(self):
        cand = self._zapflow()
        self.assertFalse(trending.candidate_is_english(cand))
        self.assertGreaterEqual(trending.marketing_signals(cand), 2)
        self.assertIsNone(trending.teachability(cand))
        self.assertFalse(trending.summary_is_usable(cand))
        self.assertFalse(trending.is_brand_safe(cand))
        self.assertIsNone(trending.topic_from_candidate(cand))
        self.assertEqual(trending.rank_candidates([cand], now=NOW), [])
        self.assertEqual(
            trending.trending_pool(fetcher=lambda: [self._zapflow()]), [])

    def test_pool_still_200_via_topup_when_trending_rejected(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=lambda: [self._zapflow()])
        self.assertEqual(len(candidates), 200)
        self.assertTrue(all(c.source_kind in ("curated", "evergreen")
                            for c in candidates))
        self.assertNotIn("zapflow", " ".join(
            c.topic.title.lower() for c in candidates))

    def test_english_product_marketing_without_concept_rejected(self):
        cand = candidate(
            "zapflow: Your WhatsApp turned into a CRM. Free and open "
            "source: support, Kanban funnel, payments, scheduling",
            "Free and open source WhatsApp CRM for teams with Kanban "
            "funnel, payments and scheduling included",
            source="GitHub", engagement=5000, tags=("javascript",))
        self.assertTrue(trending.candidate_is_english(cand))
        self.assertGreaterEqual(trending.marketing_signals(cand), 2)
        self.assertIsNone(trending.teachability(cand))
        self.assertIsNone(trending.topic_from_candidate(cand))

    def test_non_english_summary_rejected_even_with_english_title(self):
        cand = candidate(
            "React hooks guide for developers",
            "Aprenda como usar hooks para construir interfaces "
            "modernas com exemplos praticos para voce agora",
            source="dev.to", tags=("react",))
        self.assertFalse(trending.candidate_is_english(cand))
        self.assertIsNone(trending.topic_from_candidate(cand))

    def test_accented_name_does_not_reject_english_lesson(self):
        cand = candidate(
            "How Jose built a React performance guide for developers",
            "How React rendering works, why memoization helps, and "
            "what developers should measure before optimizing",
            tags=("react",))
        self.assertTrue(trending.candidate_is_english(cand))
        self.assertIsNotNone(trending.topic_from_candidate(cand))

    def test_trending_title_always_rewritten_never_copied(self):
        cand = candidate(
            "TypeScript 6 release: what developers need to know",
            "TypeScript brings faster builds and stricter checks "
            "for teams shipping large applications",
            tags=("typescript",))
        topic = trending.topic_from_candidate(cand)
        self.assertIsNotNone(topic)
        self.assertNotEqual(topic.title, cand.title)
        self.assertNotIn("need to know", topic.title)
        self.assertIn("TypeScript", topic.title)



class TestEvergreen(unittest.TestCase):
    def test_virtual_catalogue_is_huge(self):
        concepts = evergreen.all_concepts()
        self.assertGreaterEqual(len(concepts), 300)
        size = evergreen.virtual_catalogue_size()
        self.assertGreaterEqual(size, 50_000)
        # At 3 Shorts/day the combination space alone lasts decades.
        self.assertGreater(size / 3 / 365, 40)

    def test_permutation_is_bijective_sample(self):
        size = 1000
        values = [evergreen.permute(i, size) for i in range(size)]
        self.assertEqual(sorted(values), list(range(size)))

    def test_distinct_episodes_sample(self):
        slugs = {evergreen.evergreen_pick("short", DAY, slot=0, attempt=i).topic.slug
                 for i in range(500)}
        self.assertEqual(len(slugs), 500)

    def test_backup_interleaves_curated_and_evergreen(self):
        kinds = {evergreen.backup_pick("short", DAY, slot=0, attempt=i).source_kind
                 for i in range(8)}
        self.assertEqual(kinds, {"curated", "evergreen"})

    def test_generated_topics_pass_script_qa_sample(self):
        failures = []
        for attempt in range(200):
            pick = evergreen.evergreen_pick("short", DAY, slot=attempt % 3,
                                            attempt=attempt)
            for fmt in ("short", "long"):
                script = build_script(pick.topic, fmt, angle=pick.angle,
                                      cycle=pick.cycle)
                qa = qa_script(script, pick.topic)
                if not qa["passed"]:
                    failed = {c["name"] for c in qa["checks"]
                              if not c["ok"]}
                    # Long coding pool is code-backed only (Mapped
                    # Types review): codeless evergreen concepts are
                    # Short-eligible and must fail long QA on the
                    # code gate alone, never on content quality.
                    if fmt == "long" and failed <= {
                            "long_code_scene_required",
                            "flagship_structure",
                            "named_api_in_code"}:
                        continue
                    failures.append((pick.topic.slug, fmt,
                                     script.word_count, failed))
        self.assertEqual(failures, [])


class TestSelectionOrder(unittest.TestCase):
    def _trending_fixture(self):
        return [candidate(
            "React compiler release explained for developers",
            "The React compiler automatically memoizes components, reducing "
            "manual useMemo work in large applications")]

    def test_pool_contains_trending_topped_up_to_200(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=self._trending_fixture)
        self.assertEqual(len(candidates), 200)
        trending = [c for c in candidates if c.source_kind == "trending"]
        self.assertEqual(len(trending), 1)
        self.assertEqual(trending[0].pool_rank, 1)
        self.assertGreaterEqual(trending[0].score, trending_module_threshold())
        self.assertTrue(all(c.source_kind in ("curated", "evergreen")
                            for c in candidates if c not in trending))

    def test_backup_when_trending_empty(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto", trending_fetcher=lambda: [])
        self.assertEqual(len(candidates), 200)
        self.assertTrue(all(c.source_kind in ("curated", "evergreen")
                            for c in candidates))

    def test_manual_override_is_only_candidate(self):
        slug = all_topics()[0].slug
        candidates = pipeline._candidates("short", DAY, 0, slug, "auto",
                                          trending_fetcher=self._trending_fixture)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].topic.slug, slug)

    def test_precheck_advances_past_repeat(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "backup")
        first = candidates[0]
        script = build_script(first.topic, "short", angle=first.angle,
                              cycle=first.cycle)
        data = meta.build_metadata(script, first.topic, DAY)
        history = [upload(tags=data["tags"], title=data["title"])]
        chosen, report = pipeline._select_candidate(
            candidates, "short", DAY, 0, history,
            manual=False, allow_repeat=False)
        self.assertNotEqual(chosen.topic.slug, first.topic.slug)
        self.assertTrue(report["advanced"])

    def test_manual_repeat_fails_clearly(self):
        slug = all_topics()[0].slug
        candidates = pipeline._candidates("short", DAY, 0, slug, "auto")
        first = candidates[0]
        script = build_script(first.topic, "short", angle=first.angle,
                              cycle=first.cycle)
        data = meta.build_metadata(script, first.topic, DAY)
        history = [upload(tags=data["tags"], title=data["title"])]
        with self.assertRaises(ValueError):
            pipeline._select_candidate(candidates, "short", DAY, 0, history,
                                       manual=True, allow_repeat=False)
        chosen, _ = pipeline._select_candidate(
            candidates, "short", DAY, 0, history,
            manual=True, allow_repeat=True)
        self.assertEqual(chosen.topic.slug, slug)


class TestManualRerunRotation(unittest.TestCase):
    """Manual reruns must not regenerate the same video.

    Cause of the bug: one trending topic won every day and uniqueness
    only compared against published uploads, so publish-off manual
    samples repeated forever. Manual dispatch now offsets the pool
    by GITHUB_RUN_NUMBER; scheduled slots stay deterministic.
    """

    def _one_trending(self):
        return [candidate(
            "React compiler release explained for developers",
            "The React compiler automatically memoizes components, reducing "
            "manual useMemo work in large applications")]

    def test_offset_only_for_workflow_dispatch(self):
        base = {"GITHUB_RUN_NUMBER": "7", "GITHUB_RUN_ATTEMPT": "1"}
        self.assertEqual(pipeline.manual_run_offset(
            {**base, "GITHUB_EVENT_NAME": "workflow_dispatch"}), 7)
        # Re-run attempt of the same run also moves.
        self.assertEqual(pipeline.manual_run_offset(
            {"GITHUB_EVENT_NAME": "workflow_dispatch",
             "GITHUB_RUN_NUMBER": "7", "GITHUB_RUN_ATTEMPT": "2"}), 8)
        # Scheduled (even publish-paused) and local runs: deterministic.
        self.assertEqual(pipeline.manual_run_offset(
            {**base, "GITHUB_EVENT_NAME": "schedule"}), 0)
        self.assertEqual(pipeline.manual_run_offset(base), 0)
        self.assertEqual(pipeline.manual_run_offset(
            {"GITHUB_EVENT_NAME": "workflow_dispatch",
             "GITHUB_RUN_NUMBER": "junk"}), 0)

    def test_consecutive_run_numbers_pick_different_topics(self):
        heads = []
        for run_number in range(5, 13):
            offset = pipeline.manual_run_offset(
                {"GITHUB_EVENT_NAME": "workflow_dispatch",
                 "GITHUB_RUN_NUMBER": str(run_number),
                 "GITHUB_RUN_ATTEMPT": "1"})
            candidates = pipeline._candidates(
                "short", DAY, 0, None, "auto",
                trending_fetcher=self._one_trending,
                rotation_offset=offset)
            heads.append(candidates[0].topic.slug)
        self.assertEqual(len(set(heads)), len(heads), heads)

    def test_scheduled_pick_unchanged_and_slots_distinct(self):
        for slot in range(3):
            a = pipeline._candidates("short", DAY, slot, None, "auto",
                                     trending_fetcher=self._one_trending)
            b = pipeline._candidates("short", DAY, slot, None, "auto",
                                     trending_fetcher=self._one_trending,
                                     rotation_offset=0)
            self.assertEqual([c.topic.slug for c in a],
                             [c.topic.slug for c in b])
            # Weighted draw: head need not be trending, but the
            # trending candidate is in the 200-pool every coding
            # slot. Slot 2 on launch day is a curiosity slot in the
            # deterministic 70/30 mix: generic pool, no trending.
            self.assertEqual(len(a), 200)
            if slot == 2:
                self.assertEqual({c.source_kind for c in a},
                                 {"curiosity"})
            else:
                self.assertIn("trending", {c.source_kind for c in a})
        slot_heads = {pipeline._candidates(
            "short", DAY, slot, None, "backup")[0].topic.slug
            for slot in range(3)}
        self.assertEqual(len(slot_heads), 3)

    def test_manual_topic_exact_under_rotation(self):
        slug = all_topics()[0].slug
        for offset in (0, 1, 7, 42):
            candidates = pipeline._candidates(
                "short", DAY, 0, slug, "auto",
                trending_fetcher=self._one_trending,
                rotation_offset=offset)
            self.assertEqual([c.topic.slug for c in candidates], [slug])

    def test_rotation_still_advances_past_published_repeat(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=self._one_trending, rotation_offset=3)
        first = candidates[0]
        script = build_script(first.topic, "short", angle=first.angle,
                              cycle=first.cycle)
        data = meta.build_metadata(script, first.topic, DAY)
        history = [upload(tags=data["tags"], title=data["title"])]
        chosen, report = pipeline._select_candidate(
            candidates, "short", DAY, 0, history,
            manual=False, allow_repeat=False)
        self.assertNotEqual(chosen.topic.slug, first.topic.slug)
        self.assertTrue(report["advanced"])

    def test_long_manual_rotation_differs(self):
        heads = {pipeline._candidates(
            "long", DAY, 0, None, "auto",
            trending_fetcher=self._one_trending,
            rotation_offset=offset)[0].topic.slug
            for offset in range(1, 7)}
        self.assertEqual(len(heads), 6)


class TestTopicPool200(unittest.TestCase):
    """200-candidate quality pool, weighted-random selection."""

    def _many_trending(self, count=260):
        topics = ("react hooks", "node streams", "typescript generics",
                  "postgres indexing", "redis caching", "api design",
                  "jwt authentication", "docker deployment",
                  "kubernetes scaling", "graphql federation")
        return [candidate(
            f"{topics[i % len(topics)]} pattern {i} explained for developers",
            f"How {topics[i % len(topics)]} works in production systems "
            f"with example number {i} and measurable trade-offs today",
            source="dev.to", engagement=50 + i, tags=("react", "node"))
            for i in range(count)]

    def test_trending_pool_caps_at_200_scored_deduped(self):
        pool = trending.trending_pool(fetcher=lambda: self._many_trending())
        self.assertEqual(len(pool), 200)
        self.assertEqual([e.rank for e in pool[:3]], [1, 2, 3])
        self.assertTrue(all(e.score >= trending.SCORE_THRESHOLD
                            for e in pool))
        self.assertEqual(len({e.topic.slug for e in pool}), 200)
        scores = [e.score for e in pool]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_pool_no_topup_when_trending_fills_200(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=lambda: self._many_trending())
        self.assertEqual(len(candidates), 200)
        self.assertTrue(all(c.source_kind == "trending"
                            for c in candidates))

    def test_weighted_order_deterministic_and_quality_biased(self):
        def cand(slug, weight):
            topic = all_topics()[0]
            from dataclasses import replace
            return pipeline.Candidate(replace(topic, slug=slug),
                                      "core", 0, "trending",
                                      weight=weight)
        pool = [cand("heavy", 100.0), cand("light", 1.0)]
        first = pipeline._weighted_order(pool, "seed-a")
        self.assertEqual([c.topic.slug for c in first],
                         [c.topic.slug for c in
                          pipeline._weighted_order(pool, "seed-a")])
        wins = sum(pipeline._weighted_order(pool, f"seed-{i}")[0]
                   .topic.slug == "heavy" for i in range(40))
        self.assertGreater(wins, 30)  # ~99% expected at 100:1

    def test_scheduled_draw_reproducible_manual_differs(self):
        fixture = lambda: self._many_trending(20)  # noqa: E731
        a = pipeline._candidates("short", DAY, 1, None, "auto",
                                 trending_fetcher=fixture)
        b = pipeline._candidates("short", DAY, 1, None, "auto",
                                 trending_fetcher=fixture)
        self.assertEqual([c.topic.slug for c in a],
                         [c.topic.slug for c in b])
        manual = pipeline._candidates("short", DAY, 1, None, "auto",
                                      trending_fetcher=fixture,
                                      rotation_offset=9)
        self.assertNotEqual(manual[0].topic.slug, a[0].topic.slug)
        # Different slot draws differently (scheduled slots distinct).
        other_slot = pipeline._candidates("short", DAY, 2, None, "auto",
                                          trending_fetcher=fixture)
        self.assertNotEqual([c.topic.slug for c in other_slot],
                            [c.topic.slug for c in a])

    def test_pool_excludes_published_fingerprint_and_topic(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=lambda: self._many_trending(20))
        first = candidates[0]
        script = build_script(first.topic, "short", angle=first.angle,
                              cycle=first.cycle)
        data = meta.build_metadata(script, first.topic, DAY)
        history = [upload(tags=data["tags"], title=data["title"])]
        chosen, report = pipeline._select_candidate(
            candidates, "short", DAY, 0, history,
            manual=False, allow_repeat=False)
        self.assertNotEqual(chosen.topic.slug, first.topic.slug)
        self.assertEqual(report["pool_size"], 200)
        self.assertEqual(report["selected"]["topic"], chosen.topic.slug)
        self.assertGreater(report["selected"]["score"], 0)


class TestOnlyPublishedUploadedAreDuplicates(unittest.TestCase):
    """User clarification: duplicate exclusion ONLY for published/
    uploaded videos — generated-but-unpublished samples never block."""

    def _meta(self):
        candidates = pipeline._candidates("short", DAY, 0, None, "backup")
        first = candidates[0]
        script = build_script(first.topic, "short", angle=first.angle,
                              cycle=first.cycle)
        return candidates, meta.build_metadata(script, first.topic, DAY)

    def test_generated_sample_record_never_blocks(self):
        _candidates, data = self._meta()
        for state in ("generated", "not_published", "artifact_only"):
            record = upload(tags=data["tags"], title=data["title"])
            record.update(state=state, published=False)
            record.pop("video_id", None)
            verdict = youtube.check_uniqueness([record], data)
            self.assertTrue(verdict["unique"], (state, verdict))
            self.assertEqual(verdict["checked_uploads"], 0)

    def test_uploaded_record_still_blocks(self):
        _candidates, data = self._meta()
        record = upload(tags=data["tags"], title=data["title"])
        record.update(upload_status="processed",
                      privacy_status="public")
        verdict = youtube.check_uniqueness([record], data)
        self.assertFalse(verdict["unique"])

    def test_publish_off_selection_ignores_generated_history(self):
        # No upload history is fetched/used for publish-off samples, so
        # the drawn head is selected even if it was generated before;
        # manual rotation, not exclusion, varies reruns.
        candidates, _data = self._meta()
        for uploads in (None, []):
            chosen, report = pipeline._select_candidate(
                candidates, "short", DAY, 0, uploads,
                manual=False, allow_repeat=False)
            self.assertEqual(chosen.topic.slug, candidates[0].topic.slug)
            self.assertFalse(report["advanced"])


if __name__ == "__main__":
    unittest.main()
