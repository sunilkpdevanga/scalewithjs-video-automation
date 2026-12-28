import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
import release
from render import clock, phrases

class Tests(unittest.TestCase):
    def test_cues(self):
        self.assertEqual(clock(59.9999,True),'00:01:00,000')
        for _,_,line in json.loads(Path('content/stampede.json').read_text())['scenes']:
            cues = list(phrases(line))
            self.assertEqual(' '.join(cues),line)
            self.assertLessEqual(max(len(c.split()) for c in cues),9)

    @patch('release.prepare_thumbnail',return_value=Path('thumbnail.jpg'))
    @patch('release.verify',return_value='hash')
    def test_private(self,verify,prepare_cover):
        client = Mock()
        client.channel.return_value = 'wrong'
        client.upload.return_value = dict(id='v',status=dict(privacyStatus='private'),
                                          snippet=dict(channelId=release.CHANNEL))
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            def attempt(proof=False,digest='hash'):
                (folder/'review.json').write_text(json.dumps(dict(proof=proof,sha256='hash',
                    topic=dict(id='cache-stampede'))))
                return release.stage(folder,folder/'ledger',digest,client)
            self.assertRaises(ValueError,attempt)
            client.channel.return_value = release.CHANNEL
            self.assertRaises(ValueError,attempt,True)
            self.assertRaises(ValueError,attempt,False,'other')
            client.upload.assert_not_called()
            self.assertEqual(attempt(),'v')
            self.assertRaises(sqlite3.IntegrityError,attempt)
            client.upload.assert_called_once()
            self.assertEqual(client.upload.call_args.args[1]['status']['privacyStatus'],'private')

class CaptionTests(unittest.TestCase):
    def test_alignment(self):
        from types import SimpleNamespace as Token
        from render import aligned_words, highlights
        tokens = [Token(text='Cache',start_ts=0,end_ts=.3),
                  Token(text='hit',start_ts=.35,end_ts=.5)]
        results = [Token(tokens=tokens,audio=range(14000))]
        words = aligned_words('Cache hit.',results,24000)
        self.assertEqual(words,[(24000,31200,'Cache'),(32400,36000,'hit.')])
        self.assertRaises(ValueError,aligned_words,'Cache miss.',results,0)
        rows = list(highlights([(24000,37000,words)]))
        self.assertEqual(rows[0][1],rows[1][0])
        self.assertIn('FFDE59&}hit.',rows[1][2])

class MasterTests(unittest.TestCase):
    def test_reference_covers_script(self):
        times = json.loads(Path('timing.json').read_text())
        script = json.loads(Path('content/stampede.json').read_text())['scenes']
        self.assertEqual(sum(len(t)-1 for t in times),sum(len(s[2].split()) for s in script))
        flat = [t for line in times for t in line]
        self.assertEqual(sorted(set(flat)),flat)
        self.assertLess(flat[-1],52.3)

    def test_timing_locked_to_recording(self):
        from master import reference_track
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder/'voice.wav').write_bytes(b'other')
            self.assertRaises(ValueError,reference_track,folder,[])
