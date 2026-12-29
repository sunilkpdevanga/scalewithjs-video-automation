import unittest

import numpy as np

from render import SOURCE_RATE, tighten_phrase


class NarrationAudio(unittest.TestCase):
    def setUp(self):
        self.audio = np.zeros(2 * SOURCE_RATE)
        self.words = [(6000,10000,"one"),(33000,36500,"two")]
        for start,end,_ in self.words:
            self.audio[start:end] = .1

    def test_removes_only_silence_and_syncs_words(self):
        audio, words = tighten_phrase(self.audio,self.words,first=True)
        self.assertEqual(words[0][0],round(.04*SOURCE_RATE))
        self.assertEqual(words[1][0]-words[0][1],round(.24*SOURCE_RATE))
        self.assertEqual(words[0][1]-words[0][0],4000)
        self.assertEqual(words[1][1]-words[1][0],3500)
        for (start,end,_),(before,after,_) in zip(words,self.words):
            np.testing.assert_array_equal(audio[start:end],self.audio[before:after])
        self.assertEqual(len(audio)-words[-1][1],round(.05*SOURCE_RATE))

    def test_preserves_breath_within_a_gap(self):
        self.audio[20000:22000]=.008
        _,words=tighten_phrase(self.audio,self.words)
        self.assertEqual(words[0][0],round(.105*SOURCE_RATE))
        self.assertEqual(words[1][0]-words[0][1],23000)

    def test_rejects_silent_input_and_invalid_alignment(self):
        with self.assertRaisesRegex(ValueError,'Silent narration'):
            tighten_phrase(np.zeros_like(self.audio),self.words)
        with self.assertRaisesRegex(ValueError,'Invalid phrase timing'):
            tighten_phrase(self.audio,[(0,len(self.audio)+1,'too long')])


class OrderedNarrationWorkers(unittest.TestCase):
    def test_parallel_matches_serial_and_preserves_order(self):
        from render import ordered_prefetch
        def produce(i):
            return i*2
        def process(i,value):
            return (i,value+1)
        expected=list(ordered_prefetch(range(12),produce,process,1))
        self.assertEqual(list(ordered_prefetch(range(12),produce,process,2)),expected)

    def test_producer_overlaps_processing(self):
        from render import ordered_prefetch
        from threading import Event
        started=Event()
        second=Event()
        def produce(i):
            if i==1:
                self.assertTrue(started.wait(2))
                second.set()
            return i
        def process(i,value):
            if i==0:
                started.set()
                self.assertTrue(second.wait(2))
            return value
        self.assertEqual(list(ordered_prefetch(range(2),produce,process,2)),[0,1])

    def test_worker_failure_is_not_suppressed(self):
        from render import ordered_prefetch
        def process(i,value):
            raise ValueError("invalid alignment")
        with self.assertRaisesRegex(ValueError,"invalid alignment"):
            list(ordered_prefetch(range(3),lambda i:i,process,2))


class ChannelVoiceTests(unittest.TestCase):
    def test_body_and_signoff_share_camera_short_voice(self):
        import sys
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        import outro,render
        engine=Mock()
        engine.g2p=lambda text:(text,None)
        audio=.1*np.sin(np.arange(SOURCE_RATE)*.05)
        engine.return_value=[SimpleNamespace(audio=audio,tokens=[
            SimpleNamespace(text="Focus.",start_ts=.1,end_ts=.8)])]
        engine.generate_from_tokens.return_value=[(None,None,audio)]
        pipeline=Mock(return_value=engine)
        with TemporaryDirectory() as tmp, patch.dict(sys.modules,{
                "kokoro":SimpleNamespace(KPipeline=pipeline),"torch":Mock()}), \
                patch("voice_master.write_raw"),patch("voice_master.master",return_value={}):
            render.narrate(Path(tmp),[("","","Focus.")],short=False)
            outro.voice(Path(tmp))
        self.assertEqual([c.kwargs["lang_code"] for c in pipeline.call_args_list],["a","a"])
        for call in [engine.call_args,engine.generate_from_tokens.call_args]:
            self.assertEqual(call.kwargs,dict(voice="am_michael",speed=1.01))
        self.assertEqual(outro.CTA,"Subscribe to ScaleWithJS YouTubeChannel for more.")
        self.assertEqual(outro.body("Focus. "+outro.PREVIOUS_CTA),"Focus.")
        self.assertEqual(outro.body("Focus. "+outro.CTA),"Focus.")