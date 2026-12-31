import os
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from scalewithtech import evergreen, llm, metadata as meta, pipeline, trending, youtube
from scalewithtech.config import ANGLE_IDS, PALETTES, variant_for_seed, variant_seed
from scalewithtech.script import build_long, build_script, build_short, qa_script
from scalewithtech.topics import all_topics, rotation_pick

DAY = date(2026, 12, 31)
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
                    failures.append((pick.topic.slug, fmt, script.word_count))
        self.assertEqual(failures, [])


class TestSelectionOrder(unittest.TestCase):
    def _trending_fixture(self):
        return [candidate(
            "React compiler release explained for developers",
            "The React compiler automatically memoizes components, reducing "
            "manual useMemo work in large applications")]

    def test_trending_first_then_backup(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto",
            trending_fetcher=self._trending_fixture)
        self.assertEqual(candidates[0].source_kind, "trending")
        self.assertIn(candidates[1].source_kind, ("curated", "evergreen"))

    def test_backup_when_trending_empty(self):
        candidates = pipeline._candidates(
            "short", DAY, 0, None, "auto", trending_fetcher=lambda: [])
        self.assertIn(candidates[0].source_kind, ("curated", "evergreen"))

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


if __name__ == "__main__":
    unittest.main()
