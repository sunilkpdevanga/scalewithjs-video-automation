import math
import unittest
from human_actor import load_asset,solve_two_bone,envelope,motion_report
from motion_graphics import route,relationships
from content_optimization import editing_report
from youtube_interest import duration_seconds
from mechanism_visual import build
from test_visual_recovery import event


class PremiumQualityTests(unittest.TestCase):
    def test_clothed_asset_integrity_and_topology(self):
        data=load_asset()
        self.assertEqual(set(data["meshes"]),{"head","hands","garment","eye_l","eye_r","lashes_l","lashes_r","hair"})
        for mesh in data["meshes"].values():
            self.assertTrue(mesh["v"] and mesh["f"])
            self.assertTrue(all(3<=len(f)<=4 and min(f)>=0 and max(f)<len(mesh["v"]) for f in mesh["f"]))
        self.assertGreater(len(data["meshes"]["head"]["v"]),3000)

    def test_reachable_and_unreachable_ik_preserves_lengths(self):
        for target in ((.18,-.2,-.3),(4,2,5),(0,0,0)):
            e,w,reachable=solve_two_bone((0,0,0),target,.28,.26,(1,.3,-1))
            self.assertAlmostEqual(math.dist((0,0,0),e),.28,places=6)
            self.assertAlmostEqual(math.dist(e,w),.26,places=6)
            self.assertEqual(reachable,math.dist((0,0,0),target)<=.54)
            if .02<math.dist((0,0,0),target)<.54:self.assertLess(math.dist(w,target),1e-6)

    def test_word_clock_and_planted_feet_report(self):
        a=dict(frame=12,end=28)
        self.assertEqual([envelope(f,a) for f in (11,12,20,28,29)],[0,0,1,0,0])
        joints={k:[0,0,0] for k in ("l-hand","r-hand","l-foot","r-foot")}
        rows=[dict(frame=f,action_id=0,human_joints=[dict(entity="person",joints=dict(joints,**{"l-hand":[x,0,0]}))])
              for f,x in ((11,0),(12,0),(20,.13),(28,0))]
        self.assertTrue(motion_report(rows)["passed"])
        rows[2]["human_joints"][0]["joints"]["l-foot"]=[.2,0,0]
        self.assertFalse(motion_report(rows)["passed"])

    def test_relationships_are_grounded_and_persistent(self):
        v=build(event("the DNS resolver maps IP address to host name"))
        a=next(a for a in v["actions"] if a["label"]=="Mapping")
        self.assertEqual((a["source"],a["target"]),("ip address","host name"))
        self.assertFalse(a["directed"])
        self.assertEqual(relationships([a],a["at"]-.001),[])
        self.assertEqual(relationships([a],a["at"]+4),[a])
        self.assertEqual(relationships([a,dict(a,at=a["at"]+1)],a["at"]+2)[0]["at"],a["at"]+1)
        points=route((145,395),(395,395))
        self.assertGreater(points[0][0],145)
        self.assertLess(points[-1][0],395)
        self.assertNotEqual(points[24][1],395)

    def test_retention_age_duration_matching_and_no_claim_without_data(self):
        rows=[dict(edit_arm=arm,video_id=f"{arm}-{i}",age_hours=200,duration_seconds=duration,
                   analytics=dict(views=200,averageViewPercentage=score))
              for arm,duration,score in (("balanced",55,40),("brisk",100,85)) for i in range(20)]
        self.assertIsNone(editing_report(rows)["preferred"])
        for row in rows:row["duration_seconds"]=55
        self.assertEqual(editing_report(rows)["preferred"],"brisk")
        self.assertEqual(editing_report(rows)["matched_samples"],{"balanced":20,"brisk":20})
        self.assertEqual(editing_report([])["status"],"insufficient_data")
        self.assertEqual(duration_seconds("PT1H2M3S"),3723)
        self.assertIsNone(duration_seconds("bad"))


if __name__=="__main__":unittest.main()
