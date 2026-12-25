"""Regression for the observed failed podcast episode and related domains."""
import unittest
from PIL import ImageChops
from mechanism_visual import build,apply,select,mentions,render
from semantic_plan import cuts_for
from rendered_semantics import score_prompts
from test_visual_recovery import event

# Recovered clauses from the failed run's recorded semantic prompts; the
# original word timestamps were not retained, so these use synthetic timing.
CLAUSES=[
    "have you ever experienced a podcast",
    "app stopping playback mid sentence",
    "because it could not fetch more episodes before the",
    "download expires",
    "your listening experience is interrupted and you lose",
    "valuable content you were in the middle of",
    "podcast apps use a mechanism called",
    "download expiry to manage available content",
    "this mechanism controls when and how much content",
    "is downloaded to ensure a seamless",
    "listening experience",
    "to prevent interruptions apps order and prioritize",
    "downloads based on the importance of the content",
    "imagine a podcast app with a twenty four hour",
    "download expiry setting",
    "when deciding which episodes to download the",
    "app sorts them based on a priority list",
    "the app downloads episodes from the top of",
    "the list first ensuring recent",
    "content is available",
    "if you lose internet connection during the download the app",
    "reorders the list to fetch the next most",
    "important content",
    "this way you do not lose all your",
    "content only the ones from the download expiry",
]


def fixture():
    events=[]
    for i,line in enumerate(CLAUSES):
        e=event(line,i,i*3)
        e.update(editorial=True,theme="industrial-extended-0573")
        events.append(e)
    select(events,{})
    return events


class SemanticContextTests(unittest.TestCase):
    def test_failed_episode_uses_specific_grounded_entities(self):
        events=fixture()
        affected=(0,1,2,3,10,17,18,19,21)
        for i in affected:
            with self.subTest(scene=i):
                e=events[i]
                self.assertEqual(e["shot"],"architecture")
                nodes=e["mechanism"]["nodes"]
                self.assertGreaterEqual(len(nodes),2)
                self.assertTrue({n["role"] for n in nodes}&{"media","sequence","time","transfer"})
                self.assertNotEqual([n["id"] for n in nodes],["app"])
        self.assertIn("download expiry",{n["id"] for n in events[3]["mechanism"]["nodes"]})
        self.assertIn("sequence",{n["role"] for n in events[21]["mechanism"]["nodes"]})

    def test_inflection_does_not_damage_physical_names(self):
        self.assertEqual(mentions(event("the lens focuses light")["spoken"])[0]["id"],"lens")
        self.assertIn("episode",{m["id"] for m in mentions(event("downloads episodes")["spoken"])})

    def test_recovery_changes_actual_pixel_composition(self):
        e=fixture()[3]
        a=render(e,e["start"]+.5)
        v=build(e,fixture()[1:6],attempt=2)
        apply(e,v)
        b=render(e,e["start"]+.5)
        self.assertTrue(ImageChops.difference(a,b).getbbox())
        # Clock is visible and the model gets an independent, more specific
        # visual expectation; there is still a blank negative prompt.
        p=score_prompts(cuts_for([e])[0],"download expires")
        self.assertIn("clock or timer",p[0])
        self.assertIn("blank",p[2])

    def test_other_domains_use_same_roles(self):
        for line,r in (("the browser shows an application dashboard","interface"),
                       ("a video stream resumes playback","media"),
                       ("an upload expires before timeout","time"),
                       ("a database sorts the priority list","sequence"),
                       ("the network connection transfers the file","transfer")):
            self.assertIn(r,{m["role"] for m in mentions(event(line)["spoken"])})

if __name__=="__main__":unittest.main()
