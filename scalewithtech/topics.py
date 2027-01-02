"""Topic catalogue access, deterministic rotation and the content mix.

Content mix (deterministic, never random drift): the *kind* of every
scheduled slot is decided by date+slot alone, before any pool draw.

- Shorts/Reels: exactly 70% JS/frameworks/coding + 30% generic tech
  curiosity. In every 10-day block, nine days carry exactly one
  curiosity Short (the slot rotates evening/midday/morning) and one
  day is all coding: 21 coding / 9 curiosity per 30 slots, exact
  by construction, not statistical.
- Long-form: mostly coding with an occasional curiosity bridge —
  3 curiosity episodes per 24 days (12.5%, inside the 10-15% band),
  placed so they never land on a coding-demo day (every 3rd day).

Manual --topic and an explicit --source trending override the slot
kind deliberately; manual rerun rotation and the uniqueness advance
operate *within* the slot's kind pool, so they can never change the
ratio. Coding slots draw only from coding categories (Career and
Tech Facts are manual-only, so a "coding" slot is genuinely
JS/frameworks/engineering); curiosity slots draw from the generic
catalogue in curiosity_data.py (relatable question, complete points,
simple tradeoff, bridge to coding, diagram instead of forced code).

Rotation uses a fixed-seed permutation of the catalogue and advances one step
per slot, so every topic is used exactly once per cycle before any repeat, and
the same date always yields the same topic (safe re-runs, easy debugging).
Shorts and long-form use different offsets so they do not collide on a day.

When the catalogue cycles, a returning topic carries the next editorial
angle (see config.ANGLE_IDS), so the episode is re-taught with a different
title, hook and framing instead of repeating content.
"""

from __future__ import annotations

import random
import re
from functools import lru_cache
from dataclasses import dataclass
from datetime import date

from .concepts_data import CONCEPTS as _CONCEPTS
from .config import ANGLE_IDS
from .curiosity_data import CURIOSITY as _CURIOSITY
from .curiosity_data import DOMAIN_SOURCES as _DOMAIN_SOURCES
from .models import Topic
from .topics_data import TOPICS as _RAW_TOPICS

EPOCH = date(2026, 12, 31)  # launch epoch: cycle 0 = "core" angle
_PERMUTATION_SEED = 20261231

# --- Content mix -------------------------------------------------------
CODING = "coding"
CURIOSITY_KIND = "curiosity"
# Categories that count toward the 70% coding side. Career and
# Tech Facts stay in the catalogue for manual --topic use but are
# excluded from automatic coding selection, so the ratio is honest.
CODING_CATEGORIES = frozenset({
    "JavaScript", "TypeScript", "React", "Next.js", "Microfrontends",
    "Node.js", "Backend", "Microservices", "Databases", "APIs",
    "Security", "Testing", "Browser & Performance", "DevOps & Cloud",
    "System Design", "AI Engineering",
})
NON_CODING_CATEGORIES = frozenset({"Career", "Tech Facts"})
CURIOSITY_CATEGORY = "Tech Curiosity"

# Shorts: one curiosity slot on nine of every ten days (slot
# rotates 2 -> 1 -> 0 so generic episodes are not stuck at one
# time of day), day 3 of the block all coding. 21/9 per 30 slots.
SHORT_MIX_BLOCK_DAYS = 10
SHORT_CURIOSITY_SLOT_BY_DAY = (2, 1, 0, None, 2, 1, 0, 2, 1, 0)
# Long-form: curiosity on days 4/12/19 of every 24-day block
# (3/24 = 12.5%). None is a coding-demo day (day % 3 == 2), and over
# the Mon/Wed/Fri/Sun publish cadence the ratio stays exact too
# (168-day lcm of the 24-day block and the week).
LONG_MIX_BLOCK = 24
LONG_CURIOSITY_POSITIONS = frozenset({4, 12, 19})

# Angles that make sense for a generic curiosity episode (no
# interview/career/performance/security framing for everyday tech).
CURIOSITY_ANGLES = ("core", "common-mistake", "real-world",
                    "comparison", "myth-busting", "checklist")


def content_kind_for(fmt: str, on: date, slot: int = 0) -> str:
    """Deterministic slot kind: "coding" or "curiosity".

    Pure function of format+date+slot — same slot, same kind, forever.
    This is the entire ratio mechanism; pool draws happen inside it.
    """
    days = (on - EPOCH).days
    if fmt == "short":
        # 30,000-topic catalogue governs Short slots from
        # 2027-01-02 (exact 21,000 tech / 9,000 generic).
        from .catalogue30k import kind_for as _catalogue_kind
        catalogue_kind = _catalogue_kind(on, slot)
        if catalogue_kind is not None:
            return catalogue_kind
        curiosity_slot = SHORT_CURIOSITY_SLOT_BY_DAY[
            days % SHORT_MIX_BLOCK_DAYS]
        return (CURIOSITY_KIND if curiosity_slot is not None
                and slot == curiosity_slot else CODING)
    return (CURIOSITY_KIND
            if days % LONG_MIX_BLOCK in LONG_CURIOSITY_POSITIONS
            else CODING)


_GENERIC_BEFORE_CACHE: dict[int, int] = {0: 0}


def _generic_index(fmt: str, on: date, slot: int = 0) -> int:
    """Ordinal of this slot among curiosity slots (0-based at epoch).

    Counts curiosity slots before this one, so successive curiosity
    episodes walk the catalogue in order without repeats until it
    cycles, regardless of how coding slots interleave.
    """
    days = (on - EPOCH).days
    if fmt == "short":
        # Catalogue30k governs slot kinds from 2027-01-02, so
        # count actual curiosity slots (cached per date) rather
        # than the legacy pattern; successive curiosity episodes
        # then walk the catalogue without repeats/skips.
        from datetime import timedelta
        cache = _GENERIC_BEFORE_CACHE
        start = max((d for d in cache if d <= days), default=0)
        count = cache.get(start, 0)
        for d in range(start, days):
            count += sum(
                1 for s in range(3)
                if content_kind_for(
                    "short", EPOCH + timedelta(days=d), s)
                == CURIOSITY_KIND)
            cache[d + 1] = count
        return count + sum(
            1 for s in range(slot)
            if content_kind_for("short", on, s) == CURIOSITY_KIND)
    block, position = divmod(days, LONG_MIX_BLOCK)
    return block * len(LONG_CURIOSITY_POSITIONS) + sum(
        1 for p in LONG_CURIOSITY_POSITIONS if p < position)


def content_mix_counts(fmt: str, start: date, days: int) -> dict:
    """Simulated slot-kind counts over ``days`` from ``start``.

    Shorts count all 3 daily slots; long-form counts one episode per
    day (the selection layer's view — publish cadence filtering is a
    workflow concern and preserves the ratio, see docs/CONTENT.md).
    """
    from datetime import timedelta

    counts = {CODING: 0, CURIOSITY_KIND: 0}
    for offset in range(days):
        on = start + timedelta(days=offset)
        slots = range(3) if fmt == "short" else range(1)
        for slot in slots:
            counts[content_kind_for(fmt, on, slot)] += 1
    total = sum(counts.values()) or 1
    counts["total"] = total
    counts["curiosity_share"] = round(counts[CURIOSITY_KIND] / total, 4)
    counts["coding_share"] = round(counts[CODING] / total, 4)
    return counts


def is_coding_topic(topic: Topic) -> bool:
    return (getattr(topic, "content_kind", CODING) == CODING
            and topic.category in CODING_CATEGORIES)


def is_curiosity_topic(topic: Topic) -> bool:
    return getattr(topic, "content_kind", CODING) == CURIOSITY_KIND


def all_topics() -> list[Topic]:
    """Hand-curated seed topics (all 18 pillars, incl. manual-only
    Career/Tech Facts). Automatic coding selection uses
    coding_topics() so the 70% side stays genuinely coding."""
    topics = [Topic.from_dict(raw) for raw in _RAW_TOPICS]
    slugs = [t.slug for t in topics]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Duplicate topic slugs in topics_data.py")
    return topics


def coding_topics() -> list[Topic]:
    """Curated topics eligible for automatic coding slots."""
    return [t for t in all_topics() if t.category in CODING_CATEGORIES]


def _curiosity_topic(entry: tuple, angle: str = "core") -> Topic:
    (domain, slug, title, hook, points, tradeoff, bridge,
     misconception, fact, diagram, tags) = entry
    return Topic(
        slug=f"curiosity-{slug}" + ("" if angle == "core"
                                    else f"-{angle}"),
        category=CURIOSITY_CATEGORY,
        title=title,
        hook=hook,
        # Points 1-3 are the mechanism; point 4 is the simple
        # tradeoff, so long-form teaches it as a numbered beat and
        # metadata bullets carry it too.
        points=tuple(points) + (tradeoff,),
        code="",  # never forced code: diagram/UI-mock scene instead
        language="",
        misconception=misconception,
        fact=fact,
        sources=(_DOMAIN_SOURCES[domain],) if domain in _DOMAIN_SOURCES
        else (),
        tags=tuple(tags) + ("tech curiosity", domain.lower()),
        origin="curiosity",
        content_kind=CURIOSITY_KIND,
        tradeoff=tradeoff,
        bridge=bridge,
        diagram=tuple(diagram),
        domain=domain,
    )


def all_curiosity_topics() -> list[Topic]:
    """Generic curiosity catalogue as Topics (core angle)."""
    topics = [_curiosity_topic(entry) for entry in _CURIOSITY]
    slugs = [t.slug for t in topics]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Duplicate slugs in curiosity_data.py")
    return topics


def curiosity_catalogue_size() -> dict:
    """Catalogue counts for docs/reporting (entries, domains, combos)."""
    domains = {entry[0] for entry in _CURIOSITY}
    return {
        "entries": len(_CURIOSITY),
        "domains": len(domains),
        "angles": len(CURIOSITY_ANGLES),
        "combinations": len(_CURIOSITY) * len(CURIOSITY_ANGLES),
    }


def resolve_manual_topic(slug: str) -> tuple[Topic, str | None]:
    """Resolve a manual --topic slug to (topic, encoded angle).

    Every slug the system itself emits must be forceable again:
    curated seeds, coding demos, curiosity base/angle slugs (with or
    without the ``curiosity-`` prefix), and evergreen episodes in
    base (``ev-deterministic-time-control``) or full variant form
    (``ev-deterministic-time-control-core-advanced-production``).
    The angle is the one encoded in the slug, or None when the slug
    carries none (caller falls back to the rotation angle).
    """
    slug = (slug or "").strip().lower()
    for topic in all_topics():
        if topic.slug == slug:
            return topic, None
    # Curiosity topics: base slug, or slug-angle for a returning
    # episode (curiosity-phone-camera-bump-comparison); the bare
    # catalogue slug and an explicit -core suffix also resolve.
    for entry in _CURIOSITY:
        for prefix in (f"curiosity-{entry[1]}", entry[1]):
            if slug in (prefix, f"{prefix}-core"):
                return _curiosity_topic(entry), "core"
            for angle in CURIOSITY_ANGLES[1:]:
                if slug == f"{prefix}-{angle}":
                    return _curiosity_topic(entry, angle), angle
    from .demos import get_demo
    demo = get_demo(slug)
    if demo is not None:
        return demo.topic(), "core"
    from .evergreen import resolve_evergreen_slug
    resolved = resolve_evergreen_slug(slug)
    if resolved is not None:
        return resolved
    raise KeyError(f"Unknown topic slug: {slug!r}. Run `python -m scalewithtech topics`.")


def get_topic(slug: str) -> Topic:
    return resolve_manual_topic(slug)[0]


def _permutation(topics: list[Topic]) -> list[Topic]:
    order = list(topics)
    random.Random(_PERMUTATION_SEED).shuffle(order)
    return order


def angle_for_cycle(cycle: int) -> str:
    return ANGLE_IDS[cycle % len(ANGLE_IDS)]


@dataclass(frozen=True)
class RotationPick:
    topic: Topic
    cycle: int
    angle: str
    attempt: int = 0  # 0 = scheduled topic; >0 = advanced past a repeat


def rotation_pick(fmt: str, on: date, slot: int = 0, attempt: int = 0) -> RotationPick:
    """Scheduled topic for a date/slot, plus its cycle and editorial angle.

    ``attempt`` advances through the permutation; the pipeline uses it to skip
    topics that were already uploaded in this format+angle (uniqueness
    pre-check) without disturbing the rest of the rotation.
    """
    # Coding rotation only: Career/Tech Facts seeds are manual-only,
    # so a coding slot never quietly becomes a non-coding episode.
    topics = _permutation(coding_topics())
    offset = 0 if fmt == "short" else len(topics) // 2
    steps_per_day = 3 if fmt == "short" else 1
    days = (on - EPOCH).days
    steps = days * steps_per_day + slot + attempt
    # Cycle counts topic occurrences, not permutation position, so every
    # topic's first appearance (either format) is cycle 0 / "core".
    cycle = steps // len(topics)
    # Slot-strided index: with 99 topics and 3 slots/day a plain step
    # revisits only 33 topics per slot. Advancing one per day with slots
    # a third of the catalogue apart visits every topic per slot-cycle
    # while keeping the three daily slots distinct.
    slot_stride = len(topics) // 3 if fmt == "short" else 0
    index = (days + slot * slot_stride + attempt + offset) % len(topics)
    return RotationPick(topic=topics[index], cycle=cycle,
                        angle=angle_for_cycle(cycle), attempt=attempt)


@dataclass(frozen=True)
class CuriosityPick:
    topic: Topic
    angle: str
    cycle: int
    attempt: int = 0


@lru_cache(maxsize=1)
def _curiosity_order() -> tuple[tuple, ...]:
    """Fixed-seed permutation of the curiosity catalogue.

    Domains are interleaved by the shuffle, so consecutive curiosity
    episodes rarely share a domain, and every entry appears exactly
    once before any repeat (144 episodes = ~160 days of Shorts at
    30% of 3/day; then the next angle re-teaches the catalogue).
    """
    order = list(_CURIOSITY)
    random.Random(_PERMUTATION_SEED + 7).shuffle(order)
    return tuple(order)


def curiosity_pick(fmt: str, on: date, slot: int = 0,
                   attempt: int = 0) -> CuriosityPick:
    """Deterministic curiosity episode for a curiosity slot.

    ``attempt`` advances within the curiosity catalogue only (pool
    fall-through / uniqueness advance / manual rerun rotation), so it
    can never turn a curiosity slot into a coding one or vice versa.
    Long-form starts half a catalogue away from Shorts so the two
    formats do not teach the same question in the same week.
    """
    order = _curiosity_order()
    index = _generic_index(fmt, on, slot) + attempt
    if fmt == "long":
        index += len(order) // 2
    cycle, position = divmod(index, len(order))
    angle = CURIOSITY_ANGLES[cycle % len(CURIOSITY_ANGLES)]
    return CuriosityPick(topic=_curiosity_topic(order[position], angle),
                         angle=angle, cycle=cycle, attempt=attempt)


_BRIDGE_CODE_RE = re.compile(
    r"\b(code|coding|developer|developers|software|programmer|"
    r"programmers|programming)\b", re.IGNORECASE)
# Digits are allowed only inside technology names (5G, 4G); invented
# statistics/percentages/multipliers are a catalogue defect.
_STAT_RE = re.compile(
    r"\d+\s*%|\b\d+(?:\.\d+)?\s*(?:x|times|percent|hours?|minutes?|"
    r"seconds?|days?|users?|people)\b", re.IGNORECASE)


def validate_curiosity_catalogue() -> list[str]:
    """Quality gate for the generic catalogue; [] means clean.

    Every entry must be relatable-everyone material: a curiosity
    question title, three complete mechanism points, one simple
    choose/when tradeoff, a bridge sentence to coding, a misconception
    correction, a verifiable fact, and three complete diagram labels.
    No junk/filler text, no invented statistics, no forced code.
    """
    from .teaching_qa import (generic_filler_hits, is_complete_point,
                              label_fragment_reasons)

    errors: list[str] = []
    seen_slugs: set[str] = set()
    seen_titles: set[str] = set()
    for entry in _CURIOSITY:
        (domain, slug, title, hook, points, tradeoff, bridge,
         misconception, fact, diagram, tags) = entry
        where = slug or title
        if slug in seen_slugs:
            errors.append(f"{where}: duplicate slug")
        seen_slugs.add(slug)
        if title.lower() in seen_titles:
            errors.append(f"{where}: duplicate title")
        seen_titles.add(title.lower())
        if not title.endswith("?"):
            errors.append(f"{where}: title is not a curiosity question")
        if len(title) > 70:
            errors.append(f"{where}: title over 70 chars")
        if len(hook.split()) < 6:
            errors.append(f"{where}: hook too short to be relatable")
        if len(points) != 3:
            errors.append(f"{where}: needs exactly 3 mechanism points")
        for point in points:
            if not is_complete_point(point):
                errors.append(f"{where}: incomplete point {point!r}")
        if tradeoff.lower().count("choose ") < 2 \
                or tradeoff.lower().count(" when ") < 2:
            errors.append(f"{where}: tradeoff needs two choose/when rules")
        if not is_complete_point(tradeoff):
            errors.append(f"{where}: tradeoff is not a complete point")
        if not _BRIDGE_CODE_RE.search(bridge):
            errors.append(f"{where}: bridge does not reach coding")
        if len(misconception.split()) < 6:
            errors.append(f"{where}: misconception too short")
        if len(fact.split()) < 6:
            errors.append(f"{where}: fact too short")
        if len(diagram) != 3:
            errors.append(f"{where}: diagram needs 3 labels")
        for label in diagram:
            reasons = label_fragment_reasons(label)
            # Complete clause labels ("Software merges them",
            # "Pixels stretch") are mechanism labels, not
            # fragments: subject + verb is complete.
            if reasons and len(label.split()) >= 2 and all(
                    "ends on verb" in r or "ends on stranded" in r
                    or "starts on verb" in r for r in reasons):
                reasons = []
            if reasons:
                errors.append(f"{where}: diagram label fragment {label!r}")
        if not (3 <= len(tags) <= 5):
            errors.append(f"{where}: needs 3-5 tags")
        text = " ".join([title, hook, *points, tradeoff, bridge,
                         misconception, fact])
        if is_junk_text(text) or generic_filler_hits(text):
            errors.append(f"{where}: junk or generic filler text")
        stat_text = re.sub(
            r"(?:example|imagine)[^.]{0,60}?\d+\s*(?:%|percent)",
            "", text, flags=re.IGNORECASE)
        if _STAT_RE.search(stat_text):
            errors.append(f"{where}: invented-looking statistic")
        if has_first_person_voice(title):
            errors.append(f"{where}: first-person title")
    return errors


def topic_for_date(fmt: str, on: date, slot: int = 0) -> Topic:
    """Topic for a date and daily slot (Shorts run 3 slots/day).

    Slots advance through the permutation, so the three Shorts on one day are
    always three different topics, and no topic repeats within a cycle.
    """
    return rotation_pick(fmt, on, slot=slot).topic


def cycle_for_date(fmt: str, on: date, slot: int = 0) -> int:
    return rotation_pick(fmt, on, slot=slot).cycle


def select_topic(fmt: str, on: date, slug: str | None = None, slot: int = 0) -> Topic:
    if slug:
        return get_topic(slug)
    return topic_for_date(fmt, on, slot=slot)


# ---------------------------------------------------------------------------
# Text hygiene: blog/meta junk must never become teaching content.
#
# Trending summaries are untrusted editorial text. AI-disclosure lines,
# "in this article" meta narration and first-person blog voice are filtered
# here, once, so trending/script/metadata all share the same gate.

JUNK_PATTERNS = (
    r"\bai disclosure\b",
    r"\bthis article was written\b",
    r"\bwritten (?:by|with) (?:claude|chatgpt|gpt|an? ai|gemini|copilot)\b",
    r"\bgenerated (?:by|with) (?:claude|chatgpt|gpt|an? ai|gemini|copilot)\b",
    r"\bdisclosure\s*:",
    r"\bin this (?:article|post|blog|video|tutorial|guide|piece)\b",
    r"\bin today'?s (?:article|post|video)\b",
    r"\blet'?s (?:dive|get started|begin|explore)\b",
    r"\bwithout further ado\b",
    r"\bas an ai\b",
    r"\bthe author\b",
    r"\bthanks for reading\b",
    r"\bif you (?:enjoyed|liked) this\b",
    r"\bfollow me\b",
    r"\bmy (?:blog|newsletter|journey|experience|story)\b",
    r"\bworth understanding properly\b",
    r"\bthis just started trending\b",
    r"\bjust started trending\b",
    r"\bhere'?s what you need to know\b",
    r"\bread (?:more|the full)\b",
    r"\bclick here\b",
    r"\bsubscribe to my\b",
)
_JUNK_RE = re.compile("|".join(JUNK_PATTERNS), re.IGNORECASE)

# First-person blog voice: "I lost 86 of my 1,000 rows", "how I built...".
_FIRST_PERSON_RE = re.compile(
    r"(?:^|\b)(?:i|i'?m|i'?ve|i'?ll|my|me|mine|myself)\b", re.IGNORECASE)
_FIRST_PERSON_STRONG_RE = re.compile(
    r"\b(?:i\s+(?:lost|built|tried|learned|learnt|spent|wrote|made|found|"
    r"discovered|noticed|realised|realized|switched|moved|deleted|broke|"
    r"fixed|shipped|quit|started|stopped|used|ran|hit|got)|my\s+\w+|"
    r"how i\b|why i\b|what i\b|when i\b)\b", re.IGNORECASE)

# Evergreen template filler (evergreen.py composes points from these shapes);
# the real lesson is the concept definition/pitfall/fact, not the template.
_TEMPLATE_FILLER_RE = re.compile(
    r"(?:from the \w+(?: \w+)? angle, for \w+ developers"
    r"|start with the smallest example that shows"
    r"|the next step is edge cases"
    r"|at senior level the discussion is trade-offs"
    r"|the fundamentals to lock in are the mechanism"
    r"|when .{0,60} misbehaves, shrink the problem"
    r"|for performance, measure before optimising"
    r"|test .{0,60} at the boundary"
    r"|in production, make .{0,60} explicit in code"
    r"|in an interview, explain .{0,60} as mechanism"
    r"|keep the mental model simple"
    r"|the mistake survives code review because it looks reasonable"
    r"|a strong answer adds the trade-off"
    r"|real projects add messy data"
    r"|compare options on correctness, cost and operational burden"
    r"|turn it into a checklist you run before shipping"
    r"|check the claim against documentation and a tiny experiment"
    r"|profile first, optimise the measured bottleneck"
    r"|assume hostile input and tired developers"
    r"|being able to explain this clearly is itself a career skill"
    r"|you meet .{0,60} in everyday"
    r"|is where type safety either protects you"
    r"|shapes how components render"
    r"|affects what runs on the server"
    r"|influences throughput, reliability"
    r"|is a design decision with consequences for correctness"
    r"|decides whether queries stay fast"
    r"|determines whether clients can evolve safely"
    r"|is about safe defaults"
    r"|separates suites that catch real bugs"
    r"|directly affects how fast and responsive"
    r"|is what keeps deployments boring"
    r"|is a trade-off you choose deliberately"
    r"|separates demos that impress"
    r"|is visible in interviews, code reviews"
    r"|explains why modern tools behave the way they do)",
    re.IGNORECASE)

_LABEL_RE = re.compile(
    r"^(?:what it is|why it matters|how to evaluate it|what to try first|"
    r"the trap|key idea|note|tl;?dr)\s*:\s*", re.IGNORECASE)


def is_junk_text(text: str) -> bool:
    """True for meta/disclosure/template text that must not be taught."""
    text = (text or "").strip()
    if not text:
        return True
    if text.endswith("...") or text.endswith("…"):
        return True
    return bool(_JUNK_RE.search(text) or _TEMPLATE_FILLER_RE.search(text))


def has_first_person_voice(text: str) -> bool:
    """True for first-person blog voice (titles/hooks), not quoted code."""
    return bool(_FIRST_PERSON_STRONG_RE.search(text or ""))


def is_first_person_title(text: str) -> bool:
    text = (text or "").strip()
    if has_first_person_voice(text):
        return True
    # A bare leading "I ..." / any " my " in a short title is blog voice.
    return bool(re.match(r"^(?:i|my)\b", text, re.IGNORECASE)
                or re.search(r"\bmy\b", text, re.IGNORECASE))


def clean_lesson_text(text: str) -> str:
    """Return teachable text with junk sentences removed ('' if unusable).

    Sentence-level filtering: one disclosure line must not poison a whole
    summary, and a summary that is *only* disclosure returns ''.
    """
    text = " ".join((text or "").split())
    text = _LABEL_RE.sub("", text)
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = []
    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence.split()) < 4:
            continue
        if sentence.endswith("...") or sentence.endswith("…"):
            continue
        if _JUNK_RE.search(sentence) or _TEMPLATE_FILLER_RE.search(sentence):
            continue
        if has_first_person_voice(sentence):
            continue
        kept.append(sentence)
    return " ".join(kept).strip()


def strip_level_suffix(title: str) -> str:
    """'Cursor Pagination (Beginner)' -> 'Cursor Pagination'."""
    return re.sub(r"\s*\((?:beginner|intermediate|advanced)\)\s*$", "",
                  (title or "").strip(), flags=re.IGNORECASE).strip()


@dataclass(frozen=True)
class ConceptEntry:
    category: str
    name: str
    definition: str
    pitfall: str
    fact: str
    source: str


@lru_cache(maxsize=1)
def concept_entries() -> tuple[ConceptEntry, ...]:
    entries: list[ConceptEntry] = []
    for category, (source, rows) in _CONCEPTS.items():
        for name, definition, pitfall, fact in rows:
            entries.append(ConceptEntry(category, name, definition,
                                        pitfall, fact, source))
    return tuple(entries)


_STOPWORDS = frozenset(
    "the a an and or of to in for with on how why what when versus vs "
    "basics basic explained guide using use used your you".split())


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if len(w) > 2 and w not in _STOPWORDS}


def match_concept_entry(text: str,
                        min_score: float = 0.6) -> ConceptEntry | None:
    """Best evergreen concept for free text, by name-word coverage.

    Requires most of the concept's distinctive name words to appear, so a
    trending item only maps to a concept it is actually about.
    """
    words = _content_words(text)
    if not words:
        return None
    best: ConceptEntry | None = None
    best_score = 0.0
    for entry in concept_entries():
        name_words = _content_words(entry.name)
        if not name_words:
            continue
        hits = len(name_words & words)
        if hits < 2 and len(name_words) > 1:
            continue
        score = hits / len(name_words)
        # Prefer fuller coverage, then more matched words.
        ranked = score + hits * 0.01
        if score >= min_score and ranked > best_score:
            best, best_score = entry, ranked
    return best
