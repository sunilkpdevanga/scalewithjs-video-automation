"""Automatic category playlists: mapping, create/reuse, dedupe, fail-soft."""

import unittest

from scalewithtech import notify, pipeline, youtube


class _Req:
    def __init__(self, fn):
        self._fn = fn

    def execute(self):
        return self._fn()


class FakeYouTube:
    """Minimal Data API v3 fake: playlists + playlistItems."""

    def __init__(self, existing=None, members=None, fail_insert=False,
                 fail_list=False):
        self.existing = dict(existing or {})      # title -> id
        self.members = {k: set(v) for k, v in (members or {}).items()}
        self.fail_insert = fail_insert
        self.fail_list = fail_list
        self.created = []                          # (title, body)
        self.inserted = []                         # (playlist_id, video_id)
        self.list_calls = 0
        self._next = 1

    # -- playlists resource
    def playlists(self):
        outer = self

        class _Playlists:
            def list(self, part=None, mine=None, maxResults=None,
                     pageToken=None):
                def run():
                    outer.list_calls += 1
                    if outer.fail_list:
                        raise RuntimeError("api down")
                    assert mine is True
                    return {"items": [
                        {"id": pid, "snippet": {"title": title}}
                        for title, pid in outer.existing.items()]}
                return _Req(run)

            def insert(self, part=None, body=None):
                def run():
                    if outer.fail_insert:
                        raise RuntimeError("quotaExceeded")
                    title = body["snippet"]["title"]
                    pid = f"PL{outer._next}"
                    outer._next += 1
                    outer.existing[title] = pid
                    outer.created.append((title, body))
                    return {"id": pid}
                return _Req(run)

        return _Playlists()

    # -- playlistItems resource
    def playlistItems(self):
        outer = self

        class _Items:
            def list(self, part=None, playlistId=None, videoId=None,
                     maxResults=None, pageToken=None):
                def run():
                    if videoId in outer.members.get(playlistId, set()):
                        return {"items": [{"id": "item1"}]}
                    return {"items": []}
                return _Req(run)

            def insert(self, part=None, body=None):
                def run():
                    if outer.fail_insert:
                        raise RuntimeError("quotaExceeded")
                    snippet = body["snippet"]
                    pid = snippet["playlistId"]
                    vid = snippet["resourceId"]["videoId"]
                    assert snippet["resourceId"]["kind"] == "youtube#video"
                    outer.members.setdefault(pid, set()).add(vid)
                    outer.inserted.append((pid, vid))
                    return {"id": "new-item"}
                return _Req(run)

        return _Items()


class TestPlaylistMapping(unittest.TestCase):
    def test_all_pillars_covered(self):
        pillars = {
            "JavaScript", "TypeScript", "React", "Next.js", "Node.js",
            "Backend", "Databases", "APIs", "Security", "Testing",
            "Browser & Performance", "DevOps & Cloud", "System Design",
            "AI Engineering", "Career", "Tech Facts",
            "Microfrontends", "Microservices",
            # Curiosity long-form category (topics.CURIOSITY_CATEGORY).
            "Tech Curiosity"}
        self.assertEqual(set(youtube.PLAYLIST_BY_CATEGORY), pillars)

    def test_grouping(self):
        self.assertEqual(
            youtube.playlist_titles_for("long", "JavaScript"),
            ["JavaScript | ScaleWithTech"])
        self.assertEqual(
            youtube.playlist_titles_for("long", "React"),
            ["React | ScaleWithTech"])
        for cat in ("Node.js", "Backend", "APIs"):
            self.assertEqual(
                youtube.playlist_titles_for("long", cat),
                ["Node.js & Backend | ScaleWithTech"])
        self.assertEqual(
            youtube.playlist_titles_for("long", "System Design"),
            ["System Design | ScaleWithTech"])
        self.assertEqual(
            youtube.playlist_titles_for("long", "AI Engineering"),
            ["AI Engineering | ScaleWithTech"])

    def test_curiosity_long_gets_tech_curiosity_playlist(self):
        self.assertEqual(
            youtube.playlist_titles_for("long", "Tech Curiosity"),
            ["Tech Curiosity | ScaleWithTech"])
        desc = youtube.playlist_description(
            "Tech Curiosity | ScaleWithTech")
        self.assertIn("Tech Curiosity, Explained", desc)
        # Curiosity Shorts still file under Shorts only.
        self.assertEqual(
            youtube.playlist_titles_for("short", "Tech Curiosity"),
            ["Shorts | ScaleWithTech"])

    def test_coding_demo_gets_both_playlists(self):
        self.assertEqual(
            youtube.playlist_titles_for("long", "Security",
                                        is_coding_demo=True),
            ["Security | ScaleWithTech", "Coding Demos | ScaleWithTech"])

    def test_short_goes_to_shorts_playlist_only(self):
        self.assertEqual(
            youtube.playlist_titles_for("short", "React",
                                        is_coding_demo=True),
            ["Shorts | ScaleWithTech"])

    def test_unknown_category_falls_back(self):
        self.assertEqual(youtube.playlist_titles_for("long", "Rust"),
                         ["Tech Lessons | ScaleWithTech"])
        self.assertEqual(youtube.playlist_titles_for("long", None),
                         ["Tech Lessons | ScaleWithTech"])

    def test_description_has_channel_and_website(self):
        desc = youtube.playlist_description("React | ScaleWithTech")
        self.assertIn("React", desc)
        self.assertIn("@ScaleWithTech", desc)
        self.assertIn("scalewithtech.pages.dev", desc)


class TestAddToPlaylists(unittest.TestCase):
    def test_creates_playlist_then_adds(self):
        fake = FakeYouTube()
        result = youtube.add_video_to_playlists(
            "vid1", "long", category="React", service=fake, env={})
        self.assertEqual(result["status"], "added")
        entry = result["playlists"][0]
        self.assertEqual(entry["status"], "created_and_added")
        self.assertEqual(entry["title"], "React | ScaleWithTech")
        self.assertIn("youtube.com/playlist?list=", entry["url"])
        title, body = fake.created[0]
        self.assertEqual(body["status"]["privacyStatus"], "public")
        self.assertIn("scalewithtech.pages.dev",
                      body["snippet"]["description"])
        self.assertEqual(fake.inserted, [(entry["playlist_id"], "vid1")])
        # 1 list + 50 create + 1 dedupe check + 50 insert
        self.assertEqual(result["quota_estimate"], 101)  # no dup-check on new playlist

    def test_reuses_existing_playlist_case_insensitive(self):
        fake = FakeYouTube(existing={"react | scalewithtech": "PLexisting"})
        result = youtube.add_video_to_playlists(
            "vid2", "long", category="React", service=fake, env={})
        self.assertEqual(result["playlists"][0]["status"], "added")
        self.assertEqual(result["playlists"][0]["playlist_id"], "PLexisting")
        self.assertEqual(fake.created, [])
        self.assertEqual(result["quota_estimate"], 52)

    def test_already_present_no_duplicate_insert(self):
        fake = FakeYouTube(
            existing={"JavaScript | ScaleWithTech": "PLjs"},
            members={"PLjs": {"vid3"}})
        result = youtube.add_video_to_playlists(
            "vid3", "long", category="JavaScript", service=fake, env={})
        self.assertEqual(result["status"], "added")
        self.assertEqual(result["playlists"][0]["status"], "already_present")
        self.assertEqual(fake.inserted, [])

    def test_coding_demo_two_playlists_one_list_call(self):
        fake = FakeYouTube()
        result = youtube.add_video_to_playlists(
            "vid4", "long", category="Security", is_coding_demo=True,
            service=fake, env={})
        self.assertEqual([e["title"] for e in result["playlists"]],
                         ["Security | ScaleWithTech",
                          "Coding Demos | ScaleWithTech"])
        self.assertEqual(fake.list_calls, 1)
        self.assertEqual(len(fake.inserted), 2)

    def test_cache_shared_within_run(self):
        fake = FakeYouTube()
        cache: dict = {}
        youtube.add_video_to_playlists("v1", "short", service=fake,
                                       env={}, cache=cache)
        result = youtube.add_video_to_playlists(
            "v2", "short", service=fake, env={}, cache=cache)
        self.assertEqual(fake.list_calls, 1)  # listed once per run
        self.assertEqual(len(fake.created), 1)
        self.assertEqual(result["playlists"][0]["status"], "added")

    def test_insert_failure_is_fail_soft(self):
        fake = FakeYouTube(existing={"React | ScaleWithTech": "PLr"},
                           fail_insert=True)
        result = youtube.add_video_to_playlists(
            "vid5", "long", category="React", service=fake, env={})
        self.assertEqual(result["status"], "failed")
        self.assertIn("quota", result["playlists"][0]["error"].lower())

    def test_list_failure_is_fail_soft(self):
        fake = FakeYouTube(fail_list=True)
        result = youtube.add_video_to_playlists(
            "vid6", "long", category="React", service=fake, env={})
        self.assertEqual(result["status"], "failed")
        self.assertIn("api down", result["reason"])

    def test_partial_failure(self):
        fake = FakeYouTube(existing={"Security | ScaleWithTech": "PLs"})

        real_insert = fake.playlists().insert

        def flaky_insert(part=None, body=None):
            if "Coding Demos" in body["snippet"]["title"]:
                return _Req(lambda: (_ for _ in ()).throw(
                    RuntimeError("boom")))
            return real_insert(part=part, body=body)

        fake.playlists = lambda: type(
            "P", (), {"list": lambda self, **kw: _Req(lambda: {"items": [
                {"id": "PLs",
                 "snippet": {"title": "Security | ScaleWithTech"}}]}),
                      "insert": lambda self, **kw: flaky_insert(**kw)})()
        result = youtube.add_video_to_playlists(
            "vid7", "long", category="Security", is_coding_demo=True,
            service=fake, env={})
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["playlists"][0]["status"], "added")
        self.assertEqual(result["playlists"][1]["status"], "failed")

    def test_env_opt_outs(self):
        fake = FakeYouTube()
        result = youtube.add_video_to_playlists(
            "v", "long", category="React", service=fake,
            env={"SWT_PLAYLISTS": "0"})
        self.assertEqual(result["status"], "skipped")
        result = youtube.add_video_to_playlists(
            "v", "short", service=fake, env={"SWT_SHORTS_PLAYLIST": "off"})
        self.assertEqual(result["status"], "skipped")
        # Long-form unaffected by the Shorts opt-out.
        result = youtube.add_video_to_playlists(
            "v", "long", category="React", service=fake,
            env={"SWT_SHORTS_PLAYLIST": "off"})
        self.assertEqual(result["status"], "added")

    def test_no_video_id_skipped(self):
        result = youtube.add_video_to_playlists(
            "", "long", category="React", service=FakeYouTube(), env={})
        self.assertEqual(result["status"], "skipped")


class TestPlaylistStepPolicy(unittest.TestCase):
    def _adder(self, calls):
        def add(video_id, fmt, category=None, is_coding_demo=False,
                env=None):
            calls.append((video_id, fmt, category, is_coding_demo))
            return {"status": "added", "playlists": []}
        return add

    def test_public_published_long_is_filed(self):
        calls = []
        result = pipeline.playlist_step(
            "long", "public", "published", "vid9", "React",
            adder=self._adder(calls))
        self.assertEqual(result["status"], "added")
        self.assertEqual(calls, [("vid9", "long", "React", False)])

    def test_private_and_unpublished_are_skipped(self):
        calls = []
        for publish, status in ((None, "not_published"),
                                ("private", "published"),
                                ("unlisted", "published"),
                                ("public", "quota_deferred"),
                                ("public", "duplicate_refused")):
            result = pipeline.playlist_step(
                "long", publish, status, "vid9", "React",
                adder=self._adder(calls))
            self.assertEqual(result["status"], "skipped", (publish, status))
        self.assertEqual(calls, [])

    def test_adder_exception_never_raises(self):
        def boom(*args, **kwargs):
            raise RuntimeError("kaput")
        result = pipeline.playlist_step(
            "short", "public", "published", "vid9", "React", adder=boom)
        self.assertEqual(result["status"], "failed")


class TestPublishEmailPlaylists(unittest.TestCase):
    def test_email_carries_playlist_links(self):
        result = {
            "format": "long", "title": "React Memo, Properly",
            "published": {"url": "https://www.youtube.com/watch?v=vid9"},
            "youtube": {"status": "published", "visibility": "public",
                        "url": "https://www.youtube.com/watch?v=vid9"},
            "playlists": {"status": "added", "playlists": [
                {"title": "React | ScaleWithTech", "status": "added",
                 "url": "https://www.youtube.com/playlist?list=PLr"}]},
            "instagram": {"status": "skipped"},
        }
        _subject, body = notify.build_published_email(result, env={})
        self.assertIn("Playlist: React | ScaleWithTech (added)", body)
        self.assertIn("playlist?list=PLr", body)


class TestInsertErrorButPresent(unittest.TestCase):
    def test_status_not_failed_when_video_actually_added(self):
        fake=FakeYouTube(existing={"Shorts | ScaleWithTech":"PLs"})
        orig=fake.playlistItems
        def items():
            resource=orig()
            real_insert=resource.insert
            def insert(part=None,body=None):
                def run():
                    real_insert(part=part,body=body).execute()
                    raise RuntimeError("backendError after insert")
                return _Req(run)
            resource.insert=insert
            return resource
        fake.playlistItems=items
        result=youtube.add_video_to_playlists("vid1","short",service=fake,env={})
        self.assertEqual(result["status"],"added")
        self.assertEqual(result["playlists"][0]["status"],"already_present")
        self.assertIn("playlist?list=PLs",result["playlists"][0]["url"])


class TestNewPlaylistPropagation(unittest.TestCase):
    def test_created_skips_duplicate_check_and_insert_retries_404(self):
        fake=FakeYouTube()  # playlist will be created
        orig=fake.playlistItems
        state={"inserts":0,"lists":0}
        def items():
            resource=orig(); real_insert=resource.insert; real_list=resource.list
            def list_(part=None,playlistId=None,videoId=None,maxResults=None,pageToken=None):
                state["lists"]+=1
                def run(): raise RuntimeError("404 playlistNotFound")
                return _Req(run)
            def insert(part=None,body=None):
                def run():
                    state["inserts"]+=1
                    if state["inserts"]<3:
                        raise RuntimeError("404 playlistNotFound")
                    return real_insert(part=part,body=body).execute()
                return _Req(run)
            resource.list=list_; resource.insert=insert
            return resource
        fake.playlistItems=items
        sleeps=[]
        result=youtube.add_video_to_playlists(
            "vid1","short",service=fake,env={},sleeper=sleeps.append)
        self.assertEqual(result["status"],"added",result)
        self.assertEqual(result["playlists"][0]["status"],"created_and_added")
        self.assertEqual(state["lists"],0)       # no duplicate check
        self.assertEqual(state["inserts"],3)     # 404,404,success
        self.assertEqual(sleeps,[2,4])


if __name__ == "__main__":
    unittest.main()
