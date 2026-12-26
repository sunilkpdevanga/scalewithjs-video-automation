import math
import unittest
from PIL import ImageChops
from cinematic_finish import world_camera,BOUNDS,shot_style
from entity_world import compile_world
from world_plates import motion_plan
from content_optimization import editing_report,choose_edit_arm
from editorial_sync import align,spoken
from mechanism_visual import build,apply,render
from test_visual_recovery import event


class CinematicFinishTests(unittest.TestCase):
    def test_camera_fits_all_subject_corners_in_portrait(self):
        # Different real asset dimensions and relationship orientations.
        from itertools import product
        for text,prop in (("the user sends a request to the server","rack"),
                          ("the resolver maps IP address to host name","network"),
                          ("the database sends a record to the replica","storage"),
                          ("the processor scans the chip","silicon")):
            e=event(text,prop=prop);e.update(editorial=True,editorial_native=True)
            plan=list(motion_plan([e]));world=compile_world(plan,24)["episode"]
            for shot in plan:
                for f in (shot["first"],(shot["first"]+shot["stop"])//2,shot["stop"]-1):
                    d=world_camera(world,shot,f,"warm copper")
                    self.assertEqual(d,world_camera(world,shot,f,"warm copper"))
                    def dot(a,b):return sum(x*y for x,y in zip(a,b))
                    def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
                    def unit(a):
                        length=math.sqrt(dot(a,a))
                        return tuple(v/length for v in a)
                    forward=unit(tuple(a-b for a,b in zip(d["target"],d["location"])))
                    right=unit(cross(forward,(0,0,1)));up=cross(right,forward)
                    for ent in world["entities"]:
                        if ent["id"] not in d["entities"]:continue
                        x,y,z=ent["position"];w,depth,h=BOUNDS.get(ent["kind"],(.70,.62,1.18))
                        for sx,sy,zz in product((-1,1),(-1,1),(z-.15,z+h)):
                            p=(x+sx*w,y+sy*depth,zz)
                            v=tuple(a-b for a,b in zip(p,d["location"]));dist=dot(v,forward)
                            self.assertGreater(dist,0)
                            self.assertLessEqual(abs(dot(v,right))/dist/(18/d["lens"]*9/16),.86)
                            self.assertLessEqual(abs(dot(v,up))/dist/(18/d["lens"]),.70)

    def test_handled_device_insert_clears_actor_torso(self):
        from adaptive_storyboard import compile_episode
        from visual_recovery import assign_cuts
        from test_adaptive_storyboard import sample
        from narrative_world import position
        for text in ("The engineer opens a laptop", "A developer carefully taps the phone",
                     "A scientist carefully scans the chip"):
            shots=assign_cuts(compile_episode(sample([text]),{}))
            world=compile_world(shots,24)["episode"];shot=shots[0];cue=shot["gesture"]
            actor=next(e for e in world["entities"] if e["id"]==cue["actor"])
            target=next(e for e in world["entities"] if e["id"]==cue["target"])
            self.assertEqual(target["handled_by"],actor["id"])
            frame=cue["cut"]
            d=world_camera(world,shot,frame,"midnight teal")
            self.assertEqual(d["entities"],[target["id"]])
            # Minimum horizontal distance between torso and sightline to
            # device. The initial camera intersected the actor here.
            ax,ay,_=position(world,actor,frame);x,y,_=d["target"];cx,cy,_=d["location"]
            vx,vy=cx-x,cy-y
            t=max(0,min(1,((ax-x)*vx+(ay-y)*vy)/(vx*vx+vy*vy)))
            self.assertGreater(math.hypot(x+t*vx-ax,y+t*vy-ay),.35)
            self.assertEqual(d,world_camera(world,shot,frame,"midnight teal"))

    def test_camera_varies_by_shot_and_time(self):
        e=event("the processor scans the chip",prop="silicon")
        e.update(editorial=True,editorial_native=True)
        plan=list(motion_plan([e]));world=compile_world(plan,24)["episode"]
        shot=plan[0]
        a=world_camera(world,shot,shot["first"],"midnight teal")
        b=world_camera(world,shot,shot["stop"]-1,"midnight teal")
        self.assertNotEqual(a["location"],b["location"])
        self.assertEqual(a["style"],"macro")
        self.assertEqual(a["lens"],57)

    def test_motion_graphics_change_with_time_and_theme(self):
        e=event("the resolver maps IP address to host name");e["editorial"]=True
        v=build(e);apply(e,v)
        a=render(dict(e,theme="warm copper"),.1)
        b=render(dict(e,theme="warm copper"),.9)
        c=render(dict(e,theme="forest jade"),.9)
        self.assertTrue(ImageChops.difference(a,b).getbbox())
        self.assertTrue(ImageChops.difference(b,c).getbbox())
        self.assertEqual(a.size,(540,960))
        self.assertEqual(a.tobytes(),render(dict(e,theme="warm copper"),.1).tobytes())

    def test_native_hero_only_for_grounded_physical_subjects(self):
        from mechanism_visual import select
        physical=event("the camera scans the scene");physical["editorial"]=True
        abstract=event("the DNS resolver maps IP address to host name");abstract["editorial"]=True
        select([physical,abstract],{})
        self.assertTrue(physical.get("cinematic_hero"))
        self.assertEqual(physical["prop"],"optics")
        self.assertNotEqual(abstract.get("prop"),"handset")
        self.assertFalse(abstract.get("cinematic_hero"))
        lens=event("the lens focuses light");lens["editorial"]=True
        select([lens],{})
        shot=list(motion_plan([lens]))[0]
        self.assertEqual(shot["illustrates"],"camera")

    def test_pacing_does_not_change_word_clock(self):
        text="The phone sends a request to the server and the server returns the response after the database records the result for the user"
        words=[(i*.28,(i+1)*.28,w) for i,w in enumerate(text.split())]
        total=words[-1][1];cues=[(0,total,words)]
        events=[dict(start=0,end=total,at=0,shot="architecture")]
        for arm in ("balanced","brisk"):
            cuts=align(events,cues,total,arm)
            self.assertEqual([tuple(w) for e in cuts for w in e["spoken"]],spoken(cues))
            self.assertTrue(all(e["edit_arm"]==arm for e in cuts))
            self.assertLessEqual(cuts[0]["end"],3.5)
            self.assertTrue(all(a["end"]==b["start"] for a,b in zip(cuts,cuts[1:])))
        with self.assertRaises(ValueError):align(events,cues,total,"unknown")

    def test_retention_feedback_requires_measured_mature_samples(self):
        rows=[dict(edit_arm=arm,video_id=f"{arm}-{i}",age_hours=100,
                   analytics=dict(views=200,averageViewPercentage=score))
              for arm,score in (("balanced",51),("brisk",68)) for i in range(20)]
        self.assertIsNone(editing_report(rows[:20])["preferred"])
        self.assertEqual(editing_report(rows)["preferred"],"brisk")
        self.assertEqual(choose_edit_arm(rows,randbelow=lambda n:1),"brisk")
        self.assertEqual(choose_edit_arm(rows,randbelow=lambda n:0),"balanced")
        self.assertEqual(editing_report(rows+rows)["arms"]["brisk"]["n"],20)
        self.assertIsNone(editing_report([dict(r,analytics={}) for r in rows])["preferred"])
        self.assertIsNone(editing_report([dict(r,age_hours=3) for r in rows])["preferred"])


if __name__=="__main__":unittest.main()
