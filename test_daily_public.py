import unittest
from unittest.mock import Mock,patch
from tempfile import TemporaryDirectory
from daily_publish import CHANNEL,REPO,IST,Path,json,hashlib,datetime,request,validate,publish

class DailyTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.now=datetime(2026,12,24,8,12,tzinfo=IST)
        body=b'approved'
        self.record=dict(slot='2026-12-24-08',channel=CHANNEL,visibility='public',audio_reviewed=True,
            visuals_reviewed=True,rights_checked=True,metadata_reviewed=True,artifact_id='123',source='b'*40,
            sha256=hashlib.sha256(body).hexdigest(),title='Test episode',description='Demo')
        topic=dict(id='demo-episode',slot=self.record['slot'],title='Test episode',description='Demo')
        (self.folder/'short.mp4').write_bytes(body)
        (self.folder/'review.json').write_text(json.dumps(dict(proof=False,sha256=self.record['sha256'],topic=topic)))
        self.client=Mock()
        self.client.channel.return_value=CHANNEL
        self.client.already_uploaded.return_value=False
        self.client.upload.return_value=dict(id='ABCDEFGHIJK',snippet=dict(channelId=CHANNEL),status=dict(privacyStatus='public'))

    def test_valid_new_release(self):
        self.assertEqual(publish(self.folder,validate(self.record,self.now),self.client),'ABCDEFGHIJK')
        self.assertEqual(self.client.upload.call_args.args[1]['status']['privacyStatus'],'public')

    def test_partial_review_and_stale_slots(self):
        for change in [dict(visuals_reviewed=False),dict(audio_reviewed=False),dict(slot='2026-12-23-20'),dict(channel='other')]:
            self.assertRaises(ValueError,validate,{**self.record,**change},self.now)

    def test_rejected_release(self):
        for change in [dict(title='changed'),dict(sha256='c'*64),dict(slot='different')]:
            self.assertRaises(ValueError,publish,self.folder,{**self.record,**change},self.client)
        self.client.already_uploaded.return_value=True
        self.assertRaises(ValueError,publish,self.folder,self.record,self.client)
        self.client.upload.assert_not_called()

    def test_no_retry_or_pr(self):
        env=dict(GITHUB_EVENT_NAME='push',GITHUB_REF='refs/heads/main',GITHUB_REPOSITORY=REPO,GITHUB_RUN_ATTEMPT='1')
        for change in [dict(GITHUB_RUN_ATTEMPT='2'),dict(GITHUB_EVENT_NAME='pull_request'),dict(GITHUB_REF='refs/heads/test')]:
            self.assertRaises(ValueError,request,{**env,**change})

    def test_visibility_must_be_confirmed(self):
        self.client.upload.return_value['status']['privacyStatus']='private'
        self.assertRaises(RuntimeError,publish,self.folder,self.record,self.client)
