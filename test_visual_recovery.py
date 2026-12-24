import json
import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import assembly
import director
import subject_media as sm
from episode_generator import generate


class VisualRecovery(unittest.TestCase):
    def test_launch_pad_is_local(self):
        with patch("episode_generator.model_json", side_effect=AssertionError):
            recipe=assembly.validate(assembly.design("launch pad",[]))
            self.assertTrue(recipe["gantry"])
            self.assertEqual(recipe["action"],"slide")
            self.assertEqual(sum(p["moving"] for p in recipe["parts"]),4)

    @patch("subject_media.time.sleep")
    def test_busy_then_success(self,sleep):
        busy=b'{"error":{"code":"cirrussearch-too-busy-error"}}'
        ok=b'{"query":{"pages":{"1":{"title":"File:Launch pad.jpg"}}}}'
        with patch("subject_media.read",side_effect=[busy,HTTPError("url",429,"busy",{"Retry-After":"4"},None),ok]):
            self.assertEqual(list(sm.query("launch pad","bitmap"))[0]["title"],"File:Launch pad.jpg")
        self.assertEqual([c.args[0] for c in sleep.call_args_list],[1,4])

    @patch("subject_media.time.sleep")
    def test_busy_is_bounded(self,sleep):
        with patch("subject_media.read",return_value=b'{"error":{"code":"maxlag"}}') as read:
            self.assertFalse(list(sm.query("unknown","article")))
            self.assertEqual(read.call_count,3)

    def test_reject_overlapping_sources(self):
        reports=[dict(source="a"),dict(source="b")]
        with patch("episode_generator.history",return_value=[]),patch("episode_generator.discover_verified",return_value=[dict(corroboration=reports)]):
            with self.assertRaisesRegex(ValueError,"No recent story"):
                generate("test",exclude_sources=["b","c"])

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir,os.getcwd())
        os.chdir(temp.name)
        self.args=Namespace(topic=Path("candidate.json"),out=Path("output"),recover_visuals=True,
                            audio=None,words=None,reference=False,natural_duration=False,rules=None)
        self.args.topic.write_text(json.dumps(dict(slot="test",news_sources=["a","b"])))

    def replace(self,slot,exclude_sources):
        self.assertEqual(exclude_sources,["a","b"])
        self.assertFalse(self.args.out.exists())
        self.args.topic.write_text(json.dumps(dict(slot=slot,news_sources=["c","d"])))

    def test_clean_alternate_only_once(self):
        for fail_again in (True,False):
            calls=[]
            def render(args):
                self.assertFalse(args.out.exists())
                calls.append(1)
                if len(calls)==1 or fail_again:
                    args.out.mkdir()
                    (args.out/"voice.wav").write_bytes(b"rejected")
                    raise sm.VisualUnavailable("launch pad")
                return "verified"
            with patch("director.render_topic",side_effect=render),patch("episode_generator.generate",side_effect=self.replace) as generate_next:
                if fail_again:
                    self.assertRaises(sm.VisualUnavailable,director.render_candidate,self.args)
                    (self.args.out/"voice.wav").unlink()
                    self.args.out.rmdir()
                    self.args.topic.write_text(json.dumps(dict(slot="test",news_sources=["a","b"])))
                else:
                    self.assertEqual(director.render_candidate(self.args),"verified")
                self.assertEqual(len(calls),2)
                generate_next.assert_called_once()

    def test_other_failures_still_stop(self):
        with patch("director.render_topic",side_effect=ValueError("Bad signature")),patch("episode_generator.generate") as retry:
            self.assertRaisesRegex(ValueError,"Bad signature",director.render_candidate,self.args)
            retry.assert_not_called()
