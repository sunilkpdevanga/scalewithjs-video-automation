"""Instagram Reels publishing via the official Meta Graph API.

The same 1080x1920 master that goes to YouTube Shorts is published as a
Reel on @scalewithtech.daily. Design rules:

- Gated on env secrets IG_USER_ID + IG_ACCESS_TOKEN. Absent either, this
  module is a graceful no-op ("skipped" with a clear reason) so renders
  and YouTube publishing never depend on Instagram being configured.
- Official resumable-upload flow only (no scraping, no unofficial APIs):
    1. duplicate guard: search recent media captions for the episode
       marker (metadata.py embeds it in the caption); skip if present
    2. create container: POST /{ig-user-id}/media
       media_type=REELS, upload_type=resumable, caption, share_to_feed
       (+ cover_url only when a public HTTPS cover URL is available)
    3. resumable binary upload to the returned rupload.facebook.com URI
       (Authorization: OAuth <token>, offset/file_size headers, chunks)
    4. poll container status_code until FINISHED (ERROR/EXPIRED fail)
    5. publish: POST /{ig-user-id}/media_publish creation_id=<container>
    6. best-effort permalink fetch for the job summary
- Failures return a status dict, never raise into the pipeline: an
  Instagram outage/token problem must not fail the run or YouTube.
- Token expiry (Graph error 190) gets an explicit, actionable message.
- Stdlib urllib only. All network goes through an injectable opener:
  opener(method, url, headers, data, timeout) -> (status, body_bytes),
  so tests drive the whole flow with fakes and zero network.
- The access token is never logged and never included in results/errors.

Account requirements (professional account linked to a Facebook Page,
Meta app, instagram_basic + instagram_content_publish, long-lived token
refresh, rate limits): see docs/SETUP.md. The real Graph API path is
untested without credentials; the flow follows Meta's documented
resumable-upload contract and is covered by fake-opener tests.
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.facebook.com"
RUPLOAD_BASE = "https://rupload.facebook.com/ig-api-upload"
# Pin a Graph version; override with IG_GRAPH_API_VERSION when Meta
# deprecates it (versions live ~2 years). Check current version in
# Meta for Developers before first real publish.
DEFAULT_API_VERSION = "v23.0"
CAPTION_LIMIT = 2200
RECENT_MEDIA_LIMIT = 25          # duplicate-guard scan depth
DEFAULT_CHUNK_SIZE = 8 * 1024 * 1024
DEFAULT_POLL_ATTEMPTS = 30
DEFAULT_POLL_INTERVAL = 10.0     # seconds between status polls
HTTP_TIMEOUT = 120

_TOKEN_EXPIRED_CODES = {190}                 # OAuthException
_RATE_LIMIT_CODES = {4, 17, 32, 613, 80002}  # app/user/page throttling


def _result(status: str, reason: str = "", **extra) -> dict:
    return {"platform": "instagram", "status": status, "reason": reason,
            **extra}


def credentials(env: dict | None = None) -> tuple[str, str, list[str]]:
    """(ig_user_id, access_token, missing_env_names)."""
    env = os.environ if env is None else env
    user_id = (env.get("IG_USER_ID") or "").strip()
    token = (env.get("IG_ACCESS_TOKEN") or "").strip()
    missing = [name for name, value in
               (("IG_USER_ID", user_id), ("IG_ACCESS_TOKEN", token))
               if not value]
    return user_id, token, missing


def api_version(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    return (env.get("IG_GRAPH_API_VERSION") or DEFAULT_API_VERSION).strip()


def token_days_left(env: dict | None = None,
                    now: datetime | None = None) -> float | None:
    """Days until IG_ACCESS_TOKEN expiry, if IG_TOKEN_EXPIRES_AT is set.

    Accepts an ISO date/datetime (2027-03-01, 2027-03-01T00:00:00Z) or a
    unix timestamp. None when unset/unparseable (expiry unknown).
    Long-lived tokens last ~60 days; record the expiry when rotating
    (docs/SETUP.md) so runs can warn before publishing breaks.
    """
    env = os.environ if env is None else env
    raw = (env.get("IG_TOKEN_EXPIRES_AT") or "").strip()
    if not raw:
        return None
    now = now or datetime.now(timezone.utc)
    try:
        if raw.replace(".", "", 1).isdigit():
            expires = datetime.fromtimestamp(float(raw), timezone.utc)
        else:
            expires = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return (expires - now).total_seconds() / 86400.0


def _maybe_refresh_token(env: dict, token: str, opener,
                         warnings: list[str]) -> str:
    """Warn/refresh when the long-lived token nears expiry (<7 days).

    If IG_APP_ID + IG_APP_SECRET are also configured, attempt an
    fb_exchange_token refresh and use the fresh token for THIS run.
    GitHub Actions cannot write the refreshed token back into repo
    secrets without an extra PAT (deliberately not used), so a human
    must still rotate IG_ACCESS_TOKEN manually — the warning says so.
    Returns the token to use; never raises.
    """
    days = token_days_left(env)
    if days is None or days >= 7:
        return token
    warning = (f"IG_ACCESS_TOKEN expires in {days:.1f} days; rotate it "
               "manually before expiry (docs/SETUP.md) — refreshed "
               "tokens cannot be written back to GitHub secrets by "
               "Actions.")
    log.warning(warning)
    warnings.append(warning)
    app_id = (env.get("IG_APP_ID") or "").strip()
    app_secret = (env.get("IG_APP_SECRET") or "").strip()
    if not (app_id and app_secret):
        return token
    refreshed = refresh_long_lived_token(app_id, app_secret, token,
                                         env=env, opener=opener)
    if refreshed.get("access_token"):
        note = ("Token refresh succeeded for this run only; update the "
                "IG_ACCESS_TOKEN secret with a fresh long-lived token "
                "and IG_TOKEN_EXPIRES_AT with its expiry date.")
        log.warning(note)
        warnings.append(note)
        return refreshed["access_token"]
    log.warning("IG token refresh attempt failed: %s",
                refreshed.get("error"))
    warnings.append("IG token refresh attempt failed; continuing with "
                    "the existing token.")
    return token


def _urllib_opener(method: str, url: str, headers: dict,
                   data: bytes | None, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:  # Graph errors arrive as 4xx JSON
        return exc.code, exc.read()


class _GraphError(Exception):
    """Parsed Graph API error; message is token-free by construction."""

    def __init__(self, status: int, payload: dict, context: str):
        error = payload.get("error") or {}
        self.status = status
        self.code = error.get("code")
        self.subcode = error.get("error_subcode")
        message = str(error.get("message") or "unknown Graph API error")
        super().__init__(f"{context}: HTTP {status} "
                         f"code={self.code} subcode={self.subcode}: {message}")

    @property
    def token_expired(self) -> bool:
        return self.code in _TOKEN_EXPIRED_CODES

    @property
    def rate_limited(self) -> bool:
        return self.code in _RATE_LIMIT_CODES


def _call(opener, method: str, url: str, *, headers: dict | None = None,
          data: bytes | None = None, context: str) -> dict:
    status, body = opener(method, url, headers or {}, data, HTTP_TIMEOUT)
    try:
        payload = json.loads(body.decode("utf-8", "replace")) if body else {}
    except (ValueError, UnicodeDecodeError):
        payload = {}
    if status >= 400 or "error" in payload:
        raise _GraphError(status, payload, context)
    return payload if isinstance(payload, dict) else {}


def _form(fields: dict) -> tuple[dict, bytes]:
    return ({"Content-Type": "application/x-www-form-urlencoded"},
            urllib.parse.urlencode(fields).encode())


def _graph_url(version: str, path: str, params: dict | None = None) -> str:
    url = f"{GRAPH_BASE}/{version}/{path.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return url


def find_duplicate(opener, version: str, user_id: str, token: str,
                   marker: str) -> dict | None:
    """Recent media whose caption carries the episode marker, if any."""
    if not marker:
        return None
    url = _graph_url(version, f"{user_id}/media", {
        "fields": "id,caption,permalink,timestamp",
        "limit": RECENT_MEDIA_LIMIT,
        "access_token": token,
    })
    payload = _call(opener, "GET", url, context="duplicate-guard media scan")
    for media in payload.get("data") or []:
        if marker in (media.get("caption") or ""):
            return media
    return None


def _fit_caption(caption: str, marker: str) -> str:
    """Enforce Instagram's 2200-char limit without losing the marker."""
    if len(caption) <= CAPTION_LIMIT:
        return caption
    trimmed = caption[:CAPTION_LIMIT]
    if marker and marker not in trimmed:
        tail = f"\n— {marker}"
        trimmed = trimmed[:CAPTION_LIMIT - len(tail)].rstrip() + tail
    return trimmed


def _upload_binary(opener, upload_uri: str, token: str, video_path: Path,
                   chunk_size: int) -> None:
    """Resumable rupload: chunked POSTs with offset/file_size headers.

    Starts at offset 0; if a chunk response reports a different server
    offset, resume from there (that is the point of the resumable
    protocol). Bounded retries per chunk position.
    """
    size = video_path.stat().st_size
    offset = 0
    stalls = 0
    with video_path.open("rb") as handle:
        while offset < size:
            handle.seek(offset)
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            headers = {
                "Authorization": f"OAuth {token}",
                "offset": str(offset),
                "file_size": str(size),
                "Content-Type": "application/octet-stream",
            }
            payload = _call(opener, "POST", upload_uri, headers=headers,
                            data=chunk, context="resumable video upload")
            server_offset = payload.get("offset")
            if isinstance(server_offset, int) and server_offset > offset:
                offset = server_offset
                stalls = 0
            else:
                offset += len(chunk)
                stalls += 1
                if stalls > 3 and offset < size:
                    raise RuntimeError(
                        "resumable upload made no server-side progress "
                        f"(stuck near offset {offset} of {size})")


def publish_reel(video_path: Path, caption: str, marker: str = "", *,
                 env: dict | None = None, opener=None, cover_url: str | None = None,
                 chunk_size: int = DEFAULT_CHUNK_SIZE,
                 poll_attempts: int = DEFAULT_POLL_ATTEMPTS,
                 poll_interval: float = DEFAULT_POLL_INTERVAL,
                 sleeper=time.sleep) -> dict:
    """Publish one Reel; ALWAYS returns a status dict, never raises.

    status: "published" | "skipped" | "failed", with a human reason.
    cover_url is used only when it is a public HTTPS URL (Graph fetches
    it server-side; a local reel-cover.jpg cannot be a cover_url).
    """
    video_path = Path(video_path)
    user_id, token, missing = credentials(env)
    if missing:
        return _result(
            "skipped",
            "Instagram secrets not configured (missing "
            + ", ".join(missing)
            + "); Reel not published. See docs/SETUP.md to enable "
              "@scalewithtech.daily publishing.")
    if not video_path.is_file() or video_path.stat().st_size == 0:
        return _result("failed", f"video file missing or empty: {video_path}")
    opener = opener or _urllib_opener
    env = os.environ if env is None else env
    version = api_version(env)
    caption = _fit_caption(caption or "", marker)
    container_id = None
    warnings: list[str] = []
    days_left = token_days_left(env)

    def finish(result: dict) -> dict:
        if warnings:
            result["warnings"] = warnings
        if days_left is not None:
            result["token_days_left"] = round(days_left, 1)
        return result

    try:
        token = _maybe_refresh_token(env, token, opener, warnings)
        duplicate = find_duplicate(opener, version, user_id, token, marker)
        if duplicate:
            return finish(_result(
                "skipped",
                f"duplicate guard: marker {marker} already on Instagram "
                f"media {duplicate.get('id')}; not re-posting.",
                media_id=duplicate.get("id"),
                permalink=duplicate.get("permalink"), duplicate=True))

        fields = {"media_type": "REELS", "upload_type": "resumable",
                  "caption": caption, "share_to_feed": "true",
                  "access_token": token}
        if cover_url and cover_url.startswith("https://"):
            fields["cover_url"] = cover_url
        elif cover_url:
            log.warning("IG cover_url ignored (not public HTTPS): %s",
                        cover_url[:80])
        headers, data = _form(fields)
        created = _call(opener, "POST",
                        _graph_url(version, f"{user_id}/media"),
                        headers=headers, data=data,
                        context="create Reel container")
        container_id = created.get("id")
        if not container_id:
            return finish(_result(
                "failed", "Graph API returned no container id for the Reel"))
        upload_uri = created.get("uri") or \
            f"{RUPLOAD_BASE}/{version}/{container_id}"

        _upload_binary(opener, upload_uri, token, video_path, chunk_size)

        status_code = ""
        for attempt in range(max(poll_attempts, 1)):
            payload = _call(
                opener, "GET",
                _graph_url(version, str(container_id), {
                    "fields": "status_code,status", "access_token": token}),
                context="poll Reel container status")
            status_code = str(payload.get("status_code") or "")
            if status_code == "FINISHED":
                break
            if status_code in ("ERROR", "EXPIRED"):
                return finish(_result(
                    "failed",
                    f"Instagram container {status_code.lower()}: "
                    f"{payload.get('status') or 'no detail from Graph API'}",
                    container_id=container_id))
            if attempt < poll_attempts - 1:
                sleeper(poll_interval)
        else:
            return finish(_result(
                "failed",
                f"Instagram container still {status_code or 'processing'} "
                f"after {poll_attempts} polls; not published (container "
                f"{container_id} may finish later — check the account "
                "before re-running to avoid a duplicate).",
                container_id=container_id))

        headers, data = _form({"creation_id": container_id,
                               "access_token": token})
        published = _call(opener, "POST",
                          _graph_url(version, f"{user_id}/media_publish"),
                          headers=headers, data=data,
                          context="publish Reel container")
        media_id = published.get("id")
        permalink = None
        if media_id:  # best-effort; a permalink miss is not a failure
            try:
                info = _call(opener, "GET",
                             _graph_url(version, str(media_id), {
                                 "fields": "permalink",
                                 "access_token": token}),
                             context="fetch Reel permalink")
                permalink = info.get("permalink")
            except Exception:  # noqa: BLE001 - cosmetic only
                permalink = None
        log.info("Instagram Reel published: media=%s permalink=%s",
                 media_id, permalink)
        return finish(_result("published", "Reel published to @scalewithtech.daily",
                       media_id=media_id, permalink=permalink,
                       container_id=container_id))
    except _GraphError as exc:
        if exc.token_expired:
            reason = ("Instagram access token expired or invalid "
                      f"({exc}). Refresh the long-lived token and update "
                      "the IG_ACCESS_TOKEN secret (docs/SETUP.md); "
                      "YouTube publishing is unaffected.")
        elif exc.rate_limited:
            reason = (f"Instagram rate limit hit ({exc}). Content "
                      "publishing is capped (25 posts/24h per account); "
                      "the next slot will retry with a fresh episode.")
        else:
            reason = f"Instagram Graph API error: {exc}"
        log.error("Instagram publish failed: %s", reason)
        return finish(_result("failed", reason, container_id=container_id))
    except Exception as exc:  # noqa: BLE001 - never raise into pipeline
        reason = f"Instagram publish failed ({type(exc).__name__}: {exc})"
        log.error("%s", reason)
        return finish(_result("failed", reason, container_id=container_id))


def refresh_long_lived_token(app_id: str, app_secret: str, token: str, *,
                             env: dict | None = None, opener=None) -> dict:
    """Exchange/refresh a long-lived user token (manual maintenance).

    Facebook-Login flow: GET /oauth/access_token with
    grant_type=fb_exchange_token. Returns {access_token, expires_in} or
    {error: ...}; never raises. Run by a human before the 60-day expiry
    and store the result as the IG_ACCESS_TOKEN secret — the pipeline
    itself never sees the app secret. See docs/SETUP.md.
    """
    opener = opener or _urllib_opener
    url = _graph_url(api_version(env), "oauth/access_token", {
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": token,
    })
    try:
        payload = _call(opener, "GET", url, context="refresh IG token")
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    if not payload.get("access_token"):
        return {"error": "Graph API returned no access_token"}
    return {"access_token": payload["access_token"],
            "expires_in": payload.get("expires_in")}
