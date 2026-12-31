"""Owner email notifications (notify.py + pipeline wiring).

Covers: Gmail SMTP send through a fake SMTP factory (no network),
MAIL_FROM/MAIL_TO same-address fallback, graceful skip when
unconfigured, fail-soft on SMTP errors (password never leaks),
generated/published message contents (title, format, topic/source,
duration, QA, run/artifact, YouTube link, Instagram status/link),
header-injection-safe subjects, and workflow env/summary wiring in
exactly the two workflows.
"""

import unittest
from pathlib import Path

from scalewithtech import notify

ROOT = Path(__file__).resolve().parent.parent
ENV = {"GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop",
       "MAIL_FROM": "owner@gmail.com", "MAIL_TO": "alerts@example.com",
       "GITHUB_REPOSITORY": "sunilkpdevanga/scalewithtech-video-automation",
       "GITHUB_RUN_ID": "12345",
       "GITHUB_SERVER_URL": "https://github.com"}


class FakeSMTP:
    """smtplib.SMTP_SSL stand-in recording login + sent messages."""

    instances: list["FakeSMTP"] = []
    fail_with: Exception | None = None

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout = host, port, timeout
        self.login_args = None
        self.messages = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        if FakeSMTP.fail_with:
            raise FakeSMTP.fail_with
        self.login_args = (user, password)

    def send_message(self, message):
        if FakeSMTP.fail_with:
            raise FakeSMTP.fail_with
        self.messages.append(message)


def sample_result(**overrides):
    result = {
        "format": "short", "date": "2027-01-01", "slot": 1,
        "title": "React Re-renders Are Cheap #Shorts",
        "topic": "trend-react-memoization-10eeb4", "angle": "core",
        "topic_source": "trending", "source_name": "dev.to",
        "source_url": "https://dev.to/example/post",
        "voice_engine": "edge-tts",
        "script_qa": {"passed": True},
        "video_qa": {"passed": True, "duration_seconds": 58.97,
                     "size_mb": 20.0},
        "youtube": {"status": "not_published", "visibility": None},
        "published": None,
        "instagram": {"platform": "instagram", "status": "skipped",
                      "reason": "not attempted yet"},
    }
    result.update(overrides)
    return result


class MailTestCase(unittest.TestCase):
    def setUp(self):
        FakeSMTP.instances = []
        FakeSMTP.fail_with = None


class TestConfig(MailTestCase):
    def test_fallback_same_address_both_ways(self):
        only_from = notify.mail_config(
            {"GMAIL_APP_PASSWORD": "x", "MAIL_FROM": "a@gmail.com"})
        self.assertTrue(only_from["configured"])
        self.assertEqual(only_from["to"], "a@gmail.com")
        only_to = notify.mail_config(
            {"GMAIL_APP_PASSWORD": "x", "MAIL_TO": "b@gmail.com"})
        self.assertTrue(only_to["configured"])
        self.assertEqual(only_to["from"], "b@gmail.com")

    def test_app_password_spaces_stripped(self):
        config = notify.mail_config(ENV)
        self.assertEqual(config["password"], "abcdefghijklmnop")

    def test_default_owner_address_when_both_omitted(self):
        config = notify.mail_config({"GMAIL_APP_PASSWORD": "x"})
        self.assertTrue(config["configured"])
        self.assertEqual(config["from"], "sunilkpdevanga@gmail.com")
        self.assertEqual(config["to"], "sunilkpdevanga@gmail.com")
        self.assertEqual(notify.DEFAULT_MAIL_ADDRESS,
                         "sunilkpdevanga@gmail.com")

    def test_skipped_when_unconfigured(self):
        for env in ({}, {"MAIL_FROM": "a@gmail.com"},
                    {"GMAIL_APP_PASSWORD": "x", "MAIL_FROM": "not-mail"}):
            status = notify.send_email("s", "b", env=env,
                                       smtp_factory=FakeSMTP)
            self.assertEqual(status["status"], "skipped", env)
            self.assertIn("skipped", status["reason"])
        self.assertEqual(FakeSMTP.instances, [])


class TestSend(MailTestCase):
    def test_send_via_gmail_smtp(self):
        status = notify.send_email("Hello", "Body", env=ENV,
                                   smtp_factory=FakeSMTP)
        self.assertEqual(status["status"], "sent")
        self.assertEqual(status["to"], "a***@example.com")
        smtp = FakeSMTP.instances[0]
        self.assertEqual((smtp.host, smtp.port), ("smtp.gmail.com", 465))
        self.assertEqual(smtp.login_args,
                         ("owner@gmail.com", "abcdefghijklmnop"))
        message = smtp.messages[0]
        self.assertEqual(message["From"], "owner@gmail.com")
        self.assertEqual(message["To"], "alerts@example.com")
        self.assertEqual(message["Subject"], "Hello")
        self.assertIn("Body", message.get_content())

    def test_smtp_failure_is_fail_soft_and_leaks_no_password(self):
        FakeSMTP.fail_with = OSError("connection refused")
        status = notify.notify_generated(sample_result(), env=ENV,
                                         smtp_factory=FakeSMTP)
        self.assertEqual(status["status"], "failed")
        self.assertIn("connection refused", status["reason"])
        self.assertNotIn("abcdefghijklmnop", str(status))


class TestGeneratedEmail(MailTestCase):
    def test_contents(self):
        status = notify.notify_generated(sample_result(), env=ENV,
                                         smtp_factory=FakeSMTP)
        self.assertEqual(status["event"], "generated")
        self.assertEqual(status["status"], "sent")
        message = FakeSMTP.instances[0].messages[0]
        self.assertIn("Short generated", message["Subject"])
        self.assertIn("React Re-renders Are Cheap", message["Subject"])
        body = message.get_content()
        for expected in ("Format: Short",
                         "trend-react-memoization-10eeb4",
                         "trending (dev.to: https://dev.to/example/post)",
                         "Duration: 59.0s",
                         "QA: script passed, video passed, 20.0 MB",
                         "https://github.com/sunilkpdevanga/"
                         "scalewithtech-video-automation/actions/runs/12345",
                         "Artifact: scalewithtech-short-12345",
                         "not requested"):
            self.assertIn(expected, body)

    def test_long_format_and_publish_requested(self):
        result = sample_result(
            format="long",
            video_qa={"passed": True, "duration_seconds": 520.75,
                      "size_mb": 67.5},
            youtube={"status": "not_published", "visibility": "public"})
        subject, body = notify.build_generated_email(result, env=ENV)
        self.assertIn("Long-form generated", subject)
        self.assertIn("Format: Long-form", body)
        self.assertIn("Duration: 8m 41s (520.8s)", body)
        self.assertIn("Artifact: scalewithtech-long-12345", body)
        self.assertIn("Publishing: requested (public)", body)

    def test_subject_newlines_collapsed(self):
        result = sample_result(title="Evil\nBcc: victim@example.com")
        subject, _ = notify.build_generated_email(result, env=ENV)
        self.assertNotIn("\n", subject)


class TestPublishedEmail(MailTestCase):
    def published_result(self):
        return sample_result(
            published={"video_id": "abc123",
                       "url": "https://www.youtube.com/watch?v=abc123",
                       "duplicate": False},
            youtube={"status": "published", "visibility": "public",
                     "url": "https://www.youtube.com/watch?v=abc123",
                     "video_id": "abc123", "duplicate": False},
            instagram={"platform": "instagram", "status": "published",
                       "media_id": "999",
                       "permalink": "https://www.instagram.com/reel/xyz/"})

    def test_contents_with_youtube_and_instagram_links(self):
        status = notify.notify_published(self.published_result(), env=ENV,
                                         smtp_factory=FakeSMTP)
        self.assertEqual(status["event"], "published")
        self.assertEqual(status["status"], "sent")
        message = FakeSMTP.instances[0].messages[0]
        self.assertIn("published on YouTube", message["Subject"])
        body = message.get_content()
        self.assertIn("YouTube: https://www.youtube.com/watch?v=abc123",
                      body)
        self.assertIn("Visibility: public", body)
        self.assertIn("Instagram (@scalewithtech.daily): published — "
                      "https://www.instagram.com/reel/xyz/", body)
        self.assertIn("Duration: 59.0s", body)
        self.assertIn("actions/runs/12345", body)

    def test_instagram_failure_reported_not_hidden(self):
        result = self.published_result()
        result["instagram"] = {"platform": "instagram", "status": "failed",
                               "reason": "token expired"}
        _, body = notify.build_published_email(result, env=ENV)
        self.assertIn("Instagram (@scalewithtech.daily): failed — "
                      "token expired", body)

    def test_skipped_when_not_published(self):
        status = notify.notify_published(sample_result(), env=ENV,
                                         smtp_factory=FakeSMTP)
        self.assertEqual(status["status"], "skipped")
        self.assertEqual(FakeSMTP.instances, [])


class TestWorkflowWiring(unittest.TestCase):
    def test_exactly_two_workflows_with_mail_env_and_summary(self):
        workflows = sorted(p.name for p in
                           (ROOT / ".github/workflows").glob("*.yml"))
        self.assertEqual(workflows, ["long-form.yml", "shorts.yml"])
        for name in workflows:
            text = (ROOT / ".github/workflows" / name).read_text()
            self.assertIn("GMAIL_APP_PASSWORD: "
                          "${{ secrets.GMAIL_APP_PASSWORD }}", text, name)
            self.assertIn("MAIL_FROM: ${{ vars.MAIL_FROM || "
                          "secrets.MAIL_FROM || "
                          "'sunilkpdevanga@gmail.com' }}", text, name)
            self.assertIn("MAIL_TO: ${{ vars.MAIL_TO || "
                          "secrets.MAIL_TO || "
                          "'sunilkpdevanga@gmail.com' }}", text, name)
            self.assertIn("email_notifications", text, name)

    def test_pipeline_calls_both_notifications(self):
        text = (ROOT / "scalewithtech/pipeline.py").read_text()
        self.assertIn("notify.notify_generated(result)", text)
        self.assertIn("notify.notify_published(result)", text)

    def test_setup_docs_document_mail_config(self):
        text = (ROOT / "docs/SETUP.md").read_text()
        for token in ("GMAIL_APP_PASSWORD", "MAIL_FROM", "MAIL_TO",
                      "sunilkpdevanga@gmail.com",
                      "App Password", "email_notifications"):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
