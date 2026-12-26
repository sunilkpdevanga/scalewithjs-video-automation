"""Historical artifact replay never overrides current release safety gates."""
import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from handoff_validation import historical_outro
from outro import CTA
class HistoricalOutroTests(unittest.TestCase):
    def test_exact_historical_outro_is_ineligible_not_passed(self):
        old="Subscribe to ScaleWithJS YouTubeChannel for more"
        source="a"*40
        response=json.dumps(dict(encoding="base64",content=base64.b64encode(
            f"CTA={old!r}\nraise RuntimeError('never executed')\n".encode()).decode()))
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);captions=folder/"captions.srt"
            captions.write_text("Example caption\n"+old)
            with patch("handoff_validation.api",return_value=response) as fetch:
                self.assertEqual(historical_outro(folder,source),"superseded_source_commit_outro")
                fetch.assert_called_once_with(f"contents/outro.py?ref={source}")
            captions.write_text("Unrelated outro")
            with patch("handoff_validation.api",return_value=response),self.assertRaises(ValueError):
                historical_outro(folder,source)
            captions.write_text(CTA)
            with patch("handoff_validation.api") as fetch:
                self.assertIsNone(historical_outro(folder,source));fetch.assert_not_called()

if __name__=="__main__":unittest.main()
