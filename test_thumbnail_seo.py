"""Cover, metadata, and YouTube post-processing contract (no live API)."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType,SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from content_optimization import editorial_metadata,upload_description, title_options
from thumbnail_optimizer import (artwork,choose,ensure,metadata,palette,sample_times,
                                 select,sha,verify,POLICY)
from catalog_index import by_id
from release import CHANNEL,YouTube,attach_thumbnail,prepare_thumbnail
from daily_publish import publish

class MetadataTests(unittest.TestCase):
    def test_source_and_grounded_copy(self):
        row=by_id("cat-0050001")
        raw=dict(hook="YouTube videos buffer when the network slows.",
                 cause="The connection cannot deliver video data quickly enough.",
                 purpose="The player measures network throughput.",
                 action="The server sends a smaller segment.",
                 payoff="A lower bitrate can help playback.")
        data=editorial_metadata(row,raw,dict(url="https://example.org/docs#streaming"))
        self.assertIn("YouTube",data["title"])
        self.assertIn("adaptive bitrate",data["title"])
        self.assertLessEqual(len(data["title"]),100)
        self.assertIn(raw["hook"],data["description"])
        self.assertIn(raw["action"],data["description"])
        self.assertIn("https://example.org/docs#streaming",data["description"])
        self.assertNotIn("4K",data["description"])
        self.assertNotIn("tutorial",str(data["seo_keywords"]).lower())
        tags=upload_description(dict(data,catalog_id=row["id"])).splitlines()[-1].split()
        self.assertEqual(len(tags),5)
        self.assertEqual(tags[-1],"#scalewithjs")
        self.assertEqual(len(set(t.casefold() for t in tags)),5)

    def test_qa_metadata_uses_actual_questions_answers_and_search_tags(self):
        from catalog_engine import draft,authored_model,reference_context
        from content_optimization import public_upload_tags,upload_hashtags
        from episode_policy import apply_format
        row=by_id("cat-0050001")
        topic=draft(row,reference_context(row,lambda _:[]),"2026-12-28-10",authored_model(row))
        topic.update(theme="pastel",edit_arm="balanced")
        apply_format(topic,46)
        self.assertTrue(topic["title"].startswith("How Does Adaptive Bitrate Streaming Reduce Buffering on YouTube?"))
        self.assertTrue(topic["title"].endswith("#Shorts"))
        description=upload_description(topic)
        self.assertIn("What is adaptive bitrate streaming on YouTube?",description)
        self.assertIn("Why does video streaming need adaptive bitrate?",description)
        self.assertIn("How does adaptive bitrate streaming reduce buffering on YouTube?",description)
        self.assertEqual(description.count("🔹 "),5)
        self.assertIn("https://www.youtube.com/@ScaleWithJS",description)
        self.assertIn("No external reference verified",description)
        self.assertEqual(upload_hashtags(topic),["#YouTube","#AdaptiveBitrateStreaming","#VideoStreaming","#NetworkThroughput","#scalewithjs"])
        tagged=public_upload_tags(dict(topic,seo_keywords=["unrelated brand","viral"]), "a"*64)
        for term in ("YouTube","adaptive bitrate streaming","video streaming","network throughput"):
            self.assertIn(term,tagged)
        self.assertNotIn("unrelated brand",tagged)
        self.assertLessEqual(sum(len(t)+3 for t in tagged),490)
        self.assertEqual(metadata(topic,"a"*64)["tags"],tagged)
        apply_format(topic,240)
        self.assertNotIn("#Shorts",topic["title"])

    def test_all_catalog_product_feature_pairs(self):
        from catalog_index import blocks,lookup,BLOCK_SIZE,OBJECTIVES,CONTEXTS
        from content_optimization import words
        for block in range(len(blocks())):
            for pair in range(BLOCK_SIZE//(len(CONTEXTS)*len(OBJECTIVES))):
                row=lookup(block*BLOCK_SIZE+pair*len(CONTEXTS)*len(OBJECTIVES))
                for title in title_options(row):
                    self.assertLessEqual(len(title),100)
                    self.assertTrue(set(words(row["product"]))|set(words(row["feature"])) <= set(words(title)))

class CoverTests(unittest.TestCase):
    def images(self):
        from PIL import Image,ImageDraw
        def make(color,shape):
            im=Image.new("RGB",(540,520),color)
            d=ImageDraw.Draw(im)
            if shape==1:d.rounded_rectangle((70,90,480,440),radius=25,fill="black",outline="white",width=12)
            else:d.ellipse((110,120,430,440),fill="white",outline="black",width=15)
            return im
        return [dict(seconds=1,score=60,usable=True,image=make("#da8844",1),scene_id="a"),
                dict(seconds=4,score=100,usable=False,image=make("#000000",1),scene_id="b"),
                dict(seconds=10,score=70,usable=True,image=make("#4488dd",2),scene_id="c")]

    def test_frame_separation_and_actual_aspect_ratios(self):
        from PIL import ImageStat
        candidates=self.images()
        selected=choose(candidates)
        self.assertEqual([c["scene_id"] for c in selected],["a","c"])
        topic=dict(title="YouTube adaptive bitrate",catalog_id="cat-0050001",theme="frost")
        self.assertEqual(artwork(topic,selected).size,(1080,1920))
        self.assertEqual(artwork(dict(topic,format="video"),selected).size,(1280,720))
        self.assertNotEqual(palette(topic),palette(dict(topic,theme="ocean")))
        self.assertGreater(ImageStat.Stat(artwork(topic,selected).convert("L")).stddev[0],20)
        self.assertEqual(len(choose([candidates[0],dict(candidates[0],seconds=10)])),1)

    def test_samples_use_scene_clock_and_skip_outro(self):
        rows=sample_times([dict(start=0,end=2,scene_id="a"),dict(start=6,end=8,scene_id="b")],12)
        self.assertEqual([x["seconds"] for x in rows],[1.6,7.6])
        self.assertEqual([x["scene_id"] for x in rows],["a","b"])

    def test_real_ffmpeg_and_tamper_detection(self):
        import subprocess
        from shutil import which
        if not which("ffmpeg") or not which("ffprobe"):self.skipTest("FFmpeg not installed")
        with TemporaryDirectory() as d:
            folder=Path(d)
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",
                "testsrc2=size=360x640:rate=12:duration=4","-c:v","libx264",
                "-threads","1",str(folder/"short.mp4")],check=True,timeout=20)
            topic=dict(title="YouTube adaptive bitrate",description="Adaptive bitrate explained.",
                       theme="frost",catalog_id="cat-0050001",metadata_policy="grounded-seo-v1")
            cover=select(folder,topic,[])
            digest=sha(folder/"short.mp4")
            self.assertEqual(verify(folder,topic,digest),cover)
            self.assertEqual(prepare_thumbnail(folder,topic,digest),cover)
            self.assertEqual(ensure(folder,topic,digest),cover)
            report=json.loads((folder/"thumbnail-report.json").read_text())
            self.assertEqual(report["policy"],POLICY)
            self.assertEqual(report["metadata"],metadata(topic))
            self.assertEqual(report["source"],"actual-master-frames")
            self.assertLess(cover.stat().st_size,2_000_001)
            with self.assertRaises(ValueError):verify(folder,dict(topic,title="wrong"),digest)
            with self.assertRaises(ValueError):verify(folder,topic,"0"*64)
            # New Q&A cover metadata binds the exact backend tags as well.
            from catalog_engine import draft,authored_model,reference_context
            from episode_policy import apply_format
            row=by_id("cat-0050001")
            qa=draft(row,reference_context(row,lambda _:[]),"2026-12-28-10",authored_model(row))
            apply_format(qa,46)
            cover=select(folder,qa,[])
            self.assertEqual(verify(folder,qa,digest),cover)
            metadata_path=folder/"upload-metadata.json"
            package=json.loads(metadata_path.read_text())
            self.assertIn("network throughput",package["tags"])
            package["tags"].append("irrelevant")
            metadata_path.write_text(json.dumps(package))
            with self.assertRaises(ValueError):verify(folder,qa,digest)
            cover.write_bytes(b"tampered")
            with self.assertRaises(ValueError):prepare_thumbnail(folder,qa,digest)

    def test_failed_cover_blocks_insert_and_api_result_is_recorded(self):
        with TemporaryDirectory() as d:
            folder=Path(d)
            body=b"video";(folder/"short.mp4").write_bytes(body)
            digest=hashlib.sha256(body).hexdigest()
            topic=dict(id="fixture",slot="2026-12-28-08",title="Fixture",
                       description="Example",metadata_policy="grounded-seo-v1")
            (folder/"review.json").write_text(json.dumps(dict(topic=topic,sha256=digest,proof=False)))
            record=dict(title=topic["title"],description=topic["description"],slot=topic["slot"],sha256=digest)
            client=Mock();client.channel.return_value=CHANNEL;client.already_uploaded.return_value=False
            with self.assertRaises(OSError):publish(folder,record,client)
            client.upload.assert_not_called()
            client.set_thumbnail.side_effect=TimeoutError()
            self.assertEqual(attach_thumbnail(folder,client,"ABCDEFGHIJK",folder/"thumbnail.jpg"),"unconfirmed")
            self.assertEqual(json.loads((folder/"thumbnail-upload.json").read_text())["video_id"],"ABCDEFGHIJK")

class ApiTests(unittest.TestCase):
    def libs(self):
        # Offline CI uses narrow fake imports; test the real client method.
        api=ModuleType("googleapiclient")
        http=ModuleType("googleapiclient.http");http.MediaFileUpload=Mock()
        errors=ModuleType("googleapiclient.errors")
        class HttpError(Exception):
            def __init__(self,code):self.resp=SimpleNamespace(status=code)
        errors.HttpError=HttpError
        return {"googleapiclient":api,"googleapiclient.http":http,"googleapiclient.errors":errors},HttpError

    def row(self,status,channel=CHANNEL):
        return dict(items=[dict(id="ABCDEFGHIJK",snippet=dict(channelId=channel),
                                processingDetails=dict(processingStatus=status))])

    def test_wait_for_processing_then_attach_same_video(self):
        libs,error=self.libs()
        client=YouTube.__new__(YouTube);client.api=Mock()
        client.api.videos.return_value.list.return_value.execute.side_effect=[self.row("processing"),self.row("succeeded")]
        client.api.thumbnails.return_value.set.return_value.execute.side_effect=[error(503),{"items":[{"default":{"url":"test"}}]}]
        with patch.dict("sys.modules",libs),patch("time.sleep"):
            self.assertEqual(client.set_thumbnail("ABCDEFGHIJK",Path("thumb.jpg")),"accepted")
        self.assertEqual(client.api.thumbnails.return_value.set.call_count,2)
        self.assertEqual(client.api.thumbnails.return_value.set.call_args.kwargs["videoId"],"ABCDEFGHIJK")
        client.api.videos.return_value.insert.assert_not_called()

    def test_processing_timeout_wrong_channel_and_permission(self):
        libs,error=self.libs()
        client=YouTube.__new__(YouTube);client.api=Mock()
        listing=client.api.videos.return_value.list.return_value.execute
        listing.return_value=self.row("processing")
        with patch.dict("sys.modules",libs),patch("time.sleep"):
            self.assertEqual(client.set_thumbnail("ABCDEFGHIJK",Path("thumb.jpg"),polls=2),"processing_timeout")
            client.api.thumbnails.assert_not_called()
            listing.return_value=self.row("succeeded","other")
            with self.assertRaises(ValueError):client.set_thumbnail("ABCDEFGHIJK",Path("thumb.jpg"))
            client.api.thumbnails.assert_not_called()
            listing.return_value=self.row("succeeded")
            client.api.thumbnails.return_value.set.return_value.execute.side_effect=error(403)
            self.assertEqual(client.set_thumbnail("ABCDEFGHIJK",Path("thumb.jpg")),"rejected")
            self.assertEqual(client.api.thumbnails.return_value.set.call_count,1)

if __name__=="__main__":unittest.main()
