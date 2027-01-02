"""30,000-day topic catalogue: the trained selection model.

User-supplied catalogue (10,000 days x 3 Shorts/day from
2027-01-02): exactly 21,000 tech (70%) + 9,000 generic (30%),
each row carrying category, angle and the production QA criteria.
Levels repeat deeper each cycle (level = occurrence of the base).

How the GitHub Actions code "learns" it:
- Selection by date+slot: the catalogue row for that slot is the
  anchor candidate and decides the slot kind (70/30 by
  construction, exact over every 10/100/1000/10000-day block).
- Trending recent topics are scored against the catalogue
  (similarity to the anchor/base topics): a recent trending topic
  that is similar to the catalogue quality bar AND scores better
  gets a weight boost and may outrank the anchor; unrelated or
  weaker trending never displaces it.
- QA gate per topic: every row must pass qa_gate(); the anchor
  must additionally ground in an authored lesson (curated /
  evergreen concept / curiosity entry / canonical lesson). An
  ungrounded anchor is rejected and selection falls through the
  pool — catalogue titles are never padded into filler lessons.
- Duplicates count only against published/uploaded videos (the
  pipeline uniqueness gate); catalogue rows themselves are never
  excluded by previews/samples.
"""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

from .catalogue30k_data import BASES, CANONICAL_SHA256, PRODUCTION_CRITERIA, SEQUENCE_B85

START = date(2027, 1, 2)
DAYS = 10_000
SLOTS_PER_DAY = 3
TOTAL = DAYS * SLOTS_PER_DAY
TECH = "70% Tech"
GENERIC = "30% Generic"
ANGLES = (
    "Interview question", "Real production bug", "Myth vs reality",
    "Before vs after code", "Senior developer approach",
    "Hidden trap", "5-minute practical fix", "Checklist",
    "Mini demo", "Beginner mistake",
)
# Catalogue angle -> engine angle id (script.ANGLES / config).
ANGLE_MAP = {
    "Interview question": "interview",
    "Real production bug": "real-world",
    "Myth vs reality": "myth-busting",
    "Before vs after code": "comparison",
    "Senior developer approach": "career",
    "Hidden trap": "common-mistake",
    "5-minute practical fix": "checklist",
    "Checklist": "checklist",
    "Mini demo": "core",
    "Beginner mistake": "common-mistake",
}
_GENERIC_ANGLES = ("core", "common-mistake", "real-world",
                   "comparison", "myth-busting", "checklist")


@dataclass(frozen=True)
class Entry:
    index: int          # 0..29999 scheduled order
    day: int            # 1..10000
    on: date
    slot: int           # 0..2 (CSV slot-1)
    mix: str            # TECH | GENERIC
    category: str
    base: str           # base topic without (Level N)
    level: int
    angle: str          # catalogue angle label
    criteria: str = PRODUCTION_CRITERIA

    @property
    def kind(self) -> str:
        return "coding" if self.mix == TECH else "curiosity"

    @property
    def topic(self) -> str:
        """Exact CSV topic string, level re-inserted."""
        if " — bridge to coding" in self.base:
            head, tail = self.base.split(" — bridge to coding", 1)
            return f"{head} (Level {self.level}) — bridge to coding{tail}"
        return f"{self.base} (Level {self.level})"

    @property
    def engine_angle(self) -> str:
        mapped = ANGLE_MAP[self.angle]
        if self.kind == "curiosity" and mapped not in _GENERIC_ANGLES:
            return _GENERIC_ANGLES[self.index % len(_GENERIC_ANGLES)]
        return mapped

    @property
    def cycle(self) -> int:
        return self.level - 1


@lru_cache(maxsize=1)
def _sequence() -> bytes:
    seq = base64.b85decode(SEQUENCE_B85.encode())
    assert len(seq) == TOTAL, len(seq)
    return seq


@lru_cache(maxsize=1)
def _levels() -> tuple[int, ...]:
    counts: dict[int, int] = {}
    levels = []
    for base_idx in _sequence():
        counts[base_idx] = counts.get(base_idx, 0) + 1
        levels.append(counts[base_idx])
    return tuple(levels)


def entry_at(index: int) -> Entry:
    if not 0 <= index < TOTAL:
        raise IndexError(index)
    mix, category, base = BASES[_sequence()[index]]
    day, slot = divmod(index, SLOTS_PER_DAY)
    return Entry(index=index, day=day + 1, on=START + timedelta(days=day),
                 slot=slot, mix=mix, category=category, base=base,
                 level=_levels()[index], angle=ANGLES[index % len(ANGLES)])


def entry_for(on: date, slot: int) -> Entry | None:
    """Catalogue row for a Short date+slot, or None outside range."""
    day = (on - START).days
    if day < 0 or day >= DAYS or slot not in (0, 1, 2):
        return None
    return entry_at(day * SLOTS_PER_DAY + slot)


def kind_for(on: date, slot: int) -> str | None:
    entry = entry_for(on, slot)
    return entry.kind if entry else None


def validate_counts() -> dict:
    counts = {"total": TOTAL, "tech": 0, "generic": 0,
              "bases": len(BASES), "days": DAYS,
              "start": START.isoformat(),
              "end": (START + timedelta(days=DAYS - 1)).isoformat()}
    for base_idx in _sequence():
        counts["tech" if BASES[base_idx][0] == TECH else "generic"] += 1
    counts["tech_share"] = counts["tech"] / TOTAL
    return counts


def canonical_sha256() -> str:
    lines = []
    for i in range(TOTAL):
        e = entry_at(i)
        lines.append("|".join([str(e.day), e.on.isoformat(),
                               str(e.slot + 1), e.mix, e.category,
                               e.topic, e.angle, e.criteria]))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def qa_gate(entry: Entry) -> list[str]:
    """Per-topic production QA criteria; [] means pass."""
    errors = []
    if entry.mix not in (TECH, GENERIC):
        errors.append("mix not 70% Tech / 30% Generic")
    if not entry.category.strip():
        errors.append("missing category")
    if entry.angle not in ANGLES:
        errors.append("unknown angle")
    if entry.level < 1:
        errors.append("level must deepen from 1")
    if len(entry.base.split()) < 3:
        errors.append("topic too thin to teach")
    if entry.mix == TECH and "with real code" not in entry.base:
        errors.append("tech topic must promise real code")
    if entry.mix == GENERIC and "bridge to coding" not in entry.base:
        errors.append("generic topic must bridge to coding")
    for required in ("real code/demo", "no generic filler",
                     "fake metrics", "truncation", "thumbnail",
                     "watermark", "4K", "premium animation",
                     "approval before publish"):
        if required not in entry.criteria:
            errors.append(f"criteria missing: {required}")
    return errors


_STOP = frozenset(
    "the a an and or of to in on for with real code level bridge "
    "coding how why does do is are vs".split())


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.]+", text.lower())
            if t not in _STOP and len(t) > 2}


def similarity(text: str, entry: Entry) -> float:
    """0..1 token overlap of free text with a catalogue entry."""
    a, b = _tokens(text), _tokens(f"{entry.category} {entry.base}")
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def trending_boost(text: str, score: float, entry: Entry | None) -> float:
    """Weight multiplier for a recent trending topic.

    Similar-or-better rule: only a trending topic that resembles
    the catalogue anchor (similarity >= 0.34, i.e. shares the
    concept/category vocabulary) and already passed the trending
    quality gate with a strong score (>= 80) is boosted, up to
    3x. Everything else keeps its pool weight and cannot displace
    the catalogue anchor on novelty alone.
    """
    if entry is None or score < 80:
        return 1.0
    sim = similarity(text, entry)
    if sim < 0.34:
        return 1.0
    return 1.0 + 2.0 * sim


@lru_cache(maxsize=1)
def _grounding_index():
    """Authored lessons a catalogue anchor may ground in."""
    from .evergreen import _topic_for, coding_concepts
    from .topics import all_curiosity_topics, coding_topics

    index = []
    for topic in coding_topics():
        index.append((topic, _tokens(f"{topic.category} {topic.title} "
                                     f"{' '.join(topic.tags)}")))
    for concept in coding_concepts():
        index.append((concept, _tokens(f"{concept.category} {concept.name}")))
    for topic in all_curiosity_topics():
        index.append((topic, _tokens(f"{topic.domain} {topic.title} "
                                     f"{' '.join(topic.tags)}")))
    return tuple(index), _topic_for


def grounded_topic(entry: Entry):
    """Authored Topic for the anchor, or None (QA-reject anchor).

    Best token-overlap lesson of the same kind; requires a real
    concept overlap (>= 0.5 of the smaller token set, at least two
    shared concept tokens) so a catalogue title is never taught
    from an unrelated lesson or padded filler. Deeper levels map
    to deeper evergreen level/focus and a higher cycle.
    """
    if qa_gate(entry):
        return None
    from .evergreen import FOCUSES, LEVELS
    from .models import Topic

    index, topic_for = _grounding_index()
    want = _tokens(entry.base)
    best, best_sim, best_shared = None, 0.0, 0
    for candidate, tokens in index:
        kind = getattr(candidate, "content_kind", "coding")
        if kind != entry.kind:
            continue
        shared = len(want & tokens)
        sim = shared / min(len(want), len(tokens)) if tokens else 0.0
        if (sim, shared) > (best_sim, best_shared):
            best, best_sim, best_shared = candidate, sim, shared
    if best is None or best_sim < 0.5 or best_shared < 2:
        return None
    if isinstance(best, Topic):
        return best
    level = LEVELS[min(entry.level - 1, len(LEVELS) - 1)] \
        if entry.level <= 3 else "advanced"
    focus = FOCUSES[(entry.level - 1) % len(FOCUSES)]
    return topic_for(best, entry.engine_angle, level, focus)


def anchor_candidate(entry: Entry):
    """(topic, angle, cycle) for the slot anchor, or None."""
    topic = grounded_topic(entry)
    if topic is None:
        return None
    return topic, entry.engine_angle, entry.cycle
