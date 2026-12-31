"""Zero-manual token upkeep: IG health/Page-token/refresh/persist + YT.

All network through fakes; no real tokens anywhere. Covers:
- debug_token health (valid PAGE never-expires; USER expiring; invalid)
- /me fallback health without app credentials
- Page-token derivation (IG_PAGE_ID / instagram_business_account match)
- auto-exchange within 10 days + GitHub secret write-back (sealed box
  via fake sealer, and real PyNaCl roundtrip when installed)
- no-PAT path: refresh for this run only + clear warning
- publish_reel end-to-end with auto-upgrade; token never leaks
- GitHub secret/variable updater gating and failure modes
- YouTube token_health: healthy / revoked / not configured / error
"""

import base64
import json
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path

from scalewithtech import instagram, tokens, youtube

MARKER = "swt-short-backend-cursor-pagination-20270101-s0-core"
ENV = {"IG_USER_ID": "17841400000000000", "IG_ACCESS_TOKEN": "user-token",
       "IG_APP_ID": "app-1", "IG_APP_SECRET": "app-secret"}


class FakeGraph:
    """Graph fake with configurable token state."""

    def __init__(self, *, token_type="USER", days_left=3, valid=True,
                 pages=None, refresh_ok=True):
        self.calls = []
        self.token_type = token_type
        self.days_left = days_left
        self.valid = valid
        self.pages = pages if pages is not None else []
        self.refresh_ok = refresh_ok

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url, "data": data,
                           "headers": dict(headers)})
        path = urllib.parse.urlparse(url).path
        if "rupload.facebook.com" in url:
            return 200, json.dumps({"success": True}).encode()
        if path.endswith("/debug_token"):
            expires = 0 if self.days_left is None else \
                int(time.time()) + int(self.days_left * 86400)
            return 200, json.dumps({"data": {
                "is_valid": self.valid, "type": self.token_type,
                "expires_at": expires,
                "error": None if self.valid else
                {"message": "Session has expired", "code": 190}}}).encode()
        if path.endswith("/me/accounts"):
            return 200, json.dumps({"data": self.pages}).encode()
        if path.endswith("/me"):
            return 200, json.dumps({"id": "1", "name": "ScaleWithTech"}).encode()
        if path.endswith("/oauth/access_token"):
            if not self.refresh_ok:
                return 400, json.dumps({"error": {
                    "message": "exchange failed", "code": 190}}).encode()
            return 200, json.dumps({"access_token": "fresh-user-token",
                                    "expires_in": 5184000}).encode()
        if path.endswith("/media_publish"):
            return 200, json.dumps({"id": "media-99"}).encode()
        if path.endswith("/media"):
            if method == "GET":
                return 200, json.dumps({"data": []}).encode()
            return 200, json.dumps({
                "id": "container-1",
                "uri": "https://rupload.facebook.com/ig-api-upload/"
                       "v23.0/container-1"}).encode()
        if path.endswith("/container-1"):
            return 200, json.dumps({"status_code": "FINISHED"}).encode()
        if path.endswith("/media-99"):
            return 200, json.dumps(
                {"permalink": "https://www.instagram.com/reel/ABC/"}).encode()
        return 404, json.dumps({"error": {"message": "no route",
                                          "code": 100}}).encode()

    def routes(self):
        out = []
        for call in self.calls:
            path = urllib.parse.urlparse(call["url"]).path
            out.append(path.rsplit("/", 1)[-1])
        return out


class FakeGitHub:
    def __init__(self, *, public_key_status=200, put_status=204,
                 variable_status=204):
        self.calls = []
        self.public_key_status = public_key_status
        self.put_status = put_status
        self.variable_status = variable_status

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url,
                           "headers": dict(headers), "data": data})
        if url.endswith("/actions/secrets/public-key"):
            if self.public_key_status != 200:
                return self.public_key_status, b"{}"
            return 200, json.dumps(
                {"key": "ZmFrZS1wdWJsaWMta2V5", "key_id": "key-123"}).encode()
        if "/actions/secrets/" in url:
            return self.put_status, b""
        if "/actions/variables" in url:
            return self.variable_status, b""
        return 404, b"{}"


def fake_sealer(public_key_b64, value):
    return base64.b64encode(b"sealed:" + value.encode()).decode()


PAGE = {"id": "61597999063771", "name": "Scalewithtech",
        "access_token": "page-token-never-expires",
        "instagram_business_account": {"id": ENV["IG_USER_ID"]}}


class TestTokenHealth(unittest.TestCase):
    def test_debug_token_page_never_expires(self):
        fake = FakeGraph(token_type="PAGE", days_left=None)
        health = instagram.token_health(ENV, "page-token", fake)
        self.assertTrue(health["valid"])
        self.assertEqual(health["token_type"], "PAGE")
        self.assertTrue(health["never_expires"])
        self.assertIsNone(health["days_left"])
        self.assertEqual(health["checked_via"], "debug_token")
        # App token format app_id|app_secret; user token as input_token.
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(fake.calls[0]["url"]).query)
        self.assertEqual(query["input_token"], ["page-token"])
        self.assertEqual(query["access_token"], ["app-1|app-secret"])

    def test_debug_token_user_expiring(self):
        health = instagram.token_health(
            ENV, "user-token", FakeGraph(days_left=3))
        self.assertTrue(health["valid"])
        self.assertFalse(health["never_expires"])
        self.assertAlmostEqual(health["days_left"], 3, delta=0.1)

    def test_debug_token_invalid(self):
        health = instagram.token_health(
            ENV, "dead", FakeGraph(valid=False))
        self.assertFalse(health["valid"])
        self.assertIn("expired", health["detail"])

    def test_me_fallback_without_app_credentials(self):
        env = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "t",
               "IG_TOKEN_EXPIRES_AT": "2999-01-01"}
        health = instagram.token_health(env, "t", FakeGraph())
        self.assertTrue(health["valid"])
        self.assertEqual(health["checked_via"], "me")
        self.assertGreater(health["days_left"], 365)

    def test_health_never_raises(self):
        def boom(*_a):
            raise OSError("down")
        health = instagram.token_health(ENV, "t", boom)
        self.assertIsNone(health["valid"])


class TestDerivePageToken(unittest.TestCase):
    def test_match_by_instagram_account(self):
        other = {"id": "999", "access_token": "other-page-token",
                 "instagram_business_account": {"id": "someone-else"}}
        fake = FakeGraph(pages=[other, PAGE])
        self.assertEqual(
            instagram.derive_page_token(ENV, "user-token", fake),
            "page-token-never-expires")

    def test_match_by_page_id(self):
        env = dict(ENV, IG_PAGE_ID="999")
        pages = [PAGE, {"id": "999", "access_token": "chosen"}]
        self.assertEqual(
            instagram.derive_page_token(env, "user-token",
                                        FakeGraph(pages=pages)), "chosen")

    def test_no_pages_returns_none(self):
        self.assertIsNone(instagram.derive_page_token(
            ENV, "user-token", FakeGraph(pages=[])))


class TestEnsureFreshToken(unittest.TestCase):
    def test_page_token_needs_nothing(self):
        warnings = []
        fake = FakeGraph(token_type="PAGE", days_left=None)
        token, health = instagram.ensure_fresh_token(
            ENV, "page-token", fake, warnings)
        self.assertEqual(token, "page-token")
        self.assertTrue(health["never_expires"])
        self.assertFalse(health["refreshed"])
        self.assertEqual(warnings, [])
        self.assertEqual(fake.routes(), ["debug_token"])  # one cheap call

    def test_user_token_auto_upgrades_and_persists(self):
        env = dict(ENV, GH_SECRETS_PAT="pat-value",
                   GITHUB_REPOSITORY="sunilkpdevanga/scalewithtech-video-automation")
        github = FakeGitHub()
        warnings = []
        token, health = instagram.ensure_fresh_token(
            env, "user-token", FakeGraph(days_left=45, pages=[PAGE]),
            warnings, github_opener=github, sealer=fake_sealer)
        self.assertEqual(token, "page-token-never-expires")
        self.assertTrue(health["never_expires"])
        self.assertTrue(health["secret_updated"])
        put = [c for c in github.calls if c["method"] == "PUT"][0]
        self.assertTrue(put["url"].endswith(
            "/repos/sunilkpdevanga/scalewithtech-video-automation"
            "/actions/secrets/IG_ACCESS_TOKEN"))
        body = json.loads(put["data"])
        self.assertEqual(body["key_id"], "key-123")
        self.assertEqual(base64.b64decode(body["encrypted_value"]),
                         b"sealed:page-token-never-expires")
        self.assertEqual(put["headers"]["Authorization"], "Bearer pat-value")
        # Variable synced to "never"; no secret values in warnings.
        self.assertTrue(any("rotated automatically" in w for w in warnings))
        self.assertNotIn("page-token", " ".join(warnings))
        self.assertNotIn("pat-value", " ".join(warnings))

    def test_expiring_soon_exchanges_then_persists_page_token(self):
        env = dict(ENV, GH_SECRETS_PAT="pat",
                   GITHUB_REPOSITORY="o/r")
        fake = FakeGraph(days_left=3, pages=[])  # derive fails pre-refresh
        # After exchange, derivation from the fresh token finds the Page.
        original = fake.__call__
        state = {"refreshed": False}

        def opener(method, url, headers, data, timeout):
            if url.endswith("/oauth/access_token") or \
                    "/oauth/access_token?" in url:
                state["refreshed"] = True
            if state["refreshed"]:
                fake.pages = [PAGE]
            return original(method, url, headers, data, timeout)

        warnings = []
        token, health = instagram.ensure_fresh_token(
            env, "user-token", opener, warnings,
            github_opener=FakeGitHub(), sealer=fake_sealer)
        self.assertEqual(token, "page-token-never-expires")
        self.assertTrue(health["refreshed"])
        self.assertTrue(health["secret_updated"])
        self.assertTrue(any("expires in" in w for w in warnings))

    def test_expiring_without_pat_warns_run_only(self):
        warnings = []
        token, health = instagram.ensure_fresh_token(
            ENV, "user-token", FakeGraph(days_left=3, pages=[]), warnings)
        self.assertEqual(token, "fresh-user-token")
        self.assertTrue(health["refreshed"])
        self.assertFalse(health["secret_updated"])
        self.assertTrue(any("GH_SECRETS_PAT" in w for w in warnings))
        self.assertNotIn("fresh-user-token", " ".join(warnings))

    def test_expiring_without_app_credentials_warns(self):
        from datetime import datetime, timedelta, timezone
        soon = (datetime.now(timezone.utc) + timedelta(days=2)).date()
        env = {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "t",
               "IG_TOKEN_EXPIRES_AT": soon.isoformat()}
        warnings = []
        token, health = instagram.ensure_fresh_token(
            env, "t", FakeGraph(pages=[]), warnings)
        self.assertEqual(token, "t")
        self.assertTrue(any("IG_APP_ID" in w for w in warnings))

    def test_healthy_user_token_no_page_no_refresh(self):
        warnings = []
        token, health = instagram.ensure_fresh_token(
            ENV, "user-token", FakeGraph(days_left=45, pages=[]), warnings)
        self.assertEqual(token, "user-token")
        self.assertFalse(health["refreshed"])
        self.assertEqual(warnings, [])

    def test_invalid_token_warns_youtube_unaffected(self):
        warnings = []
        token, health = instagram.ensure_fresh_token(
            ENV, "dead", FakeGraph(valid=False), warnings)
        self.assertEqual(token, "dead")
        self.assertTrue(any("YouTube" in w for w in warnings))


class TestGitHubSecretUpdater(unittest.TestCase):
    def test_skipped_without_pat(self):
        result = tokens.update_github_secret(
            "IG_ACCESS_TOKEN", "v", env={}, opener=FakeGitHub(),
            sealer=fake_sealer)
        self.assertEqual(result["status"], "skipped")
        self.assertIn("GH_SECRETS_PAT", result["reason"])

    def test_failed_public_key_and_put(self):
        env = {"GH_SECRETS_PAT": "p", "GITHUB_REPOSITORY": "o/r"}
        result = tokens.update_github_secret(
            "IG_ACCESS_TOKEN", "v", env=env,
            opener=FakeGitHub(public_key_status=403), sealer=fake_sealer)
        self.assertEqual(result["status"], "failed")
        result = tokens.update_github_secret(
            "IG_ACCESS_TOKEN", "v", env=env,
            opener=FakeGitHub(put_status=422), sealer=fake_sealer)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("v", result["reason"].split()[-1])

    def test_variable_create_on_404(self):
        env = {"GH_SECRETS_PAT": "p", "GITHUB_REPOSITORY": "o/r"}
        calls = []

        def opener(method, url, headers, data, timeout):
            calls.append(method)
            return (404 if method == "PATCH" else 201), b""

        result = tokens.update_github_variable(
            "IG_TOKEN_EXPIRES_AT", "never", env=env, opener=opener)
        self.assertEqual(result["status"], "updated")
        self.assertEqual(calls, ["PATCH", "POST"])

    def test_real_sealed_box_roundtrip_if_pynacl_present(self):
        try:
            from nacl.public import PrivateKey, SealedBox
        except ImportError:
            self.skipTest("PyNaCl not installed in this environment "
                          "(pinned in requirements.txt for Actions)")
        secret_key = PrivateKey.generate()
        public_b64 = base64.b64encode(
            bytes(secret_key.public_key)).decode()
        encrypted = tokens.seal_secret_value(public_b64, "token-value")
        decrypted = SealedBox(secret_key).decrypt(
            base64.b64decode(encrypted))
        self.assertEqual(decrypted, b"token-value")


class TestPublishWithAutoUpgrade(unittest.TestCase):
    def test_publish_uses_page_token_and_reports_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "video.mp4"
            video.write_bytes(b"\0" * 500)
            env = dict(ENV, GH_SECRETS_PAT="pat",
                       GITHUB_REPOSITORY="o/r")
            fake = FakeGraph(days_left=45, pages=[PAGE])
            result = instagram.publish_reel(
                video, "Hook\n\n— " + MARKER, MARKER, env=env, opener=fake,
                poll_interval=0, sleeper=lambda _s: None,
                github_opener=FakeGitHub(), sealer=fake_sealer)
            self.assertEqual(result["status"], "published", result)
            self.assertTrue(result["token_health"]["never_expires"])
            self.assertTrue(result["token_health"]["secret_updated"])
            create = [c for c in fake.calls
                      if c["method"] == "POST"
                      and c["url"].endswith("/media")][0]
            fields = urllib.parse.parse_qs(create["data"].decode())
            self.assertEqual(fields["access_token"],
                             ["page-token-never-expires"])
            self.assertNotIn("page-token", json.dumps(result))
            self.assertNotIn("user-token", json.dumps(result))


class TestYouTubeTokenHealth(unittest.TestCase):
    GOOD = {"YOUTUBE_OAUTH_JSON": json.dumps(
        {"client_id": "c", "client_secret": "s", "refresh_token": "r"})}

    def test_healthy(self):
        result = youtube.token_health(self.GOOD, refresher=lambda info: None)
        self.assertEqual(result["status"], "healthy")
        self.assertNotIn("warning", result)

    def test_revoked_clear_warning(self):
        def refresher(info):
            raise RuntimeError("invalid_grant: Token has been expired "
                               "or revoked.")
        result = youtube.token_health(self.GOOD, refresher=refresher)
        self.assertEqual(result["status"], "revoked")
        self.assertIn("re-authorise", result["warning"])
        self.assertIn("Instagram", result["warning"])

    def test_not_configured(self):
        self.assertEqual(youtube.token_health({})["status"],
                         "not_configured")
        self.assertEqual(
            youtube.token_health({"YOUTUBE_OAUTH_JSON": "junk"})["status"],
            "not_configured")

    def test_transient_error_not_revoked(self):
        def refresher(info):
            raise OSError("network down")
        result = youtube.token_health(self.GOOD, refresher=refresher)
        self.assertEqual(result["status"], "error")


if __name__ == "__main__":
    unittest.main()
