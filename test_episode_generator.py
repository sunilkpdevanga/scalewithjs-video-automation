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


class ScheduledTests(unittest.TestCase):
    def test_three_daily_slots(self):
        from datetime import datetime,timezone
        from episode_generator import scheduled_slot
        from pathlib import Path
        import re
        crons=re.findall("cron: '([^']+)'",Path(".github/workflows/autonomous.yml").read_text())
        self.assertEqual(len(crons),3)
        for cron,hour in zip(crons,[8,13,20]):
            now=datetime(2026,12,24,int(cron.split()[1]),48,tzinfo=timezone.utc)
            self.assertEqual(scheduled_slot(now,cron),f"2026-12-24-{hour:02}")
            self.assertRaises(ValueError,scheduled_slot,now.replace(hour=now.hour+3),cron)

    def test_spoken_focus_and_packet_paths(self):
        from architecture import select,packet_progress,graph
        for kind,word in [('limit','rejected'),('retry','timer'),('replica','replicas')]:
            e=dict(shot='architecture',topology=kind,start=0,end=5)
            select([e],[(0,5,[(1.4,2,word)])],{})
            self.assertEqual(e['focus'][0][0],1.4)
            self.assertTrue(all(x in graph(kind)[0] for x in e['focus'][0][1]))
        self.assertLess(packet_progress('retry','Retry timer','API',.4,1),0)
        self.assertGreater(packet_progress('retry','Retry timer','API',.8,1),0)
        self.assertLess(packet_progress('replica','API','Replica A',.2,1),0)
        self.assertFalse(any(a=='Rejected' for a,b,c in graph('limit')[1]))

    def test_persistent_record_and_slot(self):
        import tempfile,json
        from unittest.mock import patch
        from pathlib import Path
        from episode_generator import history
        old=CandidateTests().candidate()
        old.update(slot='2026-12-24-08')
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'record.json'
            path.write_text(json.dumps(dict(episode=old,title=old['title'],slot=old['slot'])))
            with patch('episode_generator.subprocess.check_output',return_value=''),patch.object(Path,'glob',lambda p,g:[path] if str(p)=='reviews' else []):
                saved=history()
                self.assertNotIn(old,history(path))
                self.assertRaisesRegex(ValueError,'Duplicate slot',validate,old,saved)
                changed=dict(old,slot='2026-12-24-13',title='Different title',id='other')
                self.assertRaisesRegex(ValueError,'Duplicate',validate,changed,saved)
