import unittest

from narration_actions import build, states_at


def words(text, interval=.25):
    return [(word, i * interval) for i, word in enumerate(text.split())]


class NarrationActionTests(unittest.TestCase):
    def test_multiple_actions_in_one_sentence_keep_word_timestamps(self):
        spoken = words("When you unlock your smartphone the camera scans your face and verifies your identity")
        actions = build(spoken)
        self.assertEqual([action["kind"] for action in actions], ["open", "scan", "verify"])
        self.assertEqual([action["at"] for action in actions],
                         [spoken[2][1], spoken[7][1], spoken[11][1]])
        self.assertEqual([action["target"] for action in actions], ["phone", "face", "identity"])

    def test_object_identity_and_state_persist_across_action_cues(self):
        spoken = words(
            "You tap the heart and it turns red a request travels to the server "
            "the database records your like the server confirms the request "
            "a response travels back to your smartphone"
        )
        actions = build(spoken)
        self.assertEqual(
            [(action["kind"], action["target"]) for action in actions],
            [("tap", "heart"), ("change", "heart"), ("send", "server"),
             ("record", "database"), ("confirm", "server"), ("confirm", "phone")],
        )
        self.assertEqual(states_at(actions, actions[1]["at"])["heart"], "red")
        self.assertEqual(states_at(actions, actions[-1]["at"])["database"], "recorded")

    def test_negated_actions_do_not_trigger_choreography(self):
        self.assertEqual(build(words("The phone does not unlock and the user never taps the heart")), [])

    def test_action_context_is_kept_for_semantic_audit(self):
        action = build(words("The database records your like"))[0]
        self.assertEqual(action["context"], "the database records your like")
        self.assertEqual(action["object_id"], action["target"])

    def test_world_plan_carries_each_action_into_the_blender_track(self):
        from world_plates import motion_plan
        spoken = words("You tap the heart and it turns red", interval=.2)
        event = dict(shot="real_world", spoken=spoken, start=0, end=2, at=0, prop="handset")
        cuts = list(motion_plan([event]))
        cues = [cue for cut in cuts for cue in cut.get("actions", [])]
        self.assertEqual([(cue["kind"], cue["target"]) for cue in cues],
                         [("tap", "heart"), ("change", "heart")])
        self.assertEqual([cue["at"] for cue in cues], [spoken[1][1], spoken[6][1]])

    def test_ai_target_refines_the_action_cue_used_by_blender(self):
        from world_plates import _action_cues
        spoken = words("When you unlock your smartphone")
        planned = [dict(index=2, kind="open", target="smartphone",
                        object_id="smartphone", context="unlock your smartphone")]
        cue = _action_cues(spoken, planned)[0]
        self.assertEqual(cue["at"], spoken[2][1])
        self.assertEqual(cue["target"], "smartphone")
        self.assertEqual(cue["object_id"], "smartphone")

    def test_semantic_audit_samples_at_each_action_timestamp(self):
        from rendered_semantics import action_samples
        shot = dict(first=24, stop=72, actions=[
            dict(at=1.25, kind="scan", object_id="face"),
            dict(at=2.1, kind="verify", object_id="identity"),
        ])
        self.assertEqual(action_samples(shot, offset=24, fps=24), [
            dict(frame=48, action=None),
            dict(frame=30, action=shot["actions"][0]),
            dict(frame=51, action=shot["actions"][1]),
        ])


if __name__ == "__main__":
    unittest.main()
