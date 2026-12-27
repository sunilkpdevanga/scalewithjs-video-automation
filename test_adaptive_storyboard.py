"""Narration-derived worlds; 100 distinct cross-domain script plans, no model/network."""
import copy
import math
import unittest
from adaptive_storyboard import compile_episode, validate_events, validate_recipe, validate_suggestions
from entity_world import compile_world,snapshot
from visual_recovery import assign_cuts,repair_plan
from cinematic_policy import require
from test_visual_recovery import event,row

CASES=[
 ("products",["browser verifies a password","dashboard displays data","app receives a message","interface updates a record","website sends a request","screen displays a notification","software processes input","editor stores a file"]),
 ("everyday",["speaker plays audio","headphones play music","camera sends a video","battery charges","motor rotates a gear","sensor measures pressure","clock controls a timer","router sends packets"]),
 ("ai",["neural network processes a query","ai model predicts a result","language model processes a token","neural network processes an embedding","ai agent sends a request","processor processes inference","model stores data","neural network compares a record"]),
 ("phones",["phone sends a message","smartphone scans a code","tablet plays a video","phone charges a battery","smartphone connects to wifi","phone stores a file","tablet downloads a document"]),
 ("social",["message sends data to server","app receives an attachment","video stream buffers a file","browser verifies identity","social app stores a record","app plays audio","server returns a message"]),
 ("network",["dns resolver maps ip address to hostname","router sends packets to server","gateway forwards a request","wifi transmits data","network connection fails","server returns a response","dns resolver compares a hostname"]),
 ("iot",["smart thermostat sends data","smartwatch measures heart rate","camera detects motion","smart doorbell sends a message","sensor scans pressure","battery powers a sensor","smart glasses receive a message"]),
 ("security",["lock blocks a device","server verifies a certificate","authentication verifies identity","encryption protects a record","firewall blocks an address","password verifies permission","server renews a key"]),
 ("payments",["payment terminal verifies a credit card","bank confirms a transaction","wallet sends a payment","merchant receives a refund","terminal processes a card","bank stores a balance","checkout validates an invoice"]),
 ("commerce",["inventory records stock","warehouse sorts a package","shopping cart stores an order","server confirms a booking","delivery receives a message","inventory updates a product","checkout sends an invoice"]),
 ("software",["database writes a record","cache stores a response","queue reorders a task","api sends a request","server processes a batch","replica synchronizes data","scheduler sorts a queue"]),
 ("gaming",["processor processes a frame","graphics card sends data","controller sends a signal","audio plays a waveform","server processes a player request","streaming buffers a video","network sends a packet"]),
 ("cloud",["cloud server stores a backup","container processes a workload","server sends data to cache","database replica writes a record","gateway verifies an address","queue reorders a batch","cloud stores a file"]),
 ("future",["battery charges a solar panel","neural network processes a prediction","vehicle navigates a route","robot rotates a motor","sensor measures oxygen","processor calculates a result","battery discharges"]),
]
def sample(lines):
    events=[];start=0
    for i,line in enumerate(lines):
        e=event(line,i,start);e["editorial"]=True;events.append(e);start=e["end"]
    return events

class AdaptiveTests(unittest.TestCase):
    def test_isolation_and_packet_corruption_are_distinct(self):
        from adaptive_storyboard import bind_packet_views
        from adaptive_geometry import packet_pose
        items=[dict(kind="semantic_signal",name="network isolation"),dict(kind="semantic_layer",name="data")]
        bind_packet_views([dict(spoken=[("network",0)],adaptive_entities=items)])
        self.assertEqual([i["packet_view"] for i in items],["isolation","transport"])
        node=dict(packet_view="transport",packet_cues=[(0,"flow"),(24,"lost"),(40,"corrupted")])
        self.assertTrue(packet_pose(node,41,0)[1])
        self.assertTrue(packet_pose(node,30,0)[2])
        self.assertFalse(packet_pose(node,23,0)[2])
        node.update(packet_view="isolation",packet_cues=[(0,"flow")])
        self.assertTrue(all(packet_pose(node,f,0)[0]<0 for f in range(90)))

    def test_speaker_uses_native_animated_cones_without_model_design(self):
        for name in ("smart speakers","bluetooth speaker","wireless speakers"):
            def infer(prompt,*args):
                if prompt.startswith("Design"): self.fail("Unexpected model geometry")
                return {"entities":[{"name":name,"role":"custom"}]}
            for model in (None,infer):
                events=compile_episode(sample([name+" play audio"]),{"title":name},model,seconds=0)
                validate_events(events)
                entities=compile_world(assign_cuts(events),24)["episode"]["entities"]
                self.assertTrue(any(e["id"]==name and e["kind"]=="semantic_media" for e in entities))

    def test_native_alerts_without_design_budget(self):
        for name,material in (("error message","red"),("warning notifications","amber")):
            def infer(prompt,*args):
                if prompt.startswith("Design"): self.fail("Unexpected model geometry")
                if name.startswith("warning"): raise TimeoutError()
                return {"entities":[{"name":name,"role":"custom"}]}
            events=compile_episode(sample(["the browser shows an "+name,"the server sends a response"]),
                                   {"title":name},infer,seconds=0)
            validate_events(events)
            entities=compile_world(assign_cuts(events),24)["episode"]["entities"]
            alert=next(e for e in entities if e["id"]==name)
            self.assertEqual(alert["recipe"][2]["material"],material)

    def test_collaboration_and_membership_have_native_semantic_geometry(self):
        from rendered_semantics import score_prompts,flags
        from mechanism_visual import membership_description
        for phrase in ("group invitations","workspace invitations","friend requests","join requests",
                       "team membership","project membership","channel invite","access request"):
            with self.subTest(phrase=phrase):
                events=compile_episode(sample(["users wait",phrase,"users accept "+phrase]),{})
                validate_events(events)
                shot=assign_cuts(events)[1]
                self.assertEqual(events[1]["adaptive_entities"][0]["kind"],"semantic_membership")
                self.assertEqual(len(events[1]["adaptive_entities"]),1)
                prompt=score_prompts(shot,phrase,frame=shot["first"]+8)
                self.assertIn("profile avatars",prompt[1])
                self.assertIn(phrase,prompt[1])
                self.assertIn(membership_description(phrase)," ".join(prompt[:2]))
                # An unrelated person still fails if narration loses to the
                # negative comparison; no score or threshold modification.
                self.assertTrue(flags([29,21,25,19,22])["review_required"])
                a=next(a for a in events[2]["adaptive_actions"] if a["word"]=="accept")
                self.assertEqual(a["kind"],"confirm")
                self.assertEqual(a["target"],events[1]["native_primary"])
        e=compile_episode(sample(["users do not accept group invitations"]),{})[0]
        self.assertFalse(any(a["word"]=="accept" for a in e["adaptive_actions"]))
        e=compile_episode(sample(["users accept payment"]),{})[0]
        self.assertFalse(any(r["kind"]=="semantic_membership" for r in e["adaptive_entities"]))
        # Singular/plural surface forms preserve one persistent membership ID.
        e=compile_episode(sample(["group invitations","a group invitation"]),{})
        self.assertEqual(e[0]["native_primary"],e[1]["native_primary"])

    def test_100_distinct_scripts_all_catalog_domains(self):
        cases=[(domain,line) for domain,lines in CASES for line in lines][:100]
        self.assertEqual(len(cases),100)
        self.assertEqual(len(set(cases)),100)
        self.assertEqual(len({c[0] for c in cases}),14)
        kinds=set()
        for domain,line in cases:
            with self.subTest(domain=domain,script=line):
                events=compile_episode(sample([line,"The server sends a response to the client"]),{"title":line})
                plans=assign_cuts(events)
                self.assertEqual(require(events)["native_fraction"],1)
                world=compile_world(plans,24)["episode"]
                kinds|={e["kind"] for e in world["entities"]}
                self.assertTrue(all(c["subject"]=="adaptive" for c in plans))
                self.assertTrue(all(a["frame"]==math.ceil(a["at"]*24) for a in world["actions"]))
        self.assertGreaterEqual(len(kinds),17)

    def test_distinct_shapes_and_no_phone_alias(self):
        e=compile_episode(sample(["The app opens a dashboard","The neural network processes a query","The battery charges"]),{})
        kinds={r["kind"] for s in e for r in s["adaptive_entities"]}
        self.assertNotIn("phone",kinds)
        self.assertTrue({"semantic_interface","semantic_neural","semantic_energy"}<=kinds)

    def test_persistent_identity_and_clock(self):
        events=compile_episode(sample(["The database stores data","The database sends data to the server","The server returns data"]),{})
        world=compile_world(assign_cuts(events),24)["episode"]
        self.assertEqual(len([e for e in world["entities"] if e["kind"]=="database"]),1)
        a=next(a for a in world["actions"] if a["kind"]=="send")
        self.assertNotIn(a["id"],snapshot(world,a["frame"]-1)[a["actor"]]["history"])
        self.assertIn(a["id"],snapshot(world,a["frame"])[a["actor"]]["history"])
        self.assertEqual(snapshot(world,0)["database"]["position"],snapshot(world,200)["database"]["position"])

    def test_original_new_physical_geometry(self):
        recipe={"components":[[0,1,0,0,0,80,55,12,0,0,0],[1,0,-20,0,18,25,25,35,0,0,0],
          [0,1,20,0,18,22,22,35,0,0,0],[1,5,0,0,34,24,24,12,0,0,0],
          [2,2,0,0,45,30,30,22,0,0,0],[0,1,0,10,15,60,12,10,0,0,0]]}
        def infer(prompt,seed,schema):
            if "entities" in schema["properties"]:return {"entities":[{"name":"electron microscope","role":"custom"},{"name":"spaceship","role":"custom"}]}
            return recipe
        events=compile_episode(sample(["The electron microscope scans a sample"]),{"title":"Electron microscope"},infer)
        custom=next(r for r in events[0]["adaptive_entities"] if r["kind"]=="custom")
        self.assertEqual(custom["name"],"electron microscope")
        self.assertEqual(len(custom["recipe"]),6)
        assign_cuts(events);self.assertTrue(require(events)["passed"])
        self.assertFalse(validate_suggestions({"entities":[{"name":"spaceship","role":"custom"}]},["the","microscope"]))
        with self.assertRaises(ValueError):validate_recipe({"components":[recipe["components"][0]]*6})

    def test_negation_noun_and_correction(self):
        events=compile_episode(sample(["The database does not send a record","The battery charges"]),{})
        self.assertFalse(any(a["kind"]=="send" for a in events[0]["adaptive_actions"]))
        self.assertFalse(any(a["word"]=="record" for a in events[0]["adaptive_actions"]))
        assign_cuts(events)
        revised,changes=repair_plan(events,[row(events[0])],1,native_first=True,pre_render=True)
        self.assertTrue(changes)
        self.assertEqual(revised[1],events[1])
        self.assertTrue(revised[0]["adaptive"])
        assign_cuts(revised);require(revised)
        tamper=copy.deepcopy(events);tamper[0]["adaptive_entities"][0]["name"]="invented object"
        with self.assertRaises(ValueError):validate_events(tamper)
        with self.assertRaises(ValueError):compile_episode(sample(["What an amazing thing"]),{})

if __name__=="__main__":unittest.main()
