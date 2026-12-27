import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_visual_recovery import event, row
from adaptive_storyboard import compile_episode, validate_events
from visual_recovery import repair_plan, assign_cuts
from entity_world import compile_world
from catalog_engine import generate, DEMONSTRATIONS, reserve_candidates, authored_model, draft, reference_context
from catalog_index import by_id
from animation_contract import plan_beats

class ProductionRecovery(unittest.TestCase):
    def test_repair_restores_grounded_entities_and_action(self):
        for line in ("the database sends a record to the server",
                     "the motor rotates a gear", "the sensor sends a measurement to the monitor",
                     "the payment server verifies a transaction"):
            with self.subTest(line=line):
                e=compile_episode([event(line)],{})[0]
                previous=copy.deepcopy(e)
                # Deliberately retain only one actual mentioned subject,
                # simulating an incorrectly selected scene with no relationship.
                e["adaptive_entities"]=e["adaptive_entities"][:1]
                e["native_primary"]=e["adaptive_entities"][0]["id"]
                e["adaptive_actions"]=[]
                fixed,changes=repair_plan([e],[row(e)],1,native_first=True,pre_render=True)
                self.assertIn("grounded_entity_action_regeneration",changes[0]["reasons"])
                self.assertEqual(fixed[0]["spoken"],previous["spoken"])
                self.assertEqual(fixed[0]["end"],previous["end"])
                self.assertGreater(len(fixed[0]["adaptive_entities"]),1)
                self.assertTrue(fixed[0]["adaptive_actions"])
                validate_events(fixed)
                world=compile_world(assign_cuts(fixed),24)["episode"]
                self.assertTrue(world["actions"])

    def test_incident_visuals_are_routed_packets_not_antenna_or_layers(self):
        events=[event("data getting stuck lost or corrupted",0,0),
                event("implement network isolation to ensure",1,4),
                event("implement the chosen network isolation",2,8)]
        for i,e in enumerate(events):
            name,kind=("data","semantic_layer") if i==0 else ("network isolation","semantic_signal")
            at=next(t for w,t in e["spoken"] if w==name.split()[0])
            e.update(shot="real_world",prop="adaptive",adaptive=True,native_primary=name,native_label=name,
                     adaptive_entities=[dict(id=name,name=name,kind=kind,anchor=name,at=at,
                         index=next(j for j,(w,t) in enumerate(e["spoken"]) if t==at))],
                     adaptive_actions=[],adaptive_environment="network lab",native_camera="detail")
        fixed,changes=repair_plan(events,[row(e) for e in events],1,native_first=True,pre_render=True)
        self.assertEqual(len(changes),3)
        world=compile_world(assign_cuts(fixed),24)["episode"]
        packets={e["id"]:e for e in world["entities"]}
        self.assertEqual(packets["data"]["packet_view"],"transport")
        self.assertEqual(packets["network isolation"]["packet_view"],"isolation")
        self.assertTrue(any(w=="corrupted" for t,w in packets["data"]["packet_cues"]))
        self.assertEqual(sum(e["id"]=="network isolation" for e in world["entities"]),1)

    def test_incident_group_invitation_recovery_restores_repeated_interaction(self):
        # Replay the actual rejected speech segmentation (run 52157411332).
        # The old compiler reused a person for "group invitations" and did
        # not compile the later acceptance action.
        lines=["users see a delay in receiving new","group invitations",
               "fixing the bottleneck ensures","users can accept group invitations promptly"]
        events=compile_episode([event(line,i,i*4) for i,line in enumerate(lines)],{})
        person=next(r for r in events[0]["adaptive_entities"] if r["kind"]=="person")
        events[1].update(adaptive_entities=[copy.deepcopy(person)],native_primary=person["id"],
                         native_label=person["name"],adaptive_actions=[])
        events[3]["adaptive_entities"]=[r for r in events[3]["adaptive_entities"] if r["kind"]=="person"]
        events[3].update(native_primary=person["id"],native_label=person["name"],adaptive_actions=[])
        camera=events[3]["native_camera"]
        fixed,changes=repair_plan(events,[row(events[1])],1,native_first=True,pre_render=True)
        self.assertEqual({c["event_id"] for c in changes},{events[1]["scene_id"],events[3]["scene_id"]})
        self.assertEqual(fixed[1]["native_primary"],"group invitation")
        self.assertEqual(fixed[3]["native_camera"],camera)
        self.assertEqual(fixed[2],events[2])
        self.assertTrue(all(a["spoken"]==b["spoken"] and a["start"]==b["start"] and a["end"]==b["end"]
                            for a,b in zip(events,fixed)))
        validate_events(fixed)
        world=compile_world(assign_cuts(fixed),24)["episode"]
        self.assertEqual(len([e for e in world["entities"] if e["id"]=="group invitation"]),1)
        decision=next(a for a in world["actions"] if a["word"]=="accept")
        self.assertEqual((decision["target"],decision["kind"],decision["at"]),
                         ("group invitation","confirm",next(t for w,t in events[3]["spoken"] if w=="accept")))

    def test_role_repair_updates_shared_identity_not_accepted_camera(self):
        events=compile_episode([event("the motor rotates a gear",0,0),
                                event("the motor rotates",1,4)],{})
        for e in events:
            for r in e["adaptive_entities"]:
                if r["id"]=="motor":r["kind"]="semantic_layer"
        old_camera=events[1]["native_camera"]
        fixed,changes=repair_plan(events,[row(events[0])],1,native_first=True,pre_render=True)
        self.assertEqual(fixed[1]["native_camera"],old_camera)
        self.assertTrue(all(r["kind"]=="semantic_mechanical" for e in fixed
                            for r in e["adaptive_entities"] if r["id"]=="motor"))
        self.assertIn("shared_entity_regeneration",changes[1]["reasons"])

    def test_unsupported_vague_script_is_rejected_before_tts(self):
        with self.assertRaises(ValueError):
            plan_beats(["The experience becomes much better for everyone."]*10,{})

    def test_each_candidate_gets_fresh_budget_and_reserve_after_timeouts(self):
        rows=list(reserve_candidates([],[]))
        first,second=rows[:2]
        clock=[0.]
        deadlines=[]
        def stub(row,proof,slot,infer,deadline):
            deadlines.append((row["id"],deadline-clock[0]))
            if len(deadlines)<=2:
                clock[0]=deadline
                raise TimeoutError("simulated exhausted inference")
            return draft(row,proof,slot,infer,deadline)
        original=os.getcwd()
        with tempfile.TemporaryDirectory() as directory,patch("episode_generator.history",return_value=[]), \
             patch("catalog_engine.shortlist",return_value=[first,second]), \
             patch("catalog_engine.reference_context",side_effect=lambda r,f:reference_context(r,lambda _:[])), \
             patch("catalog_engine.time.monotonic",side_effect=lambda:clock[0]), \
             patch("catalog_engine.draft",side_effect=stub):
            try:
                os.chdir(directory)
                generate("fixture",infer=lambda *_:None,mode="random")
                candidate=json.loads(Path("candidate.json").read_text())
            finally:os.chdir(original)
        self.assertEqual([seconds for _,seconds in deadlines[:2]],[90.,90.])
        self.assertEqual(deadlines[2][1],15.)
        self.assertEqual(candidate["narration_source"],"authored_catalog")
        self.assertIn(candidate["catalog_id"],DEMONSTRATIONS)

    def test_no_model_install_uses_catalog_and_duplicate_exclusion(self):
        eligible=list(reserve_candidates([],[]))
        only=eligible[0]
        skipped=[r["id"] for r in eligible[1:]]
        original=os.getcwd()
        with tempfile.TemporaryDirectory() as directory,patch("episode_generator.history",return_value=[]), \
             patch.dict(os.environ,{"CATALOG_AUTHORED_ONLY":"true"}), \
             patch("catalog_engine.trend_shortlist") as trend,patch("catalog_engine.shortlist") as random:
            try:
                os.chdir(directory)
                generate("fixture",excluded=skipped,infer=lambda *_:self.fail("AI was called"))
                chosen=json.loads(Path("candidate.json").read_text())
            finally:os.chdir(original)
        self.assertEqual(chosen["catalog_id"],only["id"])
        self.assertEqual(chosen["narration_source"],"authored_catalog")
        trend.assert_not_called()
        random.assert_not_called()
