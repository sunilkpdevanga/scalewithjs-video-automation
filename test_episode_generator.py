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
        from datetime import datetime,timezone,timedelta
        from episode_generator import scheduled_slot
        from pathlib import Path
        import re
        crons=re.findall("cron: '([^']+)'",Path(".github/workflows/autonomous.yml").read_text())
        self.assertEqual(crons,["30 2 * * *","30 8 * * *","30 14 * * *"])
        for cron in crons:
            utc=int(cron.split()[1])
            now=datetime(2026,12,24,utc,48,tzinfo=timezone.utc)
            self.assertEqual(scheduled_slot(now,cron),now.astimezone(__import__('episode_generator').IST).strftime("%Y-%m-%d-%H"))
            self.assertEqual(scheduled_slot(now+timedelta(hours=9),cron),scheduled_slot(now,cron))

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
            import os
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME":"pull_request"}, clear=True):
                self.assertEqual(history(), [])
            path.write_text(json.dumps([old]))
            with patch.dict(os.environ, {"CHANNEL_UPLOADS":str(path)}, clear=True):
                saved=history()
                self.assertEqual(saved,[old])
                self.assertRaisesRegex(ValueError,'Duplicate slot',validate,old,saved)
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME":"schedule"}, clear=True):
                self.assertRaisesRegex(ValueError,"upload history",history)

    def test_rank_active_novel_topics(self):
        from trend_discovery import rank
        def trend(name,age,score,kind='retry'):
            return dict(source=name,timestamp=700000-age*3600,title=name,score=score,concept=kind)
        rows=[trend('old',180,5000),trend('seen',1,400),trend('inactive',0,1),
              trend('slow payments',1,70,'limit'),trend('prior',120,120),
              trend('second',3,25,'limit')]
        self.assertEqual([t['source'] for t in rank(rows,[dict(source_url='seen')],700000)],
                         ['slow payments','prior','second'])

    def test_generated_beat_timing(self):
        from episode_generator import KEYS,compile_episode
        from director import timeline
        draft=dict(zip(KEYS,[f'{key} begins when a shopper selects a watch in the sale' for key in KEYS]))
        draft['title']='What makes a store slow?'
        for kind in ('limit','retry','replica'):
            episode=compile_episode(draft,kind,'2026-12-24-08')
            validate(episode,[])
            for seconds in (3.9,5.4):
                cues=[(i*seconds,(i+1)*seconds,[(i*seconds,(i+1)*seconds,draft[k])])
                      for i,k in enumerate(KEYS)]
                events=timeline(cues,seconds*10,episode['rules'])
                self.assertEqual(len(events),10)
                self.assertEqual(events[0]['shot'],'tap')
                self.assertEqual(events[-1]['shot'],'resolved')
                self.assertEqual(events[4]['topology'],kind)
                self.assertAlmostEqual(events[4]['at'],4*seconds)

    def test_undersized_draft_adds_specific_context(self):
        from episode_generator import KEYS,compile_episode,NAMES
        draft={key:f'{key} begins when the user opens the app' for key in KEYS}
        draft['title']='Why did the app slow down?'
        for kind in NAMES:
            topic=compile_episode(draft,kind,'2026-12-24-08')
            validate(topic,[])
            self.assertGreater(len(topic['rules']),10)

    def test_no_false_trend_or_watch(self):
        from trend_discovery import relevant
        from episode_generator import KEYS,compile_episode
        self.assertFalse(relevant('An unrelated headline','edge'))
        self.assertTrue(relevant('Where does a CDN store files?', 'edge'))
        draft={key:f'{key} begins when servers store photos in the app' for key in KEYS}
        draft['title']='Why are my photos slow?'
        rules=compile_episode(draft,'edge','2026-12-24-14')['rules']
        self.assertTrue(all(r['shot']=='architecture' for r in rules))
        self.assertEqual(rules[0]['device'],'waiting')
        self.assertEqual(rules[-1]['device'],'ready')

    def test_brand_alone_is_not_a_topic(self):
        from trend_discovery import relevant
        self.assertFalse(relevant('Cloudflare updates AI policy','edge'))
        self.assertFalse(relevant('Redis announces security changes','hit'))
        self.assertTrue(relevant('Replicas speed up vector search','replica'))

    def test_whole_sentences(self):
        from render import sentences
        lines=['Data travels from your phone to the server and back.',
               'A nearby copy can save a trip to the origin.']
        self.assertEqual(list(sentences(' '.join(lines))),lines)
