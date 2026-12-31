import json
import random
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from catalog_index import lookup,by_id,validate_index,shortlist,CATEGORIES,BLOCK_SIZE,blocks
from catalog_engine import evidence_for,reference_context,verify_catalog_episode,history_duplicate,generate,draft

def sample():
    for i,b in enumerate(blocks()):
        if b[1]=="payment experiences":
            # UPI apps / payment retries / timed-out request / duplicate prevention
            return lookup(i*BLOCK_SIZE+((3*20+9)*25+13))
    raise AssertionError("Missing catalog payments domain")

class CatalogTests(unittest.TestCase):
    def test_stream_quality_rewrites_blurry_audio_before_synthesis(self):
        from catalog_engine import validated_narration,check_copy
        row=by_id("cat-0949025")
        drafts=iter(["Why do some podcast apps show blurry audio at low stream quality?",
                     "Podcast apps use a decision making process to set stream quality.",
                     "Podcast apps adjust stream quality by requesting a lower bitrate segment."])
        def infer(prompt,seed,schema):
            return dict(title="Streaming",beat=next(drafts))
        result=validated_narration(row,"",{},infer,["beat"])
        self.assertIn("lower bitrate",result["beat"])
        check_copy(row,["The video turns blurry while the audio stays clear."])

    def test_authored_reserve_preserves_checks(self):
        from catalog_engine import reserve_candidates,authored_model,DEMONSTRATIONS
        from episode_generator import validate
        rows=list(reserve_candidates([],[]))
        self.assertEqual(len(rows),len(DEMONSTRATIONS))
        for row in rows:
            proof=reference_context(row,lambda _:[])
            with patch("episode_generator.history",return_value=[]):
                video=draft(row,proof,"test",authored_model(row))
            validate(video,[])
            self.assertEqual(video["narration_policy"],"concept-qa-v1")
            self.assertEqual(video["story_arm"],"concept-qa")
            self.assertEqual([s[0] for s in video["scenes"]],
                ["The answer","The problem","How it works"])
            self.assertEqual([s[2].count("?") for s in video["scenes"]],[1,0,0])
            self.assertTrue(video["scenes"][0][2].split("?")[1].strip())
            self.assertNotIn(row["id"],[x["id"] for x in reserve_candidates([video],[])])
            self.assertNotIn(row["id"],[x["id"] for x in reserve_candidates([],[row["id"]])])

    def test_concept_qa_rejects_story_and_unanswered_questions(self):
        from catalog_engine import validate_concept_qa,DEMONSTRATIONS,validated_narration
        from episode_generator import KEYS
        row=by_id("cat-0050001")
        good=dict(zip(KEYS,DEMONSTRATIONS[row["id"]]),title=row["topic"])
        self.assertTrue(validate_concept_qa(row,good))
        for change in (dict(hook="Imagine watching a video on YouTube."),
                       dict(hook="What is adaptive bitrate streaming on YouTube?"),
                       dict(hook="How does adaptive bitrate streaming on YouTube work?"),
                       dict(hook="Why does YouTube turn blurry?",result="A server sends data.",payoff="A screen changes color."),
                       dict(cause="Why does a slow connection cause buffering?"),
                       dict(hook=good["hook"]+" Why?"),
                       dict(payoff="How does this help."),
                       dict(purpose="What does the video player do?"),
                       dict(solution="Should the player choose lower quality?"),
                       dict(consequence="Imagine a phone playing a video.")):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,"Concept Q&A"):
                validate_concept_qa(row,dict(good,**change))
        from unittest.mock import Mock
        mock=Mock(side_effect=[dict(good,hook="Imagine adaptive bitrate on YouTube."),good])
        result=validated_narration(row,"Use direct Q&A",{},mock,KEYS,
                                   check=lambda value:validate_concept_qa(row,value))
        self.assertEqual(result["hook"],good["hook"])
        self.assertEqual(mock.call_count,2)

    def test_incorrect_network_claim_and_seed_rotation(self):
        from catalog_engine import validated_narration
        seeds=[]
        def infer(prompt,seed,schema):
            seeds.append(seed)
            return dict(title="Networks",beat="Online stores use network isolation to prevent packet loss.")
        with self.assertRaisesRegex(ValueError,"reachability"):
            validated_narration(by_id("cat-0744276"),"prompt",{},infer,["beat"])
        self.assertEqual(seeds,[43,44,45])

    def test_feature_coverage_speech_and_aliases(self):
        from catalog_engine import feature_covered
        self.assertTrue(feature_covered("IPv6", "IPv six"))
        self.assertTrue(feature_covered("payment retries", "Try again after a timeout"))
        self.assertTrue(feature_covered("authentication", "Identity verification"))
        self.assertFalse(feature_covered("encryption", "A phone displays a picture"))

    def test_feature_repair_and_bounded_rejection(self):
        from catalog_engine import validated_narration
        from unittest.mock import Mock
        row=dict(id="fixture",product="Example",feature="encryption")
        bad=dict(title="Encryption",beat="Example displays a picture.")
        good=dict(title="Encryption",beat="Example uses encrypted messages.")
        infer=Mock(side_effect=[bad,good])
        result=validated_narration(row,"Original factual constraints",{},infer,["beat"])
        self.assertEqual(result["beat"],good["beat"])
        self.assertEqual(infer.call_count,2)
        self.assertIn("Previous draft rejected",infer.call_args.args[0])
        self.assertIn("Original factual constraints",infer.call_args.args[0])
        infer=Mock(return_value=bad)
        with self.assertRaisesRegex(ValueError,"Narration does not cover catalog feature"):
            validated_narration(row,"prompt",{},infer,["beat"])
        self.assertEqual(infer.call_count,3)

    def test_catalog_visual_fallback_and_repeated_objects(self):
        from episode_generator import KEYS,label_spoken_props,compile_episode,check_local_scenes
        from architecture import graph
        lines=[
            "Unexpected delays can make an ordinary interaction feel frustrating.",
            "A temporary interruption does not necessarily mean permanent failure.",
            "Repeated attempts without coordination may increase the existing pressure.",
            "Exponential backoff introduces progressively longer waits between successive attempts.",
            "This approach reduces unnecessary contention during a temporary interruption.",
            "Each subsequent attempt can wait for a longer interval.",
            "Random variation helps prevent simultaneous attempts from recurring together.",
            "Only safe operations should be attempted again after failure.",
            "A bounded policy eventually stops attempting the same operation.",
            "This distinction helps explain why patience can improve reliability."]
        raw=dict(zip(KEYS,lines),title="Understanding retry timing")
        labeled=label_spoken_props(raw,catalog_visuals=True)
        episode=compile_episode(labeled,"story","fixture","Retry timing",catalog_visuals=True)
        self.assertTrue(any(r["shot"]=="architecture" for r in episode["rules"]))
        for rule in episode["rules"]:
            if rule["shot"]=="architecture":
                graph(rule["topology"],rule.get("props"))
        check_local_scenes(episode)
        repeated=dict(raw,**{k:"The phone "+raw[k][0].lower()+raw[k][1:] for k in KEYS})
        labeled=label_spoken_props(repeated,catalog_visuals=True)
        self.assertTrue(all(labeled[k] for k in ("visual_problem","visual_mechanism","visual_response")))
        with self.assertRaises(ValueError):
            label_spoken_props(repeated)

    def test_exact_quotas_and_source_coverage(self):
        report=validate_index()
        self.assertEqual(report["total"],1000000)
        self.assertEqual(report["counts"],CATEGORIES)
        self.assertEqual(report["product_feature_pairs"],2000)
        self.assertEqual(report["canonical_context_families"],40000)
        self.assertEqual(report["source_seed"]["rows"],1000000)
        self.assertEqual(report["source_seed"]["distinct_product_feature_scenario"],20000)
        self.assertTrue(set(report["source_seed"]["products"])<=set(p for b in blocks() for p in b[2]))
        self.assertEqual(by_id("cat-0000001"),lookup(0))
        self.assertEqual(by_id("cat-1000000"),lookup(999999))
        for bad in ("cat-0000000","cat-1000001","not-approved"):
            with self.assertRaises(ValueError):by_id(bad)

    def test_bounded_random_ranking_and_catalog_membership(self):
        a=shortlist([],[],rng=random.Random(1));b=shortlist([],[],rng=random.Random(2))
        self.assertEqual(len(a),24)
        self.assertNotEqual([r["id"] for r in a],[r["id"] for r in b])
        self.assertTrue(all(by_id(r["id"])["key"]==r["key"] for r in a))
        used=a[0]
        previous=[dict(catalog_id=used["id"],catalog_family=used["family"],catalog_key=used["key"],title=used["topic"])]
        b=shortlist(previous,[],rng=random.Random(1))
        self.assertNotIn(used["id"],[r["id"] for r in b])
        self.assertNotIn(used["family"],[r["family"] for r in b])
        self.assertNotIn(used["id"],[r["id"] for r in shortlist([],[],rng=random.Random(1),excluded=[used["id"]])])

    def test_uniform_selection_ignores_popularity_and_preserves_sample_order(self):
        seed=123
        expected=random.Random(seed).sample(range(1000000),320)[0]
        baseline=shortlist([],[],pool=320,rng=random.Random(seed))
        signals=[dict(title="cloud storage object storage",views_per_hour=1000000000)]
        biased=shortlist([],signals,pool=320,rng=random.Random(seed))
        self.assertEqual(baseline,biased)
        self.assertEqual(baseline[0]["id"],lookup(expected)["id"])
        self.assertEqual(baseline[0]["rank"]["method"],"uniform_random")
        self.assertEqual(baseline[0]["rank"]["catalog_size"],1000000)

    def test_optional_research_never_invents_a_reference(self):
        row=sample()
        with self.assertRaisesRegex(ValueError,"No directly relevant"):
            evidence_for(row,lambda _:["This is unrelated documentation about animals."])
        self.assertIsNone(reference_context(row,lambda _:["This is irrelevant."])["url"])
        quote="Payment retries must use an idempotency key to avoid duplicate requests."
        evidence=reference_context(row,lambda _:[quote])
        self.assertIn(quote,evidence["excerpt"])

    def test_catalog_membership_and_duplicate_family(self):
        row=sample()
        quote="Payment retries must use an idempotency key to avoid duplicate requests."
        proof=reference_context(row,lambda _:[quote])
        topic=dict(id=row["id"],catalog_id=row["id"],catalog_key=row["key"],catalog_family=row["family"],
                   catalog_version=row["version"],category=row["category"],source_url=proof["url"],news_sources=[proof["url"]],
                   description=f"Catalog topic: {row['id']}\n{proof['url']}",title="Why payment retries need a key")
        evidence=dict(selected=row,technical=proof)
        self.assertEqual(verify_catalog_episode(topic,evidence),row)
        with self.assertRaises(ValueError):verify_catalog_episode(dict(topic,catalog_id="cat-9999999"),evidence)
        with self.assertRaises(ValueError):verify_catalog_episode(topic,dict(evidence,technical=dict(proof,excerpt="Unverified evidence")))
        with self.assertRaises(ValueError):history_duplicate(topic,[dict(catalog_family=row["family"])])
        with self.assertRaises(ValueError):history_duplicate(topic,[dict(title=topic["title"])])

    def test_mocked_source_and_model_generate_actual_catalog_episode(self):
        from episode_generator import KEYS,validate
        row=sample()
        quote="Payment retries must use an idempotency key to avoid duplicate requests."
        lines=[
          "Why can UPI apps show a timeout after a payment succeeds?",
          "Payment retries send another request after a timeout.",
          "A payment screen can freeze after the bank receives the request.",
          "A timed out request can hide a completed payment.",
          "An idempotency key gives each payment a stable identity.",
          "The phone sends an idempotency key with the first request.",
          "The database can store the key together with the first transaction result.",
          "A repeated request includes the same key rather than a new payment identity.",
          "The processor checks whether a result already exists for that key.",
          "After a timeout the screen can display the stored payment result."]
        raw=dict(zip(KEYS,lines),title="Why payment retries need an idempotency key")
        replies=iter([raw])
        ranked=dict(row,rank=dict(score=0,method="uniform_random"))
        import os
        original=Path.cwd()
        with TemporaryDirectory() as tmp,patch("episode_generator.history",return_value=[]),patch("catalog_engine.shortlist",return_value=[ranked]):
            try:
                os.chdir(tmp)
                generate("2026-12-26-02",infer=lambda *_:next(replies),fetch=lambda _:[quote])
                episode=json.loads(Path("candidate.json").read_text())
                evidence=json.loads(Path("trend-evidence.json").read_text())
            finally:
                os.chdir(original)
        self.assertEqual(verify_catalog_episode(episode,evidence),row)
        self.assertEqual(validate(episode,[]),evidence["script_sha256"])
        self.assertGreaterEqual(len(episode["rules"]),8)
        from daily_publish import verify_source,CHANNEL
        from hashlib import sha256
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);video=b"fixture render";digest=sha256(video).hexdigest()
            (folder/"short.mp4").write_bytes(video)
            (folder/"review.json").write_text(json.dumps(dict(topic=episode,proof=False,sha256=digest)))
            (folder/"trend-evidence.json").write_text(json.dumps(evidence))
            record=dict(episode=episode,slot=episode["slot"],source="a"*40,sha256=digest,title=episode["title"],description=episode["description"])
            run=dict(head_sha="a"*40,head_branch="main",event="schedule")
            verify_source(run,record,folder)
            evidence["selected"]["id"]="cat-0000001"
            (folder/"trend-evidence.json").write_text(json.dumps(evidence))
            with self.assertRaises(ValueError):verify_source(run,record,folder)

    def test_exclusive_generation_no_uncataloged_fallback(self):
        from episode_generator import NoFreshStory
        with patch("episode_generator.history",return_value=[]),patch("catalog_engine.shortlist",return_value=[]),patch("catalog_engine.reserve_candidates",return_value=[]):
            with self.assertRaises(NoFreshStory):generate("2026-12-26-02",infer=lambda *_:None)
        import episode_generator
        with patch("catalog_engine.generate") as run:
            episode_generator.generate("slot",["cat-0000001"])
            run.assert_called_once_with("slot",["cat-0000001"])

    def test_production_and_visual_fallback_use_catalog(self):
        s=Path("director.py").read_text()
        self.assertIn('excluded.append(topic["catalog_id"])',s)
        self.assertIn('generate(topic["slot"],excluded,mode="random")',s)
        self.assertNotIn("everyday_episode",s)
        w=Path(".github/workflows/autonomous.yml").read_text()
        self.assertEqual(w.count("- cron:"),3)
        self.assertIn("vars.ZERO_SPEND_BUDGET_CONFIRMED == 'true'",w)
        self.assertNotIn("discover_verified",w)
        self.assertNotIn("from everyday import",w)
        from visual_theme import PALETTES,choose_cinematic,select_episode_theme,ass_accent
        from unittest.mock import patch
        with patch('secrets.choice',side_effect=lambda choices: choices[0]):
            first=select_episode_theme()
            second=select_episode_theme([{'theme':first}])
            self.assertNotEqual(first,second)
            self.assertEqual(select_episode_theme(existing=first),first)
            self.assertEqual(len(ass_accent(first)),6)
        self.assertEqual(len(PALETTES),10000)
        self.assertEqual(len(set(PALETTES.values())),10000)
        self.assertGreater(len({choose_cinematic({"id":i}) for i in range(2000)}),1700)

    def test_theme_render_backgrounds(self):
        from architecture import backdrop,render_frame
        from device_view import phone
        a,b="midnight teal","warm copper"
        self.assertNotEqual(backdrop(a).tobytes(),backdrop(b).tobytes())
        self.assertNotEqual(render_frame("retry",.5,theme=a).tobytes(),render_frame("retry",.5,theme=b).tobytes())
        self.assertNotEqual(phone("retry",.5,False,theme=a).tobytes(),phone("retry",.5,False,theme=b).tobytes())

    def test_upload_history_has_catalog_markers(self):
        from youtube_interest import uploads,CHANNEL
        channel=dict(id=CHANNEL,contentDetails=dict(relatedPlaylists=dict(uploads="mine")))
        row=sample()
        upload=dict(id="a",status=dict(uploadStatus="processed"),snippet=dict(title=row["topic"],channelId=CHANNEL,
              tags=["catalog-key-"+row["key"],"catalog-cat-"+row["id"][4:],"catalog-family-"+row["family"]],description=""))
        with patch("youtube_interest.request",side_effect=[dict(items=[channel]),dict(items=[dict(contentDetails=dict(videoId="a"))]),dict(items=[upload])]):
            saved=uploads("token")[0]
        self.assertEqual(saved["catalog_id"],row["id"])
        self.assertEqual(saved["catalog_key"],row["key"])
        self.assertEqual(saved["catalog_family"],row["family"])




class ChannelAccessTests(unittest.TestCase):
    info = dict(client_id="client", client_secret="test-secret", refresh_token="refresh")

    def test_invalid_grant_redacted_and_not_retried(self):
        from urllib.error import HTTPError
        from io import BytesIO
        import youtube_interest as yt
        error = HTTPError("url",400,"bad",{},BytesIO(b'{"error":"invalid_grant","error_description":"test-secret"}'))
        with patch.object(yt,"request",side_effect=error) as req:
            with self.assertRaises(yt.AuthUnavailable) as caught:
                yt.refresh(self.info)
        self.assertEqual(str(caught.exception),"invalid_grant")
        req.assert_called_once()

    def test_transient_refresh_retries_only(self):
        from urllib.error import HTTPError
        import youtube_interest as yt
        waits=[]
        with patch.object(yt,"request",side_effect=[TimeoutError(), HTTPError("url",503,"busy",{},None),
                                                     {"access_token":"valid"}]):
            self.assertEqual(yt.refresh(self.info,waits.append),"valid")
        self.assertEqual(waits,[2,4])
        with patch.object(yt,"request",side_effect=TimeoutError()) as req:
            with self.assertRaises(yt.AuthUnavailable):
                yt.refresh(self.info,waits.append)
            self.assertEqual(req.call_count,3)

    def test_partial_history_for_prepare_only(self):
        import youtube_interest as yt
        from io import BytesIO
        feed=f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"><yt:channelId>{yt.CHANNEL}</yt:channelId><entry><yt:channelId>{yt.CHANNEL}</yt:channelId><title>Already covered</title></entry><entry><yt:channelId>other</yt:channelId><title>Other</title></entry></feed>'
        with patch.dict(yt.os.environ,{},clear=True),patch.object(yt,"urlopen",return_value=BytesIO(feed.encode())) as fetch:
            token,history=yt.channel_history(["--prepare"])
            self.assertIsNone(token)
            self.assertEqual([r["title"] for r in history],["Already covered"])
            with self.assertRaises(ValueError):history_duplicate(dict(title="Already covered"),history)
            for args in ([],["--uploads-only"],["--analytics-check"],["--prepare","--uploads-only"]):
                with self.assertRaises(SystemExit) as exc:yt.channel_history(args)
                self.assertEqual(exc.exception.code,75)
            fetch.assert_called_once()

    def test_verified_channel_errors_do_not_fall_back(self):
        import youtube_interest as yt
        with patch.dict(yt.os.environ,{"YOUTUBE_OAUTH_JSON":json.dumps(self.info)}), \
                patch.object(yt,"request",return_value={"access_token":"valid"}), \
                patch.object(yt,"uploads",side_effect=ValueError("Wrong upload channel")), \
                patch.object(yt,"recent_public_titles") as public:
            with self.assertRaisesRegex(ValueError,"Wrong upload channel"):yt.channel_history(["--prepare"])
            public.assert_not_called()

    def test_reconnect_checks_owner_before_secret_write(self):
        import reconnect_youtube as reconnect
        from types import SimpleNamespace
        with patch.object(reconnect,"refresh",return_value="valid"), \
                patch.object(reconnect,"uploads",side_effect=[ValueError("Wrong upload channel"),[]]), \
                patch.object(reconnect.subprocess,"run") as run:
            with self.assertRaises(ValueError):reconnect.install(SimpleNamespace(**self.info))
            run.assert_not_called()
            reconnect.install(SimpleNamespace(**self.info))
            self.assertNotIn("test-secret",str(run.call_args.args))
            self.assertEqual(json.loads(run.call_args.kwargs["input"]),self.info)

    def test_workflow_only_defers_when_auth_is_unavailable(self):
        import subprocess
        from textwrap import dedent
        source=Path(".github/workflows/autonomous.yml").read_text()
        shell=dedent(source.split("id: release\n",1)[1].split("run: |\n",1)[1].split("\n\n",1)[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"output"
            for code in (0,75,1):
                stub='python() { if [[ "$1" == "-I" ]]; then return '+str(code)+'; fi; echo PUBLISH; }\n'
                result=subprocess.run(["bash","-e","-c",stub+shell],env={"GITHUB_OUTPUT":str(path)},
                                      capture_output=True,text=True)
                self.assertEqual(result.returncode,1 if code==1 else 0)
                self.assertEqual("PUBLISH" in result.stdout,code==0)
            self.assertEqual(path.read_text().strip(),"auth_deferred=true")


if __name__=="__main__":unittest.main()
