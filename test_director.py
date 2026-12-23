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
