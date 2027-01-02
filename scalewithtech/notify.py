"""Owner email notifications via Gmail SMTP (fail-soft, always).

Two events, for every future video (shared pipeline, both formats):

1. ``generated`` — after rendering + QA complete, before publishing.
2. ``published`` — after a successful YouTube publish (sent after the
   Instagram step so the mail can carry the Reel status/permalink too).

Configuration comes only from the environment (GitHub Actions
secrets/variables — see docs/SETUP.md section 7):

- ``GMAIL_APP_PASSWORD`` (secret): Gmail App Password for the sender
  account. Never logged, never written to result.json.
- ``MAIL_FROM`` / ``MAIL_TO`` (variables or secrets): sender and
  recipient. Either may be omitted; the other is used for both
  (mailing yourself). If both are omitted, both default to the
  channel owner's address (``DEFAULT_MAIL_ADDRESS``). Only a missing
  app password (or an invalid address) makes notifications report
  ``skipped``; nothing else changes.

Email is advisory only: every failure is caught and reported as
``{"status": "failed", "reason": ...}`` in result.json and the job
summary. It can never fail generation or publishing.
"""

from __future__ import annotations

import logging
import os
import re
import smtplib
import ssl
from email.message import EmailMessage

log = logging.getLogger(__name__)

DEFAULT_MAIL_ADDRESS = "sunilkpdevanga@gmail.com"

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # implicit TLS
SMTP_TIMEOUT_SECONDS = 20

_EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")


def _clean_address(value: str | None) -> str:
    return (value or "").strip()


def mail_config(env: dict | None = None) -> dict:
    """Resolve sender/recipient/password from env (never raises).

    Returns {"configured": bool, "from": str, "to": str,
    "password": str, "reason": str} — reason explains a skip.
    """
    env = os.environ if env is None else env
    mail_from = _clean_address(env.get("MAIL_FROM"))
    mail_to = _clean_address(env.get("MAIL_TO"))
    # Fallback: same address for both directions (mailing yourself);
    # both omitted -> the channel owner's default address.
    mail_from = mail_from or mail_to or DEFAULT_MAIL_ADDRESS
    mail_to = mail_to or mail_from
    # Gmail shows app passwords in space-separated groups; the spaces
    # are not part of the password.
    password = "".join((env.get("GMAIL_APP_PASSWORD") or "").split())
    config = {"configured": False, "from": mail_from, "to": mail_to,
              "password": password, "reason": ""}
    if not password:
        config["reason"] = ("GMAIL_APP_PASSWORD not configured; "
                            "email notifications skipped "
                            "(docs/SETUP.md section 7)")
    elif not mail_from:
        config["reason"] = ("MAIL_FROM/MAIL_TO not configured; "
                            "email notifications skipped "
                            "(docs/SETUP.md section 7)")
    elif not _EMAIL_RE.match(mail_from) or not _EMAIL_RE.match(mail_to):
        config["reason"] = ("MAIL_FROM/MAIL_TO is not a valid email "
                            "address; email notifications skipped")
    else:
        config["configured"] = True
    return config


def _mask(address: str) -> str:
    """Mask an address for result.json/summaries (artifacts are shared)."""
    local, _, domain = address.partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}***@{domain}"


def _one_line(text: object, limit: int = 160) -> str:
    """Collapse whitespace/newlines (header-injection safe subject)."""
    collapsed = " ".join(str(text or "").split())
    return collapsed[:limit].rstrip() or "(untitled)"


def _duration_text(result: dict) -> str:
    seconds = (result.get("video_qa") or {}).get("duration_seconds")
    if seconds is None:
        return "unknown"
    try:
        total = float(seconds)
    except (TypeError, ValueError):
        return str(seconds)
    minutes, secs = divmod(int(round(total)), 60)
    if minutes:
        return f"{minutes}m {secs:02d}s ({total:.1f}s)"
    return f"{total:.1f}s"


def _qa_text(result: dict) -> str:
    script_ok = (result.get("script_qa") or {}).get("passed")
    video_qa = result.get("video_qa") or {}
    video_ok = video_qa.get("passed")
    size = video_qa.get("size_mb")
    text = (f"script {'passed' if script_ok else 'FAILED'}, "
            f"video {'passed' if video_ok else 'FAILED'}")
    if size is not None:
        text += f", {size} MB"
    return text


def _run_lines(result: dict, env: dict) -> list[str]:
    """GitHub Actions run/artifact pointers, when the env provides them."""
    lines: list[str] = []
    run_id = (env.get("GITHUB_RUN_ID") or "").strip()
    repo = (env.get("GITHUB_REPOSITORY") or "").strip()
    server = (env.get("GITHUB_SERVER_URL") or "https://github.com").strip()
    server = server.rstrip("/")
    if run_id and repo:
        lines.append(f"Workflow run: {server}/{repo}/actions/runs/{run_id}")
        artifact = ("scalewithtech-short" if result.get("format") == "short"
                    else "scalewithtech-long")
        lines.append(f"Artifact: {artifact}-{run_id} "
                     "(video, thumbnail, captions, result.json; "
                     "kept 7 days)")
    elif run_id:
        lines.append(f"Workflow run ID: {run_id}")
    return lines


def _common_lines(result: dict, env: dict) -> list[str]:
    fmt = "Short" if result.get("format") == "short" else "Long-form"
    source = str(result.get("topic_source") or "unknown")
    if result.get("source_url"):
        source += f" ({result.get('source_name')}: {result['source_url']})"
    lines = [
        f"Title: {result.get('title')}",
        f"Format: {fmt}",
        f"Topic: {result.get('topic')} (angle: {result.get('angle')})",
        f"Topic source: {source}",
        f"Duration: {_duration_text(result)}",
        f"QA: {_qa_text(result)}",
        f"Voice: {result.get('voice_engine')}",
        f"Date/slot: {result.get('date')} slot {result.get('slot')}",
    ]
    flagship = result.get("flagship_gate") or result.get("flagship") or {}
    if flagship:
        state = (flagship.get("state") or flagship.get("status") or
                 ("ready_for_user_review"
                  if flagship.get("ready_for_user_review")
                  else "needs_improvement"))
        lines.append(f"Flagship checklist: {state}")
        reasons = (flagship.get("blocking_reasons") or
                   flagship.get("remediation_reasons") or
                   flagship.get("reasons") or [])
        for reason in list(reasons)[:8]:
            lines.append(f"  - {reason}")
    lines += _run_lines(result, env)
    return lines


def build_generated_email(result: dict, env: dict | None = None) -> tuple[str, str]:
    """(subject, body) for the generation-complete notification."""
    env = os.environ if env is None else env
    fmt = "Short" if result.get("format") == "short" else "Long-form"
    flagship = result.get("flagship_gate") or result.get("flagship") or {}
    ready = flagship.get("ready_for_user_review")
    label = ("ready for review" if ready else
             "generated (needs improvement)" if flagship else "generated")
    subject = _one_line(f"[ScaleWithTech] {fmt} {label}: "
                        f"{result.get('title')}")
    youtube = result.get("youtube") or {}
    visibility = youtube.get("visibility")
    if visibility:
        publish_line = (f"Publishing: requested ({visibility}); a second "
                        "email follows once YouTube publishing finishes.")
    else:
        publish_line = ("Publishing: not requested for this run "
                        "(artifact/preview only).")
    body = "\n".join(
        [("Your ScaleWithTech video passed every flagship checklist "
          "item and is ready for your review." if ready else
          "Your ScaleWithTech video was generated but did not pass "
          "every flagship checklist item; it is needs-improvement, "
          "not ready for review and not publishable." if flagship else
          "Your ScaleWithTech video has been generated."), ""]
        + _common_lines(result, env)
        + ["", publish_line, "",
           "— ScaleWithTech automation"]) + "\n"
    return subject, body


def build_published_email(result: dict, env: dict | None = None) -> tuple[str, str]:
    """(subject, body) for the YouTube-published notification."""
    env = os.environ if env is None else env
    fmt = "Short" if result.get("format") == "short" else "Long-form"
    published = result.get("published") or {}
    youtube = result.get("youtube") or {}
    url = published.get("url") or youtube.get("url") or ""
    subject = _one_line(f"[ScaleWithTech] {fmt} published on YouTube: "
                        f"{result.get('title')}")
    lines = ["Your ScaleWithTech video is published on YouTube.", ""]
    if url:
        lines.append(f"YouTube: {url}")
    if published.get("duplicate"):
        lines.append("Note: this episode was already on YouTube; the "
                     "duplicate guard prevented a second upload and the "
                     "link above is the existing video.")
    visibility = youtube.get("visibility")
    if visibility:
        lines.append(f"Visibility: {visibility}")
    playlists = result.get("playlists") or {}
    for entry in playlists.get("playlists") or []:
        line = f"Playlist: {entry.get('title')} ({entry.get('status')})"
        if entry.get("url"):
            line += f" — {entry['url']}"
        elif entry.get("error"):
            line += f" — {entry['error']}"
        lines.append(line)
    if not playlists.get("playlists") and playlists.get("reason"):
        lines.append(f"Playlist: {playlists.get('status', 'skipped')} "
                     f"— {playlists['reason']}")
    instagram = result.get("instagram") or {}
    if result.get("format") == "short":
        ig_line = f"Instagram (@scalewithtech.daily): {instagram.get('status', 'unknown')}"
        if instagram.get("permalink"):
            ig_line += f" — {instagram['permalink']}"
        elif instagram.get("reason"):
            ig_line += f" — {instagram['reason']}"
        lines.append(ig_line)
    lines += [""] + _common_lines(result, env)
    lines += ["", "— ScaleWithTech automation"]
    return subject, "\n".join(lines) + "\n"


def send_email(subject: str, body: str, env: dict | None = None,
               smtp_factory=None) -> dict:
    """Send one plain-text email via Gmail SMTP. Never raises.

    ``smtp_factory`` is injectable for tests: called as
    ``factory(host, port, timeout=..., context=...)`` and must return a
    context manager with ``login(user, password)`` and
    ``send_message(message)`` (smtplib.SMTP_SSL's interface).
    """
    config = mail_config(env)
    if not config["configured"]:
        log.info("Email notification skipped: %s", config["reason"])
        return {"status": "skipped", "reason": config["reason"]}
    message = EmailMessage()
    message["From"] = config["from"]
    message["To"] = config["to"]
    message["Subject"] = _one_line(subject, limit=300)
    message.set_content(body)
    factory = smtp_factory or smtplib.SMTP_SSL
    try:
        with factory(SMTP_HOST, SMTP_PORT,
                     timeout=SMTP_TIMEOUT_SECONDS,
                     context=ssl.create_default_context()) as smtp:
            smtp.login(config["from"], config["password"])
            smtp.send_message(message)
    except Exception as exc:  # noqa: BLE001 - email must never fail a run
        # Type + message only; the app password is never in either.
        reason = f"{type(exc).__name__}: {exc}"
        log.error("Email notification failed: %s", reason)
        return {"status": "failed", "reason": reason,
                "to": _mask(config["to"])}
    log.info("Email notification sent to %s: %s",
             _mask(config["to"]), message["Subject"])
    return {"status": "sent", "to": _mask(config["to"]),
            "subject": str(message["Subject"])}


def notify_generated(result: dict, env: dict | None = None,
                     smtp_factory=None) -> dict:
    """Generation-complete email. Never raises; returns status dict."""
    try:
        subject, body = build_generated_email(result, env=env)
        return {"event": "generated",
                **send_email(subject, body, env=env,
                             smtp_factory=smtp_factory)}
    except Exception as exc:  # noqa: BLE001 - advisory only
        log.error("Generated-email build failed: %s", exc)
        return {"event": "generated", "status": "failed",
                "reason": f"{type(exc).__name__}: {exc}"}


def notify_published(result: dict, env: dict | None = None,
                     smtp_factory=None) -> dict:
    """YouTube-published email (with link + Instagram status).

    Never raises. Callers invoke this only after a successful publish;
    the guard here keeps a stray call from mailing a link-less
    "published" claim.
    """
    published = result.get("published") or {}
    youtube = result.get("youtube") or {}
    if youtube.get("status") != "published" and not published.get("url"):
        return {"event": "published", "status": "skipped",
                "reason": "YouTube publishing did not succeed "
                          f"(status: {youtube.get('status', 'unknown')})"}
    try:
        subject, body = build_published_email(result, env=env)
        return {"event": "published",
                **send_email(subject, body, env=env,
                             smtp_factory=smtp_factory)}
    except Exception as exc:  # noqa: BLE001 - advisory only
        log.error("Published-email build failed: %s", exc)
        return {"event": "published", "status": "failed",
                "reason": f"{type(exc).__name__}: {exc}"}
