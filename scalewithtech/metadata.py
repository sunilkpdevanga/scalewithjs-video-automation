"""YouTube metadata: titles, descriptions, tags, uniqueness markers.

Every upload carries three machine-checkable tags so the channel's own
history proves what has already been published:
- marker:      swt-<format>-<slug>-<yyyymmdd>-s<slot>-<angle>  (this episode)
- fingerprint: swt-fp-<12 hex>  (hash of the normalised script narration)
- topic:       swt-topic-<slug> (topic identity across formats/angles)
youtube.check_uniqueness() compares all three, plus title similarity,
against recent uploads before anything is published.
"""

from __future__ import annotations

import copy
import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import date

from .config import (BRAND_HANDLE, BRAND_NAME, BRAND_WEBSITE,
                     BRAND_WEBSITE_URL, COVER_KEY_BOX_FRACTIONS,
                     COVER_SIZE, INSTAGRAM_HANDLE, centre_crop_bounds,
                     cover_key_box, series_for)
from . import storyboard
from .models import Script, Topic
from .script import canonical_for_text, rewrite_channel_title
from .topics import clean_lesson_text, is_first_person_title

# ---------------------------------------------------------------------------
# Flagship publishing-package constants (single source of truth)
#
# youtube.py imports the playlist mapping / playlist_titles_for from here
# (youtube already imports metadata, so the reverse import would be
# circular). Every flagship package carries these exact values; the
# validators below and youtube.build_insert_body reject anything else
# instead of silently publishing with the wrong disclosure/audience.
# ---------------------------------------------------------------------------

AI_DISCLOSURE = (
    "Disclosure: this video was produced with AI assistance (script, voice and "
    "motion graphics) and reviewed against the sources above.")
CONTAINS_SYNTHETIC_MEDIA = True
SELF_DECLARED_MADE_FOR_KIDS = False
AUDIENCE_NOT_MADE_FOR_KIDS = "not_made_for_kids"

TITLE_MAX_CHARS = 100
DESCRIPTION_MAX_CHARS = 4900      # house cap, under YouTube's 5000
TAGS_MAX_TOTAL_CHARS = 480        # house cap, under YouTube's ~500
TAG_MAX_CHARS = 100
HASHTAG_MAX = 5
THUMBNAIL_TEXT_MAX_WORDS = 5
INSTAGRAM_CAPTION_MAX_CHARS = 2200
LONG_CHAPTER_MIN = 5
LONG_CHAPTER_MAX = 8

# All 18 coding/facts pillars plus Tech Curiosity, sensibly grouped so a
# viewer bingeing one subject finds one obvious list (Node.js/Backend/
# APIs share a home; Browser & Performance reads better as Web
# Performance; Microfrontends and Microservices each get their own
# architecture list so the two series binge independently).
PLAYLIST_BY_CATEGORY = {
    "JavaScript": "JavaScript | ScaleWithTech",
    "TypeScript": "TypeScript | ScaleWithTech",
    "React": "React | ScaleWithTech",
    "Next.js": "Next.js | ScaleWithTech",
    "Microfrontends": "Microfrontends | ScaleWithTech",
    "Node.js": "Node.js & Backend | ScaleWithTech",
    "Backend": "Node.js & Backend | ScaleWithTech",
    "APIs": "Node.js & Backend | ScaleWithTech",
    "Microservices": "Microservices | ScaleWithTech",
    "Databases": "Databases | ScaleWithTech",
    "Security": "Security | ScaleWithTech",
    "Testing": "Testing | ScaleWithTech",
    "Browser & Performance": "Web Performance | ScaleWithTech",
    "DevOps & Cloud": "DevOps & Cloud | ScaleWithTech",
    "System Design": "System Design | ScaleWithTech",
    "AI Engineering": "AI Engineering | ScaleWithTech",
    "Career": "Developer Career | ScaleWithTech",
    "Tech Facts": "Tech Facts | ScaleWithTech",
    # Curiosity long-form (category "Tech Curiosity", topics.py):
    # its own bingeable list, matching the "Tech Curiosity,
    # Explained" series. Curiosity Shorts still go to Shorts only.
    "Tech Curiosity": "Tech Curiosity | ScaleWithTech",
}
CODING_DEMOS_PLAYLIST = "Coding Demos | ScaleWithTech"
SHORTS_PLAYLIST = "Shorts | ScaleWithTech"
FALLBACK_PLAYLIST = "Tech Lessons | ScaleWithTech"


def playlist_titles_for(fmt: str, category: str | None,
                        is_coding_demo: bool = False) -> list[str]:
    """Playlist titles a published video belongs in (ordered, unique).

    Long-form: its category playlist, plus Coding Demos for demo
    lessons. Shorts: the Shorts playlist only (one 50-unit insert per
    Short keeps a 3-Shorts day quota-safe; category bingeing is a
    long-form behaviour). Unknown categories fall back to Tech Lessons
    so a video is never left unfiled.

    Canonical implementation; youtube.playlist_titles_for re-exports
    this function so the metadata plan and the publish step can never
    drift apart.
    """
    if fmt == "short":
        return [SHORTS_PLAYLIST]
    titles = [PLAYLIST_BY_CATEGORY.get(category or "", FALLBACK_PLAYLIST)]
    if is_coding_demo and CODING_DEMOS_PLAYLIST not in titles:
        titles.append(CODING_DEMOS_PLAYLIST)
    return titles


def marker_tag(fmt: str, slug: str, on: date, slot: int = 0,
               angle: str = "core") -> str:
    return f"swt-{fmt}-{slug}-{on:%Y%m%d}-s{slot}-{angle}"


def topic_tag(slug: str) -> str:
    return f"swt-topic-{slug}"


def normalise_text(text: str) -> str:
    """Lowercase alphanumeric word stream, for fingerprinting/similarity."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def content_fingerprint(script: Script) -> str:
    """Stable 12-hex fingerprint of the exact spoken content.

    Includes format, topic and angle so the same words taught as a Short
    vs long-form, or from a different angle, are different episodes; the
    normalised narration makes trivial punctuation/casing edits collide.
    """
    payload = "|".join((script.format, script.topic_slug, script.angle,
                        normalise_text(script.narration)))
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def fingerprint_tag(script: Script) -> str:
    return f"swt-fp-{content_fingerprint(script)}"


def build_title(script: Script, topic: Topic) -> str:
    """Channel-voice title; first-person blog voice never reaches YouTube."""
    title = script.title.strip()
    if is_first_person_title(title):
        context = " ".join(topic.points) + " " + " ".join(topic.tags)
        title = rewrite_channel_title(title, context, topic.category)
    if script.format == "short" and "#shorts" not in title.lower():
        suffix = " #Shorts"
        title = title[:100 - len(suffix)].rstrip() + suffix
    return title[:100]


def _timestamp(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _lesson_bullets(script: Script, topic: Topic) -> list[str]:
    """Real lesson bullets: cleaned points, else script scene headings.

    Summary garbage (AI disclosure, meta text, first-person blog voice)
    is filtered by clean_lesson_text and can never become a bullet.
    """
    bullets: list[str] = []
    for point in topic.points:
        cleaned = clean_lesson_text(point)
        if len(cleaned.split()) >= 5:
            bullets.append(cleaned.rstrip("."))
    if len(bullets) < 3:
        for scene in script.scenes:
            if scene.kind in ("point", "code", "pitfall", "recap"):
                for bullet in scene.bullets:
                    cleaned = clean_lesson_text(bullet)
                    if len(cleaned.split()) >= 3 and \
                            cleaned not in bullets:
                        bullets.append(cleaned.rstrip("."))
            if len(bullets) >= 4:
                break
    if not bullets:
        bullets = [scene.heading for scene in script.scenes
                   if scene.kind in ("point", "code", "pitfall")][:4]
    return bullets[:5]


SHORTS_SERIES = "ScaleWithTech Daily"

CURIOSITY_SERIES = "Tech Curiosity, Explained"


DEMO_SERIES = "Build It Live"


def series_name(script: Script, topic: Topic) -> str:
    """Consistent series naming: Daily Shorts, named long-form series."""
    if script.format == "short":
        return SHORTS_SERIES
    if getattr(script, "lesson_format", "") == "coding-demo":
        return DEMO_SERIES
    if getattr(topic, "content_kind", "coding") == "curiosity":
        return CURIOSITY_SERIES
    return series_for(topic.category)


_THUMBNAIL_TEXT = {
    "cursor-pagination": "STOP SKIPPING ROWS",
    "offset-pagination": "OFFSET GETS SLOWER",
    "database-indexing": "ONE MISSING INDEX",
    "caching": "STALE CACHE LIES",
    "queues": "SPIKES BECOME BACKLOG",
    "rate-limiting": "ONE CLIENT, WHOLE BUDGET",
    "jwt-auth": "SIGNED, NOT ENCRYPTED",
    "idempotency": "NEVER CHARGE TWICE",
    "retries-backoff": "RETRIES CAUSE OUTAGES",
    "n-plus-one": "101 QUERIES, ONE PAGE",
    "connection-pooling": "POOLS KILL DATABASES",
    "closures": "CAPTURES VARIABLES, NOT VALUES",
    "event-loop": "PROMISES BEAT TIMERS",
    "react-memoization": "MEMOIZE LESS, RENDER FASTER",
    "react-effects": "EFFECTS ARE NOT DERIVATION",
    "typescript-narrowing": "ILLEGAL STATES, UNREPRESENTABLE",
    "sql-injection": "INPUT BECOMES SYNTAX",
    "xss": "INPUT BECOMES JAVASCRIPT",
    "cors": "CORS IS NOT SECURITY",
    "websockets": "POLLING IS THE BUG",
    "transactions": "ALL OR NOTHING",
    "circuit-breaker": "FAIL FAST, STAY UP",
    "http-caching": "ONE HEADER, EVERYONE'S PAGE",
    "big-o": "GROWTH RATE, NOT STOPWATCH",
    "testing-mocks": "GREEN TESTS, BROKEN PROD",
    "load-balancing": "SECOND SERVER BREAKS SESSIONS",
    "webhooks": "DUPLICATES ARE NORMAL",
    "debounce-throttle": "ONE REQUEST PER KEYSTROKE",
}


def thumbnail_text(script: Script, topic: Topic) -> str:
    """<=5 words, distinct from the title, stakes-first."""
    board = storyboard.storyboard_for(topic)
    if board and board.get("thumbnail_text"):
        return board["thumbnail_text"]
    from .demos import get_demo
    demo = get_demo(topic.slug)
    if demo is not None and demo.thumbnail:
        return demo.thumbnail
    lesson = canonical_for_text(
        f"{topic.title} {' '.join(topic.points)}",
        title_text=topic.title)
    if lesson is not None and lesson.key in _THUMBNAIL_TEXT:
        return _THUMBNAIL_TEXT[lesson.key]
    if getattr(topic, "content_kind", "coding") == "curiosity":
        stop = {"why", "how", "what", "who", "does", "can", "is",
                "your", "you", "the", "a", "an", "to", "of", "in",
                "on", "for", "with", "actually", "really"}
        words = [w.strip(".,:;!?") for w in topic.title.split()
                 if w.strip(".,:;!?").lower() not in stop][:4]
        return " ".join(words).upper() or "TECH CURIOSITY"
    hook = script.scenes[0].heading.strip(".?!") if script.scenes else ""
    name = re.sub(r"\s*\([^)]*\)\s*$", "",
                  topic.title.split(":")[0]).strip()
    words = f"{hook} {name}".split()[:4]
    while len(words) > 2 and words[-1].strip(".,:;!?").lower() in {
            "at", "the", "a", "an", "and", "or", "of", "to", "in", "on",
            "for", "with", "is", "are", "be", "as", "by"}:
        words.pop()
    text = " ".join(words).upper()
    if text.lower() == script.title.lower():
        text = (text + " EXPLAINED").split()
        text = " ".join(text[:5])
    return text


def build_description(script: Script, topic: Topic,
                      chapters: list[tuple[float, str]] | None = None) -> str:
    hook = clean_lesson_text(topic.hook)
    if len(hook.split()) < 5 or is_first_person_title(hook):
        # Fall back to the script's own hook scene, already QA-gated.
        hook = script.scenes[0].narration if script.scenes else topic.title
    payoff_scene = next(
        (sc for sc in script.scenes if sc.kind == "recap"), None) or next(
        (sc for sc in reversed(script.scenes)
         if sc.kind == "cta" and "payoff" in sc.heading.lower()), None)
    payoff = ""
    if payoff_scene is not None:
        # Never a truncated/numbered fragment in the description:
        # take the first complete sentence of the recap/payoff.
        for sentence in re.split(r"(?<=[.!?])\s+",
                                 payoff_scene.narration):
            candidate = sentence.strip().rstrip(".")
            tail = candidate.split()[-1].lower() if candidate \
                else ""
            if len(candidate.split()) >= 6 and not re.match(
                    r"^\d+[:.)]", candidate) and tail not in (
                    "seamless", "single", "simple", "real",
                    "whole", "everyday", "daily", "instant",
                    "automatic", "digital", "into", "onto",
                    "with", "for", "from", "than", "one",
                    "the", "a", "an", "and", "or", "to", "of"):
                payoff = candidate + "."
                break
    if not payoff:
        bullets = _lesson_bullets(script, topic)
        if bullets:
            payoff = bullets[0].rstrip(".") + "."
    hook_line = hook.strip()
    if hook_line and not hook_line.endswith((".", "!", "?")):
        hook_line += "."
    lines = [hook_line, payoff, ""] if payoff else [hook_line, ""]
    if script.angle != "core":
        from .script import angle_spec
        lines += [f"Episode angle: {angle_spec(script.angle)['label']}.", ""]
    lines.append("You will learn:")
    lines += [f"- {bullet}." if not bullet.endswith((".", "!", "?")) else f"- {bullet}" for bullet in _lesson_bullets(script, topic)]
    if chapters and script.format == "long":
        lines += ["", "Chapters:"]
        lines += [f"{_timestamp(start)} {label}" for start, label in chapters]
    if topic.origin == "trending" and topic.source_url:
        lines += ["", f"Trending source ({topic.source_name}): {topic.source_url}"]
    if topic.sources:
        lines += ["", "Sources and further reading:"]
        lines += [f"- {url}" for url in topic.sources]
    curiosity = getattr(topic, "content_kind", "coding") == "curiosity"
    if curiosity and topic.bridge:
        lines += ["", f"Bridge to coding: {topic.bridge}"]
    playlist_titles = playlist_titles_for(
        script.format, topic.category,
        is_coding_demo=getattr(script, "lesson_format", "") == "coding-demo")
    lines += [
        "",
        (f"Series: {series_name(script, topic)} — watch the playlist "
         f"\"{playlist_titles[0]}\" for the full path."),
        (f"Subscribe to {BRAND_NAME} on YouTube ({BRAND_HANDLE}) for "
         "everyday tech curiosity plus deeper coding lessons on "
         "JavaScript, frontend and backend libraries, system design "
         f"and AI engineering. More lessons: {BRAND_WEBSITE_URL}"
         if curiosity else
         f"Subscribe to {BRAND_NAME} on YouTube ({BRAND_HANDLE}) for daily "
         "Shorts and deeper long-form lessons on JavaScript, frontend and "
         "backend libraries, system design, AI engineering and interesting "
         f"tech facts. More lessons: {BRAND_WEBSITE_URL}"),
        f"Daily Reels on Instagram: {INSTAGRAM_HANDLE}. "
        "Tech, explained clearly.",
        "",
        AI_DISCLOSURE,
    ]
    hashtags = (["#ScaleWithTech", "#TechExplained", "#EverydayTech",
                 "#LearnToCode"] if curiosity else
                ["#ScaleWithTech", "#JavaScript", "#WebDevelopment",
                 "#Programming"])
    if script.format == "short":
        hashtags.insert(0, "#Shorts")
    category_tag = "#" + "".join(topic.category.replace("&", " ").split())
    if category_tag not in hashtags:
        hashtags.append(category_tag)
    lines += ["", " ".join(hashtags[:5])]  # hashtags max 5
    text = "\n".join(lines)
    if len(text) > 4900:
        # Cut at a line/sentence boundary, never mid-sentence.
        cut = text[:4900]
        boundary = max(cut.rfind("\n"), cut.rfind(". "))
        text = cut[:boundary + 1].rstrip() if boundary > 0 \
            else cut.rstrip()
    return text


def build_tags(script: Script, topic: Topic, on: date, slot: int = 0) -> list[str]:
    tags: list[str] = []
    curiosity = getattr(topic, "content_kind", "coding") == "curiosity"
    candidates = [marker_tag(script.format, topic.slug, on, slot, script.angle),
                  fingerprint_tag(script), topic_tag(topic.slug),
                  "scalewithtech", topic.category.lower(),
                  *[t.lower() for t in topic.tags],
                  *(["tech explained", "everyday tech",
                     "how technology works", "learn to code"]
                    if curiosity else
                    ["javascript", "web development",
                     "programming tutorial", "software engineering",
                     "coding"])]
    if getattr(script, "lesson_format", "") == "coding-demo":
        candidates[3:3] = ["coding demo", "code along", "build it live",
                           "live coding tutorial"]
    if script.format == "short":
        candidates.insert(3, "shorts")
    total = 0
    for tag in candidates:
        tag = tag.strip()[:100]
        if tag and tag not in tags and total + len(tag) + 1 <= 480:
            tags.append(tag)
            total += len(tag) + 1
    return tags


def pinned_comment(script: Script, topic: Topic) -> str:
    """Easy-choice pinned question: comment 1, 2 or 3."""
    beats = [sc.heading for sc in script.scenes
             if sc.heading[:2].rstrip(".").isdigit()][:3]
    options = " ".join(f"({i + 1}) {beat.split('.', 1)[-1].strip()}"
                       for i, beat in enumerate(beats))
    return (
        f"Comment 1, 2 or 3: which beat surprised you most? {options} "
        f"Reply below — every comment gets read. "
        f"This is part of \"{series_name(script, topic)}\"; "
        "the playlist link is in the description. "
        f"Subscribe for the next lesson, and find more at {BRAND_WEBSITE}. "
        "Save this one for your next project."
    )


def community_post(script: Script, topic: Topic) -> str:
    hook = clean_lesson_text(topic.hook) or (
        script.scenes[0].narration if script.scenes else "")
    return (
        f"New {'Short' if script.format == 'short' else 'lesson'}: "
        f"{build_title(script, topic)}\n"
        f"{hook}\n"
        f"Part of {series_name(script, topic)}. What should we cover next?"
    )


def _hashtag(phrase: str) -> str:
    """'event loop' -> '#EventLoop'; '' if nothing hashtag-safe remains."""
    words = re.findall(r"[A-Za-z0-9]+", phrase)
    if not words:
        return ""
    return "#" + "".join(w[:1].upper() + w[1:] for w in words)


def instagram_hashtags(topic: Topic, limit: int = 5) -> list[str]:
    """<=5 relevant hashtags: niche (topic/category) first, then broad.

    Instagram allows 30, but a tight relevant set reads premium and avoids
    spam signals; the cap is a hard design limit, enforced here.
    """
    candidates = [_hashtag(t) for t in topic.tags]
    candidates.append(_hashtag(topic.category))
    if getattr(topic, "content_kind", "coding") == "curiosity":
        candidates += ["#ScaleWithTech", "#TechExplained",
                       "#EverydayTech", "#TechReels", "#HowItWorks",
                       "#LearnToCode", "#Coding", "#Developer"]
    else:
        candidates += ["#ScaleWithTech", "#CodingTips", "#TechReels",
                       "#Programming", "#WebDevelopment",
                       "#SoftwareEngineering", "#LearnToCode",
                       "#Coding", "#Developer"]
    tags: list[str] = []
    seen: set[str] = set()
    for tag in candidates:
        if tag and len(tag) > 2 and tag.lower() not in seen:
            seen.add(tag.lower())
            tags.append(tag)
        if len(tags) >= limit:
            break
    return tags[:limit]


def instagram_caption(script: Script, topic: Topic,
                      marker: str | None = None) -> str:
    """Reels caption for @scalewithtech.daily, funneling to YouTube.

    Structure: hook first line (the only line guaranteed visible before
    "...more"), value bullets, the same comment 1/2/3 CTA used on
    YouTube, follow/YouTube lines, <=5 hashtags, and a subtle marker
    line carrying the episode marker — instagram.py searches recent
    captions for that marker as its duplicate guard, so it must survive
    verbatim. YouTube Subscribe + scalewithtech.pages.dev are primary;
    Instagram follow is secondary (UDxoj0Q9toQ 3/10 review).
    """
    hook = clean_lesson_text(topic.hook)
    if len(hook.split()) < 5 or is_first_person_title(hook) \
            or len(hook) > 130:
        hook = build_title(script, topic).replace(" #Shorts", "").strip()
    bullets = _lesson_bullets(script, topic)[:4]
    beats = [sc.heading for sc in script.scenes
             if sc.heading[:2].rstrip(".").isdigit()][:3]
    options = " ".join(f"({i + 1}) {beat.split('.', 1)[-1].strip()}"
                       for i, beat in enumerate(beats))
    lines = [hook, ""]
    if bullets:
        lines.append("What you'll learn:")
        lines += [f"• {bullet}" for bullet in bullets]
        lines.append("")
    lines += [
        f"Comment 1, 2 or 3: which beat surprised you most? {options}".strip(),
        "Save this for your next project and share it with a developer "
        "who needs it.",
        "",
        f"Subscribe on YouTube: {BRAND_HANDLE} "
        f"({series_name(script, topic)} series). More: {BRAND_WEBSITE}",
        f"Follow {INSTAGRAM_HANDLE} for one clear tech idea every day.",
        "",
        " ".join(instagram_hashtags(topic)),
    ]
    if marker:
        lines += ["", f"— {marker}"]
    caption = "\n".join(lines)
    if len(caption) > 2200:  # Instagram caption hard limit
        cut = caption[:2200]
        boundary = max(cut.rfind("\n"), cut.rfind(". "))
        caption = cut[:boundary + 1].rstrip() \
            if boundary > 0 else cut.rstrip()
        if marker and marker not in caption:
            tail = f"\n— {marker}"
            caption = caption[:2200 - len(tail)].rstrip() + tail
    return caption


# ---------------------------------------------------------------------------
# Flagship metadata validation helpers
#
# Report shape mirrors quality.py: {"passed": bool, "checks":
# [{"name", "ok", "detail"}, ...], "blocking_reasons": [str, ...]}.
# These are pure text/dict checks (no network, no rendering) so the
# flagship gate can run them on a freshly built metadata dict or on a
# loaded upload-metadata.json before anything is sent/published.
# ---------------------------------------------------------------------------

_HASHTAG_RE = re.compile(r"(?<![A-Za-z0-9_])#[A-Za-z0-9_]+")
_MARKER_LINE_RE = re.compile(
    r"swt-(?:short|long)-[a-z0-9-]+-\d{8}-s\d+(?:-[a-z-]+)?")
_CHAPTER_LINE_RE = re.compile(
    r"^(\d+):([0-5]\d)(?::([0-5]\d))?\s+(\S.*)$")


def _check(checks: list[dict], name: str, ok: bool, detail: str) -> bool:
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    return bool(ok)


def _report(checks: list[dict]) -> dict:
    blocking = [f"{c['name']}: {c['detail']}" for c in checks if not c["ok"]]
    return {"passed": not blocking, "checks": checks,
            "blocking_reasons": blocking}


def _hashtags(text: str) -> list[str]:
    return _HASHTAG_RE.findall(text or "")


def _parse_chapters(description: str) -> list[tuple[float, str]]:
    chapters: list[tuple[float, str]] = []
    for line in (description or "").splitlines():
        match = _CHAPTER_LINE_RE.match(line.strip())
        if not match:
            continue
        first, second, third, label = match.groups()
        if third is not None:
            start = int(first) * 3600 + int(second) * 60 + int(third)
        else:
            start = int(first) * 60 + int(second)
        chapters.append((float(start), label.strip()))
    return chapters


def validate_instagram_caption(caption: str, marker: str | None = None,
                               expected_hook: str | None = None,
                               require_marker: bool = True) -> dict:
    """Gate an Instagram Reel caption before it may be sent.

    Hook first line, concrete Comment 1/2/3 question with options,
    YouTube subscribe + handle, Instagram handle, website, <=5
    hashtags, the episode duplicate marker (existing convention:
    instagram.py searches recent captions for it), <=2200 chars.
    ``require_marker=False`` is only for a promo-Short draft whose
    marker is minted after approval; a publishable caption must
    carry it.
    """
    caption = caption or ""
    checks: list[dict] = []
    lines = [line.strip() for line in caption.splitlines() if line.strip()]
    first = lines[0] if lines else ""
    hook_ok = (
        len(first.split()) >= 3 and len(first) <= 150
        and not first.startswith(("#", "—", "-"))
        and not re.match(r"(?i)(comment|subscribe|follow|save this)\b",
                         first))
    if expected_hook:
        hook_ok = hook_ok and first == expected_hook.strip()
    _check(checks, "instagram_caption_hook_first_line", hook_ok,
           f"first line is the hook ({len(first)} chars)"
           if hook_ok else
           "first line must be the hook (3+ words, <=150 chars, not a "
           "hashtag/marker/CTA"
           + (", exactly the expected hook" if expected_hook else "")
           + f"); got {first[:80]!r}")
    comment_ok = bool(re.search(r"(?i)comment\s+1\s*,\s*2\s+or\s+3",
                                caption)) and "?" in caption
    _check(checks, "instagram_caption_comment_question", comment_ok,
           "Comment 1, 2 or 3 question present" if comment_ok
           else "caption needs a 'Comment 1, 2 or 3: ...?' question")
    options_ok = all(f"({i})" in caption for i in (1, 2, 3))
    _check(checks, "instagram_caption_comment_options", options_ok,
           "comment options (1) (2) (3) present" if options_ok
           else "comment question needs concrete (1) (2) (3) options")
    subscribe_ok = ("subscribe on youtube" in caption.lower()
                    and BRAND_HANDLE in caption)
    _check(checks, "instagram_caption_youtube_subscribe", subscribe_ok,
           f"Subscribe on YouTube {BRAND_HANDLE} present" if subscribe_ok
           else f"caption needs 'Subscribe on YouTube: {BRAND_HANDLE}'")
    _check(checks, "instagram_caption_instagram_handle",
           INSTAGRAM_HANDLE in caption,
           f"{INSTAGRAM_HANDLE} present"
           if INSTAGRAM_HANDLE in caption
           else f"caption needs {INSTAGRAM_HANDLE}")
    _check(checks, "instagram_caption_website", BRAND_WEBSITE in caption,
           f"{BRAND_WEBSITE} present" if BRAND_WEBSITE in caption
           else f"caption needs {BRAND_WEBSITE}")
    tags = _hashtags(caption)
    _check(checks, "instagram_caption_hashtags",
           1 <= len(tags) <= HASHTAG_MAX,
           f"{len(tags)} hashtags (max {HASHTAG_MAX})"
           if 1 <= len(tags) <= HASHTAG_MAX
           else f"caption has {len(tags)} hashtags; need 1-{HASHTAG_MAX}")
    if marker:
        marker_ok = caption.count(marker) == 1
        marker_detail = (f"duplicate marker {marker} present once"
                         if marker_ok else
                         f"caption must carry duplicate marker {marker} "
                         "exactly once")
    elif require_marker:
        found = _MARKER_LINE_RE.findall(caption)
        marker_ok = len(found) == 1
        marker_detail = (f"duplicate marker {found[0]} present"
                         if marker_ok else
                         "caption must carry exactly one swt- episode "
                         "duplicate marker")
    else:
        marker_ok = True
        marker_detail = "draft caption; marker minted after approval"
    _check(checks, "instagram_caption_duplicate_marker", marker_ok,
           marker_detail)
    _check(checks, "instagram_caption_length",
           0 < len(caption) <= INSTAGRAM_CAPTION_MAX_CHARS,
           f"{len(caption)} chars (max {INSTAGRAM_CAPTION_MAX_CHARS})"
           if 0 < len(caption) <= INSTAGRAM_CAPTION_MAX_CHARS
           else f"caption is {len(caption)} chars; need "
                f"1-{INSTAGRAM_CAPTION_MAX_CHARS}")
    return _report(checks)


def validate_seo_metadata(metadata: dict,
                          chapters: list[tuple[float, str]] | None = None
                          ) -> dict:
    """Gate title/description/tags/thumbnail text for YouTube SEO.

    Title length (+ #Shorts on Shorts), description hook + lesson
    bullets + Long chapters (5-8, starting 0:00, increasing) +
    series/playlist + subscribe/website/Instagram + exact AI
    disclosure + <=5 hashtags, tag limits with marker/fingerprint/
    topic tags, thumbnail text <=5 words and distinct from title.
    ``chapters`` (pipeline timings) is cross-checked against the
    description when supplied; otherwise chapters are parsed from
    the description itself.
    """
    metadata = metadata or {}
    fmt = str(metadata.get("format") or "")
    title = str(metadata.get("title") or "")
    description = str(metadata.get("description") or "")
    tags = metadata.get("tags") or []
    thumbnail = str(metadata.get("thumbnail_text") or "")
    checks: list[dict] = []

    _check(checks, "seo_format", fmt in ("short", "long"),
           f"format {fmt!r}" if fmt in ("short", "long")
           else f"format must be short|long, got {fmt!r}")
    _check(checks, "seo_title_length",
           10 <= len(title) <= TITLE_MAX_CHARS,
           f"title {len(title)} chars (max {TITLE_MAX_CHARS})"
           if 10 <= len(title) <= TITLE_MAX_CHARS
           else f"title is {len(title)} chars; need 10-{TITLE_MAX_CHARS}")
    if fmt == "short":
        _check(checks, "seo_title_shorts", "#shorts" in title.lower(),
               "Short title carries #Shorts"
               if "#shorts" in title.lower()
               else "Short title must carry #Shorts")
    elif fmt == "long":
        _check(checks, "seo_title_shorts", "#shorts" not in title.lower(),
               "Long title has no #Shorts"
               if "#shorts" not in title.lower()
               else "Long title must not carry #Shorts")

    desc_lines = [line.strip() for line in description.splitlines()
                  if line.strip()]
    first = desc_lines[0] if desc_lines else ""
    hook_ok = (len(first.split()) >= 5
               and not re.match(
                   r"(?i)(you will learn|series:|subscribe|disclosure|"
                   r"chapters:|#)", first))
    _check(checks, "seo_description_hook", hook_ok,
           "description opens with the hook" if hook_ok
           else "description first line must be a 5+ word hook, "
                f"got {first[:80]!r}")
    bullets: list[str] = []
    in_bullets = False
    for line in description.splitlines():
        stripped = line.strip()
        if stripped.lower() == "you will learn:":
            in_bullets = True
            continue
        if in_bullets:
            if stripped.startswith("- "):
                bullets.append(stripped[2:].strip())
            elif stripped:
                break
    _check(checks, "seo_description_bullets", len(bullets) >= 3,
           f"{len(bullets)} lesson bullets under 'You will learn:'"
           if len(bullets) >= 3
           else "description needs 'You will learn:' with 3+ bullets")
    _check(checks, "seo_description_length",
           0 < len(description) <= DESCRIPTION_MAX_CHARS,
           f"description {len(description)} chars "
           f"(max {DESCRIPTION_MAX_CHARS})"
           if 0 < len(description) <= DESCRIPTION_MAX_CHARS
           else f"description is {len(description)} chars; need "
                f"1-{DESCRIPTION_MAX_CHARS}")

    if fmt == "long":
        effective = ([(float(start), str(label))
                      for start, label in chapters]
                     if chapters is not None
                     else _parse_chapters(description))
        starts = [start for start, _label in effective]
        labels_ok = all(label.strip() for _s, label in effective)
        chapters_ok = (LONG_CHAPTER_MIN <= len(effective) <= LONG_CHAPTER_MAX
                       and starts[:1] == [0.0]
                       and starts == sorted(starts)
                       and len(set(starts)) == len(starts)
                       and labels_ok)
        detail = (f"{len(effective)} chapters from 0:00, increasing"
                  if chapters_ok else
                  f"Long needs {LONG_CHAPTER_MIN}-{LONG_CHAPTER_MAX} "
                  "chapters starting at 0:00 with increasing timestamps "
                  f"and labels; got {len(effective)} "
                  f"({[ _timestamp(s) for s in starts]})")
        if chapters_ok and chapters is not None:
            missing = [label for start, label in effective
                       if f"{_timestamp(start)} {label}" not in description]
            if missing:
                chapters_ok = False
                detail = ("chapters missing from description: "
                          + ", ".join(missing))
        _check(checks, "seo_description_chapters", chapters_ok, detail)
    else:
        _check(checks, "seo_description_chapters", True,
               "chapters not required for Shorts")

    series = str(metadata.get("series") or "")
    playlist_titles = metadata.get("playlist_titles") or []
    series_ok = bool(series) and series in description \
        and "playlist" in description.lower()
    if playlist_titles:
        series_ok = series_ok and str(playlist_titles[0]) in description
    _check(checks, "seo_description_series_playlist", series_ok,
           f"series {series!r} + playlist in description" if series_ok
           else "description must name the series and its playlist"
                + (f" {playlist_titles[0]!r}" if playlist_titles else ""))
    subscribe_ok = ("subscribe" in description.lower()
                    and BRAND_HANDLE in description)
    _check(checks, "seo_description_subscribe", subscribe_ok,
           f"subscribe {BRAND_HANDLE} in description" if subscribe_ok
           else f"description needs subscribe + {BRAND_HANDLE}")
    _check(checks, "seo_description_website",
           BRAND_WEBSITE in description,
           f"{BRAND_WEBSITE} in description"
           if BRAND_WEBSITE in description
           else f"description needs {BRAND_WEBSITE}")
    _check(checks, "seo_description_instagram",
           INSTAGRAM_HANDLE in description,
           f"{INSTAGRAM_HANDLE} in description"
           if INSTAGRAM_HANDLE in description
           else f"description needs {INSTAGRAM_HANDLE}")
    _check(checks, "seo_description_ai_disclosure",
           AI_DISCLOSURE in description,
           "exact AI disclosure in description"
           if AI_DISCLOSURE in description
           else "description must carry the exact AI disclosure text")
    desc_tags = _hashtags(description)
    _check(checks, "seo_description_hashtags",
           1 <= len(desc_tags) <= HASHTAG_MAX,
           f"{len(desc_tags)} description hashtags (max {HASHTAG_MAX})"
           if 1 <= len(desc_tags) <= HASHTAG_MAX
           else f"description has {len(desc_tags)} hashtags; "
                f"need 1-{HASHTAG_MAX}")

    tags_ok = (isinstance(tags, list) and bool(tags)
               and all(isinstance(t, str) and t.strip()
                       and len(t) <= TAG_MAX_CHARS for t in tags)
               and len(set(tags)) == len(tags)
               and sum(len(t) + 1 for t in tags) <= TAGS_MAX_TOTAL_CHARS)
    _check(checks, "seo_tags_limits", tags_ok,
           f"{len(tags) if isinstance(tags, list) else 0} tags, "
           f"{sum(len(t) + 1 for t in tags if isinstance(t, str))} "
           f"chars (max {TAGS_MAX_TOTAL_CHARS})" if tags_ok
           else "tags must be unique non-empty strings, each "
                f"<={TAG_MAX_CHARS} chars, total "
                f"<={TAGS_MAX_TOTAL_CHARS} chars")
    tag_set = set(tags) if isinstance(tags, list) else set()
    for name, key in (("seo_tags_marker", "marker"),
                      ("seo_tags_fingerprint", "fingerprint_tag"),
                      ("seo_tags_topic", "topic_tag")):
        value = metadata.get(key)
        _check(checks, name, bool(value) and value in tag_set,
               f"{key} {value!r} in tags" if value and value in tag_set
               else f"tags must carry {key} {value!r}")

    thumb_words = thumbnail.split()
    title_norm = normalise_text(title.replace("#Shorts", ""))
    thumb_ok = (1 <= len(thumb_words) <= THUMBNAIL_TEXT_MAX_WORDS
                and normalise_text(thumbnail) != title_norm)
    _check(checks, "seo_thumbnail_text", thumb_ok,
           f"thumbnail {thumbnail!r} ({len(thumb_words)} words, "
           "distinct from title)" if thumb_ok
           else f"thumbnail text must be 1-{THUMBNAIL_TEXT_MAX_WORDS} "
                f"words and distinct from the title; got {thumbnail!r}")
    return _report(checks)


# ---------------------------------------------------------------------------
# Flagship publishing package
#
# build_metadata() embeds this package (as a plain JSON dict) under
# "flagship_package" plus top-level mirrors of the fields publishers
# read directly. The package is a *plan + gate*, not a publish action:
# playlist/end-screen/promo entries describe what must happen after a
# public publish / after user approval, and metadata_ready is False
# until SEO (and, for Shorts, the Instagram caption) validation passes.
# Script/visual QA remain separate gates; nothing here overrides them.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FlagshipMetadataPackage:
    """Gated metadata/publishing plan for one flagship episode."""

    format: str
    topic_slug: str
    title: str
    marker: str
    series: str
    playlist_titles: list[str]
    playlist_plan: dict
    ai_disclosure: str = AI_DISCLOSURE
    contains_synthetic_media: bool = CONTAINS_SYNTHETIC_MEDIA
    self_declared_made_for_kids: bool = SELF_DECLARED_MADE_FOR_KIDS
    audience: str = AUDIENCE_NOT_MADE_FOR_KIDS
    flagship_default: bool = True
    captions: dict = field(default_factory=dict)
    end_screen: dict | None = None        # Long only
    promo_short: dict | None = None       # Long only, approval-gated
    instagram_cover: dict | None = None   # Short only
    instagram_caption_validation: dict | None = None  # Short only
    seo_validation: dict = field(default_factory=dict)
    metadata_ready: bool = False
    gate_status: str = "blocked"          # ready | blocked
    blocking_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["publish_gate"] = {
            "metadata_ready": self.metadata_ready,
            "gate_status": self.gate_status,
            "blocking_reasons": list(self.blocking_reasons),
            # A Long may publish while its promo Short is still
            # awaiting approval; the promo itself may not.
            "promo_short_eligible": bool(
                self.promo_short and self.promo_short.get("eligible")),
        }
        return data


def _hook_line(script: Script, topic: Topic) -> str:
    """Caption/description hook, mirroring instagram_caption's choice."""
    hook = clean_lesson_text(topic.hook)
    if len(hook.split()) < 5 or is_first_person_title(hook) \
            or len(hook) > 130:
        hook = build_title(script, topic).replace(" #Shorts", "").strip()
    return hook


def _comment_question(script: Script, topic: Topic) -> str:
    board = storyboard.storyboard_for(topic)
    if board and board.get("comment_question") \
            and board.get("comment_labels"):
        options = " ".join(
            f"({i + 1}) {label}"
            for i, label in enumerate(board["comment_labels"][:3]))
        return (f"Comment 1, 2 or 3: {board['comment_question']} "
                f"{options}").strip()
    beats = [sc.heading for sc in script.scenes
             if sc.heading[:2].rstrip(".").isdigit()][:3]
    options = " ".join(f"({i + 1}) {beat.split('.', 1)[-1].strip()}"
                       for i, beat in enumerate(beats))
    return (f"Comment 1, 2 or 3: which beat surprised you most? "
            f"{options}").strip()


def _mechanism_kind(topic: Topic, mechanism_kind: str | None) -> str:
    if mechanism_kind:
        return str(mechanism_kind)
    board = storyboard.storyboard_for(topic)
    if board:
        return str(board.get("thumbnail_kind") or board.get("kind") or "")
    return ""


def instagram_cover_spec(thumbnail_text_value: str,
                         mechanism_kind: str = "",
                         path: str = "reel-cover.jpg") -> dict:
    """Instagram Reel cover spec for a Short (2160x3840 master cover).

    Key text must survive the profile-grid 1:1 and feed 4:5 centre
    crops and stay inside the union-safe right edge; the pixel boxes
    come from config so visuals/metadata can never disagree.
    """
    width, height = COVER_SIZE
    return {
        "path": path,
        "caption_path": "instagram-caption.txt",
        "width": width,
        "height": height,
        "dimensions": f"{width}x{height}",
        "thumbnail_text": thumbnail_text_value,
        "mechanism_kind": mechanism_kind or "",
        "safe_crop": {
            "key_box_fractions": list(COVER_KEY_BOX_FRACTIONS),
            "key_box_px": list(cover_key_box(width, height)),
            "grid_1x1_crop_px": list(
                centre_crop_bounds(width, height, 1, 1)),
            "feed_4x5_crop_px": list(
                centre_crop_bounds(width, height, 4, 5)),
            "rule": ("logo + thumbnail text + mechanism inside "
                     "key_box_px; nothing essential in the right rail "
                     "or bottom caption zone"),
        },
    }


def build_end_screen_plan(script: Script, topic: Topic,
                          playlist_titles: list[str]) -> dict | None:
    """Long-form end-screen/outro plan (None for Shorts).

    The Data API cannot apply end screens, so this is an explicit
    plan for the rendered outro / Studio step, never a claim that it
    was applied: next lesson + playlist/series + subscribe are native
    end-screen element kinds; website/Instagram ride the outro card
    (and pinned comment/description), last, in house CTA order.
    No next-video id is invented: it resolves at publish time from
    the series playlist.
    """
    if script.format != "long":
        return None
    primary_playlist = playlist_titles[0] if playlist_titles else ""
    return {
        "status": "planned_not_api_applied",
        "placement": "final_20_seconds",
        "duration_seconds": 20,
        "elements": [
            {"kind": "next_lesson", "element_type": "video",
             "label": "Next lesson",
             "target": {"resolve_at_publish": True,
                        "from_playlist": primary_playlist,
                        "series": series_name(script, topic)}},
            {"kind": "subscribe", "element_type": "subscribe",
             "label": "Subscribe on YouTube", "target": BRAND_HANDLE},
            {"kind": "playlist_series", "element_type": "playlist",
             "label": series_name(script, topic),
             "target": primary_playlist},
            {"kind": "website_instagram", "element_type": "outro_card",
             "label": f"{BRAND_WEBSITE} · {INSTAGRAM_HANDLE}",
             "target": {"website": BRAND_WEBSITE_URL,
                        "instagram": INSTAGRAM_HANDLE},
             "order": "last"},
        ],
    }


def build_promo_short_plan(script: Script, topic: Topic,
                           metadata: dict,
                           mechanism_kind: str = "",
                           approved: bool = False) -> dict | None:
    """Promo Short plan for a Long (None for Shorts).

    Status is awaiting_approval and eligible is False until the Long
    itself is approved; only then may the promo be generated/sent.
    The draft IG caption carries no marker yet — the promo episode
    marker is minted on approval so the duplicate guard keys on the
    promo episode, never on the Long.
    """
    if script.format != "long":
        return None
    source_title = str(metadata.get("title") or build_title(script, topic))
    promo_title = source_title.replace(" #Shorts", "").strip()
    suffix = " #Shorts"
    promo_title = promo_title[:100 - len(suffix)].rstrip() + suffix
    thumbnail = str(metadata.get("thumbnail_text")
                    or thumbnail_text(script, topic))
    hook = _hook_line(script, topic)
    draft_caption = instagram_caption(script, topic, marker=None)
    return {
        "status": "eligible" if approved else "awaiting_approval",
        "eligible": bool(approved),
        "approved": bool(approved),
        "approval_required": True,
        "source_topic_slug": topic.slug,
        "source_title": source_title,
        "source_format": "long",
        "title": promo_title,
        "hook": hook,
        "thumbnail_text": thumbnail,
        "comment_question": _comment_question(script, topic),
        "instagram_cover": instagram_cover_spec(
            thumbnail, mechanism_kind=_mechanism_kind(
                topic, mechanism_kind or None)),
        "instagram_caption_plan": {
            "caption_path": "instagram-caption.txt",
            "cover_path": "reel-cover.jpg",
            "hook_first_line": hook,
            "hashtags": instagram_hashtags(topic),
            "draft_caption": draft_caption,
            "draft_validation": validate_instagram_caption(
                draft_caption, require_marker=False),
            "marker": None,
            "marker_status": "mint_on_approval",
            "validation": ("re-run validate_instagram_caption with the "
                           "minted promo marker before sending"),
        },
    }


def flagship_metadata_package(
        script: Script, topic: Topic, metadata: dict,
        chapters: list[tuple[float, str]] | None = None,
        mechanism_kind: str | None = None,
        approved: bool = False) -> FlagshipMetadataPackage:
    """Build the gated flagship package for a built metadata dict.

    ``metadata`` is the core build_metadata dict (title/description/
    tags/marker/...). ``approved`` only unlocks the Long promo Short;
    it never makes unvalidated metadata ready.
    """
    is_demo = getattr(script, "lesson_format", "") == "coding-demo"
    titles = playlist_titles_for(script.format, topic.category,
                                 is_coding_demo=is_demo)
    validation_meta = {**metadata, "playlist_titles": titles}
    seo = validate_seo_metadata(validation_meta, chapters=chapters)
    ig_validation = None
    blocking = list(seo["blocking_reasons"])
    if script.format == "short":
        ig_validation = validate_instagram_caption(
            str(metadata.get("instagram_caption") or ""),
            marker=str(metadata.get("marker") or "") or None)
        blocking += ig_validation["blocking_reasons"]
    thumb = str(metadata.get("thumbnail_text")
                or thumbnail_text(script, topic))
    mech = _mechanism_kind(topic, mechanism_kind)
    ready = not blocking
    return FlagshipMetadataPackage(
        format=script.format,
        topic_slug=topic.slug,
        title=str(metadata.get("title") or ""),
        marker=str(metadata.get("marker") or ""),
        series=series_name(script, topic),
        playlist_titles=titles,
        playlist_plan={
            "titles": list(titles),
            "primary": titles[0] if titles else "",
            "series": series_name(script, topic),
            "category": topic.category,
            "is_coding_demo": bool(is_demo),
            "status": "planned_after_public_publish",
        },
        captions={
            "language": "en",
            "selectable": True,
            "format": "srt",
            "path": "captions.srt",
        },
        end_screen=build_end_screen_plan(script, topic, titles),
        promo_short=build_promo_short_plan(
            script, topic, metadata, mechanism_kind=mech,
            approved=approved),
        instagram_cover=(instagram_cover_spec(thumb, mechanism_kind=mech)
                         if script.format == "short" else None),
        instagram_caption_validation=ig_validation,
        seo_validation=seo,
        metadata_ready=ready,
        gate_status="ready" if ready else "blocked",
        blocking_reasons=blocking,
    )


def build_flagship_metadata_package(
        script: Script, topic: Topic, on: date,
        chapters: list[tuple[float, str]] | None = None, slot: int = 0,
        mechanism_kind: str | None = None,
        approved: bool = False) -> dict:
    """Convenience: full build_metadata, return only the package dict."""
    metadata = build_metadata(script, topic, on, chapters=chapters,
                              slot=slot, mechanism_kind=mechanism_kind,
                              approved=approved)
    return metadata["flagship_package"]


def with_promo_short_approval(metadata: dict,
                              approved: bool = True) -> dict:
    """Copy of metadata with the Long promo Short (un)locked.

    Approval happens after generation, so this flips the stored plan
    instead of regenerating metadata (which could mint a new marker).
    Raises ValueError when there is no promo plan (e.g. a Short).
    The input is never mutated.
    """
    result = copy.deepcopy(metadata or {})
    package = result.get("flagship_package")
    promos = []
    if isinstance(package, dict) and isinstance(
            package.get("promo_short"), dict):
        promos.append(package["promo_short"])
    if isinstance(result.get("promo_short"), dict) and not any(
            result["promo_short"] is promo for promo in promos):
        promos.append(result["promo_short"])
    if not promos:
        raise ValueError("metadata has no promo_short plan to approve")
    for promo in promos:
        promo["approved"] = bool(approved)
        promo["eligible"] = bool(approved)
        promo["status"] = "eligible" if approved else "awaiting_approval"
    if isinstance(package, dict):
        gate = package.setdefault("publish_gate", {})
        gate["promo_short_eligible"] = bool(approved)
    return result


def validate_flagship_metadata(
        metadata: dict,
        chapters: list[tuple[float, str]] | None = None) -> dict:
    """Full flagship metadata gate over a metadata dict.

    Recomputes SEO + Instagram validation from the current fields
    (stored validation verdicts are never trusted) and checks the
    package itself: playlist plan mirroring playlist_titles_for,
    exact AI disclosure, synthetic-media / not-made-for-kids flags,
    selectable English captions, Short IG cover spec, Long end
    screen + approval-gated promo Short. Legacy metadata without a
    flagship_package fails here by design (youtube.build_insert_body
    still accepts it with defaults; the flagship gate does not).
    """
    metadata = metadata or {}
    package = metadata.get("flagship_package")
    package = package if isinstance(package, dict) else {}
    fmt = str(metadata.get("format") or package.get("format") or "")
    checks: list[dict] = []

    _check(checks, "flagship_package_present", bool(package),
           "flagship_package present" if package
           else "metadata has no flagship_package")
    _check(checks, "flagship_default",
           package.get("flagship_default") is True,
           "flagship is the default package"
           if package.get("flagship_default") is True
           else "flagship_package.flagship_default must be True")

    is_demo = metadata.get("lesson_format") == "coding-demo"
    category = metadata.get("category") or (
        (package.get("playlist_plan") or {}).get("category")
        if isinstance(package.get("playlist_plan"), dict) else None)
    expected_playlists = playlist_titles_for(
        fmt, category, is_coding_demo=is_demo)
    planned = package.get("playlist_titles")
    top_level = metadata.get("playlist_titles")
    playlist_ok = planned == expected_playlists and (
        top_level is None or top_level == expected_playlists)
    _check(checks, "flagship_playlist_plan", playlist_ok,
           f"playlist plan {expected_playlists}"
           if playlist_ok else
           f"playlist plan must mirror playlist_titles_for: "
           f"{expected_playlists}, got package={planned!r} "
           f"top_level={top_level!r}")

    disclosure_values = [v for v in (package.get("ai_disclosure"),
                                     metadata.get("ai_disclosure"))
                         if v is not None]
    disclosure_ok = bool(disclosure_values) and all(
        v == AI_DISCLOSURE for v in disclosure_values) \
        and AI_DISCLOSURE in str(metadata.get("description") or "")
    _check(checks, "flagship_ai_disclosure", disclosure_ok,
           "exact AI disclosure in package and description"
           if disclosure_ok else
           "ai_disclosure must be the exact house text and appear in "
           "the description")

    for name, key, expected in (
            ("flagship_contains_synthetic_media",
             "contains_synthetic_media", CONTAINS_SYNTHETIC_MEDIA),
            ("flagship_self_declared_made_for_kids",
             "self_declared_made_for_kids", SELF_DECLARED_MADE_FOR_KIDS)):
        values = [v for v in (package.get(key), metadata.get(key))
                  if v is not None]
        ok = bool(values) and all(v is expected for v in values)
        _check(checks, name, ok,
               f"{key}={expected}" if ok
               else f"{key} must be {expected} in the flagship "
                    f"package, got {values!r}")
    audiences = [v for v in (package.get("audience"),
                             metadata.get("audience")) if v is not None]
    audience_ok = bool(audiences) and all(
        v == AUDIENCE_NOT_MADE_FOR_KIDS for v in audiences)
    _check(checks, "flagship_audience", audience_ok,
           f"audience={AUDIENCE_NOT_MADE_FOR_KIDS}" if audience_ok
           else f"audience must be {AUDIENCE_NOT_MADE_FOR_KIDS!r}, "
                f"got {audiences!r}")

    captions = package.get("captions") or {}
    captions_ok = (captions.get("language") == "en"
                   and captions.get("selectable") is True
                   and metadata.get("captions_language", "en") == "en"
                   and metadata.get("captions_selectable", True) is True)
    _check(checks, "flagship_captions", captions_ok,
           "selectable English captions planned" if captions_ok
           else "captions must be selectable English (en)")

    if fmt == "short":
        covers = [c for c in (package.get("instagram_cover"),
                              metadata.get("instagram_cover"))
                  if isinstance(c, dict)]
        cover = covers[0] if covers else {}
        def _cover_ok(candidate):
            safe = candidate.get("safe_crop") or {}
            return (
                candidate.get("path") == "reel-cover.jpg"
                and candidate.get("width") == COVER_SIZE[0]
                and candidate.get("height") == COVER_SIZE[1]
                and bool(candidate.get("thumbnail_text"))
                and len(str(candidate.get("thumbnail_text")).split())
                <= THUMBNAIL_TEXT_MAX_WORDS
                and bool(safe.get("key_box_px"))
                and bool(safe.get("grid_1x1_crop_px"))
                and bool(safe.get("feed_4x5_crop_px")))
        cover_ok = bool(covers) and all(_cover_ok(c) for c in covers)
        _check(checks, "flagship_instagram_cover", cover_ok,
               f"IG cover {cover.get('path')} "
               f"{cover.get('dimensions')} safe-crop planned"
               if cover_ok else
               "Short needs instagram_cover spec: reel-cover.jpg, "
               f"{COVER_SIZE[0]}x{COVER_SIZE[1]}, <=5-word thumbnail "
               "text, safe-crop boxes")
        ig = validate_instagram_caption(
            str(metadata.get("instagram_caption") or ""),
            marker=str(metadata.get("marker") or "") or None)
        checks += ig["checks"]
    elif fmt == "long":
        end_screens = [e for e in (package.get("end_screen"),
                                   metadata.get("end_screen"))
                       if isinstance(e, dict)]
        required_kinds = {"next_lesson", "subscribe",
                          "playlist_series", "website_instagram"}
        kinds = set()
        end_ok = bool(end_screens)
        for end_screen in end_screens:
            present = {str(e.get("kind")) for e in
                       (end_screen.get("elements") or [])
                       if isinstance(e, dict)}
            kinds |= present
            end_ok = end_ok and required_kinds <= present
        _check(checks, "flagship_end_screen", end_ok,
               "end screen: next lesson, subscribe, playlist/series, "
               "website/Instagram" if end_ok else
               "Long end_screen must plan next_lesson, subscribe, "
               "playlist_series and website_instagram elements; "
               f"got {sorted(kinds)}")
        promo = package.get("promo_short") or \
            metadata.get("promo_short") or {}
        promo_fields_ok = all(promo.get(key) for key in (
            "source_topic_slug", "source_title", "title", "hook",
            "thumbnail_text", "comment_question",
            "instagram_cover", "instagram_caption_plan"))
        promos = [p for p in (package.get("promo_short"),
                              metadata.get("promo_short"))
                  if isinstance(p, dict)]
        def _promo_gate_ok(candidate):
            return (
                (candidate.get("status") == "awaiting_approval"
                 and candidate.get("eligible") is False
                 and candidate.get("approved") is not True)
                or (candidate.get("status") == "eligible"
                    and candidate.get("eligible") is True
                    and candidate.get("approved") is True))
        promo_gate_ok = bool(promos) and all(
            _promo_gate_ok(p) for p in promos) and len(
            {(p.get("status"), p.get("eligible")) for p in promos}) == 1
        _check(checks, "flagship_promo_short",
               promo_fields_ok and promo_gate_ok,
               f"promo Short {promo.get('status')}, eligible="
               f"{promo.get('eligible')}"
               if promo_fields_ok and promo_gate_ok else
               "Long promo_short must carry source topic/title/hook/"
               "thumbnail/comment question + IG cover/caption plan "
               "and be eligible only after approval "
               f"(status={promo.get('status')!r}, "
               f"eligible={promo.get('eligible')!r}, "
               f"approved={promo.get('approved')!r})")

    seo = validate_seo_metadata(
        {**metadata, "playlist_titles": expected_playlists},
        chapters=chapters)
    checks += seo["checks"]
    return _report(checks)


def build_metadata(script: Script, topic: Topic, on: date,
                   chapters: list[tuple[float, str]] | None = None,
                   slot: int = 0,
                   mechanism_kind: str | None = None,
                   approved: bool = False) -> dict:
    """Full upload metadata plus the gated flagship package.

    Backward compatible: every pre-existing key keeps its meaning.
    New top-level mirrors (playlist_titles, ai_disclosure, synthetic/
    audience flags, end_screen, promo_short, instagram_cover) and the
    nested flagship_package carry the publishing plan + validation
    verdicts for the flagship gate. ``mechanism_kind`` lets the
    renderer pass the cover mechanism it actually drew;
    ``approved`` only unlocks a Long's promo Short.
    """
    metadata = {
        "title": build_title(script, topic),
        "description": build_description(script, topic, chapters),
        "tags": build_tags(script, topic, on, slot),
        "category_id": "28",  # Science & Technology
        "marker": marker_tag(script.format, topic.slug, on, slot, script.angle),
        "fingerprint": content_fingerprint(script),
        "fingerprint_tag": fingerprint_tag(script),
        "topic_tag": topic_tag(topic.slug),
        "angle": script.angle,
        "cycle": script.cycle,
        "slot": slot,
        "format": script.format,
        "topic_slug": topic.slug,
        "category": topic.category,
        "date": on.isoformat(),
        "series": series_name(script, topic),
        "thumbnail_text": thumbnail_text(script, topic),
        "topic_source": topic.origin,
        "content_kind": getattr(topic, "content_kind", "coding"),
        "domain": getattr(topic, "domain", ""),
        "lesson_format": getattr(script, "lesson_format", "standard"),
        "duration_tier": getattr(script, "duration_tier", "standard"),
        "source_name": topic.source_name,
        "source_url": topic.source_url,
        "youtube_handle": BRAND_HANDLE,
        "instagram_handle": INSTAGRAM_HANDLE,
        "pinned_comment": pinned_comment(script, topic),
        "community_post": community_post(script, topic),
        # Marker embedded in the caption = Instagram duplicate guard key.
        "instagram_caption": instagram_caption(
            script, topic,
            marker=marker_tag(script.format, topic.slug, on, slot,
                              script.angle)),
        "instagram_hashtags": instagram_hashtags(topic),
        # Selectable captions are uploaded as an English SRT track
        # (youtube.captions.insert, isDraft=False), not burned-only.
        "captions_language": "en",
        "captions_selectable": True,
    }
    package = flagship_metadata_package(
        script, topic, metadata, chapters=chapters,
        mechanism_kind=mechanism_kind, approved=approved).to_dict()
    metadata.update({
        "flagship_package": package,
        "playlist_titles": package["playlist_titles"],
        "ai_disclosure": package["ai_disclosure"],
        "contains_synthetic_media": package["contains_synthetic_media"],
        "self_declared_made_for_kids":
            package["self_declared_made_for_kids"],
        "audience": package["audience"],
        "end_screen": package["end_screen"],
        "promo_short": package["promo_short"],
        "instagram_cover": package["instagram_cover"],
        "metadata_ready": package["metadata_ready"],
        "gate_status": package["gate_status"],
        "blocking_reasons": package["blocking_reasons"],
        "publish_gate": package["publish_gate"],
    })
    return metadata
