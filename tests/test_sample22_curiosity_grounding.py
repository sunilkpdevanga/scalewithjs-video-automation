"""Sample22 regression: curiosity point grounding.

Short22 "Why Is Every Username Already Taken?" QA-failed
complete_numbered_points: "3. New names collide: not grounded in
the lesson topic". Diagram labels are an input->mechanism->result
chain; using label 3 as point 3's heading mismatched the mechanism
narration ("Adding numbers works..."). Script QA also grounded
points against topic.points/scene bodies — tautological — so it
passed what video QA failed.

Fix: point headings derive from the point itself (curiosity and
coding, Short and Long), point trims must stay grounded in their
heading/title, and script QA grounding terms mirror video QA.
"""
import unittest
from dataclasses import replace

from scalewithtech.quality import qa_script_content
from scalewithtech.script import build_script, qa_script
from scalewithtech.topics import (CURIOSITY_ANGLES,
                                  all_curiosity_topics, get_topic)


class TestSample22Username(unittest.TestCase):
    def test_point_heading_matches_narration(self):
        topic = get_topic("curiosity-username-already-taken")
        script = build_script(topic, "short")
        points = [s for s in script.scenes if s.kind == "point"]
        self.assertEqual(len(points), 3)
        # Heading is the point's own clause, not the diagram
        # result label "New names collide".
        self.assertNotIn("New names collide", points[2].heading)
        self.assertTrue(
            any(word in points[2].narration.lower()
                for word in points[2].heading.lower().split()
                if len(word) > 3),
            (points[2].heading, points[2].narration))
        for qa in (qa_script(script, topic),
                   qa_script_content(script, fmt="short")):
            check = next(c for c in qa["checks"]
                         if c["name"] == "complete_numbered_points")
            self.assertTrue(check["ok"], check)


class TestCuriosityCatalogueGroundingAudit(unittest.TestCase):
    def test_all_entries_all_angles_both_gates(self):
        failures = []
        for topic in all_curiosity_topics():
            for angle in CURIOSITY_ANGLES:
                variant = replace(
                    topic,
                    slug=topic.slug + (f"-{angle}"
                                       if angle != "core" else ""))
                for fmt in ("short", "long"):
                    script = build_script(variant, fmt, angle=angle)
                    for gate, qa in (
                            ("script", qa_script(script, variant)),
                            ("content",
                             qa_script_content(script, fmt=fmt))):
                        bad = [(c["name"], c["detail"])
                               for c in qa["checks"] if not c["ok"]]
                        if bad:
                            failures.append(
                                (topic.slug, angle, fmt, gate, bad))
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
