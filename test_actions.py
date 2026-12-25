import math
import unittest
from director import tokens
from world_plates import motion_plan
from reaction import state


def track(lines, interval=.3):
    events=[]
    start=0
    for line in lines:
        words = [(w,start+j*interval) for j,w in enumerate(tokens(line))]
        end=start+len(words)*interval
        events.append(dict(shot="real_world", spoken=words, start=start, end=end,
                           at=start, prop="handset"))
        start=end
    return list(motion_plan(events))


CASES = {
    "chat": (["send a message","tap send in WhatsApp","send the chat message","press send in chat","send a text message"],
             {"One tick appears":"sent","Two ticks appear":"received","The message is delivered":"received","The message failed":"error"}),
    "transfer": (["start a download","upload a file","tap download","start downloading the file","retry the file upload"],
                 {"The connection drops":"pause","The download resumes":"busy","The transfer finishes":"done","The upload fails":"error"}),
    "form": (["press save","click submit","submit the form","tap save on your profile","save the form"],
             {"Saving begins":"busy","Your profile is saved":"done","The submission fails":"error","The request is pending":"busy"}),
    "checkout": (["tap pay at checkout","submit the payment","retry the payment","start the transaction","click the payment button"],
                 {"The payment is approved":"done","The transaction fails":"error","The payment is pending":"busy","The bank declined it":"error"}),
    "account": (["enter a password","type your username","click login","sign in with a passkey","tap the login button"],
                {"The password is invalid":"error","Access granted":"done","The server checks it":"busy","Access denied":"error"})
}


class ActionTests(unittest.TestCase):
    def test_interactions(self):
        for family,(openings,outcomes) in CASES.items():
            for i,opening in enumerate(openings):
                for j,(result,expected) in enumerate(outcomes.items()):
                    for device in ("phone","laptop","smartphone"):
                        start="On your "+device+" you "+opening
                        with self.subTest(start=start,result=result):
                            plan=track([start,result],.15+.06*((i+j)%5))
                            self.assertEqual(len(plan),2)
                            a,b=plan
                            self.assertEqual(a["family"],family)
                            self.assertEqual(b["family"],family)
                            self.assertEqual(b["device"],"laptop" if device=="laptop" else "phone")
                            self.assertEqual(a["first"],0)
                            self.assertEqual(a["stop"],b["first"])
                            self.assertEqual(state(b,(b["stop"]-1)/24,24)[1],expected)

    def test_heart(self):
        for noun in ("photo","picture","selfie","image","post"):
            for verb in ("like","tap"):
                for device in ("phone","smartphone","mobile app"):
                    for color in ("lights up instantly","glows red"):
                        a,b=track([f"You {verb} a {noun} on your {device}",f"The heart {color}"])
                        self.assertEqual(a["action"],"tap")
                        self.assertFalse(state(a,a["at"],24)[4])
                        self.assertAlmostEqual(b["at"],b["words"][2][1])
                        self.assertFalse(state(b,b["at"]-.05,24)[4])
                        self.assertTrue(state(b,b["at"]+.05,24)[4])

    def test_rollback(self):
        plan=track(["You like a photo on your phone","The heart lights up instantly",
                    "On success the confirmed count changes","If the action fails",
                    "React drops the temporary change","The disappearing heart returns to normal"])
        self.assertEqual([s["action"] for s in plan],["tap","light","confirm","fail","undo","restore"])
        self.assertTrue(state(plan[2],plan[2]["at"]+.1,24)[5])
        self.assertFalse(state(plan[4],plan[4]["at"]+.1,24)[4])

    def test_no_false_actions(self):
        for text in ("Never tap pay at checkout","Do not send the message","A phone looks like a photo",
                     "The app looks like a picture","Don't click login","A server stores a file"):
            self.assertFalse(any("action" in shot for shot in track([text])))

    def test_rendered_heart_turns_red(self):
        import shutil
        import tempfile
        import subprocess
        from pathlib import Path
        from world_plates import render_world_clip
        if not all(shutil.which(cmd) for cmd in ("blender","ffmpeg","g++")):
            self.skipTest("Requires rendering tools")
        lines=["You like a photo on your phone","The heart lights up instantly"]
        events=[dict(shot="real_world", start=i*.5,end=(i+1)*.5,at=i*.5,prop="handset",
                     spoken=[[w,i*.5+j*.06] for j,w in enumerate(tokens(line))])
                for i,line in enumerate(lines)]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            render_world_clip(root,events,renderer="legacy")
            pixels=subprocess.check_output(["ffmpeg","-v","error","-i",str(root/"real-world.mp4"),
                "-vf","crop=460:180:70:1050,scale=115:45","-pix_fmt","rgb24","-f","rawvideo","-"])
            size=115*45*3
            def red(frame):
                rgb=pixels[size*frame:size*(frame+1)]
                return sum(r>150 and r>g*2 and r>b*1.6 for r,g,b in zip(rgb[::3],rgb[1::3],rgb[2::3]))
            self.assertEqual(len(pixels),24*size)
            self.assertGreater(red(21),red(13)+60)

    def test_noun_is_not_a_second_tap(self):
        for phrase in ("The download resumes","The upload fails","Your download finishes"):
            a,b=track(["You tap download on your phone",phrase])
            self.assertEqual(a["action"],"press")
            self.assertNotIn("press",dict(b["beats"]))
