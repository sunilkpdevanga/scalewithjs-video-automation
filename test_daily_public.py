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
        cover=patch("daily_publish.prepare_thumbnail",return_value=self.folder/"thumbnail.jpg")
        cover.start()
        self.addCleanup(cover.stop)
        self.client=Mock()
        self.client.set_thumbnail.return_value="accepted"
        self.client.channel.return_value=CHANNEL
        self.client.already_uploaded.return_value=False
        self.client.upload.return_value=dict(id='ABCDEFGHIJK',snippet=dict(channelId=CHANNEL),status=dict(privacyStatus='public'))

    def test_valid_new_release(self):
        self.assertEqual(publish(self.folder,validate(self.record,self.now),self.client),'ABCDEFGHIJK')
        self.assertEqual(self.client.upload.call_args.args[1]['status']['privacyStatus'],'public')
        self.client.set_thumbnail.assert_called_once_with('ABCDEFGHIJK',self.folder/'thumbnail.jpg')
        self.assertEqual(json.loads((self.folder/'thumbnail-upload.json').read_text())['status'],'accepted')

    def test_dynamic_hashtags_in_actual_upload_payload(self):
        from catalog_index import by_id
        from content_optimization import upload_hashtags
        row=by_id("cat-0751739")
        description="How retries work. #SystemDesign #ScaleWithJS #Shorts\nTechnical reference: https://example.com/page#retry"
        topic=dict(id=row["id"],catalog_id=row["id"],catalog_key=row["key"],catalog_family=row["family"],
                   slot=self.record["slot"],title=row["topic"][:100],description=description)
        self.record.update(title=topic["title"],description=description)
        path=self.folder/"review.json"
        path.write_text(json.dumps(dict(proof=False,sha256=self.record["sha256"],topic=topic)))
        before=path.read_bytes()
        publish(self.folder,self.record,self.client)
        snippet=self.client.upload.call_args.args[1]["snippet"]
        expected=["#UPIApps","#PaymentRetries","#PaymentExperiences","#DuplicatePrevention","#scalewithjs"]
        self.assertEqual(upload_hashtags(topic),expected)
        self.assertEqual(snippet["description"].splitlines()[-1]," ".join(expected))
        self.assertIn("https://example.com/page#retry",snippet["description"])
        self.assertNotIn("#SystemDesign",snippet["description"])
        self.assertNotIn("#Shorts",snippet["description"])
        self.assertEqual(snippet["description"].casefold().count("#scalewithjs"),1)
        self.assertEqual(snippet["description"].split()[-1],"#scalewithjs")
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.record["description"],description)
        self.assertTrue(any(tag.startswith("catalog-") for tag in snippet["tags"]))

    def test_actual_qa_upload_contains_grounded_search_tags_and_markers(self):
        from catalog_engine import draft,authored_model,reference_context
        from catalog_index import by_id
        from content_optimization import public_upload_tags
        from episode_policy import apply_format
        row=by_id("cat-0050001")
        topic=draft(row,reference_context(row,lambda _:[]),self.record["slot"],authored_model(row))
        apply_format(topic,46)
        self.record.update(title=topic["title"],description=topic["description"])
        (self.folder/"review.json").write_text(json.dumps(dict(proof=False,sha256=self.record["sha256"],topic=topic)))
        publish(self.folder,self.record,self.client)
        snippet=self.client.upload.call_args.args[1]["snippet"]
        self.assertEqual(snippet["tags"],public_upload_tags(topic,self.record["sha256"]))
        self.assertIn("adaptive bitrate streaming",snippet["tags"])
        self.assertIn("network throughput",snippet["tags"])
        self.assertIn("video streaming",snippet["tags"])
        self.assertIn("#Shorts",snippet["title"])
        self.assertTrue(snippet["description"].endswith("#scalewithjs"))
        self.assertEqual(len(snippet["description"].splitlines()[-1].split()),5)

    def test_hashtags_vary_with_topic_and_cover_all_catalog_domains(self):
        from catalog_index import blocks,lookup,BLOCK_SIZE,OBJECTIVES,CONTEXTS
        from content_optimization import catalog_hashtags,upload_description
        distinct=set()
        # Every product/feature/learning-objective combination (50,000);
        # contexts are independent and only used to resolve a duplicate.
        for block in range(len(blocks())):
            for pair in range(50):
                for objective in range(len(OBJECTIVES)):
                    row=lookup(block*BLOCK_SIZE+pair*len(CONTEXTS)*len(OBJECTIVES)+objective)
                    tags=catalog_hashtags(row)
                    self.assertEqual(len({t.casefold() for t in tags}),4)
                    self.assertTrue(all(t.startswith("#") and t[1:].isalnum() for t in tags))
                    if objective==0:distinct.add(tuple(tags))
        self.assertGreater(len(distinct),1800)
        topic=dict(catalog_id="cat-0066538",description="Text. #OldTag\nSource: https://example.com/a#b")
        final=upload_description(topic)
        self.assertEqual(upload_description(dict(topic,description=final)),final)
        self.assertTrue(final.endswith("#PodcastApps #DownloadExpiry #MediaAndEducation #OrderingGuarantee #scalewithjs"))
        with self.assertRaisesRegex(ValueError,"metadata limits"):
            upload_description(dict(topic,description="é"*2500))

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
