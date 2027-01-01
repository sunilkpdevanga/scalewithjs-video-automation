"""Regressions for the sample17 Data Fetching Caching review (6.5/10).

Defects: confusing hook grammar ("Data is fresh while a cached fetch
keeps serving stale responses"), generic filler ("Third matters",
"smallest concrete case: one input"), truncated recap label
("Fetch requests in server components can"), visual bars overlapping
text, weak first-frame thumbnail title, and no code example despite
the lesson having relevant Next.js fetch code.
"""

import unittest

from scalewithtech.config import FORMATS
from scalewithtech.evergreen import _topic_for, all_concepts
from scalewithtech.quality import qa_script_content
from scalewithtech.scene3d import DIM_BY_KIND
from scalewithtech.script import build_long, build_short, qa_script
from scalewithtech.teaching_qa import (generic_filler_hits,
                                       hook_grammar_reasons,
                                       label_fragment_reasons)
from scalewithtech.visuals import SceneAnimator, complete_label


def caching_topic():
    for concept in all_concepts():
        if concept.name == "Data Fetching Caching":
            return _topic_for(concept, "performance", "beginner",
                              "production")
    raise AssertionError("Data Fetching Caching concept missing")


class TestSample17Script(unittest.TestCase):
    def test_short_hook_clear_code_present_no_filler(self):
        topic = caching_topic()
        script = build_short(topic, "performance")
        hook = script.scenes[0]
        self.assertIn(
            "Your Next.js data looks fresh, but the cache is "
            "serving stale responses", hook.narration)
        self.assertIn("looks fresh, but", hook.body)
        self.assertEqual(generic_filler_hits(script.narration), [])
        self.assertEqual(hook_grammar_reasons(
            hook.narration + " " + hook.body), [])
        code = "\n".join(s.code for s in script.scenes if s.code)
        self.assertIn("next: { revalidate: 60, tags:", code)
        recap = next(s for s in script.scenes if s.kind == "recap")
        for bullet in recap.bullets:
            self.assertEqual(label_fragment_reasons(bullet), [], bullet)
        self.assertTrue(qa_script(script, topic)["passed"],
                        [c for c in qa_script(script, topic)["checks"]
                         if not c["ok"]])
        content = qa_script_content(script, fmt="short",
                                    technical=True,
                                    lesson_has_code=True)
        self.assertTrue(content["passed"],
                        [c for c in content["checks"] if not c["ok"]])

    def test_long_same_voice_lesson_code_and_no_filler(self):
        topic = caching_topic()
        script = build_long(topic, "performance")
        self.assertEqual(generic_filler_hits(script.narration), [])
        code = "\n".join(s.code for s in script.scenes if s.code)
        self.assertIn("revalidate: 60", code)
        self.assertIn('tags: ["posts"]', code)
        self.assertTrue(qa_script(script, topic)["passed"],
                        [c for c in qa_script(script, topic)["checks"]
                         if not c["ok"]])


class TestQaGatesRejectOldDefects(unittest.TestCase):
    def test_old_hook_grammar_rejected(self):
        self.assertTrue(hook_grammar_reasons(
            "MYTH. Data is fresh while a cached fetch keeps "
            "serving stale responses. Wrong."))
        self.assertEqual(hook_grammar_reasons(
            "MYTH. Your Next.js data looks fresh, but the cache "
            "is serving stale responses. Wrong."), [])

    def test_old_filler_rejected(self):
        for text in ("Third matters.",
                     "Take the smallest concrete case: one input, "
                     "one expected output.",
                     "Choose Caching when its guarantee matters.",
                     "Get Caching wrong and the failure hides until "
                     "real users arrive."):
            self.assertTrue(generic_filler_hits(text), text)

    def test_truncated_recap_label_rejected(self):
        self.assertTrue(label_fragment_reasons(
            "1 · Fetch requests in server components can"))
        self.assertEqual(label_fragment_reasons(
            "1 · Set revalidate on every cached fetch"), [])
        self.assertEqual(
            complete_label("1 · Fetch requests in server "
                           "components can"),
            "1 · Fetch requests in server components")

    def test_code_required_when_lesson_has_code(self):
        topic = caching_topic()
        script = build_short(topic, "performance")
        script.scenes = [s for s in script.scenes if not s.code]
        content = qa_script_content(script, fmt="short",
                                    technical=True,
                                    lesson_has_code=True)
        self.assertFalse(content["passed"])
        self.assertIn("code_example_required",
                      [c["name"] for c in content["checks"]
                       if not c["ok"]])


class TestSample17Visuals(unittest.TestCase):
    def test_first_frame_has_title_hook_and_belief(self):
        topic = caching_topic()
        script = build_short(topic, "performance")
        animator = SceneAnimator(script.scenes[0], FORMATS["short"],
                                 topic, 0, len(script.scenes), 8.0)
        self.assertEqual(animator.hook_layout["lesson_title"],
                         "Data Fetching Caching")
        starts = [el["start"] for el in animator.elements]
        self.assertTrue(any(start < 0 for start in starts),
                        "hook elements must be visible at t=0")
        frame = animator.frame(0.0, global_t=0.0, progress=0.0)
        self.assertEqual(frame.size,
                         (FORMATS["short"].width,
                          FORMATS["short"].height))

    def test_world_dimmed_under_text(self):
        # Bright 3D bars must not cross hook/point text.
        self.assertGreaterEqual(DIM_BY_KIND["hook"], 0.5)
        self.assertGreaterEqual(DIM_BY_KIND["point"], 0.6)


class TestCatalogueAuditSample(unittest.TestCase):
    def test_evergreen_sample_no_filler_or_truncated_chips(self):
        from scalewithtech.config import ANGLE_IDS
        for concept in all_concepts()[::23]:
            for angle in ANGLE_IDS:
                topic = _topic_for(concept, angle, "beginner",
                                   "production")
                script = build_short(topic, angle)
                self.assertEqual(
                    generic_filler_hits(script.narration), [],
                    (topic.slug, angle))
                for scene in script.scenes:
                    for bullet in scene.bullets:
                        if bullet[:2].rstrip(" ·").isdigit():
                            self.assertEqual(
                                label_fragment_reasons(bullet), [],
                                (topic.slug, bullet))


if __name__ == "__main__":
    unittest.main()
