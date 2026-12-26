import unittest
from director import timeline
from render import tempo_for
from outro import CARD
from architecture import select

class SpeedTests(unittest.TestCase):
    def test_natural_speed_and_length(self):
        self.assertEqual(tempo_for(47,True),1)
        self.assertEqual(tempo_for(51,True),1)
        self.assertAlmostEqual(61/tempo_for(61,True),59.5-CARD)
        self.assertEqual(tempo_for(87,False),1)

    def test_diagram_follows_speech(self):
        rules=[dict(when=['shopper'],shot='tap'),dict(when=['load balancer'],shot='aisle')]
        for speed in (.85,1,1.25):
            at=3/speed
            cues=[(0,6,[(0,.6,'Shopper'),(at,at+.2,'load'),(at+.2,at+.7,'balancer')])]
            events=timeline(cues,6,rules)
            select(events,cues,{})
            self.assertAlmostEqual(events[1]['start'],at-.1)
            self.assertEqual(events[1]['topology'],'balance')
