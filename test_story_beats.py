import unittest
from unittest.mock import patch
import numpy as np

from story_beats import cues, state
from story_audit import inspect_video


class StoryTests(unittest.TestCase):
    def test_video_freezes_until_spoken_resume(self):
        from story_beats import bind,playhead
        items={k:dict(id=k,name=k,kind=kind) for k,kind in (
            ("phone","phone"),("video","semantic_media"),("bitrate","semantic_media"),
            ("podcast","semantic_media"))}
        plan=[dict(words=[["video",0],["buffering",.26],["phone",1],["spinning",1.2]],
                   entity_ids=list(items)),
              dict(words=[["lower",2],["bitrate",2.3],["resumes",3.01]],entity_ids=list(items))]
        bind(plan,items,24)
        self.assertEqual(plan[0]["player_views"],{"phone":"phone","video":"monitor","bitrate":"ladder"})
        self.assertEqual(items["bitrate"]["quality_track"],[[48,2]])
        track=items["video"]["play_track"]
        self.assertEqual(track,[[7,"Buffering"],[73,"Playing"]])
        self.assertEqual(playhead(track,6,24)[0],"Playing")
        self.assertEqual(playhead(track,7,24)[1],playhead(track,72,24)[1])
        self.assertGreater(playhead(track,74,24)[1],playhead(track,72,24)[1])
        self.assertGreater(playhead(track,72,24)[2],playhead(track,7,24)[2])

    def test_segment_delivery_is_bound_to_the_server(self):
        from story_beats import bind
        entities={k:dict(id=k,name=k,kind=v) for k,v in
                  (("network","semantic_signal"),("throughput","semantic_queue"),("server","server"))}
        words="video buffering network slows throughput server stores segments lower bitrate server sends smaller segment".split()
        plan=[dict(words=list(zip(words,range(len(words)))),entity_ids=list(entities))]
        bind(plan,entities,24)
        self.assertEqual(entities["server"]["server_track"],[[144,"store"],[264,"send"]])
        self.assertEqual(entities["server"]["quality_track"],[[192,2]])
        self.assertEqual(entities["network"]["rate_track"],[[72,True]])
        self.assertEqual(plan[0]["player_views"]["throughput"],"meter")

    def test_measured_streaming_throughput_without_explicit_drop(self):
        from story_beats import bind
        for prefix,expected in [("a slow connection",[[72,True]]),("",[]),("a slow player",[])]:
            entities={"network":dict(id="network",name="network",kind="semantic_signal")}
            words=("video streaming "+prefix+" the player measures network throughput").split()
            plan=[dict(words=list(zip(words,range(len(words)))),entity_ids=["network"])]
            bind(plan,entities,24)
            self.assertEqual(plan[0]["player_views"]["network"],"meter")
            self.assertEqual(entities["network"]["rate_track"],expected)

    def test_no_spurious_player(self):
        from story_beats import playback_track
        self.assertEqual(playback_track([dict(words=[("audio",0),("streaming",1)])],24),[])
        self.assertEqual(playback_track([dict(words=[("video",0),("without",1),("buffering",2)])],24),[[0,"Playing"]])

    def test_direction(self):
        from test_adaptive_storyboard import sample
        from adaptive_storyboard import compile_episode, validate_events
        from world_plates import motion_plan
        from entity_world import compile_world
        from cinematic_finish import world_camera
        lines=['The customer holds the phone','She taps the phone','The phone sends a payment',
               'The data transfer fails','The transaction reversal starts',
               'The service retries the request','The payment succeeds']
        events=compile_episode(sample(lines),{})
        validate_events(events)
        shots=list(motion_plan(events))
        world=next(iter(compile_world(shots,24).values()))
        self.assertEqual(shots[1]['gesture']['actor'],'customer')
        self.assertTrue(shots[1]['gesture']['contact'])
        entities={e['id']:e for e in world['entities']}
        for shot,view,status in zip(shots[3:],['route','handset']*2,['error','undo','retry','done']):
            frame=shot['stop']-2
            self.assertEqual(shot['operation_view'],view)
            self.assertEqual(world_camera(world,shot,frame,'test')['entities'],[shot['operation_focus']])
            op=entities[shot['operation_focus']]['operation']
            self.assertEqual(state(op,frame)[0],status)

    def test_timing_and_seek(self):
        track=cues([('sends',.21),('fails',1),('reversal',2),('retries',3),('confirmed',4)],24)
        op=dict(track=track,fps=24)
        self.assertEqual(state(op,130),('done',1.,2))
        self.assertEqual(state(op,5)[0],'ready')
        self.assertEqual(state(op,6)[0],'send')
        self.assertGreater(state(op,48)[1],state(op,58)[1])
        self.assertEqual(state(op,24)[1],state(op,47)[1])
        self.assertFalse(cues([('never',1),('fails',2)],24))

    def test_pixels(self):
        def result(values):
            data=np.broadcast_to(np.array(values,dtype=np.uint8)[:,None,None,None],(48,32,32,3))
            with patch('story_audit.subprocess.check_output',return_value=data.tobytes()):
                return inspect_video('sample.mp4',12)
        self.assertTrue(result([100]*48)['rejected'])
        self.assertTrue(result([20,210]*24)['rejected'])
        self.assertFalse(result([5*i for i in range(48)])['rejected'])


class WritingAssistantRegression(unittest.TestCase):
    def test_unrelated_hashtag_cannot_drive_a_technology_explainer(self):
        from catalog_index import by_id, trend_relevance
        row=by_id("cat-0319117")
        unrelated=dict(title="Book review #booktok #chess #AI #smile", tags=["books","book presentation"])
        self.assertEqual(trend_relevance(row,unrelated),0)
        self.assertGreater(trend_relevance(row,dict(reports=[dict(title="Writing assistants and hallucination detection",summary="")])),0)

    def test_broken_beats_and_unrelated_migration(self):
        from catalog_engine import check_copy
        row={"feature":"hallucination detection"}
        for text in ("How can a", "The draft missed an error. How can a",
                     "The assistant compares old and new settings."):
            with self.assertRaises(ValueError):
                check_copy(row,[text])
        check_copy(row,["The writing assistant flags an unsupported claim.",
                        "The editor compares the claim with the source document."])

    def test_grammar_errors_do_not_trigger_a_network_failure(self):
        from story_beats import bind
        shots=[dict(words=[("grammar",.51)]),dict(words=[("errors",1.25),("data",1.75)]),
               dict(words=[("compares",2.2),("settings",2.4)]),
               dict(words=[("sends",4),("request",4.5)])]
        entities={"editor":dict(kind="semantic_interface",name="writing assistant"),
                  "data":dict(kind="semantic_record",name="data")}
        bind(shots,entities,24)
        self.assertNotIn("operation",entities["data"])
        self.assertEqual(entities["editor"]["edit_track"],[[13,"Grammar"],[53,"Source"]])

class TransferTests(unittest.TestCase):
    def test_split_clause_uses_local_response_and_absolute_time(self):
        from transfer_story import direction
        plan=[dict(spoken=[("fresh",12),("cached",13),("reduce",14)]),
              dict(spoken=[("network",14.797),("transfers",15.097)],
                   adaptive_entities=[dict(kind="semantic_signal")])]
        view=direction(plan,1)
        self.assertTrue(view["reuse"])
        self.assertEqual(view["onset"],363)
        plan[0]["continuity_id"]="other"
        self.assertFalse(direction(plan,1)["reuse"])
        plan[1]["spoken"].insert(0,("wireless",14.5))
        self.assertIsNone(direction(plan,1))

    def test_failed_transfer_replaces_mesh_even_after_rollback(self):
        from visual_recovery import repair_plan
        from transfer_story import direction
        event=dict(adaptive=True,prop="adaptive",scene_id="scene-007",shot="real_world",
                   start=14.797,end=16.282,native_primary="network",native_camera="tracking",
                   spoken=[("network",14.797),("transfers",15.097)],adaptive_actions=[],
                   adaptive_entities=[dict(kind="semantic_signal",id="network",name="network",at=14.797)])
        failed=[dict(event_id="scene-007",review_required=True,reason="narration_mismatch",frame=370)]
        layouts=set()
        with patch("grounded_recovery.revise",return_value=set()):
            for attempt in (1,2,3):
                revised, changes=repair_plan([event],failed,attempt,native_first=True,pre_render=True)
                self.assertEqual(revised[0]["spoken"],event["spoken"])
                view=direction(revised,0)
                self.assertEqual(changes[0]["reasons"],["transfer_mesh_"+view["layout"]])
                layouts.add(view["layout"])
        self.assertEqual(layouts,{"rack","inspection","comparison"})
        self.assertNotIn("transfer_layout",event)

    def test_reconnect_spoken_recipient_only_in_same_sentence(self):
        from test_adaptive_storyboard import sample,compile_episode
        from grounded_recovery import reconnect
        events=sample(["server sends","a response to the browser"])
        for e in events:e["phrase"]="server sends a response to the browser"
        events=compile_episode(events,{})
        actor=events[0]["adaptive_actions"][0]
        at=actor["at"]
        events[1]["continuity_id"]="other"
        self.assertFalse(reconnect(events,{"scene-000"}))
        del events[1]["continuity_id"]
        self.assertEqual(reconnect(events,{"scene-000"}),{"scene-000"})
        self.assertEqual((actor["actor"],actor["target"],actor["at"]),("server","browser",at))
        self.assertIn("browser",[e["id"] for e in events[0]["adaptive_entities"]])

    def test_repeated_mismatch_restores_existing_subject_from_same_clause(self):
        from grounded_recovery import restore_context
        from test_adaptive_storyboard import sample,compile_episode
        shots=sample(["the browser displays","cached responses"])
        for shot in shots:shot["phrase"]="the browser displays cached responses"
        shots=compile_episode(shots,{})
        shares=restore_context(shots,{"scene-001"})
        self.assertEqual(shares,{"scene-001"})
        self.assertEqual(shots[1]["adaptive_entities"][-1],shots[0]["adaptive_entities"][-1])
