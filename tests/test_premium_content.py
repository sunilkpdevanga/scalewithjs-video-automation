"""Premium-content regression tests.

The rejected sample taught from a dev.to summary: an AI-disclosure line
became a learning point, a first-person blog headline became the title,
and generic filler replaced the lesson. Every test here pins one of
those failure modes shut.
"""

import unittest
from datetime import date, datetime, timedelta, timezone

from scalewithtech import metadata as meta
from scalewithtech import trending
from scalewithtech.models import Scene, Script, Topic
from scalewithtech.script import (CANONICAL_LESSONS, build_long,
                                  build_short, canonical_for_text,
                                  qa_script, rewrite_channel_title)
from scalewithtech.topics import (all_topics, clean_lesson_text,
                                  is_first_person_title, is_junk_text)

DAY = date(2026, 12, 31)
NOW = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)

JUNK_SUMMARY = ("AI disclosure: this article was written with Claude. "
                "In this article I share my journey and what I learned.")


def candidate(title, summary, tags=(), source="dev.to"):
    return trending.Candidate(
        title=title, summary=summary, url="https://dev.to/example/post",
        source=source, published_at=NOW - timedelta(hours=3),
        engagement=300, tags=tags)


def cursor_candidate():
    return candidate(
        "I lost 86 of my 1,000 rows to cursor pagination",
        JUNK_SUMMARY, tags=("database", "pagination"))


class TestJunkFiltering(unittest.TestCase):
    def test_ai_disclosure_summary_is_junk(self):
        self.assertTrue(is_junk_text(
            "AI disclosure: this article was written with Claude."))
        self.assertEqual(clean_lesson_text(JUNK_SUMMARY), "")

    def test_junk_sentence_removed_teachable_sentence_kept(self):
        cleaned = clean_lesson_text(
            "AI disclosure: this article was written with Claude. "
            "Cursor pagination anchors pages on the last row returned.")
        self.assertNotIn("Claude", cleaned)
        self.assertIn("Cursor pagination", cleaned)

    def test_first_person_blog_voice_detected(self):
        self.assertTrue(is_first_person_title(
            "I lost 86 of my 1,000 rows to cursor pagination"))
        self.assertTrue(is_first_person_title("How I built my API"))
        self.assertFalse(is_first_person_title(
            "Cursor Pagination Can Silently Skip Rows"))

    def test_junk_summary_without_concept_is_skipped(self):
        cand = candidate("My morning routine", JUNK_SUMMARY)
        self.assertFalse(trending.summary_is_usable(cand))
        self.assertIsNone(trending.topic_from_candidate(cand))
        self.assertEqual(trending.rank_candidates([cand], now=NOW), [])

    def test_disclosure_word_does_not_match_closure_concept(self):
        # "disclosure" contains "closure"; matching is word-boundary only.
        self.assertIsNone(canonical_for_text(JUNK_SUMMARY))


class TestTitleRewrite(unittest.TestCase):
    def test_cursor_pagination_title_rewritten_from_concept(self):
        title = rewrite_channel_title(
            "I lost 86 of my 1,000 rows to cursor pagination")
        self.assertEqual(
            title,
            "Cursor Pagination Can Silently Skip Rows — Here's the Fix")
        self.assertFalse(is_first_person_title(title))
        self.assertNotIn("my", title.lower().split())

    def test_clean_curated_title_passes_through(self):
        title = "Closures: Functions That Remember Their Scope"
        self.assertEqual(rewrite_channel_title(title), title)

    def test_trending_topic_title_is_channel_voice(self):
        topic = trending.topic_from_candidate(cursor_candidate())
        self.assertIsNotNone(topic)
        self.assertFalse(is_first_person_title(topic.title))
        self.assertNotIn("1,000", topic.title)


class TestCursorPaginationLesson(unittest.TestCase):
    def setUp(self):
        self.topic = trending.topic_from_candidate(cursor_candidate())
        self.assertIsNotNone(self.topic)

    def test_topic_grounded_in_concept_not_summary(self):
        joined = " ".join(self.topic.points)
        self.assertIn("cursor", joined.lower())
        self.assertNotIn("Claude", joined)
        self.assertNotIn("disclosure", joined.lower())
        self.assertEqual(self.topic.origin, "trending")

    def test_long_script_hook_code_pitfalls_and_qa(self):
        script = build_long(self.topic)
        kinds = [s.kind for s in script.scenes]
        self.assertEqual(kinds[0], "hook")
        self.assertIn("roadmap", kinds)  # flagship Long roadmap
        self.assertIn("code", kinds)
        self.assertIn("pitfall", kinds)
        code = "\n".join(s.code for s in script.scenes if s.kind == "code")
        self.assertIn("(created_at, id)", code)
        self.assertIn("ORDER BY created_at DESC, id DESC", code)
        hook = script.scenes[0].narration
        self.assertTrue(hook.startswith("Hi precious viewers, welcome to ScaleWithTech, where you will get daily tech insights, JavaScript, frameworks, AI tools, and interesting real-time facts to help you grow faster."))
        self.assertTrue(qa_script(script, self.topic)["passed"],
                        qa_script(script, self.topic)["checks"])
        # Tiered duration: deep concepts run 12-20 min.
        band = (480, 3200) if script.duration_tier == "deep" \
            else (430, 1000)
        self.assertTrue(band[0] <= script.word_count <= band[1],
                        (script.duration_tier, script.word_count))

    def test_short_script_word_count_and_qa(self):
        script = build_short(self.topic)
        self.assertTrue(62 <= script.word_count <= 98,
                        script.word_count)
        self.assertTrue(qa_script(script, self.topic)["passed"],
                        qa_script(script, self.topic)["checks"])

    def test_metadata_has_no_blog_voice_or_summary_garbage(self):
        script = build_long(self.topic)
        data = meta.build_metadata(script, self.topic, DAY)
        self.assertFalse(is_first_person_title(data["title"]))
        body = data["description"].split("Disclosure:")[0]
        self.assertNotIn("Claude", body)
        self.assertNotIn("In this video", data["description"])
        self.assertIn("You will learn:", data["description"])


class TestCanonicalLibrary(unittest.TestCase):
    def test_at_least_twelve_concepts_with_code(self):
        self.assertGreaterEqual(len(CANONICAL_LESSONS), 12)
        for lesson in CANONICAL_LESSONS:
            self.assertTrue(lesson.code.strip(), lesson.key)
            self.assertTrue(lesson.hook and lesson.mechanism
                            and lesson.pitfalls and lesson.checklist,
                            lesson.key)
            self.assertFalse(is_first_person_title(lesson.title),
                             lesson.key)

    def test_required_concepts_present(self):
        keys = {lesson.key for lesson in CANONICAL_LESSONS}
        for required in ("cursor-pagination", "offset-pagination",
                         "database-indexing", "caching", "queues",
                         "rate-limiting", "jwt-auth"):
            self.assertIn(required, keys)


def junk_script() -> tuple[Script, Topic]:
    """A script shaped like the rejected sample."""
    topic = Topic(
        slug="junk", category="Databases",
        title="I lost 86 of my 1,000 rows",
        hook="This just started trending and is worth understanding "
             "properly.",
        points=("AI disclosure: this article was written with Claude",),
        code="", language="javascript", misconception="x", fact="y",
        sources=(), tags=(), origin="trending")
    scenes = [
        Scene(kind="hook", heading="I lost 86 of my 1,000 rows",
              narration="This just started trending in Databases, and it "
                        "is worth understanding properly, so stay tuned "
                        "for a while as we talk around the subject in "
                        "general terms without getting specific."),
        Scene(kind="roadmap", heading="What we will cover",
              bullets=("What it is: AI disclosure: this article was "
                       "written with Claude...",),
              narration="Here is the roadmap. In this video we will "
                        "cover what it is and why it matters and how to "
                        "evaluate it and what to try first today."),
    ]
    scenes += [
        Scene(kind="point", heading=f"Part {i}",
              narration="Ideas like this change how work is done day to "
                        "day, so understanding the mechanism early is an "
                        "advantage, not trivia, for every developer "
                        "watching this lesson right now today.")
        for i in range(9)
    ]
    script = Script(format="long", topic_slug="junk",
                    title="I lost 86 of my 1,000 rows", scenes=scenes)
    return script, topic


class TestQaRejectsJunk(unittest.TestCase):
    def failed_checks(self, script, topic):
        qa = qa_script(script, topic)
        self.assertFalse(qa["passed"])
        return {c["name"] for c in qa["checks"] if not c["ok"]}

    def test_filler_script_fails_qa(self):
        script, topic = junk_script()
        failed = self.failed_checks(script, topic)
        # Roadmap scenes are required in flagship Longs; this junk
        # roadmap still fails filler/junk/truncation/structure gates.
        for expected in ("no_banned_phrases", "no_junk_text",
                         "no_first_person_title",
                         "relevant_code_or_visual", "no_truncated_bullets",
                         "no_repeated_sentences"):
            self.assertIn(expected, failed)

    def test_repeated_sentences_fail(self):
        topic = all_topics()[0]
        script = build_long(topic)
        sentence = ("The mechanism rewards careful measurement under "
                    "real production load every single time.")
        script.scenes[3].narration += " " + sentence
        script.scenes[4].narration += " " + sentence
        self.assertIn("no_repeated_sentences",
                      self.failed_checks(script, topic))

    def test_truncated_bullet_fails(self):
        topic = all_topics()[0]
        script = build_long(topic)
        script.scenes[1].bullets = ("Anchoring the cursor on the last...",)
        self.assertIn("no_truncated_bullets",
                      self.failed_checks(script, topic))

    def test_missing_code_fails_technical_long(self):
        topic = all_topics()[0]
        script = build_long(topic)
        script.scenes = [s for s in script.scenes
                         if s.kind not in ("code", "diagram", "point")]
        self.assertIn("relevant_code_or_visual",
                      self.failed_checks(script, topic))

    def test_weak_hook_fails(self):
        topic = all_topics()[0]
        script = build_long(topic)
        script.scenes[0].narration = (
            "Welcome back to the channel for another lesson about a "
            "topic that some people have been discussing recently in "
            "various places around the internet and elsewhere too.")
        self.assertIn("hook_quality",
                      self.failed_checks(script, topic))


class TestWordCounts(unittest.TestCase):
    def test_sample_topics_long_and_short_ranges(self):
        for topic in all_topics()[::13]:
            short = build_short(topic)
            self.assertTrue(62 <= short.word_count <= 98,
                            (topic.slug, short.word_count))
            long = build_long(topic)
            band = (480, 3200) if long.duration_tier == "deep" \
                else (430, 1000)
            self.assertTrue(band[0] <= long.word_count <= band[1],
                            (topic.slug, long.duration_tier,
                             long.word_count))
            self.assertTrue(qa_script(long, topic)["passed"], topic.slug)
            self.assertTrue(qa_script(short, topic)["passed"], topic.slug)


if __name__ == "__main__":
    unittest.main()


class TestEngagementStructure(unittest.TestCase):
    """Retention structure mirroring the reference Short."""

    def setUp(self):
        self.topic = trending.topic_from_candidate(cursor_candidate())

    def test_short_structure(self):
        script = build_short(self.topic)
        kinds = [s.kind for s in script.scenes]
        # Huge hook word first; hook is greeting + myth + stakes,
        # never a preview of point 3 (sample23).
        self.assertEqual(kinds[0], "hook")
        self.assertLessEqual(len(script.scenes[0].heading.split()), 3)
        self.assertNotIn("third:", script.scenes[0].narration.lower())
        self.assertNotIn("third decides",
                         script.scenes[0].narration.lower())
        self.assertIn("hi precious viewers",
                      script.scenes[0].narration.lower())
        self.assertTrue(any(word in script.scenes[0].narration.lower()
                            for word in ("wrong.", "silently",
                                         "skip", "break", "cost")))
        # Numbered beats 1/2/3 with progress fractions.
        numbered = [s for s in script.scenes
                    if s.heading[:2].rstrip(".").isdigit()]
        self.assertGreaterEqual(len(numbered), 3)
        self.assertEqual(numbered[0].bullets, ("1 / 3",))
        # Flagship Short: one real-code proof scene (before/after
        # mistake->fix is the Long structure), machine-readable.
        bodies = [s.body for s in script.scenes if s.kind == "code"]
        self.assertEqual(bodies, ["fix_code"])
        # Recap chips, payoff, easy-choice CTA, clean ending (no
        # loop slogan echoing the hook word, e.g. "Myth checked.").
        self.assertIn("recap", kinds)
        last = script.scenes[-1]
        self.assertEqual(last.kind, "cta")
        self.assertIn("comment 1 ", last.narration.lower())
        self.assertTrue(last.narration.rstrip().endswith(
            "See you in the next video."))
        self.assertLessEqual(len(last.narration.split()), 42)
        self.assertTrue(qa_script(script, self.topic)["passed"])

    def test_long_structure(self):
        script = build_long(self.topic)
        kinds = [s.kind for s in script.scenes]
        self.assertEqual(kinds[0], "hook")
        self.assertLessEqual(len(script.scenes[0].heading.split()), 3)
        # Cold open is greeting + claim/myth + stakes, with no
        # preview of point 3 before points 1, 2, 3 (sample23).
        self.assertNotIn("third:", script.scenes[0].narration.lower())
        self.assertIn("hi precious viewers",
                      script.scenes[0].narration.lower())
        # Mid-video re-hook near the middle.
        rehook = [i for i, s in enumerate(script.scenes)
                  if "still with me" in s.heading.lower()]
        self.assertEqual(len(rehook), 1)
        self.assertTrue(0.25 < rehook[0] / len(script.scenes) < 0.8)
        # Bad -> fix contrast and payoff + next-video tease ending.
        bodies = [s.body for s in script.scenes if s.kind == "code"]
        self.assertIn("bad_code", bodies)
        self.assertIn("fix_code", bodies)
        self.assertIn("next lesson",
                      script.scenes[-1].narration.lower())
        self.assertTrue(qa_script(script, self.topic)["passed"])

    def test_metadata_engagement_fields(self):
        for builder, series in ((build_short, "ScaleWithTech Daily"),
                                (build_long, None)):
            script = builder(self.topic)
            data = meta.build_metadata(script, self.topic, DAY)
            if series:
                self.assertEqual(data["series"], series)
            self.assertLessEqual(len(data["thumbnail_text"].split()), 5)
            self.assertNotEqual(data["thumbnail_text"].lower(),
                                data["title"].lower())
            lines = data["description"].splitlines()
            self.assertTrue(lines[0] and lines[1])  # hook + payoff
            self.assertIn("comment 1, 2 or 3",
                          data["pinned_comment"].lower())
            hashtags = [w for w in data["description"].split()
                        if w.startswith("#")]
            self.assertLessEqual(len(hashtags), 6)

    def test_qa_requires_engagement_structure(self):
        topic = all_topics()[0]
        script = build_short(topic)
        script.scenes = [s for s in script.scenes if s.kind != "cta"]
        failed = {c["name"] for c in qa_script(script, topic)["checks"]
                  if not c["ok"]}
        self.assertIn("cta_choice", failed)
        long_script = build_long(topic)
        long_script.scenes = [s for s in long_script.scenes
                              if "still with me" not in
                              s.heading.lower()]
        failed = {c["name"]
                  for c in qa_script(long_script, topic)["checks"]
                  if not c["ok"]}
        self.assertIn("mid_video_rehook", failed)
