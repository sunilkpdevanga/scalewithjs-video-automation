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

import hashlib
import re
from datetime import date

from .config import (BRAND_HANDLE, BRAND_NAME, BRAND_WEBSITE,
                     BRAND_WEBSITE_URL, INSTAGRAM_HANDLE, series_for)
from . import storyboard
from .models import Script, Topic
from .script import canonical_for_text, rewrite_channel_title
from .topics import clean_lesson_text, is_first_person_title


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
    lines += [
        "",
        f"Series: {series_name(script, topic)} — watch the playlist for the full path.",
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
        "Disclosure: this video was produced with AI assistance (script, voice and "
        "motion graphics) and reviewed against the sources above.",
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


def build_metadata(script: Script, topic: Topic, on: date,
                   chapters: list[tuple[float, str]] | None = None,
                   slot: int = 0) -> dict:
    return {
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
