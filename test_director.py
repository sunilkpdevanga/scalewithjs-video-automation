from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from story_engine import automatic
from director import timeline,schedule

def cues(lines):
    return [(i*3,i*3+2,[(i*3,i*3+2,text)]) for i,text in enumerate(lines)]

class DirectorTests(unittest.TestCase):
    def test_reordered(self):
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            for lines,names in [
                (['The watch','A shopper taps','Many phones'],['product','tap','crowd']),
                (['Server room','Cache miss','Distributed lock'],['aisle','miss','share']),
                (['Distributed lock','Server room'],['share','aisle'])]:
                result=automatic(out,cues(lines),len(lines)*3)
                self.assertEqual([e['shot'] for e in result],names)
                self.assertEqual(len(schedule(out,result)),72*len(lines))

    def test_custom_subjects(self):
        library={'forest':{'tags':['rainforest'],'path':'trees.mp4'},
                 'orbit':{'tags':['lunar orbit'],'path':'moon.mp4'}}
        with TemporaryDirectory() as tmp:
            result=automatic(Path(tmp),cues(['Rainforest','Lunar orbit']),6,library)
            self.assertEqual([e['shot'] for e in result],['forest','orbit'])

    def test_unavailable(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                automatic(Path(tmp),cues(['Dolphins at sea']),3)
            gap=json.loads((Path(tmp)/'missing-scenes.json').read_text())[0]
            self.assertEqual(gap['words'],'Dolphins at sea')

    def test_context(self):
        scenes=json.loads(Path('content/stampede.json').read_text())['scenes']
        words=' '.join(row[2] for row in scenes).split()
        groups=[]
        for times in json.loads(Path('timing.json').read_text()):
            groups.append((times[0],times[-1],[(a,b,words.pop(0)) for a,b in zip(times,times[1:])]))
        events=timeline(groups,52.30,json.loads(Path('content/commerce.json').read_text()))
        self.assertEqual(len(events),22)
        self.assertEqual(next(e['shot'] for e in events if e['start']<=24.2<e['end']),'load')
        self.assertEqual(next(e['shot'] for e in events if e['start']<=8.4<e['end']),'crowd')

class ArchitectureTests(unittest.TestCase):
    def test_read_paths(self):
        from architecture import graph
        for kind,count in [('hit',0),('burst',3),('single',1),('lock',1)]:
            nodes,edges=graph(kind)
            self.assertTrue(all(a in nodes and b in nodes for a,b,_ in edges))
            reads=[a for a,b,_ in edges if b.startswith(('Database','DB'))]
            self.assertEqual(len(reads),count)
            self.assertFalse(any(a.startswith('Wait') for a in reads))

    def test_selection(self):
        from architecture import select
        lines=['A load balancer','A message queue','The CDN','A shopper taps']
        with TemporaryDirectory() as tmp:
            events=automatic(Path(tmp),cues(lines),12)
            select(events,cues(lines),{})
            self.assertEqual([e['topology'] for e in events],['balance','jobs','edge',None])
            self.assertEqual(events[-1]['shot'],'tap')

    def test_context_and_opt_out(self):
        from architecture import select
        line=cues(['request coalescing'])
        event=dict(shot='share',start=0,end=3)
        select([event],line,{'architecture':False})
        self.assertEqual(event['shot'],'share')
        select([event],line,{})
        self.assertEqual(event['topology'],'single')

    def test_actual_animation(self):
        from architecture import render_frame
        first=render_frame('single',.16)
        self.assertEqual(first.size,(1080,1920))
        self.assertNotEqual(first.tobytes(),render_frame('single',.48).tobytes())

class OutroTests(unittest.TestCase):
    def test_closing_line(self):
        from outro import CTA,body,cutoff
        self.assertEqual(CTA,'Enjoyed this? Hit like and subscribe to ScaleWithJS for more tech insights. Thanks for showing some love!')
        for ending in ['Follow ScaleWithJS.','Follow Scale with JS.','Subscribe to ScaleWithJS YouTube channel for more.','Subscribe to Scale with JS YouTube channel for more.',CTA,CTA+' '+CTA,CTA.replace('ScaleWithJS','Scale with JS').replace('?','').replace('.','').replace('!','')]:
            self.assertEqual(body('Keep this. '+ending),'Keep this.')
        self.assertEqual(body('Follow the request.'),'Follow the request.')
        self.assertIsNone(cutoff(cues(['Ordinary sentence'])))
        self.assertEqual(cutoff([(0,3,[(0,1,'End.'),(1.2,2,'Follow'),(2,3,'ScaleWithJS.')])]),1.1)

    def test_encoded_outro_keeps_motion_captions_and_brand(self):
        import shutil
        import subprocess
        import wave
        import numpy as np
        from outro import CARD, CTA, close
        from render import clock, verify
        from branding import verify_signature
        if not all(shutil.which(cmd) for cmd in ('ffmpeg','ffprobe')):
            self.skipTest('Requires FFmpeg')
        with TemporaryDirectory() as tmp:
            out=Path(tmp)
            # A synthetic audio fixture exercises the actual muxing and media
            # gates without a model download or a scheduled publishing run.
            tone=(np.sin(np.arange(156000)*2*np.pi*240/24000)*10000).astype('<i2')
            with wave.open(str(out/'closing.wav'),'wb') as w:
                w.setparams((1,2,24000,0,'NONE','NONE'))
                w.writeframes(tone.tobytes())
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',
                'testsrc2=size=1080x1920:rate=24:duration=2','-f','lavfi','-i',
                'sine=frequency=440:sample_rate=48000:duration=2',
                '-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',
                '-c:a','aac','-shortest',out/'short.mp4'],check=True)
            (out/'captions.srt').write_text('1\n00:00:00,000 --> 00:00:02,000\nExample content.\n')
            close(out,end=2,recording=out/'closing.wav',theme='solar gold')
            captions=(out/'captions.srt').read_text()
            self.assertTrue(captions.endswith(CTA+'\n'))
            self.assertEqual(captions.count(CTA),1)
            self.assertIn(clock(2+CARD,True),captions)
            self.assertEqual(verify_signature(out/'short.mp4'),round((2+CARD)*24))
            self.assertEqual(len(verify(out,short=False)),64)


class ChannelPronunciationTests(unittest.TestCase):
    def test_closing_fuses_internal_word_breaks(self):
        from outro import spoken_cta, CTA, SPOKEN_CTA
        calls=[]
        phonemes={"Enjoyed this? Hit like and subscribe to":"enjoyed this? hit like and subscribe to",
                  "Scale with J S":"skˈeɪl wɪð ʤˈeɪ ˈɛs",
                  "for more tech insights. Thanks for showing some love!":"for more tech insights. thanks for showing some love!"}
        def fake(text):
            calls.append(text)
            return phonemes[text],[]
        result=spoken_cta(fake)
        self.assertEqual(result,"enjoyed this? hit like and subscribe to skˈeɪlwɪðʤˈeɪˈɛs for more tech insights. thanks for showing some love!")
        self.assertEqual(calls, list(phonemes))
        self.assertEqual(SPOKEN_CTA, CTA)
        self.assertEqual(CTA.split().count("ScaleWithJS"),1)
        for missing in phonemes:
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError,"Missing closing pronunciation"):
                spoken_cta(lambda text: ("",[]) if text==missing else (phonemes[text],[]))

    def test_voice_synthesizes_one_continuous_utterance(self):
        import sys
        import wave
        from types import SimpleNamespace
        from unittest.mock import patch
        import numpy as np
        from outro import voice
        phonemes={"Enjoyed this? Hit like and subscribe to":"enjoyed this? hit like and subscribe to",
                  "Scale with J S":"scale with j s",
                  "for more tech insights. Thanks for showing some love!":"for more tech insights. thanks for showing some love!"}
        class FakePipeline:
            def __init__(self,**kwargs):
                self.g2p=lambda text:(phonemes[text],[])
            def generate_from_tokens(self,tokens,**kwargs):
                calls.append((tokens,kwargs))
                yield None,None,(.1*np.sin(2*np.pi*220*np.arange(24000)/24000)).astype(np.float32)
        calls=[]
        with TemporaryDirectory() as tmp, patch.dict(sys.modules,{"kokoro":SimpleNamespace(KPipeline=FakePipeline)}):
            voice(Path(tmp))
            with wave.open(str(Path(tmp)/"closing.wav")) as audio:
                self.assertEqual(audio.getframerate(),48000)
                self.assertEqual(audio.getnframes(),48000)
        self.assertEqual(calls,[("enjoyed this? hit like and subscribe to scalewithjs for more tech insights. thanks for showing some love!",{"voice":"af_heart","speed":1.0})])
