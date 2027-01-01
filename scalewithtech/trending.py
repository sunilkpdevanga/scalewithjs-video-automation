"""Trending-first topic discovery from free public sources.

No API keys, no credits, no scraping: official/public APIs and RSS feeds
only, with a clear User-Agent, short timeouts, a total time budget, and
graceful failure everywhere. If nothing premium passes scoring, the caller
falls back to the evergreen backup catalogue — trending can never fail a job.

Sources (all unauthenticated, randomised pool — see pipeline.py):
- Hacker News via the Algolia API (hn.algolia.com/api/v1), four
  pillar queries (frontend/AI, backend/infra, open-source/tooling, and
  microfrontends/microservices architecture)
- dev.to public API across sixteen pillar tags (dev.to/api/articles),
  including microfrontends and microservices
- GitHub public repository search (api.github.com/search/repositories;
  unauthenticated search is rate-limited, so we make at most 2 calls/run)
- Official RSS/Atom feeds: Node.js, React, TypeScript, Vercel, GitHub
  Changelog, OpenAI, Cloudflare, Kubernetes, CNCF (cloud-native /
  microservices), PostgreSQL. Feed URLs
  occasionally move; a dead feed is skipped silently and the
  remaining sources still work.

The fetch is deliberately wide (200 quality candidates after scoring,
dedupe and the score threshold; evergreen top-up only when trending
falls short) so selection can weighted-randomise across sources
instead of always taking the single top trending item. Duplicate
exclusion downstream is against published/uploaded channel videos
only — generated-but-unpublished samples/artifacts never block a
candidate.

Candidates are scored on source quality, recency, pillar relevance,
engagement and teachability, filtered for brand safety, de-duplicated, and
only then turned into a Topic. The fetched summary is untrusted editorial
text: AI-disclosure lines, meta narration and first-person blog voice are
stripped (topics.clean_lesson_text), the core concept is extracted, and the
lesson is grounded in that concept — a canonical lesson or a matching
evergreen concept — never in summary garbage. Titles are rewritten into
channel voice from the concept, not copied from the source headline. A
candidate whose summary is unusable and which maps to no concept is
skipped, so the evergreen backup takes the slot instead.

Quality gates (Short #7 regression): English only — non-English
titles/descriptions are rejected by stopword/diacritic/script
heuristics; product/repo marketing announcements without a teachable
concept are rejected; a candidate needs a canonical lesson, a strong
concept match, or strong pillar relevance with teaching framing.
Topic titles are always generated in channel voice from the concept —
the source headline is never copied.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree

from .metadata import normalise_text
from .models import Topic
from .script import canonical_for_text, extract_concept_keywords
from .topics import (CODING_CATEGORIES, clean_lesson_text, is_junk_text,
                     match_concept_entry)
from .youtube import title_similarity

log = logging.getLogger(__name__)

USER_AGENT = "ScaleWithTech-VideoAutomation/1.0 (+https://www.youtube.com/@ScaleWithTech)"
DEFAULT_BUDGET_SECONDS = 35.0
SCORE_THRESHOLD = 68.0
MAX_CANDIDATE_AGE_DAYS = 45

RSS_FEEDS = (
    ("Node.js Blog", "https://nodejs.org/en/feed/blog.xml"),
    ("React Blog", "https://react.dev/rss.xml"),
    ("TypeScript Blog", "https://devblogs.microsoft.com/typescript/feed/"),
    ("Vercel Blog", "https://vercel.com/atom"),
    ("GitHub Changelog", "https://github.blog/changelog/feed/"),
    ("OpenAI News", "https://openai.com/news/rss.xml"),
    ("Cloudflare Blog", "https://blog.cloudflare.com/rss/"),
    ("Kubernetes Blog", "https://kubernetes.io/feed.xml"),
    ("CNCF Blog", "https://www.cncf.io/blog/feed/"),
    ("PostgreSQL News", "https://www.postgresql.org/news.rss"),
)

DEVTO_TAGS = ("javascript", "react", "node", "webdev", "ai",
              "typescript", "nextjs", "backend", "database",
              "security", "devops", "programming",
              "machinelearning", "opensource",
              "microfrontends", "microservices")

HN_QUERIES = (
    "javascript react node typescript AI developer programming",
    "backend database security devops system design API performance",
    "open source framework library runtime compiler testing cloud",
    "microfrontends microservices module federation service mesh architecture",
)

# Quality pool target: selection weighted-randomises across up to
# this many scored, deduped trending candidates (pipeline tops the
# pool up with evergreen/curated when trending is thin).
POOL_TARGET = 200

# Pillar relevance: keyword -> weight. Title hits count double in scoring.
PILLAR_KEYWORDS = {
    "javascript": 10, "typescript": 10, "react": 10, "next.js": 10,
    "nextjs": 10, "node": 9, "deno": 7, "bun": 7, "frontend": 8,
    "backend": 8, "api": 7, "database": 7, "postgres": 7, "sql": 6,
    "redis": 6, "security": 7, "authentication": 7, "testing": 6,
    "performance": 7, "browser": 7, "css": 6, "html": 5, "devops": 6,
    "kubernetes": 6, "docker": 6, "cloud": 5, "system design": 8,
    "ai": 8, "llm": 9, "agent": 8, "machine learning": 7, "openai": 7,
    "developer": 5, "programming": 6, "software": 5, "open source": 6,
    "framework": 6, "library": 5, "runtime": 7, "compiler": 6,
    "webassembly": 6, "graphql": 7, "websocket": 6, "serverless": 6,
    "microfrontend": 10, "microfrontends": 10, "micro-frontend": 9,
    "micro-frontends": 9, "module federation": 9, "single-spa": 8,
    "microservice": 10, "microservices": 10, "service mesh": 8,
    "service discovery": 7, "saga pattern": 7, "event-driven": 7,
    "distributed tracing": 7, "observability": 6, "monorepo": 6,
    "modular monolith": 7,
}

CATEGORY_HINTS = (
    # Architecture pillars first: a React microfrontend / Node
    # microservice story belongs to its architecture pillar, not the
    # framework/backend pillar it happens to mention.
    ("Microfrontends", ("microfrontend", "microfrontends",
                        "micro-frontend", "micro-frontends",
                        "module federation", "single-spa",
                        "federated module", "remote entry")),
    ("Microservices", ("microservice", "microservices", "service mesh",
                       "service discovery", "saga pattern",
                       "distributed tracing", "strangler fig")),
    ("React", ("react", "jsx", "hooks")),
    ("Next.js", ("next.js", "nextjs", "vercel")),
    ("TypeScript", ("typescript",)),
    ("Node.js", ("node", "deno", "bun", "npm")),
    ("Databases", ("database", "postgres", "sql", "redis", "mongodb",
                   "cursor pagination", "pagination", "indexing", "index")),
    ("Security", ("security", "vulnerability", "authentication", "oauth",
                  "jwt", "xss", "sql injection")),
    ("AI Engineering", ("ai", "llm", "agent", "openai", "machine learning")),
    ("DevOps & Cloud", ("kubernetes", "docker", "devops", "cloud", "ci/cd")),
    ("System Design", ("system design", "distributed", "scaling", "architecture",
                       "load balancing", "sharding", "circuit breaker")),
    ("Browser & Performance", ("browser", "performance", "webassembly", "css", "html")),
    ("APIs", ("api", "graphql", "websocket", "rest", "cors", "webhook")),
    ("Testing", ("testing", "test", "playwright", "vitest", "jest")),
    ("Backend", ("backend", "server", "caching", "queue",
                 "rate limiting", "idempotency")),
    ("JavaScript", ("javascript", "ecmascript", "tc39", "closure",
                    "event loop", "debounce", "throttle")),
)

# Brand safety: never teach from drama, scams or rumours.
BLOCKLIST = (
    "politics", "election", "president", "senator", "congress", "war ",
    "crypto", "bitcoin", "ethereum", "nft", "token sale", "get rich",
    "gambling", "casino", "adult", "porn", "celebrity", "gossip",
    "layoff", "laid off", "fired", "rumour", "rumor", "leaked", "leak:",
    "you won't believe", "you wont believe", "shocking", "secret trick",
    "doctors hate", "miracle", "scam", "fraud", "lawsuit", "arrested",
    "divorce", "dating", "horoscope",
    # Marketing / non-teaching noise that often rides trending lists.
    "prompt gallery", "image prompts", "office in", "opening an",
    "we're hiring", "we are hiring", "join our team", "discount",
    "free trial", "sign up now", "limited time", "buy now",
)


@dataclass
class Candidate:
    title: str
    summary: str
    url: str
    source: str
    published_at: datetime | None = None
    engagement: int = 0
    tags: tuple[str, ...] = ()
    score: float = 0.0
    relevance: int = 0
    score_reasons: tuple[str, ...] = field(default_factory=tuple)


# --------------------------------------------------------------------------
# Fetching (stdlib only, every failure is non-fatal)


def _get(url: str, timeout: float, accept: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(2_000_000)


def _get_json(url: str, timeout: float) -> dict | list:
    return json.loads(_get(url, timeout, "application/json").decode("utf-8", "replace"))


def _clean(text: str, limit: int = 400) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return " ".join(text.split())[:limit].strip()


def fetch_hacker_news(timeout: float = 8.0,
                      search: str = HN_QUERIES[0]) -> list[Candidate]:
    since = int((datetime.now(timezone.utc) - timedelta(days=14)).timestamp())
    query = urllib.parse.urlencode({
        "tags": "story",
        "query": search,
        "numericFilters": f"points>15,created_at_i>{since}",
        "hitsPerPage": 100,
    })
    data = _get_json(f"https://hn.algolia.com/api/v1/search?{query}", timeout)
    candidates = []
    for hit in data.get("hits", []):
        title = _clean(hit.get("title", ""), 160)
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
        if not title or not url:
            continue
        candidates.append(Candidate(
            title=title, summary=_clean(hit.get("story_text", "")),
            url=url, source="Hacker News",
            published_at=datetime.fromtimestamp(
                hit.get("created_at_i", 0), timezone.utc) if hit.get("created_at_i") else None,
            engagement=int(hit.get("points") or 0),
            tags=tuple(hit.get("_tags") or ())))
    return candidates


def fetch_devto(tag: str, timeout: float = 8.0) -> list[Candidate]:
    query = urllib.parse.urlencode({"tag": tag, "top": 14, "per_page": 100})
    data = _get_json(f"https://dev.to/api/articles?{query}", timeout)
    candidates = []
    for article in data if isinstance(data, list) else []:
        published = None
        if article.get("published_at"):
            try:
                published = datetime.fromisoformat(
                    article["published_at"].replace("Z", "+00:00"))
            except ValueError:
                published = None
        candidates.append(Candidate(
            title=_clean(article.get("title", ""), 160),
            summary=_clean(article.get("description", "")),
            url=article.get("url", ""), source="dev.to",
            published_at=published,
            engagement=int(article.get("public_reactions_count") or 0),
            tags=tuple(article.get("tag_list") or (tag,))))
    return [c for c in candidates if c.title and c.url]


def fetch_github(language: str, timeout: float = 8.0) -> list[Candidate]:
    since = (datetime.now(timezone.utc) - timedelta(days=30)).date().isoformat()
    query = urllib.parse.urlencode({
        "q": f"created:>{since} stars:>75 language:{language}",
        "sort": "stars", "order": "desc", "per_page": 100,
    })
    data = _get_json(f"https://api.github.com/search/repositories?{query}", timeout)
    candidates = []
    for repo in data.get("items", []):
        published = None
        if repo.get("created_at"):
            try:
                published = datetime.fromisoformat(
                    repo["created_at"].replace("Z", "+00:00"))
            except ValueError:
                published = None
        name = repo.get("full_name", "")
        description = _clean(repo.get("description") or "", 300)
        candidates.append(Candidate(
            title=f"{name.split('/')[-1]}: {description}"[:160] if description else name,
            summary=description, url=repo.get("html_url", ""),
            source="GitHub", published_at=published,
            engagement=int(repo.get("stargazers_count") or 0),
            tags=tuple(repo.get("topics") or (language.lower(),))))
    return [c for c in candidates if c.title and c.url]


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed(xml_bytes: bytes, source: str) -> list[Candidate]:
    """Parse RSS 2.0 or Atom without caring about namespaces."""
    root = ElementTree.fromstring(xml_bytes)
    candidates = []
    for item in root.iter():
        if _localname(item.tag) not in ("item", "entry"):
            continue
        fields: dict[str, str] = {}
        for child in item:
            name = _localname(child.tag)
            if name == "link":
                fields["link"] = child.get("href") or (child.text or "").strip()
            elif name in ("title", "description", "summary", "pubdate",
                          "published", "updated"):
                fields.setdefault(name, _clean(child.text or "", 400))
        title = _clean(fields.get("title", ""), 160)
        url = fields.get("link", "")
        if not title or not url:
            continue
        published = None
        raw_date = fields.get("pubdate") or fields.get("published") or fields.get("updated")
        if raw_date:
            for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z",
                        "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
                try:
                    published = datetime.strptime(
                        raw_date.replace("Z", "+0000") if fmt.endswith("%z") else raw_date,
                        fmt)
                    if published.tzinfo is None:
                        published = published.replace(tzinfo=timezone.utc)
                    break
                except ValueError:
                    continue
        candidates.append(Candidate(
            title=title,
            summary=fields.get("description") or fields.get("summary", ""),
            url=url, source=source, published_at=published))
    return candidates


def fetch_feed(source: str, url: str, timeout: float = 8.0) -> list[Candidate]:
    return parse_feed(_get(url, timeout, "application/rss+xml, application/atom+xml, text/xml"),
                      source)[:50]


def _fetchers() -> list[tuple[str, object]]:
    jobs: list[tuple[str, object]] = [
        (f"Hacker News:{i}", (lambda q=query: fetch_hacker_news(search=q)))
        for i, query in enumerate(HN_QUERIES)]
    jobs += [(f"dev.to:{tag}", (lambda t=tag: fetch_devto(t))) for tag in DEVTO_TAGS]
    jobs += [(f"GitHub:{lang}", (lambda l=lang: fetch_github(l)))
             for lang in ("JavaScript", "TypeScript")]
    jobs += [(name, (lambda n=name, u=url: fetch_feed(n, u))) for name, url in RSS_FEEDS]
    return jobs


def fetch_all(budget_seconds: float = DEFAULT_BUDGET_SECONDS) -> list[Candidate]:
    """Fetch every source in parallel within a total time budget.

    Any source may fail, time out or return junk; the rest still count.
    """
    started = time.monotonic()
    candidates: list[Candidate] = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(fn): name for name, fn in _fetchers()}  # type: ignore[arg-type]
        done, pending = wait(futures, timeout=budget_seconds)
        for future in done:
            name = futures[future]
            try:
                found = future.result()
                candidates.extend(found)
                log.info("Trending source %s: %d candidates", name, len(found))
            except Exception as exc:  # noqa: BLE001 - non-fatal by design
                log.info("Trending source %s unavailable (%s)", name, type(exc).__name__)
        for future in pending:
            future.cancel()
            log.info("Trending source %s exceeded budget; skipped", futures[future])
    log.info("Trending fetch: %d raw candidates in %.1fs",
             len(candidates), time.monotonic() - started)
    return candidates


# --------------------------------------------------------------------------
# Scoring and safety


# --------------------------------------------------------------------------
# Language / marketing / teachability gates

# Distinctive non-English stopwords (PT/ES/FR/DE/IT/NL/ID). Ambiguous
# short words shared with English ("a", "no", "in") are excluded.
_NON_ENGLISH_STOPWORDS = frozenset("""
seu sua seus suas virou atendimento funil agendamento para com uma como
mais sem ao aos das dos pelo pela isso agora novo nova voce muito tambem
quando onde porque entao foi sao esta este esse essa meu minha quer
precisa el la los las una con sin mas nuevo nueva ahora tu sus cuando
donde tambien muy esto quieres necesitas herramienta gratuito le les des
une pour avec sans comment nouveau nouvelle gratuit votre vous mais dans
sur chez tres aussi quand pourquoi outil der die das und fur mit ohne wie
neue neuer kostenlos ihre sie aber auch wenn warum werkzeug jetzt il lo
gli per senza nuovo gratuito vostro anche quando perche strumento ora
het een voor zonder hoe nieuwe uw maar ook wanneer waarom yang untuk
dengan tanpa bagaimana baru anda tetapi juga ketika mengapa sekarang alat
""".split())

_ENGLISH_STOPWORDS = frozenset("""
the a an and or of to in for with without how why what when where your
you this that from into using use build learn guide explained free open
source developers developer release patterns best practices deep dive
""".split())


def _fold(text: str) -> str:
    """Lowercase + strip diacritics for language heuristics."""
    decomposed = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def is_english_text(text: str) -> bool:
    """Heuristic English check for a title or description.

    Rejects clearly non-English text: foreign stopwords outnumbering
    English ones, several diacritic-bearing words with foreign
    stopwords, or a mostly non-Latin script. A lone accented name or
    loanword does not reject an otherwise English text.
    """
    raw = text or ""
    letters = [c for c in raw if c.isalpha()]
    if letters:
        latin = sum(1 for c in letters
                    if unicodedata.name(c, "").startswith("LATIN"))
        if latin / len(letters) < 0.9:
            return False
    tokens = re.findall(r"[a-zà-ÿ']+", raw.lower())
    if not tokens:
        return True
    folded = [_fold(t) for t in tokens]
    foreign = sum(1 for t in folded if t in _NON_ENGLISH_STOPWORDS)
    english = sum(1 for t in folded if t in _ENGLISH_STOPWORDS)
    diacritic_words = sum(1 for t in tokens if _fold(t) != t)
    if foreign >= 2 and foreign > english:
        return False
    if foreign >= 4:
        return False
    if diacritic_words >= 2 and foreign >= 1 and english <= foreign + 1:
        return False
    return True


def candidate_is_english(candidate: Candidate) -> bool:
    return (is_english_text(candidate.title)
            and is_english_text(candidate.summary))


# Product/repo marketing signals. One signal can be a real lesson
# ("free open source React hooks, explained"); stacked signals with no
# canonical concept are a product announcement, not teaching.
_MARKETING_PATTERNS = (
    r"\b(free|gratis|gratuito|gratuit|kostenlos)\b[^.]{0,30}\bopen source\b",
    r"\ball[- ]in[- ]one\b",
    r"\b(turn|transform) your\b",
    r"\b(crm|whatsapp|sales funnel|marketing automation|kanban)\b",
    r"\b(platform|tool|app|dashboard|solution) for\b",
    r"\b(pricing|sign up|get started|download now|try it (now|free)|"
    r"book a demo|join the waitlist)\b",
    r"^\s*(introducing|announcing|launching|meet)\b",
    r"\bfor (teams|businesses|startups|agencies|creators)\b",
)


def marketing_signals(candidate: Candidate) -> int:
    text = _fold(f"{candidate.title} {candidate.summary}")
    signals = sum(1 for pattern in _MARKETING_PATTERNS
                  if re.search(pattern, text))
    if any(ord(c) > 0x2500 for c in candidate.title):  # emoji in headline
        signals += 1
    if ":" in candidate.title and candidate.title.count(",") >= 2:
        signals += 1  # feature-list headline: "name: a, b, c"
    return signals


_TEACHING_FRAMING_RE = re.compile(
    r"\b(how|why|explained|guide|tutorial|patterns?|best practices|"
    r"deep dive|internals|under the hood|trade-?offs?|mistakes?|avoid|"
    r"fix|need to know|release notes|what'?s new|migration|walkthrough|"
    r"from scratch|step by step)\b")


def _pillar_relevance(candidate: Candidate) -> int:
    title_text = candidate.title.lower()
    body_text = f"{candidate.summary} {' '.join(candidate.tags)}".lower()
    relevance = 0
    for keyword, weight in PILLAR_KEYWORDS.items():
        pattern = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
        if re.search(pattern, title_text):
            relevance += weight
        elif re.search(pattern, body_text):
            relevance += weight // 2
    return min(relevance, 28)


def _strong_concept(context: str):
    """Evergreen concept the text is actually about, not a keyword graze.

    "open source" in a Portuguese CRM repo description grazes the
    "Open Source Contribution" concept (2 of 3 name words); that must
    not rescue a marketing announcement. Require full name coverage,
    or at least 3 matched name words at >=75% coverage.
    """
    concept = match_concept_entry(context)
    if concept is None:
        return None
    stop = {"the", "a", "an", "and", "or", "of", "to", "in", "for",
            "with", "on", "how", "why", "what", "when", "versus", "vs",
            "basics", "basic", "explained", "guide", "using", "use",
            "used", "your", "you"}
    name_words = {w for w in re.findall(r"[a-z0-9]+", concept.name.lower())
                  if len(w) > 2 and w not in stop}
    words = {w for w in re.findall(r"[a-z0-9]+", context.lower())
             if len(w) > 2}
    if not name_words:
        return None
    hits = len(name_words & words)
    coverage = hits / len(name_words)
    if coverage >= 1.0 or (hits >= 3 and coverage >= 0.75):
        return concept
    return None


def teachability(candidate: Candidate) -> str | None:
    """Why this candidate can be taught, or None to reject it.

    Acceptable grounding, strongest first: a canonical lesson, a
    strong evergreen-concept match, or strong pillar relevance with
    explicit teaching framing. GitHub repo candidates are product
    announcements by default, so they additionally need zero stacked
    marketing signals on the framing path.
    """
    context = (f"{candidate.title} {candidate.summary} "
               f"{' '.join(candidate.tags)}")
    if canonical_for_text(context, title_text=candidate.title) is not None:
        return "canonical"
    if _strong_concept(context) is not None:
        return "concept"
    relevance = _pillar_relevance(candidate)
    framing = bool(_TEACHING_FRAMING_RE.search(
        _fold(f"{candidate.title} {candidate.summary}")))
    # Strong pillar: broad relevance, or a headline pillar keyword
    # (TypeScript/React/Node...) carrying the title.
    title_pillar = max(
        (weight for keyword, weight in PILLAR_KEYWORDS.items()
         if re.search(r"(?<![a-z0-9])" + re.escape(keyword)
                      + r"(?![a-z0-9])", candidate.title.lower())),
        default=0)
    strong_pillar = relevance >= 14 or (title_pillar >= 9
                                        and relevance >= 10)
    if strong_pillar and framing:
        if candidate.source == "GitHub" and marketing_signals(candidate):
            return None
        return "pillar-framing"
    return None



def summary_is_usable(candidate: Candidate) -> bool:
    """True when a real lesson can be built from this candidate.

    English only, no stacked product-marketing signals without a
    canonical concept, and teachable grounding (canonical lesson,
    strong concept match, or strong pillar relevance with teaching
    framing). A long cleaned summary alone is no longer enough —
    that is how a Portuguese WhatsApp-CRM repo became a Short.
    """
    if not candidate_is_english(candidate):
        return False
    grounding = teachability(candidate)
    if grounding is None:
        return False
    if grounding != "canonical" and marketing_signals(candidate) >= 2:
        return False
    if grounding in ("canonical", "concept"):
        return True
    cleaned = clean_lesson_text(candidate.summary)
    return len(cleaned.split()) >= 8 and not is_junk_text(cleaned)


def is_brand_safe(candidate: Candidate) -> bool:
    text = f"{candidate.title} {candidate.summary}".lower()
    if any(term in text for term in BLOCKLIST):
        return False
    if not candidate_is_english(candidate):
        return False
    if not summary_is_usable(candidate):
        return False
    # Mostly-ASCII titles only; the channel teaches in English.
    if candidate.title:
        ascii_ratio = sum(ord(c) < 128 for c in candidate.title) / len(candidate.title)
        if ascii_ratio < 0.85:
            return False
    return True


_SOURCE_QUALITY = {"Node.js Blog": 30, "React Blog": 30, "Vercel Blog": 28,
                   "TypeScript Blog": 30, "GitHub Changelog": 28,
                   "OpenAI News": 28, "Cloudflare Blog": 26,
                   "Kubernetes Blog": 26, "PostgreSQL News": 26,
                   "GitHub": 16, "Hacker News": 20, "dev.to": 12}


def score_candidate(candidate: Candidate, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    reasons: list[str] = []
    score = float(_SOURCE_QUALITY.get(candidate.source, 14))
    reasons.append(f"source {candidate.source} +{score:.0f}")

    if candidate.published_at is not None:
        age_hours = max((now - candidate.published_at).total_seconds() / 3600, 0)
        if age_hours <= 24:
            score += 25; reasons.append("last 24h +25")
        elif age_hours <= 72:
            score += 18; reasons.append("last 3 days +18")
        elif age_hours <= 24 * 7:
            score += 10; reasons.append("last week +10")
        elif age_hours <= 24 * 30:
            score += 4; reasons.append("last month +4")
        else:
            score -= 20; reasons.append("stale -20")
    else:
        score += 6; reasons.append("undated +6")

    title_text = candidate.title.lower()
    # Word-boundary matching inside: "ai" must not match "bakery".
    relevance = _pillar_relevance(candidate)
    score += relevance
    reasons.append(f"pillar relevance +{relevance}")

    if candidate.engagement > 0:
        engagement = min(20.0, math.log10(candidate.engagement + 1) * 8)
        score += engagement
        reasons.append(f"engagement {candidate.engagement} +{engagement:.0f}")

    words = len(candidate.title.split())
    if 4 <= words <= 14:
        score += 10; reasons.append("teachable title +10")
    if len(candidate.summary.split()) >= 8:
        score += 5; reasons.append("has summary +5")
    if re.search(r"\b(how|why|guide|introducing|announcing|release|explained|"
                 r"patterns|best practices|deep dive)\b", title_text):
        score += 5; reasons.append("teaching framing +5")

    candidate.score = round(score, 1)
    candidate.score_reasons = tuple(reasons)
    candidate.relevance = relevance
    return candidate.score


def rank_candidates(candidates: list[Candidate],
                    now: datetime | None = None) -> list[Candidate]:
    """Brand-safety filter, score, threshold, de-duplicate, sort best first."""
    now = now or datetime.now(timezone.utc)
    kept: list[Candidate] = []
    for candidate in candidates:
        if not candidate.title or not candidate.url.startswith("http"):
            continue
        if candidate.published_at is not None and \
                (now - candidate.published_at).days > MAX_CANDIDATE_AGE_DAYS:
            continue
        # Cheap gates first: with ~200-pool wide fetching, the
        # teachability check in is_brand_safe (concept matching) only
        # runs on candidates that already pass score + relevance.
        if score_candidate(candidate, now) < SCORE_THRESHOLD:
            continue
        if candidate.relevance < 10:
            # Fresh + popular is not enough: it must be about our pillars.
            continue
        if not is_brand_safe(candidate):
            continue
        kept.append(candidate)
    kept.sort(key=lambda c: c.score, reverse=True)
    deduped: list[Candidate] = []
    for candidate in kept:
        if any(title_similarity(candidate.title, other.title) >= 0.8
               for other in deduped):
            continue
        deduped.append(candidate)
    return deduped


# --------------------------------------------------------------------------
# Dynamic topic construction (grounded only in fetched text)


def infer_category(candidate: Candidate) -> str:
    text = f"{candidate.title} {candidate.summary} {' '.join(candidate.tags)}".lower()
    for category, hints in CATEGORY_HINTS:
        if any(re.search(r"(?<![a-z0-9])" + re.escape(hint) + r"(?![a-z0-9])",
                         text) for hint in hints):
            return category
    return "Tech Facts"


def _slugify(text: str, limit: int = 44) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].strip("-") or "topic"


def _first_sentence(text: str, limit: int = 220) -> str:
    text = _clean(text, limit)
    match = re.split(r"(?<=[.!?])\s+", text)
    return match[0].strip() if match else text


_CHANNEL_TITLE_TEMPLATES = (
    "{subject} Explained: The Mechanism and the Trap",
    "How {subject} Actually Works — and Where It Breaks",
    "{subject}: What Developers Get Wrong",
    "The {subject} Mental Model Every Developer Needs",
    "{subject} Deep Dive: Internals, Trade-offs, Failure Modes",
    "Stop Guessing {subject}: A Practical Walkthrough",
    "{subject} in Practice: Patterns That Hold Up",
    "Why {subject} Behaves That Way Under the Hood",
)

_CHANNEL_TITLE_SUFFIXES = (
    "", " in Production", " for Real Projects",
    " Without the Guesswork", " Step by Step", " With Real Examples",
)


def _channel_title(candidate: Candidate, subject: str) -> str:
    """Channel-voice title generated from the concept, never copied.

    The source headline is untrusted marketing/blog text; even a clean
    English one is rewritten into a ScaleWithTech lesson title.
    Template and suffix rotate deterministically by source URL+title
    so a pool full of same-subject candidates does not share one
    identical title (which pool dedupe would collapse).
    """
    subject = " ".join((subject or "Tech").split()).strip(" :-")
    digest = hashlib.sha256(
        f"{candidate.url}|{candidate.title}".encode()).digest()
    title = _CHANNEL_TITLE_TEMPLATES[digest[0] % len(_CHANNEL_TITLE_TEMPLATES)] \
        .format(subject=subject)
    suffix = _CHANNEL_TITLE_SUFFIXES[digest[1] % len(_CHANNEL_TITLE_SUFFIXES)]
    if suffix and suffix.strip().lower() not in title.lower():
        title = f"{title}{suffix}"
    if title.lower() == " ".join(candidate.title.split()).lower():
        title = f"{title} — ScaleWithTech"
    return title[:100].rstrip()


def _title_subject(candidate: Candidate, category: str) -> str:
    """Specific concept subject: headline pillar + its qualifier word.

    "react hooks pattern explained" -> "React Hooks";
    "TypeScript 6 release" -> "TypeScript 6". Qualifiers keep
    same-pillar pool candidates distinct without copying the headline.
    """
    pretty = {"next.js": "Next.js", "nextjs": "Next.js", "node": "Node.js",
              "api": "API", "sql": "SQL", "ai": "AI", "llm": "LLM",
              "css": "CSS", "html": "HTML", "graphql": "GraphQL",
              "websocket": "WebSockets", "devops": "DevOps",
              "typescript": "TypeScript", "javascript": "JavaScript",
              "postgres": "Postgres", "redis": "Redis",
              "kubernetes": "Kubernetes", "docker": "Docker",
              "microfrontend": "Microfrontends",
              "microfrontends": "Microfrontends",
              "micro-frontend": "Microfrontends",
              "micro-frontends": "Microfrontends",
              "microservice": "Microservices",
              "microservices": "Microservices",
              "single-spa": "single-spa"}
    framing = {"explained", "guide", "tutorial", "pattern", "patterns",
               "release", "developers", "developer", "practical",
               "deep", "dive", "best", "practices", "need", "know",
               "what", "how", "why", "using", "with", "for", "the",
               "and", "your", "you", "from", "into", "works", "work"}
    title_folded = _fold(candidate.title)
    hits = [(m.start(), keyword) for keyword in PILLAR_KEYWORDS
            for m in [re.search(r"(?<![a-z0-9])" + re.escape(keyword)
                                + r"(?![a-z0-9])", title_folded)] if m]
    if not hits:
        summary_hits = [keyword for keyword in PILLAR_KEYWORDS
                        if re.search(r"(?<![a-z0-9])" + re.escape(keyword)
                                     + r"(?![a-z0-9])",
                                     _fold(candidate.summary))]
        if summary_hits:
            best = max(summary_hits, key=lambda k: PILLAR_KEYWORDS[k])
            return pretty.get(best, best.title())
        return category
    hits.sort(key=lambda item: (-PILLAR_KEYWORDS[item[1]], item[0]))
    start, keyword = hits[0]
    subject = pretty.get(keyword, keyword.title())
    rest = title_folded[start + len(keyword):].strip(" :-")
    tokens = re.findall(r"[a-z0-9][a-z0-9.+#-]*", rest)
    for token in tokens[:3]:
        if token.isdigit():  # version: TypeScript 6
            subject = f"{subject} {token}"
            break
        if len(token) >= 4 and token not in framing \
                and token not in PILLAR_KEYWORDS:
            subject = f"{subject} {pretty.get(token, token.title())}"
            break
    return subject

def topic_from_candidate(candidate: Candidate) -> Topic | None:
    """Build a real lesson Topic from a trending candidate, or None.

    Grounding order: (1) canonical lesson for the extracted concept,
    (2) matching evergreen concept, (3) cleaned summary sentences.
    Junk summary text never becomes a learning point, and the title is
    always generated in channel voice from the concept — the source
    headline is never copied, clean or otherwise. Non-English and
    product-marketing candidates are rejected here too, so direct
    callers get the same gates as the pool. Returns None when nothing
    teachable can be grounded; the caller then uses the backup.
    """
    if not summary_is_usable(candidate):
        log.info("Trending candidate skipped (language/marketing/"
                 "teachability gate): %s", candidate.title)
        return None
    category = infer_category(candidate)
    context = (f"{candidate.title} {candidate.summary} "
               f"{' '.join(candidate.tags)}")
    canonical = canonical_for_text(context, title_text=candidate.title)
    concept = None if canonical else _strong_concept(context)
    if concept is not None and concept.category not in CODING_CATEGORIES:
        # Trending feeds the 70% coding side only; a Career/Tech
        # Facts concept match must not turn a coding slot generic.
        concept = None
    cleaned_summary = clean_lesson_text(candidate.summary)
    summary_ok = len(cleaned_summary.split()) >= 8

    if canonical is not None:
        title = canonical.title
        hook = canonical.hook
        points = tuple(canonical.mechanism)
        misconception = canonical.pitfalls[0]
        fact = canonical.fact
        if category not in CODING_CATEGORIES:
            category = infer_category(candidate) \
                if infer_category(candidate) in CODING_CATEGORIES \
                else "Backend"
    elif concept is not None:
        category = concept.category
        title = _channel_title(candidate, concept.name)
        hook = concept.definition.rstrip(".") + "."
        points = (concept.definition,)
        misconception = concept.pitfall
        fact = concept.fact
    elif summary_ok:
        if category not in CODING_CATEGORIES:
            category = "Backend"
        title = _channel_title(candidate,
                               _title_subject(candidate, category))
        hook = (f"{title.split(':')[0]} — the mechanism matters more "
                f"than the headline.")
        points = tuple(
            sentence.strip() for sentence in
            re.split(r"(?<=[.!?])\s+", cleaned_summary)
            if len(sentence.split()) >= 6)[:4]
        if not points:
            return None
        misconception = ("Adopting a trending idea without checking its "
                         "limits, trade-offs, and failure modes against "
                         "primary documentation first")
        fact = ("Primary sources beat summaries: the linked source is "
                "where versions, limits, and migration notes live")
    else:
        log.info("Trending candidate skipped (unusable summary, no "
                 "concept): %s", candidate.title)
        return None

    keywords = extract_concept_keywords(context)
    tags = tuple(dict.fromkeys(
        [t.lower() for t in candidate.tags[:3]]
        + [k for k in keywords[:3]] + ["trending"]))
    digest = hashlib.sha256(
        f"{candidate.url}|{candidate.title}".encode()).hexdigest()[:6]
    return Topic(
        slug=(f"trend-{canonical.key}-{digest}" if canonical is not None
              else f"trend-{_slugify(title)}-{digest}"),
        category=category,
        title=title[:100].rstrip(),
        hook=hook,
        points=tuple(p.rstrip(".") for p in points),
        # Code is generated by script.py from the canonical library for
        # the concept; the Topic itself never carries invented code.
        code="",
        language="javascript",
        misconception=misconception.rstrip("."),
        fact=fact.rstrip("."),
        sources=(candidate.url,),
        tags=tags,
        origin="trending",
        content_kind="coding",
        source_name=candidate.source,
        source_url=candidate.url,
    )


@dataclass(frozen=True)
class TrendingTopic:
    """A scored trending Topic in the quality pool (rank 1 = best)."""

    topic: Topic
    score: float
    rank: int
    source: str


def trending_pool(budget_seconds: float = DEFAULT_BUDGET_SECONDS,
                  fetcher=None, limit: int = POOL_TARGET
                  ) -> list[TrendingTopic]:
    """Up to ``limit`` quality trending Topics, best first, with scores.

    Brand-safety, relevance, age and SCORE_THRESHOLD filtering plus
    title dedupe happen in rank_candidates; candidates that cannot be
    grounded into a teachable lesson are dropped here. Empty list
    means the caller tops up / falls back to the evergreen backup —
    trending can never fail a job.
    """
    try:
        candidates = fetcher() if fetcher is not None else fetch_all(budget_seconds)
    except Exception as exc:  # noqa: BLE001 - trending must never fail a job
        log.warning("Trending fetch failed (%s); using evergreen backup",
                    type(exc).__name__)
        return []
    pool: list[TrendingTopic] = []
    seen_slugs: set[str] = set()
    seen_titles: set[str] = set()
    for candidate in rank_candidates(candidates):
        topic = topic_from_candidate(candidate)
        if topic is None or topic.slug in seen_slugs:
            continue
        # Same-concept candidates share a generated title; vary the
        # suffix so pool title-dedupe does not collapse real trending
        # candidates into backup top-up.
        title_key = " ".join(topic.title.lower().split())
        if title_key in seen_titles:
            for suffix in _CHANNEL_TITLE_SUFFIXES[1:] + \
                    (" — Part 2", " — The Practical Cut",
                     " — Developer Edition"):
                varied = f"{topic.title}{suffix}"[:100].rstrip()
                if " ".join(varied.lower().split()) not in seen_titles:
                    topic = replace(topic, title=varied)
                    title_key = " ".join(varied.lower().split())
                    break
            else:
                continue
        seen_slugs.add(topic.slug)
        seen_titles.add(title_key)
        pool.append(TrendingTopic(topic=topic, score=candidate.score,
                                  rank=len(pool) + 1,
                                  source=candidate.source))
        if len(pool) >= limit:
            break
    for entry in pool:
        log.info("Trending pool #%d %.0f pts: %s (%s) -> %s",
                 entry.rank, entry.score, entry.topic.title,
                 entry.source, entry.topic.slug)
    log.info("Trending pool: %d quality candidate(s) (target %d)",
             len(pool), limit)
    if not pool:
        log.info("No trending candidate passed scoring; using evergreen backup")
    return pool


def trending_topics(budget_seconds: float = DEFAULT_BUDGET_SECONDS,
                    fetcher=None) -> list[Topic]:
    """Ranked trending Topics, best first. Empty list means use backup."""
    return [entry.topic for entry in
            trending_pool(budget_seconds, fetcher=fetcher)]
