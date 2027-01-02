"""Real-time mechanism storyboards (pure stdlib contract).

User invariant (2027-01-02, Camera Translation 4/10): when the
lesson is a physical / real-world mechanism, the video must SHOW
that mechanism step by step in real time — phone camera scanning a
foreign sign, OCR boxes locking onto words, translation morphing
in place — never a generic dashboard/App mock ("Today 99%") with
text slides around it. The thumbnail/first frame shows the same
mechanism, not a dashboard.

This module is the shared contract: visuals.py renders the
storyboard kinds, script.py narrates the steps, metadata.py picks
the mechanism thumbnail hook, quality.py / script QA enforce it.
A physical-mechanism topic whose scenes route to a generic mock
(phone/chart/settings/chat/browser dashboard) fails QA.
"""

from __future__ import annotations

import re

# Generic dashboard/App mocks: banned for physical mechanisms.
GENERIC_MOCK_KINDS = frozenset(
    {"phone", "chart", "settings", "chat", "browser", "signup"})

# Camera/OCR/translation: the named 4/10 defect. Any two signals
# (or the slug) select the dedicated storyboard.
_CAMERA_OCR_SIGNALS = (
    "camera translation", "translate camera", "ocr",
    "text recognition", "read signs", "foreign sign",
    "foreign text", "sign translation", "live translate",
    "lens translate", "scan text", "scanning text",
)

# Physical / real-world mechanism families. A topic matching one
# of these must animate its actual mechanism (input object ->
# sensing/processing steps -> visible result), storyboarded from
# its own diagram chain, instead of a generic app dashboard.
_PHYSICAL_FAMILIES = (
    ("camera", ("camera", "photo", "lens", "sensor", "image",
                "picture", "video call", "selfie")),
    ("face", ("face unlock", "fingerprint", "biometric", "iris")),
    ("location", ("gps", "location", "maps", "navigation",
                  "satellite", "compass")),
    ("radio", ("wifi", "wi-fi", "bluetooth", "5g", "4g", "signal",
               "antenna", "nfc", "airplane mode")),
    ("power", ("battery", "charging", "charger", "wireless charging",
               "power bank")),
    ("audio", ("microphone", "speaker", "headphone", "earbud",
               "noise cancelling", "voice assistant", "hearing")),
    ("display", ("screen", "display", "brightness", "refresh rate",
                 "oled", "pixel", "touchscreen")),
    ("device", ("phone", "smartwatch", "wearable", "drone",
                "robot", "printer", "keyboard", "mouse")),
    ("home", ("thermostat", "doorbell", "smart lock", "fridge",
              "washing machine", "air conditioner", "microwave")),
    ("vehicle", ("electric car", "ev charging", "self-driving",
                 "autopilot", "brake", "engine")),
    ("body", ("heart rate", "sleep tracking", "step counter",
              "blood oxygen", "fitness tracker")),
)

# Step-by-step camera-translation storyboard: each step is a
# visible real-time animation beat AND a narrated teaching beat.
CAMERA_OCR_STEPS = (
    ("scan_sign", "Phone camera scans the foreign sign",
     ("scan", "camera", "sign")),
    ("detect_boxes", "OCR boxes lock onto each word",
     ("box", "boxes", "ocr", "detect")),
    ("read_characters", "Letter shapes become digital characters",
     ("character", "letter", "recognis", "recogniz")),
    ("translate_meaning", "Meaning is translated with context",
     ("translat", "meaning", "language")),
    ("morph_in_place", "Translation morphs over the sign in place",
     ("morph", "redraw", "in place", "over the")),
    ("offline_pack", "Downloaded language pack works offline",
     ("offline", "language pack", "downloaded")),
)

CAMERA_OCR_HOOK = "Watch sign rewrite itself in your language — offline?"
CAMERA_OCR_THUMBNAIL = "SIGN REWRITES ITSELF"
CAMERA_OCR_COMMENT = "What surprised?"
CAMERA_OCR_COMMENT_LABELS = (
    "OCR boxes", "meaning translation", "offline pack")
CAMERA_OCR_APPLICATION = (
    "Next trip, point camera; watch sign rewrite.")

# Spam filter: flagship review 5.5/10 (2027-01-02). Same three
# labels repeated for 62s, no email ever shown. Authored real-time
# storyboard: email arrives -> signals light -> example score meter
# climbs to 92 -> flies to Junk -> OTP misclassified -> rescue.
_SPAM_SIGNALS = (
    "spam filter", "spam folder", "junk mail", "junk folder",
    "email spam", "spam score", "not spam",
)
SPAM_FILTER_STEPS = (
    ("email_arrives", "A real email arrives in the inbox",
     ("email", "arrives", "inbox")),
    ("signals_light", "Sender, authentication, links and wording "
     "signals light up",
     ("signal", "sender", "authentication", "link", "wording")),
    ("score_meter", "Example spam score climbs to 92 percent",
     ("score", "92", "percent", "probability", "threshold")),
    ("flies_to_junk", "The message flies into Junk, not Inbox",
     ("junk", "folder", "flies", "lands")),
    ("otp_misclassified", "A real OTP mail can be misclassified",
     ("otp", "misclassif", "borderline", "false positive")),
    ("rescue_retrain", "Mark Not spam to rescue it and retrain",
     ("not spam", "rescue", "retrain", "marking", "reported")),
)
SPAM_FILTER_HOOK = "Why did email land in Junk? Rescue follows."
SPAM_FILTER_THUMBNAIL = "92% SPAM? JUNK!"
SPAM_FILTER_COMMENT = "What first?"
SPAM_FILTER_COMMENT_LABELS = (
    "checking Junk", "verifying sender", "reporting spam")
SPAM_FILTER_APPLICATION = "Check Junk before resending expected mail."

# Notification system design: sample37 self-review FAIL. The
# evergreen compression spoke noun piles ("systems events",
# "that couples") over a generic chat mock. Authored mechanism:
# event -> queue -> channel choice -> dedupe/rate cap -> retry
# with backoff -> dead-letter queue, with real proof code.
_NOTIFICATION_SIGNALS = (
    "notification system", "notification systems",
    "notification service", "notification design",
    "push email sms", "dead-letter queue", "dead letter queue")
NOTIFICATION_STEPS = (
    ("event_queued", "Checkout queues one notification event",
     ("queue", "queued", "event")),
    ("channel_choice", "Workers choose push, email, or SMS",
     ("push", "email", "sms", "channel")),
    ("dedupe_event", "Event ID deduplication drops duplicates",
     ("dedupe", "deduplication", "duplicate", "event id")),
    ("rate_cap", "Per-user rate cap prevents notification storms",
     ("rate cap", "per user", "cap")),
    ("retry_backoff", "Provider failures retry with backoff",
     ("retry", "retries", "backoff")),
    ("dead_letter", "Poison jobs park in the dead-letter queue",
     ("dead-letter", "dead letter", "dlq", "poison")),
)
NOTIFICATION_HOOK = "One slow email provider can stall checkout."
NOTIFICATION_THUMBNAIL = "QUEUE IT. DON'T WAIT"
NOTIFICATION_COMMENT = "Which safeguard first?"
NOTIFICATION_COMMENT_LABELS = (
    "queueing events", "deduping duplicates",
    "capping notifications")
NOTIFICATION_APPLICATION = (
    "Check your queue before providers slow checkout.")


def _field(obj, name, default=""):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _topic_text(topic) -> str:
    parts = [
        str(_field(topic, "slug", "") or "").replace("-", " "),
        str(_field(topic, "title", "") or ""),
        str(_field(topic, "category", "") or ""),
        str(_field(topic, "domain", "") or ""),
        " ".join(str(t) for t in (_field(topic, "tags", ()) or ())),
        " ".join(str(d) for d in (_field(topic, "diagram", ()) or ())),
        str(_field(topic, "hook", "") or ""),
    ]
    return " ".join(parts).lower()


def _hits(signals, text) -> int:
    return sum(1 for s in signals
               if re.search(r"\b" + re.escape(s) + r"\b", text))


def is_spam_filter(topic) -> bool:
    slug = str(_field(topic, "slug", "") or "")
    if "spam-filter" in slug or "spam_filter" in slug:
        return True
    text = _topic_text(topic)
    return _hits(_SPAM_SIGNALS, text) >= 2 or (
        "spam" in text and ("email" in text or "inbox" in text
                            or "junk" in text))


def is_notification_system(topic) -> bool:
    slug = str(_field(topic, "slug", "") or "")
    if "notification-system" in slug or \
            "notification_system" in slug:
        return True
    text = _topic_text(topic)
    return _hits(_NOTIFICATION_SIGNALS, text) >= 1 and (
        "notification" in text)


def is_camera_ocr(topic) -> bool:
    slug = str(_field(topic, "slug", "") or "")
    if "translate-camera" in slug or "camera-translat" in slug:
        return True
    text = _topic_text(topic)
    return _hits(_CAMERA_OCR_SIGNALS, text) >= 2 or (
        "camera" in text and "translat" in text)


def physical_family(topic) -> str:
    """Physical mechanism family for a topic, or '' for pure code.

    Curiosity topics are everyday mechanisms by construction; a
    coding topic only counts when its own title/tags name a
    physical device/sensor (a React lesson mentioning "phone" in
    passing must not hijack the storyboard)."""
    if topic is None:
        return ""
    if is_spam_filter(topic):
        return "email"
    if is_camera_ocr(topic):
        return "camera"
    if is_notification_system(topic):
        return "notification"
    text = _topic_text(topic)
    curiosity = str(_field(topic, "content_kind", "") or "") == \
        "curiosity"
    title_tags = " ".join([
        str(_field(topic, "title", "") or ""),
        " ".join(str(t) for t in (_field(topic, "tags", ()) or ())),
        str(_field(topic, "slug", "") or "").replace("-", " "),
    ]).lower()
    for family, signals in _PHYSICAL_FAMILIES:
        if curiosity and _hits(signals, text):
            return family
        if not curiosity and _hits(signals, title_tags) >= 2:
            return family
    return "everyday" if curiosity else ""


def storyboard_for(topic) -> dict | None:
    """Mechanism storyboard for a topic, or None for pure code.

    Steps are ordered visible beats. Camera translation gets its
    authored six-step storyboard; other physical topics derive
    theirs from the authored diagram chain (input -> mechanism ->
    result) so every curiosity/coding-device lesson animates its
    own mechanism instead of a dashboard."""
    if topic is None:
        return None
    if is_spam_filter(topic):
        return {
            "kind": "spam_filter",
            "family": "email",
            "steps": [
                {"id": sid, "label": label, "keywords": list(kw)}
                for sid, label, kw in SPAM_FILTER_STEPS],
            "hook_line": SPAM_FILTER_HOOK,
            "thumbnail_text": SPAM_FILTER_THUMBNAIL,
            "comment_question": SPAM_FILTER_COMMENT,
            "comment_labels": list(SPAM_FILTER_COMMENT_LABELS),
            "application_line": SPAM_FILTER_APPLICATION,
            "thumbnail_kind": "spam_filter",
        }
    if is_notification_system(topic):
        return {
            "kind": "notification_system",
            "family": "notification",
            "steps": [
                {"id": sid, "label": label, "keywords": list(kw)}
                for sid, label, kw in NOTIFICATION_STEPS],
            "hook_line": NOTIFICATION_HOOK,
            "thumbnail_text": NOTIFICATION_THUMBNAIL,
            "comment_question": NOTIFICATION_COMMENT,
            "comment_labels": list(NOTIFICATION_COMMENT_LABELS),
            "application_line": NOTIFICATION_APPLICATION,
            "thumbnail_kind": "notification_system",
        }
    if is_camera_ocr(topic):
        return {
            "kind": "camera_ocr",
            "family": "camera",
            "steps": [
                {"id": sid, "label": label, "keywords": list(kw)}
                for sid, label, kw in CAMERA_OCR_STEPS],
            "hook_line": CAMERA_OCR_HOOK,
            "thumbnail_text": CAMERA_OCR_THUMBNAIL,
            "comment_question": CAMERA_OCR_COMMENT,
            "comment_labels": list(CAMERA_OCR_COMMENT_LABELS),
            "application_line": CAMERA_OCR_APPLICATION,
            "thumbnail_kind": "camera_ocr",
        }
    family = physical_family(topic)
    if not family:
        return None
    diagram = [str(d).strip()
               for d in (_field(topic, "diagram", ()) or ())
               if str(d).strip()]
    points = [str(p).strip()
              for p in (_field(topic, "points", ()) or ())
              if str(p).strip()]
    labels = diagram[:3] or [p.rstrip(".") for p in points[:3]]
    if len(labels) < 3:
        labels = (labels + ["Input arrives", "Mechanism runs",
                            "Result lands"])[:3]
    steps = [{"id": "observe_input",
              "label": "Real input appears on screen",
              "keywords": []}]
    for i, label in enumerate(labels):
        words = [w for w in re.findall(r"[a-z]+", label.lower())
                 if len(w) > 3][:3]
        steps.append({"id": f"step_{i + 1}", "label": label,
                      "keywords": words})
    steps.append({"id": "visible_result",
                  "label": "Visible result lands",
                  "keywords": []})
    return {
        # Named physical families get the physical storyboard
        # renderer; other everyday topics storyboard through the
        # mechanism diagram (signup/username stories keep theirs).
        "kind": "physical" if family != "everyday" else "diagram",
        "family": family,
        "steps": steps,
        "hook_line": "",
        "thumbnail_text": "",
        "comment_question": "",
        "comment_labels": [],
        "application_line": "",
        "thumbnail_kind": "physical" if family != "everyday"
        else "diagram",
    }


def expected_mock_kind(topic, scene=None) -> str:
    """Storyboard mock kind a scene must render, or '' if free."""
    board = storyboard_for(topic)
    if board is None:
        return ""
    kind = str(_field(scene, "kind", "") or "") if scene else ""
    if kind in ("code", "demo_code", "demo_output", "cta"):
        return ""
    return board["kind"]


def storyboard_reasons(topic, scenes, mock_kinds=None) -> list[str]:
    """QA reasons a physical-mechanism script is not storyboarded.

    Enforces: storyboard exists with >=4 ordered steps; every
    keyworded step is narrated/shown somewhere in the script
    (scan -> boxes -> OCR -> translate -> morph -> offline);
    no scene routes to a generic dashboard/App mock when the
    caller supplies the renderer's mock kinds."""
    board = storyboard_for(topic)
    if board is None:
        return []
    reasons: list[str] = []
    steps = board["steps"]
    if len(steps) < 4:
        reasons.append(
            f"mechanism storyboard has {len(steps)} steps, "
            "needs >=4 step-by-step beats")
    scene_list = list(scenes or [])
    haystack = " ".join(
        " ".join([
            str(_field(s, "heading", "") or ""),
            str(_field(s, "body", "") or ""),
            str(_field(s, "narration", "") or ""),
            " ".join(str(b) for b in
                     (_field(s, "bullets", ()) or ())),
        ]) for s in scene_list).lower()
    for step in steps:
        keywords = step.get("keywords") or []
        if keywords and not any(kw in haystack for kw in keywords):
            reasons.append(
                f"storyboard step '{step['id']}' "
                f"({step['label']}) is never narrated or shown")
    if mock_kinds and board["kind"] in ("camera_ocr", "physical",
                                         "spam_filter",
                                         "notification_system"):
        for i, kind in enumerate(mock_kinds):
            if kind in GENERIC_MOCK_KINDS:
                reasons.append(
                    f"scene {i + 1} routes to generic dashboard "
                    f"mock '{kind}' for a physical mechanism "
                    f"(needs '{board['kind']}')")
    return list(dict.fromkeys(reasons))
