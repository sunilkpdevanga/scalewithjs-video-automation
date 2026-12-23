import unittest
from episode_generator import validate

class CandidateTests(unittest.TestCase):
    def candidate(self):
        phrases = ["A shopper opens", "The request waits", "Traffic grows quickly",
                   "A load balancer", "Healthy servers respond", "Requests are distributed",
                   "The shopper retries", "The page appears"]
        lines = [p + " while the application handles requests from many other people safely." for p in phrases]
        return dict(id="shopping-traffic", title="Why shopping pages slow down",
            description="Illustrative scenario. AI narration.",
            scenes=[["Problem","Traffic"," ".join(lines[:3])],
                    ["Solution","Balance"," ".join(lines[3:5])],
                    ["How","Requests"," ".join(lines[5:])]],
            rules=[dict(when=[p],shot="architecture",topology="balance",label=p,detail=p) for p in phrases])

    def test_valid(self):
        self.assertEqual(len(validate(self.candidate(), [])),64)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            validate(self.candidate(),[self.candidate()])

    def test_unsupported_visual(self):
        candidate=self.candidate()
        candidate["rules"][0]["topology"]="unknown"
        with self.assertRaisesRegex(ValueError,"Unsupported"):
            validate(candidate,[])

    def test_unmatched_trigger(self):
        candidate=self.candidate()
        candidate["rules"][0]["when"]=["not spoken anywhere"]
        with self.assertRaisesRegex(ValueError,"Unmatched"):
            validate(candidate,[])

    def test_numeric_id(self):
        candidate=self.candidate()
        candidate["id"]=123
        with self.assertRaisesRegex(ValueError,"Invalid episode ID"):
            validate(candidate,[])
