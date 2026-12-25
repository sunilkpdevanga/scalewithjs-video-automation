from datetime import datetime, timezone
from email.utils import formatdate
import unittest
from unittest.mock import patch

from director import timeline
from episode_generator import KEYS, compile_episode, generate, label_spoken_props, validate
from news_discovery import parse_feed, verified_stories, verify_evidence


NOW = datetime(2026, 12, 24, tzinfo=timezone.utc).timestamp()


def article(publisher, host, slug, title, hours=1, position=0):
    return dict(publisher=publisher, source=f"https://{host}/news/{slug}", title=title,
                timestamp=NOW - hours * 3600, summary="", position=position)


class NewsTests(unittest.TestCase):
    def test_feed_discards_stale_and_untrusted_links(self):
        def item(link, hours):
            return f"<item><title>Heavy rain floods streets</title><link>{link}</link><pubDate>{formatdate(NOW-hours*3600, usegmt=True)}</pubDate></item>"
        raw = "<rss><channel>" + "".join([
            item("https://www.bbc.com/news/one?at_medium=rss", 1),
            item("https://www.bbc.com/news/old", 100),
            item("https://bbc.com.example.org/story", 1),
        ]) + "</channel></rss>"
        self.assertEqual([row["source"] for row in parse_feed(raw, "BBC", NOW)],
                         ["https://www.bbc.com/news/one"])

    def test_corroboration_and_category_rotation(self):
        stories = [
            article("BBC", "www.bbc.com", "rain", "Cloud database outage delays Mumbai app payments"),
            article("BBC", "www.bbc.co.uk", "asia-rain", "Cloud database outage delays Mumbai app payments"),
            article("TechCrunch", "techcrunch.com", "rain", "Cloud database outage delays Mumbai app payments"),
            article("BBC", "www.bbc.com", "rail", "Chrome browser security patch fixes password bug", hours=6),
            article("The Guardian", "www.theguardian.com", "rail", "Chrome browser security patch fixes password bug", hours=6),
            article("BBC", "www.bbc.com", "heat", "OpenAI launches ChatGPT offline voice controls", hours=2),
            article("TechCrunch", "techcrunch.com", "heat", "OpenAI launches ChatGPT offline voice controls", hours=3),
        ]
        self.assertEqual(verified_stories(stories[:2], [], NOW), [])
        selected = verified_stories(stories, [], NOW)
        self.assertEqual(len(selected), 3)
        self.assertNotEqual(selected[0]["category"], selected[1]["category"])
        first = selected[0]
        urls = [report["source"] for report in first["corroboration"]]
        self.assertEqual(len(urls), 2)
        episode = dict(source_url=first["source"], category=first["category"], news_sources=urls, scenes=[["beat","label",first["title"]]]*3)
        verify_evidence(first, episode, NOW)
        with self.assertRaises(ValueError):
            verify_evidence(first, dict(episode, news_sources=urls[:1]), NOW)
        with self.assertRaises(ValueError):
            verify_evidence(first, episode, NOW + 80 * 3600)
        self.assertNotIn(first, verified_stories(stories, [episode], NOW))

    def test_each_visual_is_spoken_and_survives_to_the_renderer(self):
        lines = [
            "Heavy rain covered the street before people could leave home",
            "People had to turn back when the pavement disappeared underwater",
            "Fast runoff reached a low spot where water collects naturally",
            "A wider drain can carry water away from the crossing",
            "Engineers also need somewhere for the extra flow to go",
            "A planted area can hold some runoff for a while",
            "That storage slows the flow before it reaches a bottleneck",
            "Drivers should turn their car around when the road floods",
            "The water can hide missing pavement and make steering unreliable",
            "A dry route is safer than guessing what lies underneath",
        ]
        draft = dict(zip(KEYS, lines), title="Why does a street flood so quickly?",
                     visual_problem="street", visual_mechanism="drain", visual_response="car")
        episode = compile_episode(draft, "story", "2026-12-24-08", "Climate and environment")
        validate(episode, [])
        cues = [(i*5, (i+1)*5, [(i*5, (i+1)*5, line)]) for i, line in enumerate(lines)]
        events = timeline(cues, 50, episode["rules"])
        self.assertEqual({event["active_prop"] for event in events}, {"Street", "Drain", "Car"})
        self.assertEqual({event["prop"] for event in events}, {"road", "water", "vehicle"})
        self.assertTrue(all(event["shot"] == "real_world" for event in events))
        with self.assertRaisesRegex(ValueError, "own story beat"):
            compile_episode(dict(draft, visual_problem="drain"), "story", "slot", "Climate and environment")
        with self.assertRaisesRegex(ValueError, "Name the software concept"):
            compile_episode(draft, "story", "slot", "Technology", diagram="retry")
        software = dict(draft, input="A new warning explains how retries can overwhelm the service")
        hybrid = compile_episode(software, "story", "slot", "Technology", diagram="retry")
        self.assertEqual(hybrid["rules"][0]["shot"], "real_world")
        self.assertEqual(hybrid["rules"][-1]["shot"], "real_world")
        self.assertEqual([rule["topology"] for rule in hybrid["rules"] if rule["shot"] == "architecture"], ["retry"])

    def test_inference_retry_keeps_the_verified_story_and_derives_labels(self):
        report_a = article("BBC", "www.bbc.com", "rain", "Cloud database outage delays Mumbai app payments")
        report_b = article("TechCrunch", "techcrunch.com", "rain", "Cloud database outage delays Mumbai app payments")
        ranked = verified_stories([report_a,report_b], [], NOW)
        lines = [
            "A cloud database outage delays app payments on your phone",
            "You tap the screen again because the confirmation never arrived",
            "The request waited while the main server was unavailable",
            "A backup server can route phone payments around the outage",
            "A unique payment code protects the customer from duplicate charges",
            "The database receives the payment request sent by your phone",
            "The server checks the code against the stored payment record",
            "A matching code lets the store return the original receipt",
            "Your screen displays one charge instead of two separate payments",
            "One confirmed transaction now appears in your bank account history",
        ]
        draft = dict(zip(KEYS, lines), title="Why are app payments delayed?")
        self.assertEqual(len({label_spoken_props(draft)[key] for key in
                             ("visual_problem", "visual_mechanism", "visual_response")}),3)
        with (patch("episode_generator.history", return_value=[]),
              patch("episode_generator.discover_verified", return_value=ranked),
              patch("episode_generator.subject_choices",return_value=[]),
              patch("episode_generator.infer", side_effect=[TimeoutError(), {}, draft]) as infer,
              patch("episode_generator.Path.write_text") as write):
            generate("2026-12-24-08")
        self.assertEqual(infer.call_count,3)
        self.assertIn("Return the requested JSON fields",infer.call_args.args[0])
        self.assertEqual(write.call_count,2)
        self.assertIn(report_a["source"],write.call_args_list[0].args[0])


class VisualSchemaTests(unittest.TestCase):
    def test_three_renderable_sentences(self):
        from episode_generator import assemble_draft, SCHEMA, story_props
        raw = dict.fromkeys(KEYS, "People notice something unusual")
        raw.update(consequence_subject="The road", consequence="Floods after heavy rainfall",
                   input_subject="The drain", input="carries runoff away",
                   result_subject="The car", result="The car takes another route")
        for key in ("consequence_subject", "input_subject", "result_subject"):
            self.assertIn(raw[key], SCHEMA["properties"][key]["enum"])
        draft = assemble_draft(raw)
        self.assertEqual(draft["consequence"], "The road floods after heavy rainfall")
        self.assertEqual(draft["result"], raw["result"])
        self.assertEqual([p[1] for p in story_props(label_spoken_props(draft))], ["road","water","vehicle"])
        with self.assertRaises(ValueError):
            assemble_draft(dict(raw,input_subject="The unknown"))

    def test_short_repeated_subjects_repaired_without_overwriting_good_beats(self):
        from episode_generator import infer, ANCHORS
        raw = dict.fromkeys(KEYS, "People notice a change in their daily routine")
        raw.update({k+"_subject":"The street" for k in ANCHORS})
        raw.update(title="What changed?", payoff="Everyone now knows what to do when the next storm comes")
        def model(prompt, seed, schema):
            if seed == 1:
                return raw
            props = schema["properties"]
            self.assertNotIn("payoff", props)
            self.assertFalse(set(props["input_subject"]["enum"]) & set(props["result_subject"]["enum"]))
            return {k: v["enum"][0] if "enum" in v else "changes the way that people make important decisions about where to go today"
                    for k,v in props.items()}
        with patch("episode_generator.model_json", side_effect=model):
            data = infer("test", 1)
        self.assertEqual(data["payoff"], raw["payoff"])
        self.assertEqual(len({data[k].split()[1] for k in ANCHORS}), 3)


class MotionTests(unittest.TestCase):
    def test_action_after_sixth_word_survives_and_cuts_match(self):
        from world_plates import motion_plan
        line = "the bridge over the river suddenly collapsed traffic later resumed".split()
        cues = [(0, 4, [(i*.35,i*.35+.30,w) for i,w in enumerate(line)])]
        rules = [dict(when=[w],shot="real_world",prop=p,active_prop=w)
                 for w,p in (("the bridge","water"),("traffic","road"))]
        events = timeline(cues,4,rules)
        first,second = motion_plan(events)
        self.assertEqual([first["subject"],second["subject"]],["bridge","bridge"])
        self.assertAlmostEqual(dict(first["words"])["collapsed"],2.1)
        self.assertEqual(first["stop"],second["first"])
        self.assertEqual(second["stop"],96)

    def test_spoken_noun_overrides_repeated_prop_and_excludes_diagram(self):
        from world_plates import motion_plan
        plan=list(motion_plan([dict(shot="real_world",prop="road",spoken=[["phone",.25]],
                                   at=.25,start=0,end=1.01),dict(shot="architecture")]))
        self.assertEqual([(s["subject"],s["stop"]) for s in plan],[("phone",25)])

    def test_unrelated_story_is_rejected(self):
        from episode_generator import check_subject
        draft=dict.fromkeys(KEYS,"A bridge over a river collapsed, leaving drivers stranded.")
        with self.assertRaisesRegex(ValueError,"headline"):
            check_subject(draft,[dict(title="Mistletoe claims world record for largest genome ever assembled"),
                                 dict(title="Mistletoe genome sequenced")])

    def test_camera_change_alone_fails_motion_gate(self):
        import struct
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from world_plates import verify_motion
        with TemporaryDirectory() as folder:
            path=Path(folder)/"world.bin"
            shots=[dict(first=0,stop=2)]
            header=struct.pack("ii",1,2)+bytes(20)
            frames=bytes(100)+bytes([1])*52+bytes(48)
            path.write_bytes(header+frames)
            with self.assertRaisesRegex(ValueError,"Camera-only"):
                verify_motion(path,shots)
            path.write_bytes(header+frames[:-4]+struct.pack("f",1))
            verify_motion(path,shots)

class DocumentaryTests(unittest.TestCase):
    def plan(self, words):
        from world_plates import motion_plan
        return list(motion_plan([dict(shot="real_world",prop="nature",spoken=words,
                                      start=0,at=0,end=6)]))

    def test_precise_cuts_and_provenance(self):
        from documentary import credits
        plan=self.plan([["scientists",.04],["genome",1.8276],["mistletoe",3.2],["another",4.4],["plant",4.8]])
        self.assertEqual([(s["subject"],s["first"]) for s in plan],
                         [("lab",0),("helix",44),("mistletoe",77),("seedling",116)])
        self.assertEqual(sum(s["stop"]-s["first"] for s in plan),144)
        self.assertIn("Survival Gardener",credits(plan))
        self.assertIn("Nova",credits(plan))

    def test_power_plant_is_not_a_seedling(self):
        self.assertEqual([s["subject"] for s in self.plan([["power",0],["plant",1.3]])],["power"])

    def test_continuity(self):
        from episode_generator import check_subject
        reports=[dict(title="Mistletoe claims world record for largest genome ever assembled"),
                 dict(title="Scientists assemble mistletoe genome")]
        data=dict.fromkeys(KEYS,"Scientists compare the mistletoe genome with other plants.")
        check_subject(data,reports)
        with self.assertRaisesRegex(ValueError,"unrelated"):
            check_subject(dict(data,action="Work crews build a levee near the highway."),reports)

    def test_reject_unreviewed_file(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from documentary import source,SOURCES
        with TemporaryDirectory() as d:
            (Path(d)/SOURCES["lab"][0]).write_bytes(b"wrong version")
            with self.assertRaises(ValueError):
                source(Path(d),"lab")


class DraftRecovery(unittest.TestCase):
    def test_adjacent_subjects_and_sentence_boundaries(self):
        from episode_generator import clean_line, REPEATED
        self.assertEqual(clean_line("The smart glasses the smart glasses record video"),"The smart glasses record video")
        self.assertEqual(clean_line("The road the road the road floods"),"The road floods")
        self.assertFalse(REPEATED.search("Watch the rocket. The rocket lands."))
        self.assertTrue(REPEATED.search("The driver the drivers stop"))

    def test_shared_opening_uses_exact_word_clock(self):
        lines=[f"{k} brings another local change to the road today" for k in KEYS]
        lines[0]="When the river reaches the road drivers turn back"
        lines[1]="When the river reaches the road buses stop moving"
        draft=dict(zip(KEYS,lines),title="Why do buses stop?")
        topic=compile_episode(draft,"retry","test")
        cues=[(i*4,i*4+4,[(i*4,i*4+4,line)]) for i,line in enumerate(lines)]
        events=timeline(cues,40,topic["rules"])
        self.assertEqual([e["at"] for e in events[:2]],[0,4])
        self.assertTrue(events[0]["phrase"].endswith("drivers"))
        from episode_generator import unique_cue
        self.assertIsNone(unique_cue("road blocked road blocked",["road","blocked"]))

    def test_short_and_long_repairs(self):
        from episode_generator import repair_narration,normalize
        for n in (5,14):
            draft={k:" ".join([k]+["word"]*(n-1)) for k in KEYS}
            def edit(prompt,seed,schema):
                return {k:" ".join([k]+["word"]*(14 if n==5 else 7)) for k in schema["required"]}
            with patch("episode_generator.model_json",side_effect=edit):
                repaired=repair_narration(draft,[],1)
            if n==14:
                self.assertEqual(repaired,draft)
                continue
            self.assertTrue(60<=sum(len(normalize(s).split()) for s in repaired.values())<=125)
            self.assertEqual(repaired["payoff"],draft["payoff"])

    def test_invalid_revision_stays_blocked(self):
        from episode_generator import repair_narration
        with patch("episode_generator.model_json",return_value=dict.fromkeys(KEYS,"too short")):
            self.assertRaises(ValueError,repair_narration,dict.fromkeys(KEYS,"too short"),[],1)


class TechOnly(unittest.TestCase):
    def test_non_technology_and_disguised_topics_are_excluded(self):
        for title in ("SpaceX rocket reaches launch pad","Mistletoe genome record",
                      "Heavy rain floods Mumbai streets","Football results from AI predictions",
                      "Gemini horoscope for today","Apple shares rise after quarterly results"):
            rows=[article("BBC","www.bbc.com","one",title),
                  article("TechCrunch","techcrunch.com","two",title)]
            self.assertEqual(verified_stories(rows,[],NOW),[])
            with self.assertRaises(ValueError):
                verify_evidence(dict(corroboration=rows, category="Software engineering"),{},NOW)

    def test_product_names_are_not_security_keywords(self):
        from news_discovery import category
        self.assertIsNone(category("Tesla delivers first Cybercab to a customer"))
        self.assertIsNone(category("Cyber Monday discounts"))
        self.assertEqual(category("Cybersecurity patch for router bug"),"Cybersecurity")

    def test_beat_drift(self):
        from news_discovery import check_technology
        scenes=[["x","x","The database handles a payment"] for _ in range(3)]
        check_technology(scenes)
        for i in range(3):
            with self.assertRaises(ValueError):
                check_technology(scenes[:i]+[["x","x","A rocket lands at the launch pad"]]+scenes[i+1:])

    def test_atom_feed(self):
        raw="""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>JavaScript runtime adds debugging tools</title>
        <link href="https://www.theverge.com/tech/one"/>
        <published>2026-12-23T23:00:00Z</published></entry></feed>"""
        self.assertEqual(parse_feed(raw,"The Verge",NOW)[0]["title"],"JavaScript runtime adds debugging tools")


class RotationTests(unittest.TestCase):
    def test_failed_draft_retried_next_run(self):
        from tempfile import TemporaryDirectory
        import os
        title = "Chrome browser security patch fixes password bug"
        items = [article("BBC","www.bbc.co.uk","abc",title),
                 article("TechCrunch","techcrunch.com","xyz",title)]
        ranked = verified_stories(items, [], NOW)
        with (TemporaryDirectory() as tmp,
              patch.dict(os.environ, STORY_ATTEMPTS=tmp+"/attempts.json"),
              patch("episode_generator.history",return_value=[]),
              patch("episode_generator.discover_verified",return_value=ranked),
              patch("episode_generator.subject_choices",return_value=[]),
              patch("episode_generator.generation_summary"),
              patch("episode_generator.infer",side_effect=ValueError("bad subject")) as infer):
            with patch("everyday.select", return_value=None):
                with self.assertRaisesRegex(ValueError,"No fresh"):
                    generate("a")
                with self.assertRaisesRegex(ValueError,"No fresh"):
                    generate("b")
            self.assertEqual(infer.call_count,2)

    def test_rotated_primary_aliases_and_published_history(self):
        from tempfile import TemporaryDirectory
        from story_rotation import Attempts
        def story(url, support):
            return dict(source=url,corroboration=[dict(source=support)])
        a = story("https://www.bbc.co.uk/news/abc?src=feed","https://example.com/b")
        b = story("https://example.com/new","https://bbc.com/news/abc/")
        c = story("https://example.com/b","https://example.com/c")
        d = story("https://example.com/fresh","https://example.com/d")
        with TemporaryDirectory() as tmp:
            path = tmp+"/attempts.json"
            current = Attempts(path,NOW)
            current.record(a)
            self.assertEqual(current.fresh([b,c,d],[],[]),[d])
            expired = Attempts(path,NOW+1)
            self.assertEqual(expired.fresh([b,c,d],[],[]),[b,c,d])
            self.assertEqual(expired.fresh([b,c,d],[dict(source_url=a["source"])],[]),[c,d])


class DemandTests(unittest.TestCase):
    def test_youtube_interest_reorders_only_verified_stories(self):
        from news_discovery import rank_interest
        from youtube_interest import collect
        title="Chrome browser blocks stolen password attacks"
        first=dict(priority=3, corroboration=[dict(title="Google launches new Android phone features")])
        second=dict(priority=1, corroboration=[dict(title=title)])
        snippet=dict(title="Chrome browser blocks stolen passwords",categoryId="28",
                     publishedAt="2026-12-23T22:00:00Z",liveBroadcastContent="none")
        search={"items":[dict(id=dict(videoId="abcdefghijk"))]}
        detail={"items":[dict(id="abcdefghijk",snippet=snippet,statistics=dict(viewCount="4000"))]}
        with patch("youtube_interest.request",side_effect=[search,search,detail]) as api:
            videos=collect(NOW,"test")
            self.assertEqual(api.call_count,3)
        self.assertEqual(videos[0]["views_per_hour"],2000)
        self.assertEqual(videos[0]["regions"],["IN","US"])
        self.assertEqual(rank_interest([first,second],videos,NOW),[second,first])
        self.assertFalse(first["youtube_interest"])
        self.assertEqual(rank_interest([first,second],videos,NOW+7200),[first,second])
        self.assertEqual(rank_interest([],videos,NOW),[])

    def test_youtube_unavailable(self):
        from youtube_interest import collect
        with patch("youtube_interest.request",side_effect=TimeoutError()):
            self.assertEqual(collect(NOW,"test"),[])


class ExhaustedDiscoveryTests(unittest.TestCase):
    def test_another_verified_story_survives_four_blocked_clusters(self):
        from story_rotation import Attempts
        blocked = ["https://siliconangle.com/2026/12/23/ai-safety-report-reveals-new-details-about-anthropics-internal-agent-swarms","https://www.bleepingcomputer.com/news/security/voya-financial-discloses-data-breach-exposing-financial-advisors-info","https://www.bbc.co.uk/news/articles/cqdrrd642v36o","https://www.bleepingcomputer.com/news/security/critical-mongodb-ops-manager-flaw-lets-hackers-reset-admin-passwords"]
        attempts = Attempts(None,NOW)
        title = "Chrome browser security patch fixes password bug"
        pairs = [article("Neowin","www.neowin.net","chrome",title),
                 article("Windows Latest","www.windowslatest.com","chrome",title)]
        prior = [dict(source=url,corroboration=[dict(source=url)]) for url in blocked]
        fresh = verified_stories(pairs,[],NOW)
        self.assertEqual(len(fresh),1)
        self.assertEqual(attempts.fresh(prior+fresh,[],blocked),fresh)

    def test_related_outlets_are_not_two_sources(self):
        title = "Samsung Galaxy phone receives Android security patch"
        self.assertFalse(verified_stories([
            article("Android Central","www.androidcentral.com","a",title),
            article("TechRadar","www.techradar.com","b",title)],[],NOW))

    def test_skip_is_distinct_from_failure(self):
        from episode_generator import run_candidate, NoFreshStory
        with patch("episode_generator.generate",side_effect=[NoFreshStory("empty"),ValueError("bad script"),None]):
            self.assertFalse(run_candidate("slot"))
            with self.assertRaisesRegex(ValueError,"bad script"):
                run_candidate("slot")
            self.assertTrue(run_candidate("slot"))

    def test_total_feed_failure_is_not_a_skip(self):
        from news_discovery import discover_verified
        with patch("news_discovery.read_feed",return_value=[]):
            self.assertRaises(RuntimeError,discover_verified,[])


class SpeechRepairTests(unittest.TestCase):
    def test_product_names_and_quantities(self):
        from spoken_tech import speak
        self.assertEqual(speak("iPhone 18 and 18e, Windows 11, Duo 2."),"iPhone eighteen and eighteen E, Windows eleven, Duo two.")
        self.assertEqual(speak("17.45 million, 1,000 users and 5%."),"seventeen point four five million, one thousand users and five percent.")
        self.assertEqual(speak("The camera — a new design."),"The camera, a new design.")

    def test_targeted_repair_and_recheck(self):
        from episode_generator import repair_context
        reports=[dict(title="Windows Photos editor changes"),dict(title="Microsoft Windows Photos redesign")]
        data=dict.fromkeys(KEYS,"The app makes this task easier")
        data.update(hook="The browser now displays a preview",action="The software displays your saved file")
        edits=dict(hook="Windows Photos changes the editor layout",cause="The Windows Photos controls moved",
                   solution="The Windows software offers another way to edit")
        with patch("episode_generator.model_json",return_value=edits) as model:
            repaired=repair_context(data,reports,1)
            self.assertEqual(repaired["action"],data["action"])
            self.assertEqual(model.call_count,1)
            self.assertEqual(repair_context(repaired,reports,2),repaired)
            self.assertEqual(model.call_count,1)
        with patch("episode_generator.model_json",return_value=dict(edits,solution="Try another way to edit")):
            self.assertRaisesRegex(ValueError,"technology",repair_context,data,reports,3)


class LocalReserveTests(unittest.TestCase):
    def story(self,title,slug):
        return verified_stories([article("BBC","www.bbc.com",slug,title),
                                 article("TechCrunch","techcrunch.com",slug,title)],[],NOW)[0]

    @patch("episode_generator.time.time",return_value=NOW)
    def test_all_local_explanations_and_duplicate_guard(self,clock):
        from episode_generator import reserve_candidate
        from story_rotation import Attempts
        for index,title in enumerate(("New iPhone camera design changes","Windows Photos editor changes",
                                      "Data breach at example website","iOS beta update arrives","AI models change again")):
            with self.subTest(title=title):
                trend=self.story(title,str(index))
                args=Attempts(None,NOW)
                result=reserve_candidate([trend],"first",[],args)
                self.assertIsNotNone(result)
                topic,digest,_=result
                self.assertEqual(validate(topic,[]),digest)
                self.assertIsNone(reserve_candidate([trend],"second",[topic],args))
                trend["corroboration"].pop()
                self.assertIsNone(reserve_candidate([trend],"third",[],args))

    @patch("episode_generator.time.time",return_value=NOW)
    def test_six_model_failures_then_seventh_story(self,clock):
        import json
        stories=[self.story("Cloud database outage disrupts browser services",str(i)) for i in range(6)]
        stories.append(self.story("Microsoft Windows Photos editor update","photos"))
        with (patch("episode_generator.history",return_value=[]),
              patch("episode_generator.discover_verified",return_value=stories),
              patch("episode_generator.subject_choices",side_effect=TimeoutError) as model,
              patch("episode_generator.generation_summary"),
              patch("episode_generator.Path.write_text") as save):
            generate("test-slot")
        self.assertEqual(model.call_count,6)
        topic,evidence=[json.loads(call.args[0]) for call in save.call_args_list]
        self.assertEqual(topic["source_url"],stories[-1]["source"])
        self.assertEqual(evidence["script_sha256"],validate(topic,[]))


class EverydayTests(unittest.TestCase):
    def test_catalog_rotation_and_release(self):
        from everyday import select
        from story_rotation import Attempts
        from episode_policy import apply_format
        history = []
        for i in range(6):
            episode, digest, story = select(str(i), history, Attempts(None, NOW), ())
            if not i:
                self.assertIn("WhatsApp", episode["title"])
            self.assertEqual(validate(episode, history), digest)
            apply_format(episode, 46)
            verify_evidence(story, episode, NOW)
            with self.assertRaises(ValueError):
                verify_evidence(story, dict(episode, scenes=[]), NOW)
            with self.assertRaises(ValueError):
                verify_evidence(dict(story, source="https://example.com"), episode, NOW)
            history.append(episode)
        self.assertIsNone(select("seven", history, Attempts(None, NOW), ()))

    def test_empty_feed_uses_documentation(self):
        import json
        with (patch("episode_generator.history", return_value=[]),
              patch("episode_generator.discover_verified", return_value=[]),
              patch("episode_generator.Path.write_text") as write):
            generate("demo")
            episode, evidence = [json.loads(call.args[0]) for call in write.call_args_list]
            verify_evidence(evidence["selected"], episode, NOW)
            self.assertIn("Technical reference", episode["description"])

    def test_feature_slot_needs_no_headline(self):
        import json
        with (patch("episode_generator.history", return_value=[]),
              patch("episode_generator.discover_verified", side_effect=AssertionError),
              patch("episode_generator.Path.write_text") as write):
            generate("2026-12-25-13")
            episode, evidence = [json.loads(call.args[0]) for call in write.call_args_list]
            verify_evidence(evidence["selected"], episode, NOW)
            self.assertIn("useOptimistic", episode["title"])

class UploadHistoryTests(unittest.TestCase):
    def test_only_own_uploads_paginated(self):
        from youtube_interest import uploads, CHANNEL
        channel = dict(id=CHANNEL, contentDetails=dict(relatedPlaylists=dict(uploads="mine")))
        def page(i):
            return dict(items=[dict(contentDetails=dict(videoId=i))])
        def video(i, status):
            return dict(items=[dict(id=i, status=dict(uploadStatus=status),
                snippet=dict(title="Existing video", channelId=CHANNEL, tags=["slot-2026-12-25-13","episode-example"],
                             description="Source: https://example.org/story"))])
        with patch("youtube_interest.request",side_effect=[
                dict(items=[channel]), dict(page("a"),nextPageToken="more"),video("a","processed"),
                page("b"),video("b","failed")]):
            result = uploads("token")
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["slot"],"2026-12-25-13")
        self.assertEqual(result[0]["news_sources"],["https://example.org/story"])
        with patch("youtube_interest.request",return_value=dict(items=[dict(id="other")])):
            self.assertRaises(ValueError,uploads,"token")
