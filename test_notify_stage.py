import unittest
from unittest.mock import patch
from notify_stage import ADDRESS, receipt, send


class Receipts(unittest.TestCase):
    @patch.dict("os.environ", {"GMAIL_APP_PASSWORD": "fake test"})
    @patch("notify_stage.smtplib.SMTP_SSL")
    def test_milestones(self, smtp):
        client = smtp.return_value.__enter__.return_value
        for stage, value, url in [
            ("render", "456", "actions/runs/123/artifacts/456"),
            ("public", "ABCDEFGHIJK", "youtube.com/shorts/ABCDEFGHIJK"),
        ]:
            msg = receipt(stage, "123", value)
            self.assertIn(url, msg.get_content())
            self.assertEqual(msg["To"], ADDRESS)
            send(msg)
            client.login.assert_called_with(ADDRESS, "faketest")
            client.send_message.assert_called_with(msg)
        self.assertEqual(client.send_message.call_count, 2)

    @patch.dict("os.environ", {}, clear=True)
    @patch("notify_stage.smtplib.SMTP_SSL")
    def test_fail_closed(self, smtp):
        for stage, value in [("public", ""), ("render", "../"), ("x", "123")]:
            self.assertRaises(ValueError, receipt, stage, "123", value)
        self.assertRaises(RuntimeError, send, receipt("render", "123", "456"))
        smtp.assert_not_called()
