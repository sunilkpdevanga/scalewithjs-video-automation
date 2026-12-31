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
from dataclasses import dataclass
from datetime import date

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
    steps = (on - EPOCH).days * steps_per_day + slot + attempt
    # Cycle counts topic occurrences, not permutation position, so every
    # topic's first appearance (either format) is cycle 0 / "core".
    cycle = steps // len(topics)
    index = (steps + offset) % len(topics)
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
