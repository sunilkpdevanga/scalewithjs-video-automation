"""Instagram dual-platform guards (Worker E).

Covers: union safe-zone geometry (content/caption/code clear of the IG
right rail + bottom zone and YT Shorts UI), cover centre-crop survival,
IG caption contents/marker/hashtag cap, Graph API resumable upload with
a fake opener (duplicate guard -> container -> upload -> poll ->
publish), graceful skip without secrets, token-expiry reporting, and
pipeline policy (public Shorts only; IG failure never raises).
No network: every Graph call goes through the fake opener.
"""

import json
import re
import ssl
import urllib.error
import tempfile
import unittest
import urllib.parse
from datetime import date
from pathlib import Path

from scalewithtech import instagram, metadata as meta, pipeline, visuals
from scalewithtech.config import (COVER_KEY_BOX_FRACTIONS, LONG, SHORT,
                                  centre_crop_bounds, cover_key_box,
                                  variant_for_seed)
from scalewithtech.models import Scene
from scalewithtech.script import build_short
from scalewithtech.topics import all_topics

VARIANT = variant_for_seed("short|backend-cursor-pagination|2027-01-01|s0|core")
TOPIC = next(t for t in all_topics()
             if t.slug == "backend-cursor-pagination")
ENV = {"IG_USER_ID": "17841400000000000", "IG_ACCESS_TOKEN": "test-token"}
MARKER = "swt-short-backend-cursor-pagination-20270101-s0-core"


class TestUnionSafeZones(unittest.TestCase):
    def test_content_and_caption_clear_platform_ui(self):
        zone = visuals.safe_zone(SHORT)
        x0, y0, x1, y1 = zone["content"]
        # Right edge clear of IG rail (x>=886) and YT rail (x>=918).
        self.assertLessEqual(x1, int(SHORT.width * 0.80))
        self.assertLess(x1, zone["ig_right_rail_x"])
        self.assertLess(x1, int(SHORT.width * 0.85))
        # Content above caption pill; pill bottom above IG bottom zone.
        self.assertLess(y1, zone["caption_bottom"])
        self.assertLess(zone["caption_bottom"], zone["ig_bottom_y"])
        self.assertLessEqual(zone["caption_bottom"],
                             int(SHORT.height * 0.765))
        # Header lockup starts below the top UI band, content below it.
        self.assertGreater(y0, int(SHORT.height * 0.10))

    def test_caption_pill_inside_union_safe_area(self):
        zone = visuals.safe_zone(SHORT)
        for text in ("Hello premium world",
                     "Look at the WHERE clause first always",
                     "A very long caption phrase that must shrink to fit"):
            x, y, w, h = visuals.caption_bounds(SHORT, text, 1.0, VARIANT)
            self.assertGreaterEqual(x, zone["content"][0])
            self.assertLessEqual(x + w, zone["content"][2])
            self.assertGreater(y, zone["content"][3])
            self.assertEqual(y + h, zone["caption_bottom"])
            self.assertLess(y + h, zone["ig_bottom_y"])

    def test_long_form_geometry_unchanged(self):
        zone = visuals.safe_zone(LONG)
        self.assertEqual(zone["caption_bottom"], int(LONG.height * 0.90))
        x, y, w, h = visuals.caption_bounds(LONG, "Hello premium world",
                                            visuals.spec_scale(LONG), VARIANT)
        self.assertEqual(y + h, int(LONG.height * 0.90))

    def test_code_lines_respect_safe_right_margin(self):
        # The clipped-code regression: longest SQL line must end inside
        # the panel with the reserved right pad, panel inside safe area.
        zone = visuals.safe_zone(SHORT)
        x0, _y0, x1, y1 = zone["content"]
        prep = visuals.prepare_code(TOPIC.code, (x0, 600, x1, y1), 1.0,
                                    VARIANT, "cursor-pagination.sql")
        self.assertEqual(prep["panel_x"] + prep["panel"].width, x1)
        for line in prep["lines"]:
            self.assertLessEqual(line["text_end_x"],
                                 x1 - prep["right_pad"] + 1, line["text"])
        longest = max(prep["lines"], key=lambda ln: ln["text_end_x"])
        self.assertIn("DESC", longest["text"])

    def test_cta_elements_inside_content_box(self):
        scene = Scene("cta", "ScaleWithTech Daily", "n",
                      body="Tech, explained clearly.",
                      bullets=("Cursor encodes sort key",
                               "Pages stay consistent",
                               "Sort by unique columns"))
        animator = visuals.make_animator(scene, SHORT, TOPIC, 5, 6, 8.0,
                                         VARIANT)
        x0, _y0, x1, y1 = animator.content
        for el in animator.elements:
            # Word sprites carry a transparent glow pad; the glyph box
            # (word_x/word_w) is what must stay inside the safe area.
            right = (el["word_x"] + el["word_w"] if "word_w" in el
                     else el["x"] + el["sprite"].width)
            self.assertGreaterEqual(el["x"], x0 - 40, el)
            self.assertLessEqual(right, x1 + 1, el)
            self.assertLessEqual(el["y"] + el["sprite"].height, y1 + 1, el)


class TestCoverCentreCrop(unittest.TestCase):
    def test_key_box_inside_grid_and_feed_crops(self):
        kx0, ky0, kx1, ky1 = cover_key_box(1080, 1920)
        for ratio in ((1, 1), (4, 5)):
            cx0, cy0, cx1, cy1 = centre_crop_bounds(1080, 1920, *ratio)
            self.assertGreaterEqual(kx0, cx0, ratio)
            self.assertGreaterEqual(ky0, cy0, ratio)
            self.assertLessEqual(kx1, cx1, ratio)
            self.assertLessEqual(ky1, cy1, ratio)
        # Also inside the union-safe right edge for Reel playback.
        self.assertLessEqual(kx1, int(1080 * 0.80))
        self.assertEqual(COVER_KEY_BOX_FRACTIONS[2], 0.80)

    def test_centre_crop_bounds_math(self):
        self.assertEqual(centre_crop_bounds(1080, 1920, 1, 1),
                         (0, 420, 1080, 1500))
        self.assertEqual(centre_crop_bounds(1080, 1920, 4, 5),
                         (0, 285, 1080, 1635))

    def test_cover_renders_at_master_size(self):
        cover = visuals.render_thumbnail(
            TOPIC, SHORT, "Stop Skipping Rows: Cursor Pagination", VARIANT)
        self.assertEqual(cover.size, (2160, 3840))


class TestInstagramCaption(unittest.TestCase):
    def setUp(self):
        self.data = meta.build_metadata(build_short(TOPIC), TOPIC,
                                        date(2027, 1, 1), slot=0)
        self.caption = self.data["instagram_caption"]

    def test_caption_structure(self):
        lines = self.caption.splitlines()
        self.assertTrue(lines[0])                      # hook first line
        self.assertNotIn("#Shorts", lines[0])
        self.assertIn("•", self.caption)               # value bullets
        self.assertIn("Comment 1, 2 or 3", self.caption)
        self.assertIn("@scalewithtech.daily", self.caption)
        self.assertIn("@ScaleWithTech", self.caption)  # YouTube mention
        self.assertIn("subscribe on youtube", self.caption.lower())
        self.assertIn("scalewithtech.pages.dev", self.caption)

    def test_marker_embedded_for_duplicate_guard(self):
        self.assertIn(self.data["marker"], self.caption)
        self.assertEqual(self.data["marker"], MARKER)

    def test_hashtag_cap_and_relevance(self):
        tags = re.findall(r"#\w+", self.caption)
        self.assertLessEqual(len(tags), 5)
        self.assertEqual(len(tags), len(self.data["instagram_hashtags"]))
        self.assertIn("#ScaleWithTech", tags)
        self.assertTrue(any(t.lower() in ("#backend", "#pagination",
                                          "#cursors", "#databases")
                            for t in tags))
        self.assertLessEqual(len(self.caption), 2200)

    def test_short_cta_subscribe_primary_instagram_secondary(self):
        script = build_short(TOPIC)
        cta = script.scenes[-1]
        self.assertEqual(cta.kind, "cta")
        self.assertIn("Comment 1 ", cta.narration)
        self.assertIn("Subscribe to ScaleWithTech", cta.narration)
        self.assertIn("scalewithtech.pages.dev", cta.body)
        self.assertIn("Instagram: scalewithtech.daily", cta.body)


class FakeGraph:
    """Scripted Graph API fake: records calls, replies by route."""

    def __init__(self, *, recent=None, status_sequence=("FINISHED",),
                 error_on=None):
        self.calls = []
        self.recent = recent or []
        self.status_sequence = list(status_sequence)
        self.error_on = error_on or {}   # route -> (status, payload)

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append({"method": method, "url": url,
                           "headers": dict(headers), "data": data})
        route = self._route(method, url)
        if route in self.error_on:
            status, payload = self.error_on[route]
            return status, json.dumps(payload).encode()
        if route == "media_list":
            return 200, json.dumps({"data": self.recent}).encode()
        if route == "create_container":
            return 200, json.dumps({
                "id": "container-1",
                "uri": "https://rupload.facebook.com/ig-api-upload/"
                       "v23.0/container-1?sig=fake"}).encode()
        if route == "upload":
            return 200, json.dumps({"success": True}).encode()
        if route == "poll":
            code = (self.status_sequence.pop(0)
                    if self.status_sequence else "FINISHED")
            return 200, json.dumps({"status_code": code,
                                    "status": code}).encode()
        if route == "publish":
            return 200, json.dumps({"id": "media-99"}).encode()
        if route == "me":
            return 200, json.dumps({"id": "page-or-user-1",
                                    "name": "ScaleWithTech"}).encode()
        if route == "accounts":
            return 200, json.dumps({"data": []}).encode()
        if route == "debug_token":
            import time as _time
            return 200, json.dumps({"data": {
                "is_valid": True, "type": "USER",
                "expires_at": int(_time.time()) + 3 * 86400}}).encode()
        if route == "refresh":
            return 200, json.dumps({"access_token": "fresh-token",
                                    "expires_in": 5184000}).encode()
        if route == "permalink":
            return 200, json.dumps(
                {"permalink": "https://www.instagram.com/reel/ABC/"}).encode()
        return 404, json.dumps({"error": {"message": "no route",
                                          "code": 100}}).encode()

    @staticmethod
    def _route(method, url):
        path = urllib.parse.urlparse(url).path
        if "rupload.facebook.com" in url:
            return "upload"
        if path.endswith("/oauth/access_token"):
            return "refresh"
        if path.endswith("/debug_token"):
            return "debug_token"
        if path.endswith("/me/accounts"):
            return "accounts"
        if path.endswith("/me"):
            return "me"
        if path.endswith("/media_publish"):
            return "publish"
        if path.endswith("/media"):
            return "media_list" if method == "GET" else "create_container"
        if path.endswith("/container-1"):
            return "poll"
        if path.endswith("/media-99"):
            return "permalink"
        return "unknown"

    def routes(self):
        return [self._route(c["method"], c["url"]) for c in self.calls]


class TestPublishReel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "video.mp4"
        self.video.write_bytes(b"\0" * 1000)
        self.caption = "Hook line\n\n— " + MARKER

    def tearDown(self):
        self.tmp.cleanup()

    def test_skip_when_secrets_absent(self):
        for env in ({}, {"IG_USER_ID": "123"}, {"IG_ACCESS_TOKEN": "x"}):
            result = instagram.publish_reel(self.video, self.caption,
                                            MARKER, env=env,
                                            opener=FakeGraph())
            self.assertEqual(result["status"], "skipped")
            self.assertIn("IG_", result["reason"])

    def test_duplicate_guard_skips(self):
        fake = FakeGraph(recent=[
            {"id": "old-1", "caption": f"earlier post\n— {MARKER}",
             "permalink": "https://www.instagram.com/reel/OLD/"}])
        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=ENV, opener=fake)
        self.assertEqual(result["status"], "skipped")
        self.assertTrue(result["duplicate"])
        self.assertEqual(result["media_id"], "old-1")
        # Health check + Page-token derivation attempt, then the scan;
        # nothing uploaded.
        self.assertEqual(fake.routes(), ["me", "accounts", "media_list"])

    def test_happy_path_sequence(self):
        fake = FakeGraph(status_sequence=("IN_PROGRESS", "FINISHED"))
        result = instagram.publish_reel(
            self.video, self.caption, MARKER, env=ENV, opener=fake,
            chunk_size=400, poll_interval=0, sleeper=lambda _s: None)
        self.assertEqual(result["status"], "published", result)
        self.assertEqual(result["media_id"], "media-99")
        self.assertEqual(result["permalink"],
                         "https://www.instagram.com/reel/ABC/")
        self.assertEqual(fake.routes(),
                         ["me", "accounts", "media_list", "create_container",
                          "upload", "upload", "upload",   # 1000B / 400B
                          "poll", "poll", "publish", "permalink"])
        create = urllib.parse.parse_qs(
            fake.calls[3]["data"].decode())
        self.assertEqual(create["media_type"], ["REELS"])
        self.assertEqual(create["upload_type"], ["resumable"])
        self.assertIn(MARKER, create["caption"][0])
        self.assertNotIn("cover_url", create)  # none available -> skipped
        uploads = [c for c in fake.calls
                   if FakeGraph._route(c["method"], c["url"]) == "upload"]
        self.assertEqual([c["headers"]["offset"] for c in uploads],
                         ["0", "400", "800"])
        self.assertTrue(all(c["headers"]["file_size"] == "1000"
                            for c in uploads))
        self.assertTrue(all(c["headers"]["Authorization"]
                            == "OAuth test-token" for c in uploads))
        # Token never leaks into the result.
        self.assertNotIn("test-token", json.dumps(result))

    def test_cover_url_only_when_public_https(self):
        fake = FakeGraph()
        instagram.publish_reel(self.video, self.caption, MARKER, env=ENV,
                               opener=fake,
                               cover_url="https://example.com/cover.jpg",
                               poll_interval=0, sleeper=lambda _s: None)
        create = urllib.parse.parse_qs(fake.calls[3]["data"].decode())
        self.assertEqual(create["cover_url"],
                         ["https://example.com/cover.jpg"])
        fake = FakeGraph()
        instagram.publish_reel(self.video, self.caption, MARKER, env=ENV,
                               opener=fake, cover_url="output/reel-cover.jpg",
                               poll_interval=0, sleeper=lambda _s: None)
        create = urllib.parse.parse_qs(fake.calls[3]["data"].decode())
        self.assertNotIn("cover_url", create)

    def test_token_expiry_clear_message_no_raise(self):
        fake = FakeGraph(error_on={"media_list": (400, {"error": {
            "message": "Error validating access token: Session has expired",
            "code": 190, "error_subcode": 463}})})
        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=ENV, opener=fake)
        self.assertEqual(result["status"], "failed")
        self.assertIn("expired", result["reason"])
        self.assertIn("IG_ACCESS_TOKEN", result["reason"])
        self.assertNotIn("test-token", result["reason"])

    def test_container_error_and_network_failure_never_raise(self):
        fake = FakeGraph(status_sequence=("ERROR",))
        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=ENV, opener=fake,
                                        poll_interval=0,
                                        sleeper=lambda _s: None)
        self.assertEqual(result["status"], "failed")
        self.assertIn("container", result["reason"])

        def boom(*_args):
            raise OSError("network down")

        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=ENV, opener=boom)
        self.assertEqual(result["status"], "failed")
        self.assertIn("network down", result["reason"])

    def test_token_expiry_warning_and_refresh_attempt(self):
        from datetime import datetime, timedelta, timezone
        soon = (datetime.now(timezone.utc) + timedelta(days=3)).date()
        env = dict(ENV, IG_TOKEN_EXPIRES_AT=soon.isoformat(),
                   IG_APP_ID="app-1", IG_APP_SECRET="secret-1")
        fake = FakeGraph()
        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=env, opener=fake,
                                        poll_interval=0,
                                        sleeper=lambda _s: None)
        self.assertEqual(result["status"], "published", result)
        self.assertLessEqual(result["token_days_left"], 60)
        self.assertTrue(any("expires in" in w
                            for w in result["warnings"]))
        self.assertTrue(any("this run only" in w
                            for w in result["warnings"]))
        self.assertEqual(fake.routes()[:4],
                         ["debug_token", "accounts", "refresh", "accounts"])
        self.assertTrue(result["token_health"]["refreshed"])
        # Fresh token used for the rest of the run; secrets never leak.
        create = urllib.parse.parse_qs(fake.calls[5]["data"].decode())
        self.assertEqual(create["access_token"], ["fresh-token"])
        self.assertNotIn("fresh-token", json.dumps(result))
        self.assertNotIn("secret-1", json.dumps(result))

    def test_token_expiry_warning_without_app_credentials(self):
        from datetime import datetime, timedelta, timezone
        soon = (datetime.now(timezone.utc) + timedelta(days=2)).date()
        env = dict(ENV, IG_TOKEN_EXPIRES_AT=soon.isoformat())
        fake = FakeGraph()
        result = instagram.publish_reel(self.video, self.caption, MARKER,
                                        env=env, opener=fake,
                                        poll_interval=0,
                                        sleeper=lambda _s: None)
        self.assertEqual(result["status"], "published")
        self.assertTrue(result["warnings"])
        self.assertNotIn("refresh", fake.routes())

    def test_missing_video_fails_soft(self):
        result = instagram.publish_reel(Path(self.tmp.name) / "nope.mp4",
                                        self.caption, MARKER, env=ENV,
                                        opener=FakeGraph())
        self.assertEqual(result["status"], "failed")


class TestPipelinePolicy(unittest.TestCase):
    def setUp(self):
        self.meta = {"instagram_caption": "cap", "marker": MARKER}
        self.video = Path("video.mp4")
        self.calls = []

    def fake_publisher(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return {"platform": "instagram", "status": "published",
                "reason": "ok", "media_id": "m1"}

    def test_private_and_unlisted_skip_instagram(self):
        for visibility in ("private", "unlisted"):
            result = pipeline.instagram_step(
                "short", visibility, "published", self.video, self.meta,
                publisher=self.fake_publisher, env=ENV)
            self.assertEqual(result["status"], "skipped", visibility)
            self.assertIn("public", result["reason"])
        self.assertEqual(self.calls, [])

    def test_no_publish_and_long_form_skip(self):
        self.assertEqual(pipeline.instagram_step(
            "short", None, "not_published", self.video, self.meta,
            publisher=self.fake_publisher, env=ENV)["status"], "skipped")
        self.assertEqual(pipeline.instagram_step(
            "long", "public", "published", self.video, self.meta,
            publisher=self.fake_publisher, env=ENV)["status"], "skipped")
        self.assertEqual(self.calls, [])

    def test_public_short_publishes_even_if_youtube_quota_deferred(self):
        result = pipeline.instagram_step(
            "short", "public", "quota_deferred", self.video, self.meta,
            publisher=self.fake_publisher, env=ENV)
        self.assertEqual(result["status"], "published")
        self.assertEqual(len(self.calls), 1)

    def test_youtube_duplicate_refusal_holds_instagram(self):
        result = pipeline.instagram_step(
            "short", "public", "duplicate_refused", self.video, self.meta,
            publisher=self.fake_publisher, env=ENV)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(self.calls, [])

    def test_instagram_failure_does_not_raise(self):
        def exploding(*_args, **_kwargs):
            raise RuntimeError("graph exploded")

        result = pipeline.instagram_step(
            "short", "public", "published", self.video, self.meta,
            publisher=exploding, env=ENV)
        self.assertEqual(result["status"], "failed")
        self.assertIn("graph exploded", result["reason"])


class TestUploadBinaryRegression(unittest.TestCase):
    """32MiB stall: success replies carry no offset; >4 chunks must pass."""

    def _run(self, payloads, size=1000, chunk=100):
        import tempfile
        calls=[]
        seq=list(payloads)
        def opener(method,url,headers,data,timeout):
            calls.append((int(headers["offset"]),len(data),
                          headers.get("Content-Length")))
            item=seq.pop(0) if seq else {"success":True}
            if isinstance(item,Exception): raise item
            return 200,json.dumps(item).encode()
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"v.mp4";f.write_bytes(b"\0"*size)
            instagram._upload_binary(opener,"https://rupload/x","t",f,chunk,
                                     sleeper=lambda _s:None)
        return calls

    def test_many_chunks_no_offset_in_success(self):
        calls=self._run([{"success":True}]*10)
        self.assertEqual([c[0] for c in calls],list(range(0,1000,100)))
        self.assertTrue(all(c[2] is None for c in calls))  # no explicit Content-Length

    def test_string_server_offset_resumes(self):
        calls=self._run([{"offset":"250"}])
        self.assertEqual(calls[1][0],250)

    def test_transient_error_retries_same_chunk(self):
        calls=self._run([ConnectionError("reset")])
        self.assertEqual([c[0] for c in calls[:2]],[0,0])

    def test_explicit_stall_retries_then_raises(self):
        with self.assertRaises(RuntimeError):
            self._run([{"offset":0}]*10)


class FlakyGraph(FakeGraph):
    """FakeGraph that raises a transient SSL EOF on chosen routes first."""

    def __init__(self, fail_route, fail_times=2, exc_factory=None, **kw):
        super().__init__(**kw)
        self.fail_route = fail_route
        self.remaining = fail_times
        self.exc_factory = exc_factory or (lambda: urllib.error.URLError(
            ssl.SSLEOFError("EOF occurred in violation of protocol")))

    def __call__(self, method, url, headers, data, timeout):
        route = self._route(method, url)
        if route == self.fail_route and self.remaining > 0:
            self.remaining -= 1
            self.calls.append({"method": method, "url": url,
                               "headers": dict(headers), "data": data})
            raise self.exc_factory()
        return super().__call__(method, url, headers, data, timeout)


class TestTransientRetry(unittest.TestCase):
    """One SSL EOF anywhere must not kill the Reel (2027-01-01 failure)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "video.mp4"
        self.video.write_bytes(b"\0" * 1000)
        self.caption = "Hook line\n\n— " + MARKER
        self.sleeps = []

    def tearDown(self):
        self.tmp.cleanup()

    def publish(self, fake, env=ENV):
        return instagram.publish_reel(
            self.video, self.caption, MARKER, env=env, opener=fake,
            chunk_size=400, poll_interval=0,
            sleeper=self.sleeps.append)

    def test_ssl_eof_retried_on_every_step(self):
        for route in ("me", "accounts", "media_list", "create_container",
                      "upload", "poll", "publish", "permalink"):
            with self.subTest(route=route):
                self.sleeps = []
                fake = FlakyGraph(route, fail_times=2)
                result = self.publish(fake)
                self.assertEqual(result["status"], "published", result)
                self.assertEqual(fake.routes().count(route),
                                 3 if route != "upload" else 5)
                # Exponential backoff before each retry.
                self.assertIn(2.0, self.sleeps)
                self.assertIn(4.0, self.sleeps)

    def test_publish_eof_adopts_already_live_reel(self):
        # Meta processed media_publish but the response died: the retry
        # path must spot the marker live and NOT publish a second time.
        class ProcessedThenEof(FakeGraph):
            def __call__(self, method, url, headers, data, timeout):
                if self._route(method, url) == "publish" and not self.recent:
                    self.calls.append({"method": method, "url": url,
                                       "headers": dict(headers),
                                       "data": data})
                    self.recent = [{
                        "id": "media-live",
                        "caption": "post\n— " + MARKER,
                        "permalink": "https://www.instagram.com/reel/LIVE/"}]
                    raise urllib.error.URLError(ssl.SSLEOFError("EOF"))
                return super().__call__(method, url, headers, data, timeout)

        fake = ProcessedThenEof()
        result = self.publish(fake)
        self.assertEqual(result["status"], "published", result)
        self.assertEqual(result["media_id"], "media-live")
        self.assertEqual(fake.routes().count("publish"), 1)

    def test_exhausted_transient_fails_soft_after_retries(self):
        fake = FlakyGraph("create_container", fail_times=99)
        result = self.publish(fake)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(fake.routes().count("create_container"),
                         instagram.TRANSIENT_RETRIES + 1)
        self.assertEqual(self.sleeps, [2.0, 4.0, 8.0])

    def test_non_transient_graph_error_not_retried(self):
        fake = FakeGraph(error_on={"create_container": (400, {"error": {
            "message": "bad param", "code": 100}})})
        result = self.publish(fake)
        self.assertEqual(result["status"], "failed")
        # 400 triggers exactly one minimal/single-shot fallback attempt
        self.assertEqual(fake.routes().count("create_container"), 2)
        self.assertEqual(self.sleeps, [])

    def test_5xx_and_429_retried(self):
        for status in (500, 503, 429):
            with self.subTest(status=status):
                self.sleeps = []
                fake = FakeGraph()
                calls = {"n": 0}
                real = fake.__call__

                def opener(method, url, headers, data, timeout,
                           _real=real, _calls=calls, _status=status):
                    if (FakeGraph._route(method, url) == "create_container"
                            and _calls["n"] < 1):
                        _calls["n"] += 1
                        fake.calls.append({"method": method, "url": url,
                                           "headers": dict(headers),
                                           "data": data})
                        return _status, json.dumps(
                            {"error": {"message": "oops",
                                       "code": 1}}).encode()
                    return _real(method, url, headers, data, timeout)

                result = instagram.publish_reel(
                    self.video, self.caption, MARKER, env=ENV,
                    opener=opener, poll_interval=0,
                    sleeper=self.sleeps.append)
                self.assertEqual(result["status"], "published", result)

    def test_is_transient_classification(self):
        t = instagram._is_transient
        self.assertTrue(t(urllib.error.URLError(
            ssl.SSLEOFError("EOF occurred in violation of protocol"))))
        self.assertTrue(t(ssl.SSLEOFError("eof")))
        self.assertTrue(t(ConnectionResetError("reset")))
        self.assertTrue(t(TimeoutError("slow")))
        self.assertFalse(t(ssl.SSLCertVerificationError("bad cert")))
        self.assertFalse(t(urllib.error.URLError(
            ssl.SSLCertVerificationError("bad cert"))))
        self.assertFalse(t(OSError("network down")))
        self.assertFalse(t(ValueError("nope")))

    def test_upload_chunk_eof_and_5xx_retry_4xx_raises(self):
        calls = []
        seq = [urllib.error.URLError(ssl.SSLEOFError("EOF")),
               (503, b'{"error":{"message":"oops","code":1}}'),
               (200, b'{"success":true}')]

        def opener(method, url, headers, data, timeout):
            calls.append(int(headers["offset"]))
            item = seq.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        sleeps = []
        instagram._upload_binary(opener, "https://rupload/x", "t",
                                 self.video, 1000, sleeper=sleeps.append)
        self.assertEqual(calls, [0, 0, 0])
        self.assertEqual(sleeps, [2.0, 4.0])

        calls.clear()

        def bad(method, url, headers, data, timeout):
            calls.append(1)
            return 400, b'{"error":{"message":"bad","code":100}}'

        with self.assertRaises(instagram._GraphError):
            instagram._upload_binary(bad, "https://rupload/x", "t",
                                     self.video, 1000,
                                     sleeper=lambda _s: None)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()


class TestRupload400Fallback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "video.mp4"
        self.video.write_bytes(b"\0" * 1000)
        self.caption = "Hook\n\n— " + MARKER

    def tearDown(self):
        self.tmp.cleanup()

    def test_headers_match_meta_curl_and_no_share_to_feed(self):
        fake = FakeGraph()
        result = instagram.publish_reel(
            self.video, self.caption, MARKER, env=ENV, opener=fake,
            chunk_size=400, poll_interval=0, sleeper=lambda _s: None)
        self.assertEqual(result["status"], "published", result)
        create = urllib.parse.parse_qs(fake.calls[3]["data"].decode())
        self.assertNotIn("share_to_feed", create)
        for call in fake.calls:
            if FakeGraph._route(call["method"], call["url"]) == "upload":
                self.assertEqual(set(call["headers"]),
                                 {"Authorization", "offset", "file_size"})

    def test_upload_400_falls_back_single_shot_minimal_caption(self):
        class FailFirstUpload(FakeGraph):
            def __call__(self, method, url, headers, data, timeout):
                if (self._route(method, url) == "upload"
                        and not getattr(self, "failed", False)):
                    self.failed = True
                    self.calls.append({"method": method, "url": url,
                                       "headers": dict(headers),
                                       "data": data})
                    return 400, json.dumps({"error": {
                        "message": "unknown", "fbtrace_id": "trace-1"}}).encode(), {"x-fb-trace-id": "trace-1"}
                return super().__call__(method, url, headers, data, timeout)
        fake = FailFirstUpload()
        result = instagram.publish_reel(
            self.video, self.caption, MARKER, env=ENV, opener=fake,
            chunk_size=400, poll_interval=0, sleeper=lambda _s: None)
        self.assertEqual(result["status"], "published", result)
        creates = [c for c in fake.calls
                   if FakeGraph._route(c["method"], c["url"]) == "create_container"]
        self.assertEqual(len(creates), 2)
        second = urllib.parse.parse_qs(creates[1]["data"].decode())
        self.assertIn(MARKER, second["caption"][0])
        self.assertNotIn("Hook", second["caption"][0])
        uploads = [c for c in fake.calls
                   if FakeGraph._route(c["method"], c["url"]) == "upload"]
        # failed chunk, then one single-shot POST of the whole file
        self.assertEqual(len(uploads[-1]["data"]), 1000)
        self.assertEqual(uploads[-1]["headers"]["offset"], "0")

    def test_400_diagnostics_carry_fbtrace_and_raw(self):
        fake = FakeGraph(error_on={"create_container": (400, {"error": {
            "message": "bad param", "error_user_title": "Invalid",
            "error_user_msg": "fix it", "fbtrace_id": "trace-9"}})})
        # both attempts 400 -> failed with diagnostics
        result = instagram.publish_reel(
            self.video, self.caption, MARKER, env=ENV, opener=fake,
            poll_interval=0, sleeper=lambda _s: None)
        self.assertEqual(result["status"], "failed")
        self.assertIn("fbtrace_id=trace-9", result["reason"])
        self.assertEqual(result["diagnostics"]["fbtrace_id"], "trace-9")
        self.assertEqual(result["diagnostics"]["error_user_title"], "Invalid")
        self.assertIn("bad param", result["diagnostics"]["raw_excerpt"])
