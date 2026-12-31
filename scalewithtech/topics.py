"""Topic catalogue access and deterministic rotation.

Rotation uses a fixed-seed permutation of the catalogue and advances one step
per slot, so every topic is used exactly once per cycle before any repeat, and
the same date always yields the same topic (safe re-runs, easy debugging).
Shorts and long-form use different offsets so they do not collide on a day.

When the catalogue cycles (Shorts: ~27 days at 3/day; long-form: 80
episodes), a returning topic carries the next editorial angle (see
config.ANGLE_IDS), so the episode is re-taught with a different title, hook
and framing instead of repeating content.
"""

from __future__ import annotations

import random
import re
from functools import lru_cache
from dataclasses import dataclass
from datetime import date

from .concepts_data import CONCEPTS as _CONCEPTS
from .config import ANGLE_IDS
from .models import Topic
from .topics_data import TOPICS as _RAW_TOPICS

EPOCH = date(2026, 12, 31)  # launch epoch: cycle 0 = "core" angle
_PERMUTATION_SEED = 20261231


def all_topics() -> list[Topic]:
    topics = [Topic.from_dict(raw) for raw in _RAW_TOPICS]
    slugs = [t.slug for t in topics]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Duplicate topic slugs in topics_data.py")
    return topics


def get_topic(slug: str) -> Topic:
    for topic in all_topics():
        if topic.slug == slug:
            return topic
    from .demos import get_demo
    demo = get_demo(slug)
    if demo is not None:
        return demo.topic()
    raise KeyError(f"Unknown topic slug: {slug!r}. Run `python -m scalewithtech topics`.")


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
    topics = _permutation(all_topics())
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
