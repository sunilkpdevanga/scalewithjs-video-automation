import unittest
from context_storyboard import validate

class ContextStoryboardTests(unittest.TestCase):
    def test_context_pairs(self):
        examples=[("smart glasses","wearable"),("camera","optics"),
                  ("personal data","privacy"),("court ruling","legal"),
                  ("product sales","retail"),("smartphone","handset"),
                  ("database","storage"),("server","rack"),
                  ("router","network"),("ai model","inference")]
        for first,a in examples:
            for second,b in examples:
                with self.subTest(first=first,second=second):
                    tokens=(first+" then "+second).split()
                    words=[(w,i*.3) for i,w in enumerate(tokens)]
                    j=len(first.split())+1
                    rows=[dict(index=0,scene=a,evidence=first),
                          dict(index=j,scene=b,evidence=second)]
                    result=validate(rows,words,0,len(tokens)*.3)
                    self.assertEqual([r["scene"] for r in result],[a,b])
                    self.assertEqual(result[1]["at"],j*.3)

    def test_unrelated_scene_rejected(self):
        with self.assertRaises(ValueError):
            validate([dict(index=0,scene="legal",evidence="court")],
                     [("smartphone",0)],0,1)

    def test_uncovered_opening_rejected(self):
        with self.assertRaises(ValueError):
            validate([dict(index=1,scene="legal",evidence="court")],
                     [("the",0),("court",.3)],0,1)
