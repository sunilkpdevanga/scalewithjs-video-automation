"""YouTube publishing via the official Data API v3.

Credentials come from the YOUTUBE_OAUTH_JSON secret: JSON containing
client_id, client_secret and refresh_token for the channel owner. Secrets are
never logged.

Token upkeep is automatic: the refresh token mints a fresh access token
on every run and does not expire while it is used regularly (this
pipeline uses it daily) and the OAuth consent screen is published (not
Testing mode). There is nothing to rotate on a schedule. token_health()
checks it before publishing and only warns — clearly, in the result and
job summary — if Google reports it revoked/invalid (password change,
access withdrawn, long disuse, Testing-mode expiry); the one manual fix
then is re-authorisation (docs/SETUP.md section 1). Renders and
Instagram are never blocked by a YouTube token problem.

Uniqueness: every upload carries marker + content-fingerprint + topic tags
(see metadata.py). check_uniqueness() compares those, plus title similarity,
against the channel's published/uploaded videos only (capped,
quota-aware) both before
generation (pipeline pre-check, so a repeat topic is skipped) and again at
upload time (final gate). A flagged episode is never inserted.

Playlists: every published video is filed automatically so the channel
is never scattered — long-form into its category playlist (coding demos
also into "Coding Demos"), Shorts into "Shorts". Playlists are created
(public) on first use and reused after that. Playlist work is fail-soft:
it runs after a successful publish and can never fail the publish.
Quota: playlists.list / playlistItems.list ~1 unit, playlists.insert /
playlistItems.insert ~50 units each — roughly 52 units per Short and
52-102 per long-form (see docs/SETUP.md).
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path

from .config import expected_channel_id
from .metadata import (AI_DISCLOSURE, AUDIENCE_NOT_MADE_FOR_KIDS,
                       CODING_DEMOS_PLAYLIST, CONTAINS_SYNTHETIC_MEDIA,
                       FALLBACK_PLAYLIST, PLAYLIST_BY_CATEGORY,
                       SELF_DECLARED_MADE_FOR_KIDS, SHORTS_PLAYLIST,
                       content_fingerprint, normalise_text,
                       playlist_titles_for)

log = logging.getLogger(__name__)
VISIBILITIES = ("private", "unlisted", "public")


class YouTubeError(RuntimeError):
    pass


class YouTubeQuotaError(YouTubeError):
    """Data API quota or channel upload limit reached.

    Callers must keep the rendered artifact and must NOT retry the insert
    blindly: the upload may or may not have been accepted, and quota resets
    daily (midnight Pacific). See docs/SETUP.md for quota increase requests.
    """


class YouTubeDuplicateError(YouTubeError):
    """Uniqueness gate refused the upload; carries structured reasons."""

    def __init__(self, reasons: list[dict]):
        self.reasons = reasons
        summary = "; ".join(
            f"{r['code']} (video {r.get('video_id')})" for r in reasons)
        super().__init__(
            "Uniqueness check failed, nothing uploaded: " + summary +
            ". The artifact is kept. Pick another topic/date, or pass "
            "--allow-repeat only if you deliberately want this episode again.")


# Most recent uploads scanned for uniqueness. At 3 Shorts + ~0.6 long/day
# this covers roughly two months, i.e. more than a full Shorts topic cycle,
# for about 9 quota units (1 channels.list + 4 playlistItems + 4 videos).
MAX_UPLOADS_SCANNED = 200
TITLE_SIMILARITY_THRESHOLD = 0.85

_MARKER_RE = re.compile(
    r"^swt-(short|long)-(.+)-(\d{8})-s(\d+)(?:-([a-z-]+))?$")


def is_quota_error(exc: Exception) -> bool:
    """Detect quotaExceeded / uploadLimitExceeded from a Google API error."""
    content = getattr(exc, "content", b"") or b""
    if isinstance(content, bytes):
        content = content.decode("utf-8", "replace")
    text = f"{content} {exc}".lower()
    return ("quotaexceeded" in text or "uploadlimitexceeded" in text
            or "quota exceeded" in text or "upload limit" in text)


def _raise_if_quota(exc: Exception) -> None:
    if is_quota_error(exc):
        raise YouTubeQuotaError(
            "YouTube Data API quota or channel upload limit reached. "
            "The video artifact is kept; publish it manually from the artifact "
            "or after quota resets (midnight Pacific). Do not re-run publish "
            "for this slot without checking YouTube Studio first."
        ) from None


def find_duplicate(uploads: list[dict], marker: str) -> str | None:
    """Return the video id of an existing upload carrying the marker tag."""
    for upload in uploads:
        tags = upload.get("tags") or []
        if marker in tags:
            return upload.get("video_id")
    return None


def _title_tokens(title: str) -> set[str]:
    tokens = set(normalise_text(title).split())
    return tokens - {"shorts", "scalewithtech", "the", "a", "an", "in", "of",
                     "to", "and", "for", "with", "how", "what", "why"}


def title_similarity(a: str, b: str) -> float:
    """Token Jaccard similarity of two titles (0..1)."""
    ta, tb = _title_tokens(a), _title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _upload_format_angle(tags: list[str]) -> tuple[str | None, str | None]:
    for tag in tags:
        match = _MARKER_RE.match(tag)
        if match:
            return match.group(1), match.group(5) or "core"
    return None, None


_NON_UPLOADED_STATES = {"generated", "not_published", "not_uploaded",
                        "artifact_only", "preview_only", "failed",
                        "deleted", "rejected"}


def _is_uploaded_record(upload: dict) -> bool:
    """True only for a video actually uploaded to YouTube.

    Generated-but-unpublished samples/artifacts are NOT duplicates and
    must never exclude a topic (user clarification 2027-01-01): only
    published/uploaded channel videos block marker/fingerprint/topic/
    title repeats. Records fetched from the channel uploads playlist
    carry no state marker and count as uploaded; an explicit
    generated/not-published/artifact-only state is ignored.
    """
    for key in ("state", "status", "youtube_status", "upload_status",
                "uploadStatus"):
        value = str(upload.get(key) or "").strip().lower()
        if value in _NON_UPLOADED_STATES:
            return False
    if upload.get("published") is False and not upload.get("video_id"):
        return False
    return True


def check_uniqueness(uploads: list[dict], metadata: dict,
                     script=None) -> dict:
    """Compare a planned episode against published/uploaded videos only.

    Generated-but-unpublished samples never count as duplicates.

    Pure function (testable with fakes). Flags, with structured reasons:
    same episode marker, same content fingerprint, same topic already
    uploaded in this format from the same angle (a returning topic from a
    NEW angle is a new episode, by design), and near-duplicate titles
    (token Jaccard >= 0.85). Legacy uploads without angle tags are treated
    as angle "core"/unknown and therefore block a same-topic repeat.
    """
    fmt = metadata.get("format")
    slug = metadata.get("topic_slug")
    angle = metadata.get("angle", "core")
    marker = metadata.get("marker")
    fingerprint = metadata.get("fingerprint") or (
        content_fingerprint(script) if script is not None else None)
    fingerprint_tag = metadata.get("fingerprint_tag") or (
        f"swt-fp-{fingerprint}" if fingerprint else None)
    topic_tag = metadata.get("topic_tag") or (f"swt-topic-{slug}" if slug else None)
    title = metadata.get("title", "")

    uploads = [u for u in uploads if _is_uploaded_record(u)]
    reasons: list[dict] = []
    for upload in uploads:
        tags = upload.get("tags") or []
        video_id = upload.get("video_id")
        up_title = upload.get("title", "")
        if marker and marker in tags:
            reasons.append({"code": "same_marker", "video_id": video_id,
                            "title": up_title,
                            "detail": f"episode marker {marker} already uploaded"})
            continue
        if fingerprint_tag and fingerprint_tag in tags:
            reasons.append({"code": "same_fingerprint", "video_id": video_id,
                            "title": up_title,
                            "detail": "identical script content already uploaded"})
            continue
        up_fmt, up_angle = _upload_format_angle(tags)
        same_topic = topic_tag in tags or (
            up_fmt is not None and slug and any(
                _MARKER_RE.match(t) and _MARKER_RE.match(t).group(2) == slug
                for t in tags))
        if same_topic and (up_fmt is None or up_fmt == fmt) \
                and (up_angle is None or up_angle == angle):
            reasons.append({"code": "same_topic_format", "video_id": video_id,
                            "title": up_title,
                            "detail": f"topic {slug} already uploaded as {fmt} "
                                      f"from angle {up_angle or 'unknown'}"})
            continue
        similarity = title_similarity(title, up_title)
        if similarity >= TITLE_SIMILARITY_THRESHOLD:
            reasons.append({"code": "similar_title", "video_id": video_id,
                            "title": up_title, "similarity": round(similarity, 3),
                            "detail": f"title {similarity:.0%} similar to an "
                                      "existing upload"})
    return {"unique": not reasons, "reasons": reasons,
            "checked_uploads": len(uploads)}


def _metadata_flag_values(metadata: dict, *keys: str) -> list:
    """Values supplied for a flag at top level / in flagship_package /
    in an audience dict, in that order (absent keys skipped)."""
    package = metadata.get("flagship_package")
    package = package if isinstance(package, dict) else {}
    audience = metadata.get("audience")
    audience = audience if isinstance(audience, dict) else {}
    values = []
    for source in (metadata, package, audience):
        for key in keys:
            if key in source and source[key] is not None:
                values.append(source[key])
    return values


def validate_insert_metadata(metadata: dict) -> dict:
    """Validate disclosure/audience flags before an insert.

    Legacy callers that supply no flags keep the house defaults
    (containsSyntheticMedia=True, selfDeclaredMadeForKids=False).
    But a caller/package that *does* supply a flag must supply the
    correct one: a wrong, non-bool, or conflicting synthetic-media /
    made-for-kids / audience value, a non-exact AI disclosure, or a
    flagship playlist plan that does not mirror playlist_titles_for
    raises YouTubeError instead of being silently overwritten.
    Returns the validated flags for build_insert_body.
    """
    metadata = metadata or {}
    flags: dict = {}
    for name, keys, expected in (
            ("contains_synthetic_media",
             ("contains_synthetic_media", "containsSyntheticMedia"),
             CONTAINS_SYNTHETIC_MEDIA),
            ("self_declared_made_for_kids",
             ("self_declared_made_for_kids", "selfDeclaredMadeForKids"),
             SELF_DECLARED_MADE_FOR_KIDS)):
        values = _metadata_flag_values(metadata, *keys)
        for value in values:
            if type(value) is not bool or value is not expected:
                raise YouTubeError(
                    f"Refusing to publish: {name} must be {expected} "
                    f"for ScaleWithTech flagship uploads, got "
                    f"{value!r}. Fix the metadata package; the flag "
                    "is not silently overwritten.")
        flags[name] = expected

    audiences = []
    for source in (metadata, metadata.get("flagship_package") or {}):
        if isinstance(source, dict) and isinstance(
                source.get("audience"), str):
            audiences.append(source["audience"])
    for audience in audiences:
        normalised = re.sub(r"[\s-]+", "_", audience.strip().lower())
        if normalised not in (AUDIENCE_NOT_MADE_FOR_KIDS,
                              "notmadeforkids"):
            raise YouTubeError(
                "Refusing to publish: audience must be "
                f"{AUDIENCE_NOT_MADE_FOR_KIDS!r}, got {audience!r}")
    flags["audience"] = AUDIENCE_NOT_MADE_FOR_KIDS

    disclosures = _metadata_flag_values(metadata, "ai_disclosure")
    for disclosure in disclosures:
        if disclosure != AI_DISCLOSURE:
            raise YouTubeError(
                "Refusing to publish: ai_disclosure must be the exact "
                "house disclosure text")
        if AI_DISCLOSURE not in str(metadata.get("description") or ""):
            raise YouTubeError(
                "Refusing to publish: description does not carry the "
                "AI disclosure text")

    package = metadata.get("flagship_package")
    if isinstance(package, dict) and package.get("playlist_titles") \
            is not None:
        category = metadata.get("category") or (
            (package.get("playlist_plan") or {}).get("category")
            if isinstance(package.get("playlist_plan"), dict)
            else None)
        expected_titles = playlist_titles_for(
            str(metadata.get("format") or package.get("format") or ""),
            category,
            is_coding_demo=metadata.get("lesson_format")
            == "coding-demo")
        if package["playlist_titles"] != expected_titles:
            raise YouTubeError(
                "Refusing to publish: flagship playlist plan "
                f"{package['playlist_titles']!r} does not mirror "
                f"playlist_titles_for {expected_titles!r}")
    return flags


def build_insert_body(metadata: dict, visibility: str) -> dict:
    if visibility not in VISIBILITIES:
        raise YouTubeError(f"Invalid visibility: {visibility!r}")
    flags = validate_insert_metadata(metadata)
    return {
        "snippet": {
            "title": metadata["title"][:100],
            "description": metadata["description"][:4900],
            "tags": metadata["tags"],
            "categoryId": metadata.get("category_id", "28"),
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": visibility,
            "selfDeclaredMadeForKids":
                flags["self_declared_made_for_kids"],
            "containsSyntheticMedia":
                flags["contains_synthetic_media"],
        },
    }


def _oauth_info(env: dict | None = None) -> dict:
    """Parsed YOUTUBE_OAUTH_JSON or a clear YouTubeError (no secrets in it)."""
    env = os.environ if env is None else env
    raw = env.get("YOUTUBE_OAUTH_JSON", "")
    if not raw:
        raise YouTubeError("YOUTUBE_OAUTH_JSON secret is not set")
    try:
        info = json.loads(raw)
        return {"client_id": info["client_id"],
                "client_secret": info["client_secret"],
                "refresh_token": info["refresh_token"]}
    except (ValueError, KeyError, TypeError):
        raise YouTubeError(
            "YOUTUBE_OAUTH_JSON must be JSON with client_id, client_secret, refresh_token"
        ) from None


def _is_revoked(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return ("invalid_grant" in text or "token has been expired or revoked" in text
            or "refresherror" in text)


REVOKED_MESSAGE = (
    "YouTube OAuth refresh token was rejected by Google (revoked or "
    "expired). This is the one manual case: re-authorise once and update "
    "the YOUTUBE_OAUTH_JSON secret (docs/SETUP.md section 1). Causes: "
    "Google password change, access withdrawn, OAuth consent screen left "
    "in Testing mode, or very long disuse. Renders and Instagram are "
    "unaffected; the artifact is kept.")


def _default_refresher(info: dict) -> None:
    """Mint an access token from the refresh token (raises on failure)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    credentials = Credentials(
        token=None, refresh_token=info["refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=info["client_id"], client_secret=info["client_secret"],
        scopes=["https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.force-ssl"])
    credentials.refresh(Request())
    return credentials


def token_health(env: dict | None = None, refresher=None) -> dict:
    """YouTube refresh-token health check. Never raises, no secrets out.

    status: "healthy" | "revoked" | "not_configured" | "error".
    A healthy refresh token needs no rotation: it self-refreshes every
    run and does not expire while used regularly with a published
    consent screen. Only "revoked" needs a human (re-authorise once).
    """
    try:
        info = _oauth_info(env)
    except YouTubeError as exc:
        return {"platform": "youtube", "status": "not_configured",
                "warning": str(exc)}
    try:
        (refresher or _default_refresher)(info)
    except Exception as exc:  # noqa: BLE001 - report, never crash the run
        if _is_revoked(exc):
            log.warning(REVOKED_MESSAGE)
            return {"platform": "youtube", "status": "revoked",
                    "warning": REVOKED_MESSAGE}
        warning = (f"YouTube token check failed ({type(exc).__name__}); "
                   "publishing will be attempted anyway and the artifact "
                   "is kept if it fails.")
        log.warning(warning)
        return {"platform": "youtube", "status": "error", "warning": warning}
    return {"platform": "youtube", "status": "healthy",
            "detail": "refresh token valid; access tokens auto-refresh "
                      "every run, no rotation needed"}


def _credentials():
    info = _oauth_info()
    try:
        return _default_refresher(info)
    except Exception as exc:
        if _is_revoked(exc):
            raise YouTubeError(REVOKED_MESSAGE) from None
        raise


def _service():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=_credentials(), cache_discovery=False)


def _channel_uploads(youtube, limit: int = MAX_UPLOADS_SCANNED) -> tuple[str, list[dict]]:
    response = youtube.channels().list(part="snippet,contentDetails", mine=True).execute()
    items = response.get("items", [])
    if len(items) != 1:
        raise YouTubeError(f"Expected exactly one channel, found {len(items)}")
    channel = items[0]
    expected = expected_channel_id()
    if expected and channel["id"] != expected:
        raise YouTubeError(
            f"Signed-in channel {channel['id']} does not match EXPECTED_CHANNEL_ID")
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    uploads: list[dict] = []
    page_token = None
    while True:
        page = youtube.playlistItems().list(
            part="contentDetails", playlistId=playlist,
            maxResults=50, pageToken=page_token).execute()
        video_ids = [item["contentDetails"]["videoId"] for item in page.get("items", [])]
        if video_ids:
            videos = youtube.videos().list(
                part="snippet,status", id=",".join(video_ids)).execute()
            for video in videos.get("items", []):
                if video.get("status", {}).get("uploadStatus") in ("failed", "deleted", "rejected"):
                    continue
                uploads.append({
                    "video_id": video["id"],
                    "title": video["snippet"].get("title", ""),
                    "tags": video["snippet"].get("tags", []),
                    "privacy_status": video.get("status", {}).get(
                        "privacyStatus"),
                    "upload_status": video.get("status", {}).get(
                        "uploadStatus"),
                })
        if len(uploads) >= limit:
            return channel["id"], uploads[:limit]
        page_token = page.get("nextPageToken")
        if not page_token:
            return channel["id"], uploads


def fetch_channel_uploads(limit: int = MAX_UPLOADS_SCANNED) -> tuple[str, list[dict]]:
    """Fetch recent uploads for the uniqueness pre-check (quota-aware cap).

    Raises YouTubeError/YouTubeQuotaError on failure; callers that only use
    this for pre-generation avoidance may log and continue, because the
    upload-time gate re-checks before inserting.
    """
    youtube = _service()
    try:
        return _channel_uploads(youtube, limit=limit)
    except Exception as exc:  # noqa: BLE001
        _raise_if_quota(exc)
        raise


def upload_video(video_path: Path, thumbnail_path: Path, captions_path: Path,
                 metadata: dict, visibility: str,
                 uploads: list[dict] | None = None, channel_id: str | None = None,
                 script=None,
                 allow_repeat: bool = False) -> dict:
    """Upload once, behind the uniqueness gate. Thumbnail/caption failures
    are reported but never trigger a re-upload.

    ``uploads`` may carry the pipeline pre-check's fetched history so one
    run pays the (small) history-scan quota only once.
    """
    from googleapiclient.http import MediaFileUpload

    youtube = _service()
    if uploads is None:
        try:
            channel_id, uploads = _channel_uploads(youtube)
        except Exception as exc:  # noqa: BLE001
            _raise_if_quota(exc)
            raise
    uniqueness = check_uniqueness(uploads, metadata, script=script)
    if not uniqueness["unique"]:
        if allow_repeat:
            log.warning("Uniqueness gate overridden by --allow-repeat: %s",
                        uniqueness["reasons"])
        else:
            log.warning("Upload refused by uniqueness gate: %s",
                        uniqueness["reasons"])
            raise YouTubeDuplicateError(uniqueness["reasons"])

    media = MediaFileUpload(str(video_path), mimetype="video/mp4",
                            resumable=True, chunksize=8 * 1024 * 1024)
    request = youtube.videos().insert(
        part="snippet,status", body=build_insert_body(metadata, visibility),
        media_body=media, notifySubscribers=(visibility == "public"))
    response = None
    try:
        while response is None:
            _status, response = request.next_chunk()
    except Exception as exc:  # noqa: BLE001
        _raise_if_quota(exc)
        raise
    video_id = response["id"]
    result = {"video_id": video_id,
              "url": f"https://www.youtube.com/watch?v={video_id}",
              "duplicate": False, "channel_id": channel_id,
              "thumbnail": "not attempted", "captions": "not attempted"}

    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")
        ).execute()
        result["thumbnail"] = "set"
    except Exception as exc:  # noqa: BLE001 - report, never re-upload
        result["thumbnail"] = f"failed ({type(exc).__name__}); set it in YouTube Studio"
        log.warning("Thumbnail set failed for %s: %s", video_id, type(exc).__name__)

    try:
        youtube.captions().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id, "language": "en",
                              "name": "English", "isDraft": False}},
            media_body=MediaFileUpload(str(captions_path), mimetype="text/plain")
        ).execute()
        result["captions"] = "inserted"
    except Exception as exc:  # noqa: BLE001
        result["captions"] = f"failed ({type(exc).__name__}); burned captions remain"
        log.warning("Caption insert failed for %s: %s", video_id, type(exc).__name__)
    return result


# ---------------------------------------------------------------------------
# Automatic category playlists (videos are never left scattered)
# ---------------------------------------------------------------------------

WEBSITE_URL = "https://scalewithtech.pages.dev"
CHANNEL_URL = "https://www.youtube.com/@ScaleWithTech"

# Playlist mapping + playlist_titles_for live in metadata.py (single
# source of truth, imported above and re-exported here) so the
# flagship metadata plan and this publish step can never drift; the
# reverse import would be circular because youtube imports metadata.

_PLAYLIST_BLURBS = {
    CODING_DEMOS_PLAYLIST: (
        "Hands-on coding demos: real features built from scratch, "
        "line by line, then run live so you see the actual output."),
    SHORTS_PLAYLIST: (
        "Daily 60-second tech lessons: one sharp idea per Short, "
        "explained clearly."),
    "Microfrontends | ScaleWithTech": (
        "Microfrontends, Composed: independently deployed frontend "
        "pieces — module federation, app shells, shared dependencies "
        "and composition — taught as one coherent product."),
    "Tech Curiosity | ScaleWithTech": (
        "Tech Curiosity, Explained: everyday tech questions everyone "
        "asks — phone cameras, Wi-Fi, batteries, QR codes — answered "
        "with the real mechanism, a simple tradeoff, and a bridge "
        "into the coding lessons."),
    "Microservices | ScaleWithTech": (
        "Microservices in Production: service boundaries, contracts, "
        "resilience, observability and distributed data, without the "
        "distributed-monolith trap."),
}


def playlist_description(title: str) -> str:
    """Public playlist description: what it is, channel, website."""
    subject = title.split(" | ")[0]
    blurb = _PLAYLIST_BLURBS.get(
        title,
        f"Premium {subject} lessons from ScaleWithTech — calm, clear "
        "teaching with real code, real examples and no filler. "
        "New lessons are added automatically as they publish.")
    return (f"{blurb}\n\n"
            f"ScaleWithTech on YouTube: {CHANNEL_URL}\n"
            f"Website: {WEBSITE_URL}\n"
            "Tech, explained clearly.")


def _playlists_enabled(fmt: str, env: dict | None = None) -> tuple[bool, str]:
    env = os.environ if env is None else env
    off = {"0", "false", "no", "off"}
    if (env.get("SWT_PLAYLISTS") or "").strip().lower() in off:
        return False, "disabled via SWT_PLAYLISTS"
    if fmt == "short" and \
            (env.get("SWT_SHORTS_PLAYLIST") or "").strip().lower() in off:
        return False, "Shorts playlist disabled via SWT_SHORTS_PLAYLIST"
    return True, ""


def _my_playlists(youtube) -> dict[str, str]:
    """{normalised title: playlist id} for the channel (paginated).

    playlists.list costs ~1 quota unit per page; a channel has a
    handful of playlists, so this is one cheap call per run.
    """
    found: dict[str, str] = {}
    page_token = None
    while True:
        page = youtube.playlists().list(
            part="snippet", mine=True, maxResults=50,
            pageToken=page_token).execute()
        for item in page.get("items", []):
            title = (item.get("snippet") or {}).get("title", "")
            if title and item.get("id"):
                found.setdefault(title.strip().lower(), item["id"])
        page_token = page.get("nextPageToken")
        if not page_token:
            return found


def _ensure_playlist(youtube, title: str,
                     cache: dict[str, str]) -> tuple[str, bool]:
    """(playlist_id, created) — reuse by exact title, else create public."""
    key = title.strip().lower()
    if key in cache:
        return cache[key], False
    response = youtube.playlists().insert(
        part="snippet,status",
        body={"snippet": {"title": title,
                          "description": playlist_description(title),
                          "defaultLanguage": "en"},
              "status": {"privacyStatus": "public"}}).execute()
    playlist_id = response["id"]
    cache[key] = playlist_id
    log.info("Created playlist %r (%s)", title, playlist_id)
    return playlist_id, True


def _playlist_contains(youtube, playlist_id: str, video_id: str) -> bool:
    """Cheap duplicate check (~1 unit) before a 50-unit insert."""
    page = youtube.playlistItems().list(
        part="contentDetails", playlistId=playlist_id,
        videoId=video_id, maxResults=1).execute()
    return bool(page.get("items"))


def add_video_to_playlists(video_id: str, fmt: str,
                           category: str | None = None,
                           is_coding_demo: bool = False,
                           service=None, env: dict | None = None,
                           cache: dict[str, str] | None = None,
                           sleeper=time.sleep) -> dict:
    """File a published video into its playlist(s). Never raises.

    Returns a status dict for result.json / summary / publish email:
    overall status added | partial | failed | skipped, per-playlist
    entries (added | created_and_added | already_present | failed),
    and the estimated quota spent. ``cache`` (title -> id) may be
    shared across calls within one run; the channel's playlist list
    is fetched once and merged into it.
    """
    titles = playlist_titles_for(fmt, category, is_coding_demo)
    result: dict = {"status": "skipped", "video_id": video_id,
                    "playlists": [], "quota_estimate": 0}
    enabled, reason = _playlists_enabled(fmt, env)
    if not enabled:
        result["reason"] = reason
        return result
    if not video_id:
        result["reason"] = "no video_id (publish did not succeed)"
        return result
    quota = 0
    try:
        youtube = service if service is not None else _service()
        cache = {} if cache is None else cache
        if not cache.get("_listed"):
            cache.update(_my_playlists(youtube))
            cache["_listed"] = "1"
            quota += 1  # playlists.list
        for title in titles:
            entry: dict = {"title": title, "status": "failed"}
            try:
                playlist_id, created = _ensure_playlist(youtube, title, cache)
                if created:
                    quota += 50  # playlists.insert
                entry["playlist_id"] = playlist_id
                entry["url"] = ("https://www.youtube.com/playlist?list="
                                f"{playlist_id}")
                # Newly created playlist cannot contain the video, and
                # playlistItems.list 404s (playlistNotFound) until it
                # propagates — skip the duplicate check entirely.
                present = False
                if not created:
                    quota += 1  # playlistItems.list duplicate check
                    present = _playlist_contains(youtube, playlist_id,
                                                 video_id)
                if present:
                    entry["status"] = "already_present"
                else:
                    for attempt in range(4):
                        try:
                            youtube.playlistItems().insert(
                                part="snippet",
                                body={"snippet": {
                                    "playlistId": playlist_id,
                                    "resourceId": {"kind": "youtube#video",
                                                   "videoId": video_id}}}).execute()
                        except Exception as exc:
                            # Fresh playlist may 404 until propagation.
                            if "404" in str(exc) or \
                                    "playlistNotFound" in str(exc):
                                if attempt < 3:
                                    sleeper(2 ** attempt * 2)
                                    continue
                                raise
                            # Insert can error after succeeding server-side;
                            # a link + "failed" confused reporting.
                            try:
                                present_now = _playlist_contains(
                                    youtube, playlist_id, video_id)
                            except Exception:
                                present_now = False
                            if not present_now:
                                raise
                            entry["status"] = "already_present"
                            break
                        else:
                            entry["status"] = ("created_and_added" if created
                                               else "added")
                            break
                    quota += 50  # playlistItems.insert
                log.info("Playlist %r: %s (video %s)", title,
                         entry["status"], video_id)
            except Exception as exc:  # noqa: BLE001 - fail-soft per playlist
                entry["error"] = f"{type(exc).__name__}: {exc}"
                if is_quota_error(exc):
                    entry["error"] = ("YouTube quota reached; video is "
                                      "published, add it to the playlist "
                                      "manually or next run backfills it")
                log.warning("Playlist %r failed for %s: %s", title,
                            video_id, entry["error"])
            result["playlists"].append(entry)
    except Exception as exc:  # noqa: BLE001 - never fail the publish
        result["status"] = "failed"
        result["reason"] = f"{type(exc).__name__}: {exc}"
        result["quota_estimate"] = quota
        log.warning("Playlist step failed for %s: %s", video_id,
                    result["reason"])
        return result
    result["quota_estimate"] = quota
    ok = [e for e in result["playlists"] if e["status"] != "failed"]
    if ok and len(ok) == len(result["playlists"]):
        result["status"] = "added"
    elif ok:
        result["status"] = "partial"
    else:
        result["status"] = "failed"
        result["reason"] = "every playlist insert failed (see entries)"
    return result
