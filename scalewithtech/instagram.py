"""Instagram Reels publishing via the official Meta Graph API.

The 1080x1920 derivative of the 2160x3840 YouTube Shorts master
(render.render_instagram_derivative, rendered by pipeline after QA)
is published as a Reel on @scalewithtech.daily. Design rules:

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
- Zero-manual token upkeep (pre-upload, never blocks YouTube):
    * health check via debug_token (app creds) or GET /me, every run;
    * a non-expiring PAGE access token is preferred: when the stored
      token is a user token, the linked Page token is derived from
      /me/accounts (a Page token minted from a long-lived user token
      does not expire) and used for the run;
    * if expiry is within 10 days and IG_APP_ID + IG_APP_SECRET are
      set, the token is exchanged (fb_exchange_token) and a Page token
      derived from the fresh user token;
    * when GH_SECRETS_PAT is set, the resulting token is written back
      to the IG_ACCESS_TOKEN repo secret automatically (tokens.py,
      libsodium sealed box) and IG_TOKEN_EXPIRES_AT synced. Without
      the PAT the fresh token serves this run only and the summary
      warns — see docs/SETUP.md section 6.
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

import errno
import http.client
import json
import logging
import os
import ssl
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import tokens as token_store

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
# Transient network failures (SSL EOF/reset, timeouts, 5xx/429) are
# retried with backoff on EVERY Graph/rupload step: a single
# "EOF occurred in violation of protocol" from Meta must not kill an
# otherwise healthy publish (2027-01-01 run: YouTube+playlist OK,
# Instagram failed on one URLError EOF with no retry).
TRANSIENT_RETRIES = 3            # retries after the first attempt
TRANSIENT_BACKOFF_CAP = 30.0     # seconds; delays 2, 4, 8, ... capped
_TRANSIENT_ERRNOS = {errno.ECONNRESET, errno.ECONNABORTED, errno.EPIPE,
                     errno.ETIMEDOUT, errno.EAGAIN, errno.ENETRESET,
                     errno.EHOSTUNREACH, errno.ENETUNREACH}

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
    Long-lived user tokens last ~60 days; Page tokens derived from them
    do not expire. The variable is a fallback expiry signal for when
    app credentials (debug_token) are not configured, and is kept in
    sync automatically when GH_SECRETS_PAT allows variable writes.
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


REFRESH_WINDOW_DAYS = 10.0  # exchange/rotate when expiry is this near


def token_health(env: dict, token: str, opener,
                 now: datetime | None = None, sleeper=time.sleep) -> dict:
    """Pre-upload token health check. Never raises, never returns secrets.

    With IG_APP_ID + IG_APP_SECRET, uses debug_token (authoritative:
    validity, type USER/PAGE, expires_at where 0 means never expires).
    Without app credentials, falls back to GET /me for validity and
    the IG_TOKEN_EXPIRES_AT variable for expiry. Result keys: valid
    (True/False/None=unknown), token_type, never_expires, days_left,
    checked_via, detail.
    """
    now = now or datetime.now(timezone.utc)
    health = {"valid": None, "token_type": None, "never_expires": False,
              "days_left": token_days_left(env, now=now),
              "checked_via": None, "detail": ""}
    app_id = (env.get("IG_APP_ID") or "").strip()
    app_secret = (env.get("IG_APP_SECRET") or "").strip()
    try:
        if app_id and app_secret:
            url = _graph_url(api_version(env), "debug_token", {
                "input_token": token,
                "access_token": f"{app_id}|{app_secret}"})
            payload = _call(opener, "GET", url, context="debug IG token",
                            sleeper=sleeper)
            data = payload.get("data") or {}
            health["checked_via"] = "debug_token"
            health["valid"] = bool(data.get("is_valid"))
            health["token_type"] = data.get("type")
            expires_at = data.get("expires_at")
            if expires_at == 0:
                health["never_expires"] = True
                health["days_left"] = None
            elif isinstance(expires_at, (int, float)) and expires_at > 0:
                health["days_left"] = round(
                    (expires_at - now.timestamp()) / 86400.0, 1)
            if not health["valid"]:
                error = data.get("error") or {}
                health["detail"] = str(error.get("message") or
                                       "token reported invalid by Meta")
            return health
        url = _graph_url(api_version(env), "me",
                         {"fields": "id,name", "access_token": token})
        payload = _call(opener, "GET", url, context="check IG token via /me",
                        sleeper=sleeper)
        health["checked_via"] = "me"
        health["valid"] = bool(payload.get("id"))
        return health
    except Exception as exc:  # noqa: BLE001 - health check must not break runs
        health["detail"] = f"health check unavailable ({type(exc).__name__})"
        log.warning("IG token health check failed: %s", health["detail"])
        return health


def derive_page_token(env: dict, user_token: str, opener,
                      sleeper=time.sleep) -> str | None:
    """Non-expiring Page access token for the linked Facebook Page.

    GET /me/accounts with a long-lived USER token returns Page tokens
    that do not expire. Picks the Page matching IG_PAGE_ID when set,
    else the Page whose instagram_business_account.id equals
    IG_USER_ID, else the only Page if there is exactly one. Returns
    None (never raises) when no match/token is available.
    """
    try:
        url = _graph_url(api_version(env), "me/accounts", {
            "fields": "id,name,access_token,instagram_business_account",
            "access_token": user_token})
        payload = _call(opener, "GET", url, context="list Pages for IG token",
                        sleeper=sleeper)
    except Exception as exc:  # noqa: BLE001
        log.warning("Page-token derivation unavailable (%s)",
                    type(exc).__name__)
        return None
    pages = [p for p in (payload.get("data") or []) if p.get("access_token")]
    if not pages:
        return None
    page_id = (env.get("IG_PAGE_ID") or "").strip()
    ig_user_id = (env.get("IG_USER_ID") or "").strip()
    for page in pages:
        if page_id and str(page.get("id")) == page_id:
            return page["access_token"]
    for page in pages:
        ig = page.get("instagram_business_account") or {}
        if ig_user_id and str(ig.get("id")) == ig_user_id:
            return page["access_token"]
    if len(pages) == 1 and not page_id:
        return pages[0]["access_token"]
    return None


def _persist_token(env: dict, new_token: str, expires_at_value: str,
                   warnings: list[str], *, github_opener=None,
                   sealer=None) -> bool:
    """Write a refreshed token back to GitHub secrets when possible."""
    result = token_store.update_github_secret(
        "IG_ACCESS_TOKEN", new_token, env=env, opener=github_opener,
        sealer=sealer)
    if result["status"] == "updated":
        token_store.update_github_variable(
            "IG_TOKEN_EXPIRES_AT", expires_at_value, env=env,
            opener=github_opener)
        note = ("IG_ACCESS_TOKEN secret rotated automatically; no manual "
                "token upkeep needed.")
        log.info(note)
        warnings.append(note)
        return True
    warning = ("Refreshed Instagram token is in use for this run only: "
               + result["reason"] + ". Add GH_SECRETS_PAT (fine-grained, "
               "this repo only, Secrets read/write) for fully automatic "
               "rotation, or rotate manually before expiry "
               "(docs/SETUP.md section 6).")
    log.warning(warning)
    warnings.append(warning)
    return False


def ensure_fresh_token(env: dict, token: str, opener,
                       warnings: list[str], *,
                       now: datetime | None = None, sleeper=time.sleep,
                       github_opener=None, sealer=None) -> tuple[str, dict]:
    """Health-check + auto-refresh/upgrade the IG token. Never raises.

    Order: health check -> if the token already never expires (Page
    token), done -> if it is a user token, derive the non-expiring
    Page token and persist it -> else if expiry is within
    REFRESH_WINDOW_DAYS and app credentials exist, exchange for a
    fresh long-lived token, derive a Page token from it, persist.
    Returns (token_to_use, sanitized health dict for result/summary).
    YouTube publishing is never affected by anything here.
    """
    now = now or datetime.now(timezone.utc)
    health = token_health(env, token, opener, now=now, sleeper=sleeper)
    health.update({"refreshed": False, "secret_updated": False,
                   "page_token": health.get("token_type") == "PAGE"})
    if health["valid"] is False:
        warning = ("Instagram token health check: token is invalid/"
                   f"expired ({health['detail']}). Reels will fail until "
                   "IG_ACCESS_TOKEN is replaced (docs/SETUP.md); YouTube "
                   "is unaffected.")
        log.warning(warning)
        warnings.append(warning)
        return token, health
    if health["never_expires"]:
        log.info("IG token is non-expiring (%s); no refresh needed",
                 health.get("token_type") or "page")
        return token, health

    days = health.get("days_left")
    expiring_soon = days is not None and days < REFRESH_WINDOW_DAYS
    if days is not None and days < 0:
        warning = (f"IG_ACCESS_TOKEN expired {-days:.1f} days ago; "
                   "replace it (docs/SETUP.md). YouTube is unaffected.")
        log.warning(warning)
        warnings.append(warning)
        return token, health

    # Prefer the non-expiring Page token: deriving it now, while the
    # user token is still valid, ends the 60-day rotation cycle.
    if health.get("token_type") != "PAGE":
        page_token = derive_page_token(env, token, opener, sleeper=sleeper)
        if page_token and page_token != token:
            health.update({"refreshed": True, "page_token": True,
                           "never_expires": True, "days_left": None})
            health["secret_updated"] = _persist_token(
                env, page_token, "never", warnings,
                github_opener=github_opener, sealer=sealer)
            return page_token, health

    if not expiring_soon:
        if days is not None:
            log.info("IG token healthy: %.1f days left", days)
        return token, health

    warning = (f"IG_ACCESS_TOKEN expires in {days:.1f} days; attempting "
               "automatic refresh (docs/SETUP.md section 6).")
    log.warning(warning)
    warnings.append(warning)
    app_id = (env.get("IG_APP_ID") or "").strip()
    app_secret = (env.get("IG_APP_SECRET") or "").strip()
    if not (app_id and app_secret):
        warnings.append(
            "IG_APP_ID/IG_APP_SECRET secrets are not set, so the token "
            "cannot auto-refresh; add them (Meta app settings) plus "
            "GH_SECRETS_PAT for zero-manual rotation, or rotate "
            "IG_ACCESS_TOKEN manually before expiry.")
        return token, health
    refreshed = refresh_long_lived_token(app_id, app_secret, token,
                                         env=env, opener=opener,
                                         sleeper=sleeper)
    if not refreshed.get("access_token"):
        warnings.append("IG token auto-refresh failed "
                        f"({refreshed.get('error')}); continuing with "
                        "the existing token. Rotate manually before "
                        "expiry (docs/SETUP.md).")
        return token, health
    fresh = refreshed["access_token"]
    expires_in = refreshed.get("expires_in")
    expires_value = "never"
    if isinstance(expires_in, (int, float)) and expires_in > 0:
        from datetime import timedelta
        expires_value = (now + timedelta(seconds=expires_in)).date().isoformat()
    page_token = derive_page_token(env, fresh, opener, sleeper=sleeper)
    final = page_token or fresh
    health.update({"refreshed": True, "page_token": bool(page_token),
                   "never_expires": bool(page_token),
                   "days_left": None if page_token else
                   (round(expires_in / 86400.0, 1)
                    if isinstance(expires_in, (int, float)) else None)})
    health["secret_updated"] = _persist_token(
        env, final, "never" if page_token else expires_value, warnings,
        github_opener=github_opener, sealer=sealer)
    return final, health


# Backwards-compatible alias (older name for the refresh step).
def _maybe_refresh_token(env: dict, token: str, opener,
                         warnings: list[str]) -> str:
    return ensure_fresh_token(env, token, opener, warnings)[0]


def _urllib_opener(method: str, url: str, headers: dict,
                   data: bytes | None, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), dict(response.headers)
    except urllib.error.HTTPError as exc:  # Graph errors arrive as 4xx JSON
        return exc.code, exc.read(), dict(exc.headers or {})


class _GraphError(Exception):
    """Parsed Graph API error; message is token-free by construction."""

    def __init__(self, status: int, payload: dict, context: str,
                 headers: dict | None = None, raw: bytes = b""):
        error = payload.get("error") or {}
        # rupload sometimes returns a flat/non-Graph error shape.
        if not error and payload:
            error = payload
        self.status = status
        self.context = context
        self.code = error.get("code")
        self.subcode = error.get("error_subcode")
        self.error_type = error.get("type")
        self.fbtrace_id = (error.get("fbtrace_id")
                           or (headers or {}).get("x-fb-trace-id")
                           or (headers or {}).get("X-Fb-Trace-Id"))
        self.user_title = error.get("error_user_title")
        self.user_message = error.get("error_user_msg")
        message = str(error.get("message") or self.user_message
                      or "unknown Graph API error")
        # Sanitised raw excerpt: Meta 400s with code=None are otherwise
        # undiagnosable. Never include credentials if echoed back.
        excerpt = raw[:600].decode("utf-8", "replace").strip()
        for marker in ("access_token", "OAuth "):
            if marker in excerpt:
                excerpt = excerpt.split(marker)[0] + marker + "<redacted>"
        self.raw_excerpt = excerpt
        detail = (f"{context}: HTTP {status} code={self.code} "
                  f"subcode={self.subcode} type={self.error_type} "
                  f"fbtrace_id={self.fbtrace_id}: {message}")
        if self.user_title:
            detail += f" [{self.user_title}]"
        if excerpt and message not in excerpt:
            detail += f" raw={excerpt!r}"
        super().__init__(detail)

    def diagnostics(self) -> dict:
        return {"context": self.context, "http_status": self.status,
                "code": self.code, "subcode": self.subcode,
                "type": self.error_type, "fbtrace_id": self.fbtrace_id,
                "error_user_title": self.user_title,
                "error_user_msg": self.user_message,
                "raw_excerpt": self.raw_excerpt}

    @property
    def token_expired(self) -> bool:
        return self.code in _TOKEN_EXPIRED_CODES

    @property
    def rate_limited(self) -> bool:
        return self.code in _RATE_LIMIT_CODES

    @property
    def transient(self) -> bool:
        return self.status >= 500 or self.status == 429 or self.rate_limited


def _is_transient(exc: BaseException) -> bool:
    """True for network failures worth retrying (SSL EOF/reset/timeout).

    Certificate-verification failures and plain 4xx Graph errors are
    NOT transient: retrying them only wastes the slot. URLError wraps
    the real cause in .reason (e.g. ssl.SSLEOFError for the Meta
    "EOF occurred in violation of protocol" failure).
    """
    if isinstance(exc, _GraphError):
        return exc.transient
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        if isinstance(reason, ssl.SSLCertVerificationError):
            return False
        return True
    if isinstance(exc, ssl.SSLCertVerificationError):
        return False
    if isinstance(exc, (ssl.SSLError, EOFError, ConnectionError,
                        TimeoutError, BrokenPipeError,
                        http.client.RemoteDisconnected,
                        http.client.IncompleteRead)):
        return True
    if isinstance(exc, OSError) and exc.errno in _TRANSIENT_ERRNOS:
        return True
    return False


def _backoff(attempt: int) -> float:
    return min(2.0 ** attempt, TRANSIENT_BACKOFF_CAP)


def _call(opener, method: str, url: str, *, headers: dict | None = None,
          data: bytes | None = None, context: str,
          retries: int = TRANSIENT_RETRIES, sleeper=time.sleep) -> dict:
    """One Graph/rupload request, retrying transient failures.

    SSL EOF/reset, timeouts and 5xx/429 responses retry up to
    `retries` times with exponential backoff (2s, 4s, 8s, capped).
    Non-transient errors (4xx, token expiry, cert failure) raise
    immediately. Callers with their own retry loop (rupload chunks,
    media_publish) pass retries=0 to avoid multiplying attempts.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            reply = opener(method, url, headers or {}, data, HTTP_TIMEOUT)
            status, body = reply[0], reply[1]
            resp_headers = reply[2] if len(reply) > 2 else {}
            try:
                payload = (json.loads(body.decode("utf-8", "replace"))
                           if body else {})
            except (ValueError, UnicodeDecodeError):
                payload = {}
            if status >= 400 or "error" in payload:
                raise _GraphError(status, payload, context, resp_headers, body)
            return payload if isinstance(payload, dict) else {}
        except Exception as exc:
            if attempt > retries or not _is_transient(exc):
                raise
            delay = _backoff(attempt)
            log.warning("IG %s transient failure (%s); retry %s/%s in %.0fs",
                        context, type(exc).__name__, attempt, retries, delay)
            sleeper(delay)


def _form(fields: dict) -> tuple[dict, bytes]:
    return ({"Content-Type": "application/x-www-form-urlencoded"},
            urllib.parse.urlencode(fields).encode())


def _graph_url(version: str, path: str, params: dict | None = None) -> str:
    url = f"{GRAPH_BASE}/{version}/{path.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    return url


def find_duplicate(opener, version: str, user_id: str, token: str,
                   marker: str, sleeper=time.sleep) -> dict | None:
    """Recent media whose caption carries the episode marker, if any."""
    if not marker:
        return None
    url = _graph_url(version, f"{user_id}/media", {
        "fields": "id,caption,permalink,timestamp",
        "limit": RECENT_MEDIA_LIMIT,
        "access_token": token,
    })
    payload = _call(opener, "GET", url,
                    context="duplicate-guard media scan", sleeper=sleeper)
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
                   chunk_size: int, sleeper=time.sleep) -> None:
    """Resumable rupload: 8MiB POSTs with offset/file_size headers.

    Headers match Meta's documented curl exactly (Authorization,
    offset, file_size only): an explicit Content-Type:
    application/octet-stream / Content-Length added 2027-01-01 is the
    prime suspect for the HTTP 400 code=None rupload rejection that
    followed, since chunk uploads succeeded before those headers and
    the 1080x1920 derivative itself is in spec (41MB, 68s, H.264
    High/yuv420p/30fps, AAC 48kHz, moov-first). urllib sets
    Content-Length itself. Meta normally replies {"success": true}
    with NO offset — that means
    the chunk was accepted, so advance locally. (Treating a missing
    offset as a stall falsely aborted every file after 4 chunks =
    32MiB.) An explicit server offset resumes from there; an explicit
    non-advancing offset retries the same chunk, as do transient
    transient network/5xx errors (SSL EOF/reset included), with
    backoff; non-transient 4xx errors raise immediately.
    """
    size = video_path.stat().st_size
    offset = 0
    stalls = 0
    max_stalls = TRANSIENT_RETRIES + 1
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
            }
            try:
                payload = _call(opener, "POST", upload_uri, headers=headers,
                                data=chunk, context="resumable video upload",
                                retries=0, sleeper=sleeper)
            except Exception as exc:
                if not _is_transient(exc):
                    raise
                stalls += 1
                if stalls > max_stalls:
                    raise
                log.warning("IG upload chunk at %s failed (%s); retry %s/%s",
                            offset, type(exc).__name__, stalls, max_stalls)
                sleeper(_backoff(stalls))
                continue
            raw = payload.get("offset")
            try:
                server_offset = int(raw) if raw is not None else None
            except (TypeError, ValueError):
                server_offset = None
            if server_offset is None:
                offset += len(chunk)  # success, no offset reported
                stalls = 0
            elif server_offset > offset:
                offset = min(server_offset, size)
                stalls = 0
            else:
                stalls += 1
                if stalls > max_stalls:
                    raise RuntimeError(
                        "resumable upload made no server-side progress "
                        f"(stuck near offset {offset} of {size})")
                sleeper(_backoff(stalls))

def publish_reel(video_path: Path, caption: str, marker: str = "", *,
                 env: dict | None = None, opener=None, cover_url: str | None = None,
                 chunk_size: int = DEFAULT_CHUNK_SIZE,
                 poll_attempts: int = DEFAULT_POLL_ATTEMPTS,
                 poll_interval: float = DEFAULT_POLL_INTERVAL,
                 sleeper=time.sleep, github_opener=None, sealer=None) -> dict:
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
    health: dict = {}

    def finish(result: dict) -> dict:
        if warnings:
            result["warnings"] = warnings
        if health:
            result["token_health"] = health
            if health.get("days_left") is not None:
                result["token_days_left"] = health["days_left"]
        return result

    try:
        token, health = ensure_fresh_token(
            env, token, opener, warnings, sleeper=sleeper,
            github_opener=github_opener, sealer=sealer)
        duplicate = find_duplicate(opener, version, user_id, token, marker,
                                   sleeper=sleeper)
        if duplicate:
            return finish(_result(
                "skipped",
                f"duplicate guard: marker {marker} already on Instagram "
                f"media {duplicate.get('id')}; not re-posting.",
                media_id=duplicate.get("id"),
                permalink=duplicate.get("permalink"), duplicate=True))

        # share_to_feed is NOT in Meta's supported parameter list for
        # resumable-upload Reel containers; sending unsupported params
        # is a known 400 source, so send only documented fields.
        # Fallback ladder on HTTP 400 (code=None rupload rejections):
        # attempt 2 = fresh container, minimal caption (marker only,
        # so duplicate guard still works), no cover, and the whole
        # file in ONE POST exactly like Meta's documented curl
        # (offset 0, file_size N, --data-binary). No video_url
        # fallback: that needs a public HTTPS host for the file,
        # which this zero-cost pipeline does not have; YouTube URLs
        # are not fetchable media URLs for Meta.
        attempts = [(caption, cover_url, chunk_size),
                    (f"ScaleWithTech Daily\n\n— {marker}" if marker
                     else "ScaleWithTech Daily", None,
                     max(video_path.stat().st_size, 1))]
        last_error = None
        for attempt_no, (cap, cover, chunk) in enumerate(attempts, 1):
            fields = {"media_type": "REELS", "upload_type": "resumable",
                      "caption": cap, "access_token": token}
            if cover and cover.startswith("https://"):
                fields["cover_url"] = cover
            elif cover:
                log.warning("IG cover_url ignored (not public HTTPS): %s",
                            cover[:80])
            headers, data = _form(fields)
            try:
                created = _call(opener, "POST",
                                _graph_url(version, f"{user_id}/media"),
                                headers=headers, data=data,
                                context="create Reel container",
                                sleeper=sleeper)
                container_id = created.get("id")
                if not container_id:
                    return finish(_result(
                        "failed",
                        "Graph API returned no container id for the Reel"))
                upload_uri = created.get("uri") or \
                    f"{RUPLOAD_BASE}/{version}/{container_id}"
                _upload_binary(opener, upload_uri, token, video_path,
                               chunk, sleeper=sleeper)
                break
            except _GraphError as exc:
                last_error = exc
                if exc.status != 400 or attempt_no == len(attempts):
                    raise
                log.warning("IG attempt %s rejected (%s); retrying with "
                            "fresh container, minimal caption, "
                            "single-shot upload", attempt_no, exc)
                already = find_duplicate(opener, version, user_id, token,
                                         marker, sleeper=sleeper)
                if already:
                    return finish(_result(
                        "skipped",
                        "duplicate guard: Reel already live after 400 "
                        f"retry check (media {already.get('id')})",
                        media_id=already.get("id"),
                        permalink=already.get("permalink"),
                        duplicate=True))
        else:  # pragma: no cover - loop always breaks or raises
            raise last_error

        status_code = ""
        for attempt in range(max(poll_attempts, 1)):
            payload = _call(
                opener, "GET",
                _graph_url(version, str(container_id), {
                    "fields": "status_code,status", "access_token": token}),
                context="poll Reel container status", sleeper=sleeper)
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
        # Publish is the one non-idempotent step: if Meta processed it
        # but the response died (SSL EOF), a blind retry could error or
        # double-post. Retry transient failures only after re-checking
        # the duplicate marker; if the Reel is already live, adopt it.
        published = None
        for attempt in range(1, TRANSIENT_RETRIES + 2):
            try:
                published = _call(
                    opener, "POST",
                    _graph_url(version, f"{user_id}/media_publish"),
                    headers=headers, data=data,
                    context="publish Reel container",
                    retries=0, sleeper=sleeper)
                break
            except Exception as exc:
                if attempt > TRANSIENT_RETRIES or not _is_transient(exc):
                    raise
                delay = _backoff(attempt)
                log.warning("IG publish transient failure (%s); checking "
                            "for an already-live Reel, retry %s/%s in %.0fs",
                            type(exc).__name__, attempt,
                            TRANSIENT_RETRIES, delay)
                sleeper(delay)
                already = find_duplicate(opener, version, user_id, token,
                                         marker, sleeper=sleeper)
                if already:
                    log.info("IG Reel already live after transient "
                             "publish failure: media=%s", already.get("id"))
                    return finish(_result(
                        "published",
                        "Reel published to @scalewithtech.daily",
                        media_id=already.get("id"),
                        permalink=already.get("permalink"),
                        container_id=container_id))
        media_id = published.get("id")
        permalink = None
        if media_id:  # best-effort; a permalink miss is not a failure
            try:
                info = _call(opener, "GET",
                             _graph_url(version, str(media_id), {
                                 "fields": "permalink",
                                 "access_token": token}),
                             context="fetch Reel permalink",
                             sleeper=sleeper)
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
        return finish(_result("failed", reason, container_id=container_id,
                              diagnostics=exc.diagnostics()))
    except Exception as exc:  # noqa: BLE001 - never raise into pipeline
        reason = f"Instagram publish failed ({type(exc).__name__}: {exc})"
        log.error("%s", reason)
        return finish(_result("failed", reason, container_id=container_id))


def refresh_long_lived_token(app_id: str, app_secret: str, token: str, *,
                             env: dict | None = None, opener=None,
                             sleeper=time.sleep) -> dict:
    """Exchange/refresh a long-lived user token (fb_exchange_token).

    GET /oauth/access_token with grant_type=fb_exchange_token. Returns
    {access_token, expires_in} or {error: ...}; never raises. Called
    automatically by ensure_fresh_token when IG_APP_ID/IG_APP_SECRET
    are configured and expiry is within REFRESH_WINDOW_DAYS; the fresh
    token is persisted to GitHub secrets when GH_SECRETS_PAT exists.
    See docs/SETUP.md section 6.
    """
    opener = opener or _urllib_opener
    url = _graph_url(api_version(env), "oauth/access_token", {
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": token,
    })
    try:
        payload = _call(opener, "GET", url, context="refresh IG token",
                        sleeper=sleeper)
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    if not payload.get("access_token"):
        return {"error": "Graph API returned no access_token"}
    return {"access_token": payload["access_token"],
            "expires_in": payload.get("expires_in")}
