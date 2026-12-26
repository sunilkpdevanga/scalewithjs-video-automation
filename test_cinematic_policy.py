"""Regression: a relabeled box is not a premium physical scene."""
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import unittest
from cinematic_policy import promote, require, assess, verify_folder, POLICY
from visual_recovery import assign_cuts, repair_plan
from entity_world import compile_world, snapshot
from mechanism_visual import build, apply
from test_visual_recovery import event, row

def timeline(lines):
    events=[]; start=0
    for i,line in enumerate(lines):
        e=event(line,i,start)
        apply(e,build(e))
        e["editorial"]=True
        events.append(e);start=e["end"]
    return events

class CinematicPolicyTests(unittest.TestCase):
    def test_old_clip_style_cannot_publish(self):
        events=timeline(["Smart doorbells receive remote commands","The connection keeps dropping",
                         "Consistency and synchronization affect reliability"])
        self.assertFalse(assess(events)["passed"])
        with self.assertRaisesRegex(ValueError,"native cinematic coverage"):
            require(events)

    def test_native_doorbell_context_and_persistent_status(self):
        events=timeline(["Your smart doorbell sends a command to the router","The connection drops before the response",
                         "The smart doorbell reconnects and receives the response"])
        promote(events,{"title":"Smart doorbell remote commands"})
        plan=assign_cuts(events)
        self.assertTrue(require(events)["passed"])
        self.assertTrue(all(c["native_primary"]=="doorbell" for c in plan))
        world=compile_world(plan,24)["episode"]
        self.assertEqual(len([e for e in world["entities"] if e["kind"]=="doorbell"]),1)
        fail=next(a for a in world["actions"] if a["kind"]=="fail")
        restore=next(a for a in world["actions"] if a["kind"]=="restore")
        self.assertEqual(snapshot(world,fail["frame"])["doorbell"]["status"],"failed")
        self.assertNotEqual(snapshot(world,restore["frame"])["doorbell"]["status"],"failed")
        self.assertEqual(snapshot(world,fail["frame"])["doorbell"]["position"],snapshot(world,restore["frame"])["doorbell"]["position"])

    def test_native_route_across_domains(self):
        for title,line,kind in [
            ("Smart thermostat","The smart thermostat sends data to the router","thermostat"),
            ("Smartwatch","The smartwatch receives a message","watch"),
            ("CPU","The processor sends data to the server","chip"),
            ("DNS","The DNS resolver maps IP address to hostname","resolver"),
            ("Database","The database stores a record","database")]:
            with self.subTest(title=title):
                events=timeline([line])
                promote(events,{"title":title})
                plan=assign_cuts(events)
                self.assertTrue(require(events)["passed"])
                world=compile_world(plan,24)["episode"]
                self.assertIn(kind,{e["kind"] for e in world["entities"]})

    def test_unsupported_subject_is_not_invented(self):
        events=timeline(["Priority ordering balances availability and consistency"])
        promote(events,{"title":"Unmodeled feature"})
        assign_cuts(events)
        self.assertFalse(assess(events)["passed"])

    def test_release_rejects_changed_or_legacy_native_evidence(self):
        events=timeline(["The smart doorbell sends a command"])
        from adaptive_storyboard import compile_episode
        events=compile_episode(events,{"title":"Smart doorbell"})
        plan=assign_cuts(events)
        with TemporaryDirectory() as tmp:
            root=Path(tmp);plates=root/"world-plates";plates.mkdir()
            (root/"review.json").write_text(json.dumps({"cinematic_policy":POLICY}))
            (root/"direction.json").write_text(json.dumps(events))
            (plates/"renderer.json").write_text(json.dumps({"renderer":"native","visual_backend":"native","preview_only":False}))
            (plates/"motion.json").write_text(json.dumps(plan))
            with patch("hosted_render.verify_evidence"):
                self.assertTrue(verify_folder(root)["passed"])
                (plates/"motion.json").write_text(json.dumps([dict(plan[0],subject="handset")]))
                with self.assertRaisesRegex(ValueError,"motion manifest"):verify_folder(root)
                (root/"review.json").write_text("{}")
                with self.assertRaisesRegex(ValueError,"Missing native-first"):verify_folder(root)

    def test_recovery_does_not_downgrade_native(self):
        events=timeline(["The smart doorbell sends the command"])
        promote(events,{"title":"Doorbell"})
        assign_cuts(events)
        revised,changed=repair_plan(events,[row(events[0])],1,native_first=True,pre_render=False)
        self.assertEqual(revised,events)
        self.assertFalse(changed)
        revised,changed=repair_plan(events,[row(events[0])],1,native_first=True,pre_render=True)
        self.assertTrue(changed)
        self.assertEqual(revised[0]["shot"],"real_world")
        self.assertNotEqual(revised[0]["native_camera"],events[0]["native_camera"])

if __name__=="__main__":unittest.main()
