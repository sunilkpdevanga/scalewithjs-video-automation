import math
import unittest
from entity_world import compile_world,snapshot
from world_plates import motion_plan
from director import tokens
from regression_100 import build_case,full_events


def event(text,start,prop,scope="episode"):
    spoken=[(w,start+i*.25) for i,w in enumerate(tokens(text))]
    return dict(shot="real_world",prop=prop,at=start,start=start,
                end=start+len(spoken)*.25,spoken=spoken,continuity_id=scope)


class EntityWorldTests(unittest.TestCase):
    def test_transfer_and_record_are_persistent(self):
        events=[event("The smartphone sends a request to the server",0,"handset"),
                event("The server records data in the database",3,"rack"),
                event("The database returns to the server",6,"storage")]
        plan=list(motion_plan(events,24)); world=compile_world(plan,24)["episode"]
        send=next(a for a in world["actions"] if a["kind"]=="send")
        self.assertEqual((send["actor"],send["target"]),("phone","server"))
        self.assertEqual(send["frame"],math.ceil(send["at"]*24))
        record=next(a for a in world["actions"] if a["kind"]=="record")
        before=snapshot(world,record["frame"]-1)
        after=snapshot(world,record["frame"])
        later=snapshot(world,200)
        self.assertEqual(before[record["target"]]["records"],0)
        self.assertEqual(after[record["target"]]["records"],1)
        self.assertEqual(later[record["target"]]["records"],1)
        self.assertEqual(before["server"]["position"],later["server"]["position"])

    def test_remove_restore(self):
        plan=list(motion_plan([event("The database removes a record",0,"storage"),
                               event("The database restores a record",4,"storage")],24))
        world=compile_world(plan,24)["episode"]
        actions=world["actions"]
        remove=next(a for a in actions if a["kind"]=="remove")
        self.assertTrue(snapshot(world,remove["frame"]-1)[remove["target"]]["visible"])
        self.assertFalse(snapshot(world,remove["end"])[remove["target"]]["visible"])
        self.assertTrue(snapshot(world,150)[remove["target"]]["visible"])

    def test_regression_actual_word_clock_and_context_carry(self):
        from regression_full import timed_events,aggregate
        from tempfile import TemporaryDirectory
        from pathlib import Path
        case=build_case(0)
        cues=[(0,1.1,[(.1,.3,"Database"),(.5,.9,"records")]),
              (1.1,2.2,[(1.3,1.5,"It"),(1.6,1.8,"waits")])]
        events=timed_events(case,cues,2.2)
        self.assertEqual(events[0]["spoken"],[["database",.1],["records",.5]])
        self.assertEqual(events[1]["prop"],events[0]["prop"])
        self.assertEqual(events[0]["end"],events[1]["start"])
        with TemporaryDirectory() as folder:
            self.assertFalse(aggregate(Path(folder))["premium_regression_pass"])

    def test_all_100_full_scripts_compile_with_exact_action_frames(self):
        cases=[build_case(i) for i in range(100)]
        plan=list(motion_plan(list(full_events(cases)),24))
        worlds=compile_world(plan,24)
        self.assertEqual(len(worlds),100)
        for world in worlds.values():
            ids={e["id"] for e in world["entities"]}
            positions={tuple(e["position"]) for e in world["entities"]}
            self.assertEqual(len(ids),len(positions))
            for a in world["actions"]:
                self.assertTrue(a["actor"] in ids and a["target"] in ids)
                self.assertEqual(a["frame"],math.ceil(a["at"]*24))
                self.assertGreater(a["end"],a["frame"])

if __name__=="__main__":
    unittest.main()
