import unittest
from datetime import date, timedelta

from scalewithtech import script as script_mod
from scalewithtech.topics import (all_topics, coding_topics, get_topic,
                                 topic_for_date)

EXPECTED_CATEGORIES = {
    "JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Backend",
    "Databases", "APIs", "Security", "Testing", "Browser & Performance",
    "DevOps & Cloud", "System Design", "AI Engineering", "Career", "Tech Facts",
    "Microfrontends", "Microservices",
}


class TestTopics(unittest.TestCase):
    def test_catalogue_size_and_coverage(self):
        topics = all_topics()
        self.assertGreaterEqual(len(topics), 60)
        categories = {t.category for t in topics}
        self.assertTrue(EXPECTED_CATEGORIES.issubset(categories),
                        f"missing: {EXPECTED_CATEGORIES - categories}")

    def test_topic_fields(self):
        for topic in all_topics():
            self.assertTrue(topic.slug and topic.title and topic.hook)
            self.assertGreaterEqual(len(topic.points), 3)
            self.assertTrue(topic.misconception and topic.fact)
            self.assertTrue(topic.sources)
            for url in topic.sources:
                self.assertTrue(url.startswith("https://"), url)

    def test_rotation_no_repeat_within_cycle(self):
        # Automatic rotation is coding-only (70/30 content mix);
        # Career/Tech Facts seeds are manual-only.
        topics = coding_topics()
        start = date(2026, 3, 1)
        seen = [topic_for_date("short", start + timedelta(days=i)).slug
                for i in range(len(topics))]
        self.assertEqual(len(seen), len(set(seen)))

    def test_rotation_deterministic_and_formats_differ(self):
        day = date(2026, 6, 15)
        self.assertEqual(topic_for_date("short", day), topic_for_date("short", day))
        self.assertNotEqual(topic_for_date("short", day).slug,
                            topic_for_date("long", day).slug)

    def test_three_slots_distinct_topics_per_day(self):
        for offset in range(30):
            day = date(2026, 3, 1) + timedelta(days=offset)
            slugs = {topic_for_date("short", day, slot=s).slug for s in (0, 1, 2)}
            self.assertEqual(len(slugs), 3, f"{day}: {slugs}")

    def test_get_topic_unknown(self):
        with self.assertRaises(KeyError):
            get_topic("no-such-topic-xyz")


class TestScript(unittest.TestCase):
    def test_short_scripts_pass_qa_for_all_topics(self):
        failures = []
        for topic in all_topics():
            script = script_mod.build_short(topic)
            qa = script_mod.qa_script(script, topic)
            if not qa["passed"]:
                failures.append((topic.slug, qa["checks"]))
        self.assertEqual(failures, [])

    def test_long_scripts_pass_qa_for_all_topics(self):
        failures = []
        for topic in all_topics():
            script = script_mod.build_long(topic)
            qa = script_mod.qa_script(script, topic)
            if not qa["passed"]:
                failures.append((topic.slug, qa["checks"]))
        self.assertEqual(failures, [])

    def test_short_word_bounds(self):
        for topic in all_topics()[:10]:
            script = script_mod.build_short(topic)
            self.assertTrue(62 <= script.word_count <= 98, script.word_count)
            self.assertTrue(30 <= script.estimated_seconds() <= 45,
                            script.estimated_seconds())
            self.assertEqual(script.scenes[0].kind, "hook")

    def test_long_structure(self):
        topic = all_topics()[0]
        script = script_mod.build_long(topic)
        kinds = [s.kind for s in script.scenes]
        self.assertEqual(kinds[0], "hook")
        self.assertIn("roadmap", kinds)  # flagship Long roadmap required
        chapters = {scene.chapter for scene in script.scenes if scene.chapter}
        self.assertTrue(5 <= len(chapters) <= 8, chapters)
        self.assertIn("exercise", kinds)
        self.assertTrue(430 <= script.word_count <= 1000, script.word_count)

    def test_code_syntax_check(self):
        ok, _ = script_mod.check_code_syntax("const x = 1;\nconsole.log(x);", "javascript")
        self.assertTrue(ok)
        ok, _ = script_mod.check_code_syntax("const = ;", "javascript")
        # Only meaningful when node is installed; otherwise it skips as ok.
        import shutil
        if shutil.which("node"):
            self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
