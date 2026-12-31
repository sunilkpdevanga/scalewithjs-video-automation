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

    def test_later_native_recovery_removes_unrelated_carried_entity(self):
        events=compile_episode([event("the phone displays a notification",0,0),
                                event("the motor rotates a gear",1,4)],{})
        carried=next(r for r in events[0]["adaptive_entities"] if r["name"]=="phone")
        events[1]["adaptive_entities"].append(copy.deepcopy(carried))
        before=copy.deepcopy(events)
        fixed,changes=repair_plan(events,[row(events[1])],2,native_first=True,pre_render=True)
        self.assertEqual(fixed[0],before[0])
        self.assertNotIn(carried["id"],{r["id"] for r in fixed[1]["adaptive_entities"]})
        self.assertEqual(fixed[1]["spoken"],before[1]["spoken"])
        self.assertIn("grounded_entity_action_regeneration",changes[0]["reasons"])
        validate_events(fixed)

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

    def test_dns_packet_routing_incident_uses_network_geometry(self):
        from adaptive_storyboard import bind_packet_views
        from rendered_semantics import score_prompts
        e=event("but the network routes packets using ip addresses")
        rows=[]
        for name,kind,eid in (("network","semantic_signal","network"),
                              ("packets","semantic_record","packets"),
                              ("ip addresses","address","address")):
            index=next(i for i,(w,t) in enumerate(e["spoken"]) if w==name.split()[0])
            rows.append(dict(id=eid,name=name,kind=kind,anchor=name,
                             index=index,at=e["spoken"][index][1]))
        e.update(adaptive_entities=rows,native_primary="network",native_label="network",
                 adaptive=True,prop="adaptive",adaptive_actions=[],
                 adaptive_environment="network lab",native_camera="detail")
        bind_packet_views([e])
        self.assertEqual(rows[0]["kind"],"semantic_graph")
        self.assertEqual(rows[1]["packet_view"],"transport")
        self.assertEqual(rows[1]["kind"],"semantic_graph")
        self.assertEqual(rows[2]["kind"],"address")
        validate_events([e])
        fixed,_=repair_plan([e],[row(e)],3,native_first=True,pre_render=True)
        self.assertIn("address",{r["id"] for r in fixed[0]["adaptive_entities"]})
        validate_events(fixed)
        shot=dict(subject="adaptive",first=0,words=e["spoken"],
                  adaptive_entities=rows,native_primary="packets")
        prompts=score_prompts(shot,"but the network routes packets using ip addresses")
        self.assertIn("data packets travelling",prompts[0])
        self.assertIn("data packets travelling along links",prompts[1])
        self.assertIn("but the network routes packets using ip addresses",prompts[1])
        self.assertIn("blank",prompts[2])
        # Wireless network language must not be silently converted into wired racks.
        w=event("the wireless network routes packets")
        w["adaptive_entities"]=[dict(name="network",kind="semantic_signal")]
        bind_packet_views([w])
        self.assertEqual(w["adaptive_entities"][0]["kind"],"semantic_signal")

    def test_dns_response_and_returned_address_stay_in_camera(self):
        from cinematic_finish import world_camera
        events=compile_episode([
            event("the resolver sends the answer to the browser",0,0),
            event("the browser connects to the returned network address",1,4)],{})
        self.assertEqual([e["native_variant"] for e in events],["relationship","relationship"])
        self.assertIn("address",{r["kind"] for r in events[1]["adaptive_entities"]})
        plan=assign_cuts(events)
        world=compile_world(plan,24)["episode"]
        for shot in plan:
            ids={r["id"] for r in shot["adaptive_entities"]}
            for frame in (shot["first"],(shot["first"]+shot["stop"])//2,shot["stop"]-1):
                design=world_camera(world,shot,frame,shot["theme"])
                self.assertTrue(ids<=set(design["entities"]))

    def test_dns_response_prompt_is_independent_of_planned_assets(self):
        from rendered_semantics import score_prompts
        e=event("the resolver sends the answer to the browser")
        shot=dict(subject="adaptive",first=0,words=e["spoken"],
                  adaptive_entities=[dict(id="wrong",name="motor",kind="semantic_mechanical",at=0)],
                  native_primary="wrong")
        prompts=score_prompts(shot,"the resolver sends the answer to the browser")
        self.assertIn("DNS lookup",prompts[1])
        self.assertIn("the resolver sends the answer to the browser",prompts[1])
        self.assertNotIn("motor",prompts[1])
        self.assertIn("blank",prompts[2])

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

    def test_chatbot_incident_workloads_are_not_documents_or_neural_models(self):
        from adaptive_geometry import service_descriptor
        from adaptive_storyboard import lexical_kind
        from rendered_semantics import score_prompts
        scenes=compile_episode([
            event("chatbots can struggle",0,0),
            event("suddenly the ai processing queue backs up",1,4),
            event("the chatbot responses become delayed",2,8),
            event("the restarted browser sends a surge of requests",3,12),
            event("chatbots need to prioritize requests better",4,16),
            event("optimize their response streaming algorithm",5,20)],{})
        validate_events(scenes)
        self.assertEqual(lexical_kind("chatbot"),"semantic_interface")
        self.assertEqual(lexical_kind("neural network"),"semantic_neural")
        for i in (1,2,3,4):
            with self.subTest(scene=i):
                queue=next(r for r in scenes[i]["adaptive_entities"] if r["kind"]=="semantic_queue")
                self.assertIn("pending request cards",service_descriptor(queue))
        prioritize=next(a for a in scenes[4]["adaptive_actions"] if a["word"]=="prioritize")
        target=next(r for r in scenes[4]["adaptive_entities"] if r["id"]==prioritize["target"])
        self.assertEqual(target["kind"],"semantic_queue")
        self.assertEqual(prioritize["kind"],"reorder")
        wrong=dict(subject="adaptive",first=0,words=scenes[4]["spoken"],
                   adaptive_entities=[dict(id="wrong",name="motor",kind="semantic_mechanical",at=0)],
                   native_primary="wrong")
        prompts=score_prompts(wrong,"chatbots need to prioritize requests better")
        self.assertIn("pending computer requests",prompts[1])
        self.assertIn("prioritize requests",prompts[1])
        self.assertNotIn("motor",prompts[1])
        self.assertIn("blank",prompts[2])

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


class CacheTransferTests(unittest.TestCase):
    def test_cache_storage_and_browser_request_follow_spoken_verbs(self):
        from transfer_story import direction
        from cinematic_finish import world_camera
        from rendered_semantics import spoken_scene
        import math
        for text,kind,verb in [
                ("http caching stores reusable","semantic_record","stores"),
                ("the browser sends the initial request to the server","semantic_interface","sends")]:
            with self.subTest(text=text):
                e=event(text)
                e.update(native_primary="carried",adaptive_entities=[dict(id="carried",kind=kind)])
                view=direction([e],0)
                self.assertEqual(view["onset"],math.ceil(dict(e["spoken"])[verb]*24))
                self.assertEqual(view["store"],verb=="stores")
                self.assertEqual(view["outbound"],verb=="sends")
                shot=dict(e,first=0,stop=48,transfer_view=view)
                world=dict(entities=[dict(id="carried",position=[2,1,.85])])
                start=world_camera(world,shot,0,{})
                end=world_camera(world,shot,47,{})
                self.assertEqual(start["entities"],["carried"])
                self.assertNotEqual(start["location"],end["location"])
                self.assertIn(text,spoken_scene(e["spoken"],text,None,lambda words:[]))
                e["spoken"].insert(0,["not",0])
                self.assertIsNone(direction([e],0))

    def test_transfer_packets_move_in_the_spoken_direction(self):
        from transfer_story import pose
        from types import SimpleNamespace
        class Packet(dict):
            pass
        for outbound,store in [(True,False),(False,True),(False,False)]:
            view=dict(layout="rack",onset=10,reuse=False,outbound=outbound,store=store)
            def location(frame):
                packet=Packet(transfer_first=0,transfer_layout="rack",packet_index=0)
                packet.location=SimpleNamespace(x=0,z=.49)
                pose(packet,view,frame,0,48)
                self.assertEqual(packet.hide_render,frame<10)
                return packet.location
            location(9)
            first,last=location(10),location(23)
            self.assertEqual(last.x>first.x,outbound)
            self.assertEqual(last.z<first.z,store)

    def test_app_request_uses_adjacent_server_only(self):
        from transfer_story import direction
        import math
        e=dict(event("the app sends a request to the"),native_primary="request",
               adaptive_entities=[dict(id="request",kind="semantic_record")],continuity_id="stream")
        server=dict(event("server for the chosen chunk",1,2),continuity_id="stream")
        view=direction([e,server],0)
        self.assertTrue(view["app"] and view["outbound"])
        self.assertEqual(view["onset"],math.ceil(dict(e["spoken"])["sends"]*24))
        self.assertIsNone(direction([e,dict(server,continuity_id="other")],0))
        self.assertIsNone(direction([e,dict(server,spoken=[["phone",2]])],0))

    def test_split_chat_acknowledgement_and_shipping_receipts(self):
        from adaptive_storyboard import bind_receipt_views,world
        import math
        for context in ("phone in work chat","a parcel leaves the warehouse"):
            events=[event(context),event("delivery receipts record when a receiving",1,2),
                    event("device acknowledges a message",2,4)]
            for e in events[1:]:
                e["adaptive_entities"]=[dict(id="receipt",name="delivery receipts",kind="semantic_commerce",at=2)]
            if "warehouse" in context:
                events[-1]["spoken"]=event("driver acknowledges a shipment",2,4)["spoken"]
            bind_receipt_views(events)
            shots=[dict(first=i*48,stop=(i+1)*48,words=e["spoken"],native_primary="receipt",
                        adaptive_entities=e["adaptive_entities"]) for i,e in enumerate(events) if i]
            node=world(shots,24)["entities"][0]
            if "warehouse" in context:
                self.assertNotIn("receipt_cues",node)
            else:
                self.assertEqual(node["receipt_cues"],[(48,144),(96,math.ceil(dict(shots[-1]["words"])["acknowledges"]*24))])

    def test_cache_reuse_on_first_half_of_split_clause(self):
        from transfer_story import direction
        import math
        def cut(text,kind):
            return dict(event(text),native_primary="x",adaptive_entities=[dict(id="x",kind=kind)])
        e=cut("fresh cached responses can reduce repeated","semantic_record")
        view=direction([e],0)
        self.assertTrue(view["reuse"])
        self.assertEqual(view["onset"],math.ceil(dict(e["spoken"])["reduce"]*24))
        self.assertTrue(direction([cut("http caching stores reusable responses in","cache")],0)["store"])
        self.assertIsNone(direction([cut("fresh cached responses cannot reduce repeated","semantic_record")],0))

    def test_delivery_checkmark_tracks_matching_receipt_only(self):
        import math
        from adaptive_storyboard import world
        for phrase in ("the delivery checkmark appears when the matching receipt arrives",
                       "a delivery truck arrives"):
            words=event(phrase)["spoken"]
            shot=dict(first=0,stop=60,words=words,native_primary="delivery",
                      adaptive_entities=[dict(id="delivery",name="delivery",kind="semantic_commerce",at=.27)])
            node=world([shot],24)["entities"][0]
            if "checkmark" in phrase:
                self.assertEqual(node["receipt_cues"],[(0,math.ceil(dict(words)["arrives"]*24))])
            else:
                self.assertNotIn("receipt_cues",node)
