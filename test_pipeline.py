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

    @patch('release.verify',return_value='hash')
    def test_private(self,verify):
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
