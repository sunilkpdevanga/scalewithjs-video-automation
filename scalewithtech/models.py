"""Core data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Topic:
    slug: str
    category: str
    title: str
    hook: str
    points: tuple[str, ...]
    code: str
    language: str
    misconception: str
    fact: str
    sources: tuple[str, ...]
    tags: tuple[str, ...]
    origin: str = "curated"  # curated | evergreen | trending | coding-demo
    source_name: str = ""    # trending source, e.g. "Hacker News"
    source_url: str = ""     # trending source article URL

    @classmethod
    def from_dict(cls, raw: dict) -> "Topic":
        return cls(
            slug=raw["slug"],
            category=raw["category"],
            title=raw["title"],
            hook=raw["hook"],
            points=tuple(raw["points"]),
            code=raw.get("code", ""),
            language=raw.get("language", "javascript"),
            misconception=raw["misconception"],
            fact=raw["fact"],
            sources=tuple(raw.get("sources", ())),
            tags=tuple(raw.get("tags", ())),
            origin=raw.get("origin", "curated"),
            source_name=raw.get("source_name", ""),
            source_url=raw.get("source_url", ""),
        )


@dataclass
class Scene:
    kind: str  # hook|point|code|diagram|fact|pitfall|chapter|recap|cta|roadmap|exercise|demo_code|demo_output
    heading: str
    narration: str
    body: str = ""
    bullets: tuple[str, ...] = ()
    code: str = ""
    language: str = "javascript"
    chapter: str = ""  # chapter label for long-form description markers
    output: tuple[str, ...] = ()   # demo_output: exact terminal/UI lines
    filename: str = ""             # demo_code: editor tab filename
    highlight_from: int = 0        # demo_code: first newly-typed line (0-based)
    output_kind: str = "terminal"  # demo_output: terminal | browser

    @property
    def words(self) -> int:
        return len(self.narration.split())


@dataclass
class Script:
    format: str
    topic_slug: str
    title: str
    scenes: list[Scene] = field(default_factory=list)
    source: str = "curated"  # curated|openai|gemini
    angle: str = "core"      # editorial angle; rotates each catalogue cycle
    cycle: int = 0           # catalogue cycle number for this episode
    lesson_format: str = "standard"  # standard | coding-demo
    duration_tier: str = "standard"  # standard (~9-12m) | deep (12-20m)

    @property
    def narration(self) -> str:
        return " ".join(s.narration.strip() for s in self.scenes)

    @property
    def word_count(self) -> int:
        return len(self.narration.split())

    def estimated_seconds(self,
                          words_per_minute: float | None = None) -> float:
        # Effective pace incl. pronunciation expansion + emphasis pauses
        # for en-US-ChristopherNeural (Short +8%, long +3%). Anchored to
        # measured samples: Guy +14% voiced 122 words in 58.97s
        # (~124 wpm); Christopher +8% scales to ~118 wpm. Conservative
        # so Short scripts stay inside 48-56s, hard QA fail >60s.
        if words_per_minute is None:
            words_per_minute = 118.0 if self.format == "short" else 160.0
        return self.word_count / words_per_minute * 60 + len(self.scenes) * 0.25

    def to_dict(self) -> dict:
        data = asdict(self)
        data["word_count"] = self.word_count
        data["estimated_seconds"] = round(self.estimated_seconds(), 1)
        return data
