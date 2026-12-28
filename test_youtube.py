import unittest
from unittest.mock import Mock,patch
from pathlib import Path
import tempfile
import json
import os
from youtube_stage import upload,validate_inputs,REPO
from release import YouTube,CHANNEL

class UploadGuardTests(unittest.TestCase):
    def test_inputs(self):
        validate_inputs('123','a'*64)
        for i,h in [('1/../2','a'*64),('123',''),('12','xyz')]:
            self.assertRaises(ValueError,validate_inputs,i,h)

    def test_pr_branch_push_and_missing_secret_denied(self):
        env=dict(GITHUB_REPOSITORY=REPO,GITHUB_REF='refs/heads/main',
            GITHUB_EVENT_NAME='workflow_dispatch',OPERATION='upload-private',YOUTUBE_OAUTH_JSON='mock')
        for k,v in [('GITHUB_EVENT_NAME','pull_request'),('GITHUB_EVENT_NAME','push'),
                    ('GITHUB_REF','refs/heads/test'),('YOUTUBE_OAUTH_JSON',''),('OPERATION','render')]:
            self.assertRaises(ValueError,upload,Path('absent'),'a'*64,{**env,k:v})

    def test_playlist_pagination(self):
        client=YouTube.__new__(YouTube)
        client.api=Mock()
        client.playlist='p'
        client.api.playlistItems.return_value.list.return_value.execute.side_effect=[
            dict(items=[],nextPageToken='page2'),dict(items=[dict(contentDetails=dict(videoId='v'))])]
        client.api.videos.return_value.list.return_value.execute.return_value=dict(
            items=[dict(snippet=dict(tags=['marker']))])
        self.assertTrue(client.already_uploaded('marker'))

    @patch('release.prepare_thumbnail',return_value=Path('thumbnail.jpg'))
    @patch('release.verify',return_value='a'*64)
    @patch('youtube_stage.audit')
    @patch('youtube_stage.YouTube')
    def test_upload_private(self,yt,audit,verify,prepare_cover):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            (out/'review.json').write_text(json.dumps(dict(topic=dict(id='cache-stampede'),proof=False,sha256='a'*64)))
            env=dict(GITHUB_REPOSITORY=REPO,GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='workflow_dispatch',
                     OPERATION='upload-private',YOUTUBE_OAUTH_JSON='test',RUNNER_TEMP=d,GITHUB_STEP_SUMMARY=str(out/'summary'))
            client=yt.return_value
            client.channel.return_value=CHANNEL
            client.already_uploaded.return_value=True
            self.assertRaises(ValueError,upload,out,'a'*64,env)
            client.upload.assert_not_called()
            client.already_uploaded.return_value=False
            client.upload.return_value=dict(id='ABCDEFGHIJK',status=dict(privacyStatus='private'),snippet=dict(channelId=CHANNEL))
            upload(out,'a'*64,env)
            self.assertEqual(client.upload.call_args.args[1]['status']['privacyStatus'],'private')
            description=client.upload.call_args.args[1]["snippet"]["description"]
            tags=description.splitlines()[-1].split()
            self.assertEqual(len(tags),5)
            self.assertEqual(len(set(t.casefold() for t in tags)),5)
            self.assertEqual(tags[-1],"#scalewithjs")
            self.assertTrue(all(t.startswith("#") for t in tags))
            client.set_thumbnail.assert_called_once_with('ABCDEFGHIJK',Path('thumbnail.jpg'))
            self.assertIn('ABCDEFGHIJK',(out/'summary').read_text())
