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

from .config import BRAND_HANDLE, BRAND_NAME, INSTAGRAM_HANDLE, series_for
from .models import Script, Topic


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
    title = script.title.strip()
    if script.format == "short":
        if "#shorts" not in title.lower():
            title = f"{title} #Shorts"
    return title[:100]


def _timestamp(seconds: float) -> str:
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_description(script: Script, topic: Topic,
                      chapters: list[tuple[float, str]] | None = None) -> str:
    lines = [topic.hook.strip(), ""]
    if script.angle != "core":
        from .script import angle_spec
        lines += [f"Episode angle: {angle_spec(script.angle)['label']}.", ""]
    lines.append("In this video:")
    lines += [f"- {point.rstrip('.')}" for point in topic.points]
    if chapters and script.format == "long":
        lines += ["", "Chapters:"]
        lines += [f"{_timestamp(start)} {label}" for start, label in chapters]
    if topic.origin == "trending" and topic.source_url:
        lines += ["", f"Trending source ({topic.source_name}): {topic.source_url}"]
    if topic.sources:
        lines += ["", "Sources and further reading:"]
        lines += [f"- {url}" for url in topic.sources]
    lines += [
        "",
        f"Series: {series_for(topic.category)} — watch the playlist for the full path.",
        f"{BRAND_NAME} ({BRAND_HANDLE}) publishes daily Shorts and deeper long-form "
        "lessons on JavaScript, frontend and backend libraries, system design, AI "
        f"engineering and interesting tech facts. Daily Reels: {INSTAGRAM_HANDLE} "
        "on Instagram. Tech, explained clearly.",
        "",
        "Disclosure: this video was produced with AI assistance (script, voice and "
        "motion graphics) and reviewed against the sources above.",
    ]
    hashtags = ["#ScaleWithTech", "#JavaScript", "#WebDevelopment", "#Programming"]
    if script.format == "short":
        hashtags.insert(0, "#Shorts")
    category_tag = "#" + "".join(topic.category.replace("&", " ").split())
    if category_tag not in hashtags:
        hashtags.append(category_tag)
    lines += ["", " ".join(hashtags[:6])]
    return "\n".join(lines)[:4900]


def build_tags(script: Script, topic: Topic, on: date, slot: int = 0) -> list[str]:
    tags: list[str] = []
    candidates = [marker_tag(script.format, topic.slug, on, slot, script.angle),
                  fingerprint_tag(script), topic_tag(topic.slug),
                  "scalewithtech", topic.category.lower(),
                  *[t.lower() for t in topic.tags],
                  "javascript", "web development", "programming tutorial",
                  "software engineering", "coding"]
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
    """Comment to pin after publishing: prompts replies + points to series."""
    return (
        f"Which part of {topic.title.lower()} surprised you most? "
        f"Reply below — I read every comment. "
        f"This is part of our \"{series_for(topic.category)}\" series; "
        "the playlist link is in the description. Save this one for your next project."
    )


def community_post(script: Script, topic: Topic) -> str:
    return (
        f"New {'Short' if script.format == 'short' else 'lesson'}: {script.title}\n"
        f"{topic.hook}\n"
        f"Part of {series_for(topic.category)}. What should we cover next?"
    )


def instagram_caption(script: Script, topic: Topic) -> str:
    """Reels caption for @scalewithtech.daily, funneling to YouTube."""
    hashtags = ["#ScaleWithTech", "#JavaScript", "#WebDevelopment", "#Programming",
                "#CodingTips", "#SoftwareEngineering", "#LearnToCode", "#TechReels"]
    category_tag = "#" + "".join(topic.category.replace("&", " ").split())
    if category_tag not in hashtags:
        hashtags.append(category_tag)
    lines = [
        script.title,
        "",
        topic.hook,
        "",
        "Save this for your next project and share it with a developer who needs it.",
        f"Full lessons daily on YouTube: {BRAND_HANDLE} ({series_for(topic.category)} series).",
        f"Follow {INSTAGRAM_HANDLE} for one clear tech idea every day.",
        "",
        " ".join(hashtags[:10]),
    ]
    return "\n".join(lines)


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
        "series": series_for(topic.category),
        "topic_source": topic.origin,
        "source_name": topic.source_name,
        "source_url": topic.source_url,
        "youtube_handle": BRAND_HANDLE,
        "instagram_handle": INSTAGRAM_HANDLE,
        "pinned_comment": pinned_comment(script, topic),
        "community_post": community_post(script, topic),
        "instagram_caption": instagram_caption(script, topic),
    }
