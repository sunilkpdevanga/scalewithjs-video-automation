"""Exercise trend ranking, failover, provenance, and production graph offline."""
import json
import os
import random
import time
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from catalog_index import trend_shortlist,shortlist,by_id,signal_valid
from catalog_engine import generate,verify_catalog_episode
from episode_generator import NoFreshStory,IST
from fallback_slot import retry_slot
from notify_stage import receipt,source_details
from test_catalog import sample

from technology_trends import METHOD, POLICY, coverage_score, signals_from_articles, collect, source_note


def signal(title, position=0, sampled=None, summary=""):
    import hashlib
    now=time.time() if sampled is None else sampled
    slug=hashlib.sha256(title.encode()).hexdigest()[:12]
    reports=[
        dict(publisher="TechCrunch",source="https://techcrunch.com/news/"+slug,title=title,
             timestamp=now-3600,summary=summary,position=position),
        dict(publisher="The Verge",source="https://www.theverge.com/news/"+slug,title=title+" now",
             timestamp=now-3500,summary=summary,position=position),
    ]
    return dict(kind=METHOD,title=reports[0]["title"],source=reports[0]["source"],
                sampled=now,score=coverage_score(reports,now),reports=reports)


def junk_video():
    return dict(title="🚨 STAY ALERT, STAY SAFE! ❤️ #techtips #stayalert #staysafe #location #android",
                source="https://www.youtube.com/watch?v=zlASnAG15zs",views_per_hour=197926.4,
                sampled=time.time(),published=datetime.now(timezone.utc).isoformat(),
                tags=["Android","notification channels"])


class TrendingTests(unittest.TestCase):
    def test_camera_report_beats_equal_coverage_without_changing_evidence(self):
        now=time.time()
        other=signal("React introduces error boundaries for components",sampled=now)
        camera=signal("Smartphone camera update improves OIS for low light",sampled=now)
        rows=trend_shortlist([], [other,camera],now=now)
        self.assertEqual(rows[0]["feature"],"image stabilization")
        self.assertEqual(rows[0]["rank"]["score"],camera["score"])
        self.assertEqual(rows[0]["rank"]["signal"],camera)
        self.assertFalse(trend_shortlist([], [dict(camera,reports=camera["reports"][:1])],now=now))

    def test_actual_viral_junk_and_product_only_signals_are_rejected(self):
        self.assertFalse(signal_valid(junk_video()))
        self.assertEqual(trend_shortlist([], [junk_video()]),[])
        self.assertEqual(trend_shortlist([], [signal("Android phone launch announced")]),[])
        self.assertEqual(trend_shortlist([], [signal("Stay alert stay safe Android tips")]),[])
        self.assertEqual(trend_shortlist([], [signal("Android phone launch rumored")]),[])

    def test_global_match_coverage_not_view_count_or_staleness(self):
        now=time.time()
        signals=[junk_video(),signal("WhatsApp message delivery expands across synced devices",12,now),
                 signal("Google Maps location accuracy update improves navigation",0,now),
                 signal("Android app permissions update improves privacy",0,now-7200)]
        rows=trend_shortlist([],signals,rng=random.Random(1),now=now+1)
        self.assertTrue(rows)
        self.assertEqual(rows[0]["product"],"Google Maps")
        self.assertEqual(rows[0]["feature"],"location accuracy")
        self.assertEqual(rows[0]["context"],"a software version transition")
        self.assertTrue(all(r["rank"]["method"]==METHOD for r in rows))
        self.assertTrue(all(by_id(r["id"])["key"]==r["key"] for r in rows))
        self.assertNotIn("Android phones",[r["product"] for r in rows])
        rejected=rows[0]
        next_rows=trend_shortlist([],signals,excluded=[rejected["id"]],now=now+1)
        self.assertFalse(any(r["product"]==rejected["product"] and r["feature"]==rejected["feature"] for r in next_rows))

    def test_substantive_product_releases_require_reported_feature(self):
        samples={
            "Samsung Galaxy Android app permissions update improves privacy":("Android phones","app permissions"),
            "OpenAI ChatGPT adds tool calling to its new model":("AI chatbots","tool calling"),
            "Kubernetes container scheduling advances with a new release":("container clusters","container scheduling"),
            "NVIDIA GPUs improve thermal management in desktops":("desktop computers","thermal management"),
        }
        for headline,(product,feature) in samples.items():
            with self.subTest(headline=headline):
                rows=trend_shortlist([], [signal(headline)],limit=1,rng=random.Random(1))
                self.assertEqual(rows[0]["product"],product)
                self.assertEqual(rows[0]["feature"],feature)
                self.assertEqual(rows[0]["rank"]["policy"],POLICY)
                self.assertEqual(rows[0]["rank"]["signal"]["title"],headline)

    def test_real_novel_product_can_match_reported_domain_or_summary(self):
        rows=trend_shortlist([], [signal("Horizon X new Android phone expands privacy features",
                                       summary="The platform changes app permissions.")],limit=1,rng=random.Random(1))
        self.assertEqual(rows[0]["product"],"Android phones")
        self.assertEqual(rows[0]["feature"],"app permissions")
        rows=trend_shortlist([], [signal("Orbit X AI coding assistant adds tool calling")],limit=1,rng=random.Random(1))
        self.assertEqual(rows[0]["product"],"coding assistants")
        self.assertEqual(rows[0]["feature"],"tool calling")
        for headline in ("Rocket launch","Unrelated tech","Latest movie news","A cooking recipe",
                         "Latest cybersecurity news","Google Maps exciting announcement"):
            self.assertEqual(trend_shortlist([], [signal(headline)]),[],headline)

    def test_highest_relevance_does_not_switch_to_generic_product(self):
        rows=trend_shortlist([], [signal("Android app permissions update improves privacy"),
                                  signal("ChatGPT adds tool calling to its new model",8)],limit=12,rng=random.Random(3))
        self.assertEqual({(r["product"],r["feature"]) for r in rows},
                         {("Android phones","app permissions"),("AI chatbots","tool calling")})
        self.assertEqual(rows[0]["rank"]["score"],rows[0]["rank"]["signal"]["score"])

    def test_missing_and_invalid_independent_evidence(self):
        valid=signal("WhatsApp message delivery expands across synced devices")
        import copy
        for bad in ({},dict(valid,source="https://example.org"),dict(valid,score=float("inf")),
                    dict(valid,reports=valid["reports"][:1]),dict(valid,sampled=time.time()-7200)):
            self.assertEqual(trend_shortlist([],[bad]),[])
        for change in (dict(publisher="TechCrunch",source="https://techcrunch.com/news/other"),
                       dict(source="https://www.theverge.com.example.org/news/other"),
                       dict(title="Android app permissions update improves privacy"),
                       dict(timestamp=time.time()-100*3600)):
            bad=copy.deepcopy(valid)
            bad["reports"][1].update(change)
            self.assertFalse(signal_valid(bad))

    def test_collection_uses_independent_editorial_sources(self):
        now=time.time()
        a=signal("Google Maps location accuracy update improves navigation",sampled=now)
        b=signal("WhatsApp message delivery expands across synced devices",sampled=now)
        articles=a["reports"]+b["reports"][:1]
        rows=signals_from_articles(articles,[],now)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["title"],a["reports"][1]["title"])
        self.assertTrue(signal_valid(rows[0],now))
        self.assertEqual(signals_from_articles(articles,[{"news_sources":[a["source"]]}],now),[])
        result=collect([],now,reader=lambda feed,_: [r for r in articles if r["publisher"]==feed[0]])
        self.assertEqual(len(result),1)
        self.assertEqual(collect([],now,reader=lambda *_: []),[])
        same_group=[
            dict(a["reports"][0],publisher="Tom's Hardware",source="https://www.tomshardware.com/news/one"),
            dict(a["reports"][1],publisher="TechRadar",source="https://www.techradar.com/news/two"),
        ]
        self.assertEqual(signals_from_articles(same_group,[],now),[])

    def test_successful_trend_does_not_call_random_selector(self):
        with (TemporaryDirectory() as tmp,patch("episode_generator.history",return_value=[]),
              patch("catalog_engine.shortlist") as fallback,patch("catalog_engine.reference_context",return_value={}),
              patch("catalog_engine.draft",return_value={"title":"approved","description":"Approved feature explanation"}),
              patch("episode_generator.validate",return_value="digest"),patch("catalog_engine.verify_catalog_episode")):
            cwd=Path.cwd()
            try:
                os.chdir(tmp)
                Path("technology-trends.json").write_text(json.dumps([signal("Android app permissions update improves privacy")]))
                generate("slot",infer=lambda *_:None)
                episode=json.loads(Path("candidate.json").read_text())
                evidence=json.loads(Path("trend-evidence.json").read_text())
            finally:os.chdir(cwd)
            fallback.assert_not_called()
            self.assertEqual(episode["topic_source"],"trending")
            self.assertEqual(evidence["selected"]["product"],"Android phones")
            self.assertEqual(evidence["selected"]["feature"],"app permissions")
            self.assertEqual(evidence["ranking"]["method"],METHOD)
            self.assertIn("https://techcrunch.com/",episode["description"])
            self.assertIn("https://www.theverge.com/",episode["description"])

    def test_real_qa_trend_and_audited_seo_metadata_integrate(self):
        from catalog_engine import DEMONSTRATIONS, QA_POLICY
        from episode_generator import KEYS
        from thumbnail_optimizer import metadata
        headline="Android app permissions update improves privacy"
        news=signal(headline)
        prompts=[]
        def infer(prompt,seed,schema):
            prompts.append(prompt)
            return dict(zip(KEYS,DEMONSTRATIONS["cat-0400126"]),title="Android app permissions")
        with TemporaryDirectory() as tmp,patch("episode_generator.history",return_value=[]),\
             patch.dict(os.environ,{"CATALOG_AUTHORED_ONLY":"false"}):
            cwd=Path.cwd()
            try:
                os.chdir(tmp)
                Path("technology-trends.json").write_text(json.dumps([news]))
                generate("2026-12-28-10",infer=infer,fetch=lambda _:[])
                episode=json.loads(Path("candidate.json").read_text())
                evidence=json.loads(Path("trend-evidence.json").read_text())
            finally:os.chdir(cwd)
        self.assertEqual(episode["topic_source"],"trending")
        self.assertEqual(episode["narration_policy"],QA_POLICY)
        self.assertEqual(evidence["ranking"]["method"],METHOD)
        self.assertIn(headline,prompts[0])
        self.assertIn("QUESTION AND ANSWER",prompts[0])
        self.assertEqual(verify_catalog_episode(episode,evidence)["feature"],"app permissions")
        speech=" ".join(scene[2] for scene in episode["scenes"])
        self.assertTrue(speech.startswith("Why "))
        self.assertEqual(speech.count("?"),1)
        package=metadata(episode,"a"*64)
        self.assertIn(headline,package["description"])
        for report in news["reports"]:
            self.assertIn(report["source"],package["description"])
        self.assertEqual(package["description"].splitlines()[-1].split()[-1],"#scalewithjs")
        self.assertEqual(len(package["description"].splitlines()[-1].split()),5)

    def test_failed_trend_script_falls_back_to_uniform_catalog(self):
        row=sample()
        trend=trend_shortlist([], [signal("WhatsApp message delivery expands across synced devices")])[0]
        random_row=dict(row,rank=dict(method="uniform_random",score=0))
        with TemporaryDirectory() as tmp,patch("episode_generator.history",return_value=[]),\
             patch("catalog_engine.trend_shortlist",return_value=[trend]),\
             patch("catalog_engine.shortlist",return_value=[random_row]) as fallback,\
             patch("catalog_engine.reference_context",return_value={}),\
             patch("catalog_engine.draft",side_effect=[ValueError("script rejected"),{"title":"approved"}]),\
             patch("episode_generator.validate",return_value="digest"),\
             patch("catalog_engine.verify_catalog_episode"):
            cwd=Path.cwd()
            try:
                os.chdir(tmp)
                generate("slot",infer=lambda *_:None)
                episode=json.loads(Path("candidate.json").read_text())
                evidence=json.loads(Path("trend-evidence.json").read_text())
            finally:os.chdir(cwd)
            self.assertEqual(episode["topic_source"],"catalog_random")
            self.assertEqual(evidence["topic_source"],"catalog_random")
            self.assertIn(trend["id"],fallback.call_args.kwargs["excluded"])

    def test_legacy_youtube_cache_ignored_and_random_topic_selected(self):
        row=sample()
        random_row=dict(row,rank=dict(method="uniform_random",score=0))
        with TemporaryDirectory() as tmp,patch("episode_generator.history",return_value=[]),\
             patch("catalog_engine.shortlist",return_value=[random_row]),\
             patch("catalog_engine.reference_context",return_value={}),\
             patch("catalog_engine.draft",return_value={"title":"approved"}),\
             patch("episode_generator.validate",return_value="digest"),\
             patch("catalog_engine.verify_catalog_episode"):
            cwd=Path.cwd()
            try:
                os.chdir(tmp)
                Path("youtube-interest.json").write_text(json.dumps([junk_video()]))
                Path("technology-trends.json").write_text(json.dumps([junk_video()]))
                generate("slot",infer=lambda *_:None)
                self.assertEqual(json.loads(Path("candidate.json").read_text())["topic_source"],"catalog_random")
            finally:os.chdir(cwd)

    def test_random_mode_never_tries_trend(self):
        with patch("episode_generator.history",return_value=[]),patch("catalog_engine.trend_shortlist") as trends,\
             patch("catalog_engine.shortlist",return_value=[]) as fallback,patch("catalog_engine.reserve_candidates",return_value=[]):
            with self.assertRaises(NoFreshStory):
                generate("slot",["cat-0000001"],mode="random")
            trends.assert_not_called()
            self.assertEqual(fallback.call_args.kwargs["excluded"],["cat-0000001"])

    def test_provenance_binding(self):
        from catalog_engine import reference_context
        row=trend_shortlist([], [signal("WhatsApp message delivery expands across synced devices")])[0]
        rank=row.pop("rank")
        proof=reference_context(row,lambda _: ["Message delivery describes how the message is delivered."])
        url=proof["url"]
        desc=f"Catalog topic: {row['id']}\n"+(url or "No external reference verified")
        episode=dict(id=row["id"],catalog_id=row["id"],catalog_key=row["key"],catalog_family=row["family"],
                     catalog_version=row["version"],category=row["category"],source_url=url,news_sources=[url] if url else [],
                     description=desc+"\n\n"+source_note(rank["signal"]),topic_source="trending",
                     trend_source_urls=[r["source"] for r in rank["signal"]["reports"]])
        evidence=dict(selected=row,technical=proof,ranking=rank,topic_source="trending")
        self.assertEqual(verify_catalog_episode(episode,evidence),row)
        with self.assertRaises(ValueError):verify_catalog_episode(dict(episode,topic_source="catalog_random"),evidence)
        with self.assertRaises(ValueError):verify_catalog_episode(episode,dict(evidence,ranking=dict(rank,signal=signal("Unrelated tech"))))
        with self.assertRaises(ValueError):verify_catalog_episode(episode,dict(evidence,ranking=dict(rank,relevance=999)))
        with self.assertRaises(ValueError):verify_catalog_episode(dict(episode,description=desc),evidence)
        with self.assertRaises(ValueError):verify_catalog_episode(episode,dict(evidence,ranking=dict(rank,method="recent_youtube_demand")))

    def test_email_source_comes_from_actual_review_and_public_record(self):
        for source,label in [("trending","Trending technology"),("catalog_random","Predefined topic list (random fallback)")]:
            with TemporaryDirectory() as tmp:
                cwd=Path.cwd()
                try:
                    os.chdir(tmp)
                    Path("output").mkdir()
                    episode=dict(topic_source=source,title="Actual audited title")
                    Path("output/review.json").write_text(json.dumps(dict(topic=episode)))
                    Path("verified-record.json").write_text(json.dumps(dict(episode=episode)))
                    for stage,value in [("render","456"),("public","ABCDEFGHIJK")]:
                        msg=receipt(stage,"123",value,*source_details(stage))
                        self.assertIn(label,msg.get_content())
                        self.assertIn(episode["title"],msg.get_content())
                finally:os.chdir(cwd)

    def test_same_slot_even_after_midnight(self):
        start=datetime(2026,12,26,10,tzinfo=IST)
        self.assertEqual(retry_slot("2026-12-26-10",start+timedelta(hours=2)),"2026-12-26-10")
        self.assertEqual(retry_slot("2026-12-26-10",start+timedelta(hours=19)),"2026-12-26-10")
        self.assertEqual(retry_slot("2026-12-26-10",start-timedelta(seconds=1)),"")
        with self.assertRaises(ValueError):retry_slot("not-a-slot",start)

    def test_failed_call_identity(self):
        from fallback_slot import retry_identity
        env=dict(ORIGINAL_SLOT="",EXCLUDED_ID="",GITHUB_RUN_ID="13",GITHUB_SHA="abc")
        with TemporaryDirectory() as d:
            path=Path(d)/"retry.json"
            data=dict(slot="2026-12-26-10",id="cat-0000001",run="13",sha="abc")
            path.write_text(json.dumps(data))
            self.assertEqual(retry_identity(env,path),(data["slot"],data["id"]))
            for change in [dict(GITHUB_SHA="other"),dict(GITHUB_RUN_ID="14"),dict(EXCLUDED_ID="cat-0000002")]:
                with self.assertRaises(ValueError):retry_identity(dict(env,**change),path)
            path.unlink()
            with self.assertRaises(FileNotFoundError):retry_identity(env,path)

    def test_fallback_workflow_single_publication_and_artifact_isolation(self):
        parent=Path(".github/workflows/autonomous.yml").read_text()
        attempt=Path(".github/workflows/cinematic-attempt.yml").read_text()
        for step in ("plan","render"):
            body=attempt.split("id: "+step+"\n",1)[1].split("\n      - ",1)[0]
            self.assertNotIn("continue-on-error:",body)
        self.assertIn("exit 78",attempt)
        self.assertEqual(parent.count("uses: ./.github/workflows/cinematic-attempt.yml"),2)
        self.assertIn("needs.primary.outputs.topic_source == 'trending'",parent)
        self.assertIn("needs.primary.outputs.artifact == ''",parent)
        guard=parent.split("  fallback:",1)[1].split("    permissions:",1)[0]
        self.assertIn("needs.primary.outputs.topic_source == 'catalog_random')",guard)
        self.assertIn("mode: random",parent)
        self.assertIn("excluded_id: ${{ needs.primary.outputs.catalog_id }}",parent)
        self.assertEqual(parent.count("scheduled_release.py publish"),1)
        self.assertIn("topic_source=record['episode']['topic_source']",parent)
        self.assertIn("prepared-${{ inputs.mode }}-${{ github.run_id }}",attempt)
        self.assertIn("world-shard-${{ inputs.mode }}-${{ github.run_id }}",attempt)
        self.assertIn("fromJSON(needs.prepare.outputs.worker_matrix",attempt)
        import re
        budgets=re.search(r"timeout --kill-after=30s (\d+)m python -u progress_runner.py visual_recovery.py --seconds (\d+)",attempt)
        self.assertIsNotNone(budgets)
        outer,inner=map(int,budgets.groups())
        # Run 52232304309 spent 64s on the first frame and ~14s on
        # subsequent frames. Keep encode and re-audit time separate.
        self.assertGreaterEqual(inner,64+59*14+180)
        self.assertGreaterEqual(outer*60,inner+60)
        # Run 52444232832 needed two sequential repairs (68 and 73 frames).
        self.assertGreaterEqual(inner,2*64+(68+73-2)*14+180)
        self.assertLessEqual(outer,60)
        generate=attempt.split("\n  generate:\n",1)[1].split("\n    steps:",1)[0]
        job_limit=re.search(r"(?m)^    timeout-minutes: (\d+)$",generate)
        self.assertIsNotNone(job_limit)
        # Allow dependency setup, assembly, verification and artifact transfer.
        self.assertGreaterEqual(int(job_limit.group(1)),outer+25)
        self.assertIn("steps.render.outcome == 'success'",attempt)

if __name__=="__main__":unittest.main()

class MechanismCoverage(unittest.TestCase):
    def test_report_names_real_mechanism_in_different_words(self):
        for headline,product,feature in (
            ("React introduces improved error boundaries for frontend developers","React applications","error handling"),
            ("OpenAI improves function calling for ChatGPT developers","AI chatbots","tool calling"),
            ("CloudFront updates CDN caching for faster web delivery","content delivery networks","edge caches"),
            ("Web app update changes Cache-Control headers","web applications","HTTP caching")):
            with self.subTest(headline=headline):
                r=trend_shortlist([], [signal(headline)],limit=1,rng=random.Random(3))
                self.assertEqual([(x["product"],x["feature"]) for x in r],[(product,feature)])

    def test_do_not_stitch_two_reports_or_fields_into_a_feature(self):
        from catalog_index import trend_match
        row=dict(product="React applications",feature="error handling",domain="application engineering")
        self.assertFalse(trend_match(row,dict(reports=[
            dict(title="React improves developer experience"),dict(title="New error boundaries")])))
        self.assertFalse(trend_match(row,dict(reports=[
            dict(title="React error",summary="Boundaries of a new feature remain unclear")])))
