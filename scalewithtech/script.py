"""Script generation: real lessons, curated offline, zero paid credits.

Every script follows the same teaching arc — hook with stakes, the problem,
the mechanism with a concrete example, a code walkthrough, pitfalls, a
checklist, and a payoff. There is no roadmap scene and no summary filler:
trending/evergreen topics are grounded in a canonical code library keyed by
concept keywords (below), and junk text (AI-disclosure lines, first-person
blog voice, meta narration) is filtered by topics.clean_lesson_text before
it can become a learning point. qa_script() enforces all of this, so a
junk script fails loudly instead of shipping.

Scene-metadata convention (renderer contract, within models.Scene):
- hook scene: heading is the huge hook word/phrase ("STOP."), body is the
  full episode title, bullets are numbered recap chips ("1 · ...").
- point scenes: heading/chapter are numbered ("1. ..."), bullets carry
  the progress fraction ("1 / 3") the renderer draws as dots.
- code contrast: a "bad" code scene (body="bad_code", bullets=
  ("bad_code",), heading starts "✗ Bad") precedes the fix scene
  (body="fix_code", bullets=("fix_code",), heading starts "✓ Fix"),
  so the renderer can strikethrough the bad code and glow-box the fix.
- recap scene: bullets are the numbered recap chips; cta scene is last.
- long-form re-hook: kind="chapter", chapter="Re-hook", near 50% runtime.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import statistics
import subprocess
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .config import ANGLE_IDS, FORMATS, series_for
from .models import Scene, Script, Topic
from .teaching_qa import (GENERIC_POINT_PATTERNS, WEBSITE,
                          code_relevance_reasons, content_words,
                          cta_reasons, is_complete_point,
                          point_fragment_reasons,
                          teaching_density_reasons,
                          title_promise_reasons)
from .topics import (clean_lesson_text, has_first_person_voice,
                     is_first_person_title, is_junk_text, strip_level_suffix)

BANNED_PHRASES = (
    "in today's fast-paced world",
    "delve into",
    "game-changer",
    "game changer",
    "revolutionize",
    "unlock the power",
    "as an ai",
    "in conclusion, it is important to note",
    "without further ado",
    # The rejected-sample failures, banned by name:
    "worth understanding properly",
    "this just started trending",
    "just started trending",
    "in this video",
    "in this article",
    "ai disclosure",
    "this article was written",
    "written with claude",
    "written by claude",
    "here is the roadmap",
    "here's the roadmap",
    "what we will cover",
    "let's dive in",
    "lets dive in",
)

# Categories where a long lesson must show real code. Career/history topics
# teach with examples and checklists instead of fake code.
NON_TECHNICAL_CATEGORIES = frozenset(
    {"Career", "Tech Facts", "Tech Curiosity"})

_STAKES_RE = re.compile(
    r"(?:\d|\?|!|\b(?:silently|silent|breaks?|broken|wrong|trap|fail(?:s|ure)?|"
    r"lose|lost|losing|skip(?:s|ped)?|duplicate|leak|crash|slow|expensive|"
    r"cost(?:s|ly)?|hidden|surpris\w*|reject\w*|stale|corrupt\w*|"
    r"vulnerab\w*|attack|stolen|breach|downtime|outage|race|deadlock|"
    r"budget|abuse|starve\w*|waste\w*|pitfall\w*|bug\w*|bites|"
    r"double\w*|slower|loss|attacker\w*|impossible|dead|die|"
    r"never|always|every|nobody|most developers|production)\b)",
    re.IGNORECASE)


def _pick(options: tuple[str, ...], seed_text: str) -> str:
    digest = int(hashlib.sha256(seed_text.encode()).hexdigest(), 16)
    return options[digest % len(options)]


def _seed_int(seed_text: str) -> int:
    return int(hashlib.sha256(seed_text.encode()).hexdigest(), 16)


def _sentence(text: str) -> str:
    text = " ".join((text or "").strip().split())
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _cap_words(text: str, limit: int) -> str:
    """Cap spoken text at a clause boundary; never leaves a truncation."""
    words = text.split()
    if len(words) <= limit:
        return text
    clipped = " ".join(words[:limit])
    # Latest clause boundary that keeps a complete thought; checking
    # separators in fixed order used to strand "...together or roll."
    candidates = []
    for sep in ("; ", ", ", " — ", " - ", " and ", " but ", " so ",
                " or ", " which ", " when ", " because "):
        if sep in clipped:
            head = clipped.rsplit(sep, 1)[0]
            if len(head.split()) >= 5:
                candidates.append(head)
    if candidates:
        return max(candidates, key=lambda h: len(h.split())).rstrip(",;") + "."
    return _complete_phrase(clipped).rstrip(",;") + "."


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _similar(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


# Words that can never end a complete on-screen phrase. Clipping a
# sentence to N words used to strand these at the end ("useMemo caches
# a", "...defeating React.memo on", "...comparison costs for") — the
# sample3 defect. Every label/bullet/heading is passed through
# _complete_phrase so it reads as a finished phrase, never cut
# mid-thought.
DANGLING_ENDINGS = frozenset({
    "a", "an", "the", "on", "in", "at", "to", "of", "for", "with",
    "when", "while", "and", "but", "or", "between", "into", "from",
    "by", "as", "if", "than", "then", "that", "which", "who", "is",
    "are", "was", "were", "be", "been", "it", "its", "this", "these",
    "those", "much", "more", "most", "very", "so", "such",
    "per", "via", "over", "under", "after", "before", "during",
    "without", "within", "about", "against", "through", "your",
    "their", "our", "each", "every", "any", "all", "no", "not",
    "one", "two", "three", "single", "first", "second", "third",
    # Modals/auxiliaries: sample17 recap stranded "...components can".
    "can", "could", "will", "would", "should", "may", "might",
    "must", "has", "have", "had", "do", "does", "did", "being",
})


def _complete_phrase(text: str) -> str:
    """Strip trailing dangling words/punctuation so a clipped phrase
    ends on a content word ("useMemo caches a" -> "useMemo caches")."""
    words = " ".join((text or "").split()).rstrip(".,;:").split()
    while len(words) > 1 and words[-1].strip(".,;:!?()[]").lower() \
            in DANGLING_ENDINGS:
        words.pop()
    return " ".join(words).rstrip(",;:")


def _bullet(text: str, limit: int = 11) -> str:
    """Complete on-screen bullet: clause-capped, never ending in '...'
    or on a dangling function word."""
    text = " ".join((text or "").split()).rstrip(".")
    words = text.split()
    if len(words) <= limit:
        return _complete_phrase(text)
    clipped = " ".join(words[:limit])
    for sep in (", ", "; ", " — ", " - ", " and ", " but ",
                " while ", " because ", " when ", " so "):
        if sep in clipped:
            head = clipped.rsplit(sep, 1)[0]
            if len(head.split()) >= 4:
                return _complete_phrase(head)
    return _complete_phrase(clipped)


def _chip_label(point: str) -> str:
    """Short COMPLETE recap/hook chip label from a learning point.

    Takes the first clause (before a comma / relative clause), caps it
    at five words, then strips dangling endings — labels must read as
    complete thoughts ("A transaction groups statements together"),
    never fragments ("A transaction groups") or dangling cuts."""
    text = " ".join((point or "").split()).rstrip(".")
    clause = re.split(r",|;|\s+—\s+|\s+which\s+|\s+when\s+|"
                      r"\s+because\s+", text, maxsplit=1)[0]
    words = clause.split()
    # "It was first called Mocha" -> "first called Mocha", not "It".
    while len(words) > 5 and words[0].lower() in ("it", "this", "that"):
        words = words[1:]
        while len(words) > 5 and words[0].lower() in ("was", "is", "are",
                                                      "were"):
            words = words[1:]
    label = _complete_phrase(" ".join(words[:5]))
    if len(label.split()) < 2:
        label = _complete_phrase(_bullet(point, 5))
    return label


# Warm address (sample22): every episode, both formats, opens by
# greeting "my precious viewers" and closes with a thank-you in the
# CTA (teaching_qa.cta_reasons enforces the thank-you + labelled
# comment choice). Tasteful and brief: one greeting, one thanks.
WARM_INTRO = "My precious viewers. "
WARM_INTRO_LONG = "My precious viewers, welcome. "


def _chip_labels(chips) -> list[str]:
    """Chip texts without their "N ·" prefix, for CTA meanings."""
    return [str(chip).split("·", 1)[-1].strip() for chip in chips]


def _comment_choice(labels, limit: int = 3) -> str:
    """Labelled 1/2/3 choice: each number says what it means.

    "Comment 1 for millions registered first, 2 for names stay
    reserved, or 3 for new names collide." Labels are the brief
    recap-chip texts (also the CTA bullets), capped complete."""
    short = []
    for label in list(labels)[:3]:
        text = _bullet(str(label), limit)
        short.append(text[:1].lower() + text[1:] if text else text)
    while len(short) < 3:
        short.append("the next beat")
    return (f"Comment 1 for {short[0]}, 2 for {short[1]}, "
            f"or 3 for {short[2]}.")


def _short_cta(chips) -> str:
    """Short outro: thank-you, labelled choice, Subscribe, website,
    Instagram last (nothing after the handle)."""
    return ("Thank you for watching. "
            + _comment_choice(_chip_labels(chips))
            + f" Subscribe on YouTube. {WEBSITE}. "
              "Instagram: scalewithtech.daily.")


# ---------------------------------------------------------------------------
# Canonical lesson library.
#
# Keyed by concept keywords so a trending headline or an evergreen concept
# name maps to a real, correct lesson — mechanism, concrete example, code,
# pitfalls — instead of a paraphrase of whatever summary arrived. Code is
# deliberately small and correct; JavaScript entries pass `node --check`.

@dataclass(frozen=True)
class CanonicalLesson:
    key: str
    name: str
    keywords: tuple[str, ...]
    title: str
    hook: str
    problem: str
    mechanism: tuple[str, ...]
    example: str
    code: str
    language: str
    walkthrough: tuple[str, ...]
    pitfalls: tuple[str, ...]
    checklist: tuple[str, ...]
    payoff: str
    fact: str
    extra_code: str = ""
    extra_language: str = "sql"
    extra_heading: str = "The query underneath"


def _lesson(*args, **kwargs) -> CanonicalLesson:
    return CanonicalLesson(*args, **kwargs)


CANONICAL_LESSONS: tuple[CanonicalLesson, ...] = (
    _lesson(
        "cursor-pagination", "Cursor Pagination",
        ("cursor pagination", "cursor-based pagination", "keyset pagination",
         "pagination cursor"),
        "Cursor Pagination Can Silently Skip Rows — Here's the Fix",
        "Offset pagination can skip rows silently — no error, no warning.",
        "A feed sorted newest-first gets a new row inserted while a user is "
        "paging. Every later row shifts down one position, so the next "
        "OFFSET page repeats one row and quietly drops another. Nothing "
        "crashes. The data is simply wrong, and users notice before logs do.",
        ("A cursor stores the sort key of the last row returned, not a "
         "position count, so inserts before that point cannot shift the "
         "next page.",
         "The next query asks for rows strictly after that key, using a "
         "deterministic order such as created_at plus a unique id as the "
         "tiebreaker.",
         "The cursor handed to clients is opaque — usually the key encoded "
         "— so the server can change its shape without breaking callers."),
        "Rows 86 to 100 are on page one; one insert lands at the top. With "
        "OFFSET 15 the boundary row appears twice and the last row of the "
        "feed never appears at all. With a cursor anchored on row 86's key, "
        "page two starts exactly after row 86, insert or no insert.",
        "async function nextPage(db, cursor, limit = 20) {\n"
        "  const rows = await db.query(\n"
        "    `SELECT id, created_at, title FROM posts\n"
        "      WHERE (created_at, id) < ($1, $2)\n"
        "      ORDER BY created_at DESC, id DESC\n"
        "      LIMIT $3`,\n"
        "    [cursor.createdAt, cursor.id, limit + 1]);\n"
        "  const hasMore = rows.length > limit;\n"
        "  const page = hasMore ? rows.slice(0, limit) : rows;\n"
        "  const last = page[page.length - 1];\n"
        "  return { page, nextCursor: hasMore\n"
        "    ? { createdAt: last.created_at, id: last.id } : null };\n"
        "}",
        "javascript",
        ("Look at the WHERE clause first: a tuple comparison on "
         "(created_at, id), matching the ORDER BY exactly — that pairing is "
         "the whole trick.",
         "Fetching limit plus one row answers 'is there another page' "
         "without a separate COUNT query scanning the table.",
         "The returned cursor is built from the last row actually shown, "
         "never from a row the client has not seen yet."),
        ("Sorting by created_at alone: ties make the boundary ambiguous, "
         "so rows sharing a timestamp can repeat or vanish.",
         "Letting clients build cursors by hand: an unsigned, guessable "
         "cursor invites tampering and locks in your schema forever."),
        ("Sort by a unique, deterministic key",
         "Anchor the cursor on the last row shown",
         "Fetch one extra row to detect the next page",
         "Keep the cursor opaque to clients"),
        "Stable pages under live inserts, and page 500 costs the same as "
        "page one. That is the upgrade.",
        "Cursor pagination needs an index on the sort key; without one the "
        "database still scans, it just scans in order.",
        extra_code="CREATE INDEX posts_feed_idx\n"
                   "  ON posts (created_at DESC, id DESC);",
        extra_heading="The index that makes it fast",
    ),
    _lesson(
        "offset-pagination", "Offset Pagination",
        ("offset pagination", "limit offset", "pagination offset"),
        "Why OFFSET Pagination Gets Slower — and Wrong — as Tables Grow",
        "Page 500 with OFFSET forces the database to read and discard 10,000 rows.",
        "OFFSET tells the database to produce rows and throw them away. "
        "Deep pages cost more every day the table grows, and inserts "
        "between page views shift rows across boundaries, causing repeats "
        "and silent skips.",
        ("LIMIT caps how many rows return; OFFSET skips that many rows "
         "first, but skipped rows are still read and sorted.",
         "Cost grows linearly with page depth, so the last page of a big "
         "table is the most expensive query in the product.",
         "Offset still wins for small, stable lists and jump-to-page "
         "interfaces where a total count genuinely matters."),
        "An admin table with 200 rows: offset is perfect. A public feed "
        "with two million rows and live inserts: offset is a slow, "
        "incorrect answer wearing a simple costume.",
        "async function page(db, pageNumber, pageSize = 20) {\n"
        "  const offset = (pageNumber - 1) * pageSize;\n"
        "  return db.query(\n"
        "    `SELECT id, title FROM posts\n"
        "      ORDER BY created_at DESC, id DESC\n"
        "      LIMIT $1 OFFSET $2`, [pageSize, offset]);\n"
        "}",
        "javascript",
        ("The arithmetic is trivial; the hidden cost is the database "
         "materialising every skipped row before discarding it.",
         "A deterministic ORDER BY is non-negotiable — without it, page "
         "boundaries move between identical queries."),
        ("Exposing deep offsets on a growing public feed instead of "
         "switching to a cursor.",
         "Sorting by a non-unique column, so equal rows shuffle across "
         "page boundaries."),
        ("Use offset only for small, stable lists",
         "Always sort by a unique key",
         "Cap the maximum page depth",
         "Move feeds and timelines to cursors"),
        "Simple where simple works, replaced before it silently corrupts "
        "a feed. Choose on purpose.",
        "Some databases optimise OFFSET with index-only scans, but the "
        "skipped entries are still walked one by one.",
    ),
    _lesson(
        "database-indexing", "Database Indexing",
        ("database index", "b-tree index", "composite index", "indexing",
         "query execution plan", "explain analyze", "index mechanics"),
        "One Missing Index Can Turn a 2ms Query into a 2-Second Scan",
        "A missing index turns one lookup into a scan of every row you own.",
        "Without an index the database has no shortcut: to find matching "
        "rows it reads the table end to end. That is invisible at a "
        "thousand rows and an outage at ten million, usually discovered "
        "during a traffic spike.",
        ("A B-tree index keeps keys sorted in a balanced tree, so a lookup "
         "touches a handful of pages instead of the whole table.",
         "A composite index on (user_id, created_at) serves filters on "
         "user_id alone and on both columns, but not created_at alone — "
         "column order is the design.",
         "Indexes are not free: every insert and update maintains them, "
         "so each index must earn its write cost."),
        "Filtering orders by user_id on a million-row table: a sequential "
        "scan reads all million rows; the index walks straight to that "
        "user's slice, already in created_at order.",
        "CREATE INDEX orders_user_created_idx\n"
        "  ON orders (user_id, created_at DESC);\n\n"
        "EXPLAIN ANALYZE\n"
        "SELECT id, total FROM orders\n"
        "WHERE user_id = 42\n"
        "ORDER BY created_at DESC\n"
        "LIMIT 20;",
        "sql",
        ("The composite index matches both the filter and the sort, so no "
         "separate sorting step is needed.",
         "EXPLAIN ANALYZE is the receipt: look for an index scan and the "
         "actual row count, not a sequential scan with rows removed by "
         "filter."),
        ("Indexing every column 'just in case', taxing every write for "
         "queries nobody runs.",
         "Wrapping the indexed column in a function, which quietly "
         "prevents the plain index from being used."),
        ("Index the columns you filter and join on",
         "Order composite columns: equality first, sort last",
         "Verify with EXPLAIN ANALYZE, not hope",
         "Drop indexes no query uses"),
        "Queries stay flat as the table grows. That is what scaling "
        "actually feels like.",
        "A B-tree lookup over a billion keys is only about four to five "
        "levels deep, because each page fans out to hundreds of children.",
    ),
    _lesson(
        "caching", "Caching",
        ("cache-aside", "caching layer", "redis cache", "cache invalidation",
         "caching strategies", "cache stampede"),
        "Caching Is Easy. Cache Invalidation Is Where Production Breaks",
        "A stale cache does not crash. It confidently serves yesterday's answer.",
        "Caching trades freshness for speed. The failure mode is not an "
        "error page; it is a user seeing a deleted item, an old price, or "
        "another tenant's data, while every health check stays green.",
        ("Cache-aside reads check the cache first, fall back to the "
         "database on a miss, then store the result with a TTL.",
         "Writes must invalidate or update the cached copy, or the TTL "
         "becomes the maximum staleness you have silently promised users.",
         "A stampede happens when a hot key expires and a thousand "
         "requests rebuild it at once; jittered TTLs and request "
         "coalescing spread that load."),
        "A product page cached for 60 seconds is fine. The same cache "
        "holding a permission check for 60 seconds after access is revoked "
        "is a security incident with a timer.",
        "async function getProduct(cache, db, id) {\n"
        "  const key = `product:${id}`;\n"
        "  const hit = await cache.get(key);\n"
        "  if (hit) return JSON.parse(hit);\n"
        "  const product = await db.products.findById(id);\n"
        "  if (product) {\n"
        "    const ttl = 60 + Math.floor(Math.random() * 15);\n"
        "    await cache.set(key, JSON.stringify(product), ttl);\n"
        "  }\n"
        "  return product;\n"
        "}",
        "javascript",
        ("The miss path is the design: database first, then populate the "
         "cache, so the cache can be flushed without data loss.",
         "Randomised TTL jitter stops every key expiring in the same "
         "second and stampeding the database together."),
        ("Caching per-user data under a shared key, leaking one user's "
         "response to everyone else.",
         "No invalidation on write, so correctness depends on TTL luck."),
        ("Cache-aside with an explicit TTL",
         "Invalidate on every write path",
         "Jitter TTLs against stampedes",
         "Never share keys across users or tenants"),
        "Fast reads, bounded staleness, no mystery data. Cache on purpose.",
        "The two hard problems joke survives because invalidation is a "
        "distributed-systems problem disguised as a delete call.",
    ),
    _lesson(
        "queues", "Message Queues",
        ("message queue", "queue based processing", "background job",
         "job queue", "queue decoupling", "worker queue"),
        "Queues Turn Traffic Spikes into a Backlog Instead of an Outage",
        "One slow email provider should never take checkout down with it.",
        "Doing slow work inside the request couples your latency and "
        "availability to every downstream system. A spike, or one sick "
        "dependency, and threads pile up until the whole service stops "
        "answering.",
        ("A queue accepts the job, returns immediately, and workers "
         "process it at a rate the downstream can survive.",
         "Delivery is usually at-least-once, so handlers must be "
         "idempotent: processing the same job twice must be safe.",
         "A dead-letter queue parks poison jobs after bounded retries, "
         "instead of letting one bad payload block the line forever."),
        "Checkout enqueues 'send receipt' and responds in 80 milliseconds. "
        "The email provider stalls for ten minutes; receipts arrive late, "
        "orders never notice.",
        "async function checkout(queue, order) {\n"
        "  await saveOrder(order);\n"
        "  await queue.publish(\"receipts\", {\n"
        "    jobId: `receipt:${order.id}`,\n"
        "    orderId: order.id,\n"
        "  });\n"
        "  return { status: \"confirmed\", orderId: order.id };\n"
        "}\n\n"
        "async function handleReceipt(job, mailer, seen) {\n"
        "  if (seen.has(job.jobId)) return; // idempotent\n"
        "  await mailer.sendReceipt(job.orderId);\n"
        "  seen.add(job.jobId);\n"
        "}",
        "javascript",
        ("The request path only saves the order and publishes; the slow, "
         "flaky work moves off the user's clock.",
         "The deterministic jobId is the deduplication key that makes "
         "at-least-once delivery safe to retry."),
        ("Assuming exactly-once delivery and double-charging or "
         "double-emailing on redelivery.",
         "Unbounded retries with no dead-letter queue, so one poison job "
         "retries forever at full speed."),
        ("Enqueue slow work, answer fast",
         "Make every handler idempotent",
         "Bound retries, park poison jobs",
         "Alert on queue age, not just depth"),
        "Spikes become a queue that drains, not a site that falls over.",
        "Queue age — how long the oldest job has waited — predicts user "
        "pain earlier than queue depth does.",
    ),
    _lesson(
        "rate-limiting", "Rate Limiting",
        ("rate limiting", "rate limiter", "token bucket", "leaky bucket"),
        "Rate Limiting: The Token Bucket Behind Every Serious API",
        "Without a rate limit, one buggy client can spend your whole budget.",
        "A retry loop in one client, or one scraper, can generate more "
        "traffic than every real user combined. Rate limiting is how an "
        "API stays fair, affordable, and alive under abuse.",
        ("A token bucket refills at a fixed rate and each request spends "
         "one token; bursts are allowed up to the bucket size, sustained "
         "abuse is not.",
         "Limits belong per identity — API key, user, or IP — because a "
         "global limit lets one abuser starve everyone.",
         "Rejected requests get 429 with a Retry-After hint, so "
         "well-behaved clients back off instead of hammering harder."),
        "Bucket size 100, refill 10 per second — a dashboard burst loads "
        "instantly, but a scraper settles at 10 requests a second instead "
        "of ten thousand.",
        "function allow(bucket, nowMs) {\n"
        "  const refill = (nowMs - bucket.updatedAt) / 1000 * 10;\n"
        "  bucket.tokens = Math.min(100, bucket.tokens + refill);\n"
        "  bucket.updatedAt = nowMs;\n"
        "  if (bucket.tokens < 1) return false;\n"
        "  bucket.tokens -= 1;\n"
        "  return true;\n"
        "}",
        "javascript",
        ("Refill is computed from elapsed time, so no background timer "
         "has to top up every bucket.",
         "The cap is what separates a burst allowance from an unlimited "
         "credit line."),
        ("Counting in process memory when ten instances run, multiplying "
         "the real limit by ten.",
         "Limiting only by IP, which punishes whole offices and NATs "
         "while barely inconveniencing distributed abuse."),
        ("Token bucket: burst size plus refill rate",
         "Limit per identity, not globally",
         "Return 429 with Retry-After",
         "Share counters across instances"),
        "Fair for real clients, boring for abusers. Exactly the goal.",
        "Token bucket and leaky bucket differ in burst shape: token "
        "bucket permits bursts, leaky bucket smooths them away.",
    ),
    _lesson(
        "jwt-auth", "JWT Authentication",
        ("jwt", "json web token", "bearer token", "token structure",
         "authentication bearer"),
        "JWTs Are Signed, Not Encrypted — and That Changes Everything",
        "Anyone can read a JWT payload — attackers included. Signing is not encryption.",
        "Teams stuff secrets into JWTs believing the token is encrypted. "
        "It is base64. The real risks are accepting unsigned tokens, "
        "skipping expiry, and having no revocation story when a token "
        "leaks.",
        ("A JWT is header, payload, and signature; verification recomputes "
         "the signature with the server's key and checks claims like exp "
         "and aud.",
         "Stateless verification scales beautifully, but a stolen token "
         "stays valid until expiry unless you keep a denylist or keep "
         "lifetimes short.",
         "Short-lived access tokens plus rotating refresh tokens bound "
         "the damage window without a database hit per request."),
        "A 15-minute access token leaks from a log file: the exposure is "
        "15 minutes. A 30-day token in the same log is a month-long "
        "impersonation kit.",
        "function requireAuth(verify, secret) {\n"
        "  return (req, res, next) => {\n"
        "    const header = req.headers.authorization || \"\";\n"
        "    const token = header.replace(\"Bearer \", \"\");\n"
        "    try {\n"
        "      req.user = verify(token, secret, {\n"
        "        algorithms: [\"HS256\"], audience: \"api\",\n"
        "      });\n"
        "      next();\n"
        "    } catch {\n"
        "      res.status(401).json({ error: \"invalid token\" });\n"
        "    }\n"
        "  };\n"
        "}",
        "javascript",
        ("Pinning the algorithm list kills the classic confusion attack "
         "where a token asks to be verified with 'none' or a public key "
         "as an HMAC secret.",
         "Audience and expiry are verified, not just the signature — a "
         "validly signed token for another service is still the wrong "
         "token here."),
        ("Putting secrets or personal data in the payload, readable by "
         "anyone holding the token.",
         "Long-lived access tokens with no revocation plan."),
        ("Pin allowed algorithms when verifying",
         "Check exp, aud, and issuer claims",
         "Keep access tokens short-lived",
         "Never put secrets in the payload"),
        "Stateless auth that survives a leaked token. That is the design.",
        "Base64url encoding is not encryption; pasting any JWT into a "
        "decoder shows the full payload instantly.",
    ),
    _lesson(
        "idempotency", "Idempotency Keys",
        ("idempotency", "idempotent"),
        "Idempotency Keys: How Payments Survive Retries Without Double-Charging",
        "A retried payment request must never become two charges.",
        "Networks fail after the server commits but before the client "
        "hears back. The client retries, correctly — and without "
        "idempotency the customer pays twice for one order.",
        ("The client sends a unique idempotency key per logical operation; "
         "the server stores the key with the result.",
         "A retry with the same key returns the stored result instead of "
         "executing again, making at-least-once delivery safe.",
         "Keys need an expiry window and must be scoped per account, so "
         "one tenant cannot replay another's operation."),
        "Charge succeeds, response is lost, client retries with the same "
        "key, server returns the original receipt. One charge, zero "
        "support tickets.",
        "async function charge(store, payments, key, amount) {\n"
        "  const existing = await store.get(key);\n"
        "  if (existing) return existing;\n"
        "  const receipt = await payments.charge(amount);\n"
        "  await store.set(key, receipt, { ttlHours: 24 });\n"
        "  return receipt;\n"
        "}",
        "javascript",
        ("The lookup happens before execution; that ordering is what "
         "turns a retry into a replay instead of a repeat.",
         "In production the store write and the charge need a uniqueness "
         "constraint, so two simultaneous retries cannot both slip past "
         "the check."),
        ("Generating a fresh key on every retry, which defeats the "
         "entire mechanism.",
         "Reusing one key for different amounts, returning a receipt "
         "that does not match the request."),
        ("One key per logical operation",
         "Store key and result together",
         "Enforce uniqueness in the database",
         "Expire keys after a bounded window"),
        "Retries become harmless. Payments, webhooks, and jobs all get "
        "safer at once.",
        "HTTP PUT and DELETE are idempotent by specification; POST is "
        "not, which is exactly why payment APIs invented idempotency keys.",
    ),
    _lesson(
        "retries-backoff", "Retries With Backoff",
        ("retry backoff", "exponential backoff", "retry jitter",
         "backoff jitter"),
        "Retries Without Jitter Create the Outage They Were Meant to Survive",
        "A thousand clients retrying in lockstep is a self-inflicted DDoS.",
        "A dependency blips, every client retries after exactly one "
        "second, and the recovering service is flattened by a synchronised "
        "wave — repeatedly, because the retry schedule itself is "
        "synchronised.",
        ("Exponential backoff doubles the wait each attempt, giving the "
         "dependency room to recover instead of a constant hammering.",
         "Random jitter spreads retries across time, breaking the "
         "lockstep that turns a blip into a thundering herd.",
         "Only retry idempotent operations, cap total attempts, and "
         "respect Retry-After when the server sends it."),
        "Backoff of 100ms, 200ms, 400ms with full jitter: a thousand "
        "clients spread across the window instead of landing as one "
        "spike every second.",
        "async function fetchWithRetry(url, attempts = 4) {\n"
        "  for (let i = 0; i < attempts; i++) {\n"
        "    try {\n"
        "      const res = await fetch(url);\n"
        "      if (res.status < 500) return res;\n"
        "    } catch { /* network error: retry below */ }\n"
        "    const cap = 100 * 2 ** i;\n"
        "    const wait = Math.random() * cap; // full jitter\n"
        "    await new Promise(r => setTimeout(r, wait));\n"
        "  }\n"
        "  throw new Error(\"giving up after retries\");\n"
        "}",
        "javascript",
        ("Only server errors and network failures retry; a 400 will fail "
         "identically forever and should surface immediately.",
         "Full jitter picks a random wait under the cap, which is what "
         "desynchronises the herd."),
        ("Retrying non-idempotent POSTs and duplicating side effects.",
         "No attempt cap, so a dead dependency holds threads and "
         "connections hostage indefinitely."),
        ("Back off exponentially, add jitter",
         "Retry only idempotent operations",
         "Cap attempts and total time",
         "Honour Retry-After headers"),
        "Recovery gets room to happen. Your clients stop being the outage.",
        "AWS architecture guidance popularised full jitter after "
        "measuring how much it cuts retry collisions under load.",
    ),
    _lesson(
        "n-plus-one", "N+1 Queries",
        ("n plus one", "n+1", "n plus 1"),
        "The N+1 Query: 1 Page Load, 101 Database Trips",
        "One query for the list, then one per row — 101 trips for one page.",
        "An ORM makes per-row lookups look like property access. The page "
        "works in development with ten rows and melts in production with "
        "ten thousand, one tiny query at a time.",
        ("N+1 means one query for the parent list plus one query per item "
         "for its related data, so cost grows with page size.",
         "Batching collects all the ids first and fetches related rows in "
         "a single IN query, then maps them back in memory.",
         "A JOIN or eager-load include does the same work inside the "
         "database; the right choice depends on row counts and shape."),
        "100 posts, each lazily loading its author: 101 queries and "
        "100 round trips. Batched: 2 queries, same page, a fraction of "
        "the latency.",
        "async function postsWithAuthors(db, limit = 100) {\n"
        "  const posts = await db.query(\n"
        "    \"SELECT id, author_id, title FROM posts LIMIT $1\", [limit]);\n"
        "  const ids = [...new Set(posts.map(p => p.author_id))];\n"
        "  const authors = await db.query(\n"
        "    \"SELECT id, name FROM users WHERE id = ANY($1)\", [ids]);\n"
        "  const byId = new Map(authors.map(a => [a.id, a]));\n"
        "  return posts.map(p => ({ ...p, author: byId.get(p.author_id) }));\n"
        "}",
        "javascript",
        ("Two queries total, regardless of page size — that flat line is "
         "the whole fix.",
         "Deduplicating ids before the batch keeps the IN list small "
         "when many posts share an author."),
        ("Fixing it with a cache instead of batching, hiding the query "
         "storm until cache misses align.",
         "Eager-loading entire object graphs, trading N+1 for one "
         "gigantic join that duplicates rows."),
        ("Count queries per request in logs",
         "Batch related lookups by id",
         "Eager-load only what the page renders",
         "Add a query-count test for list pages"),
        "Page cost stops scaling with page size. Databases notice that.",
        "DataLoader, from the GraphQL ecosystem, exists specifically to "
        "batch and cache these per-request lookups.",
    ),
    _lesson(
        "connection-pooling", "Connection Pooling",
        ("connection pooling", "connection pool"),
        "Connection Pools: Why 500 App Servers Can Kill One Database",
        "Every database connection costs memory — pools decide who waits.",
        "Opening a connection per request is slow, and unlimited "
        "connections exhaust database memory and file descriptors. The "
        "failure looks like random timeouts precisely when traffic peaks.",
        ("A pool keeps a bounded set of warm connections and lends them "
         "out; requests queue briefly instead of overwhelming the "
         "database.",
         "Pool size is a concurrency budget: too small starves the app, "
         "too large just moves the queue into the database where it is "
         "more expensive.",
         "Total connections equal pool size times instance count, so "
         "autoscaling the app silently multiplies database load."),
        "Ten instances with a pool of 20 is 200 connections. Scale to a "
        "hundred instances during a spike and the database sees 2,000 — "
        "unless a proxy or a smaller pool says no.",
        "const pool = createPool({\n"
        "  connectionString: process.env.DATABASE_URL,\n"
        "  max: 10,               // per instance, not per request\n"
        "  idleTimeoutMillis: 30000,\n"
        "  connectionTimeoutMillis: 2000, // fail fast, do not hang\n"
        "});\n\n"
        "async function getUser(id) {\n"
        "  const { rows } = await pool.query(\n"
        "    \"SELECT id, name FROM users WHERE id = $1\", [id]);\n"
        "  return rows[0] ?? null;\n"
        "}",
        "javascript",
        ("The timeout matters as much as the size: waiting forever for a "
         "connection turns a slow database into a hung application.",
         "Queries go through the pool, never a fresh connection per "
         "request."),
        ("Sizing the pool per instance without multiplying by instance "
         "count.",
         "Holding a connection across slow external calls, starving "
         "every other request."),
        ("Bound the pool, fail fast on checkout",
         "Multiply pool size by instance count",
         "Never hold connections across network calls",
         "Use a proxy when instances explode"),
        "Bounded concurrency, predictable database load, no mystery "
        "timeouts at peak.",
        "Postgres forks a backend process per connection, which is why "
        "connection counts there are a hard resource, not a suggestion.",
    ),
)

CANONICAL_LESSONS += (
    _lesson(
        "closures", "Closures",
        ("closure", "closures", "lexical scope"),
        "Closures Remember Variables, Not Values — and Bugs Prove It",
        "A closure captures the variable itself, so later changes leak inside.",
        "Code that builds callbacks in a loop famously prints the same "
        "final value every time. The cause is not a framework quirk; it "
        "is closures capturing bindings, combined with one shared loop "
        "variable.",
        ("A closure bundles a function with references to variables from "
         "its creation scope, keeping them alive after that scope returns.",
         "Capture is by reference: mutating the variable later is visible "
         "inside every closure that captured it.",
         "Block-scoped let creates a fresh binding per loop iteration, "
         "which is why modern loops usually behave as expected."),
        "Three counters from one factory each remember their own count. "
        "That privacy is closures doing real work, not a party trick.",
        "function makeCounter() {\n"
        "  let count = 0;\n"
        "  return {\n"
        "    increment() { count += 1; return count; },\n"
        "    value() { return count; },\n"
        "  };\n"
        "}\n"
        "const a = makeCounter();\n"
        "a.increment(); a.increment();\n"
        "console.log(a.value()); // 2, and count stays private",
        "javascript",
        ("count lives in the factory's scope; only the returned methods "
         "can touch it, which is genuine private state.",
         "Each factory call creates a fresh binding, so counters never "
         "share state by accident."),
        ("Expecting captured values to be copied at creation time.",
         "Capturing large objects in long-lived callbacks, keeping them "
         "in memory far longer than intended."),
        ("Remember: bindings, not values",
         "Use let in loops that create callbacks",
         "Use closures for private state deliberately",
         "Watch what long-lived closures retain"),
        "Predictable callbacks and real privacy, from one mechanism.",
        "Closures are why JavaScript frameworks can offer hooks: state "
        "lives in captured variables between renders.",
    ),
    _lesson(
        "event-loop", "The Event Loop",
        ("event loop", "microtask", "macrotask"),
        "Why Promises Beat setTimeout(0): The Event Loop in One Picture",
        "setTimeout with zero delay still runs after every pending promise.",
        "Ordering bugs appear when developers assume timers and promises "
        "share one queue. They do not, and the difference decides whether "
        "state updates land before or after rendering, logging, or "
        "cleanup.",
        ("Synchronous code runs to completion first; nothing interrupts "
         "the current call stack.",
         "When the stack empties, the engine drains the entire microtask "
         "queue — promise reactions and queueMicrotask — before the next "
         "task.",
         "Timers and I/O callbacks are tasks, so each runs only after "
         "microtasks queued by the previous task have finished."),
        "Start, end, promise, timer: that output order is the whole model "
        "in four words, and it predicts far messier real code.",
        "console.log(\"start\");\n"
        "setTimeout(() => console.log(\"timer\"), 0);\n"
        "Promise.resolve().then(() => console.log(\"promise\"));\n"
        "console.log(\"end\");\n"
        "// start, end, promise, timer",
        "javascript",
        ("The timer is scheduled first and still runs last, because tasks "
         "wait behind the microtask queue.",
         "A promise chain that keeps queueing microtasks can starve "
         "timers and rendering — microtasks always go first."),
        ("Expecting setTimeout 0 to mean 'immediately'.",
         "Blocking the stack with heavy synchronous work and blaming "
         "the network for frozen UI."),
        ("Sync code first, always",
         "Microtasks drain before the next task",
         "Timers are tasks, not interrupts",
         "Chunk heavy work off the stack"),
        "Async ordering becomes predictable instead of superstitious.",
        "Node adds phases around the same core idea, which is why "
        "process.nextTick and setImmediate have their own ordering rules.",
    ),
    _lesson(
        "react-memoization", "React Memoization",
        ("react compiler", "usememo", "use memo", "react memo",
         "memoization", "usecallback", "component rendering"),
        "React Re-renders Are Cheap. Unnecessary Work Inside Them Is Not",
        "Memoizing everything can make React slower, not faster.",
        "A parent re-render re-renders children by default. The expensive "
        "part is rarely the render itself; it is heavy computation, "
        "unstable props defeating memo, and effects refiring because a "
        "dependency changed identity.",
        ("useMemo caches a computed value between renders and recomputes "
         "only when its dependencies change by Object.is comparison.",
         "React.memo skips re-rendering a component when props are "
         "shallowly equal, which only helps if props keep stable "
         "identities.",
         "The React Compiler automates much of this memoization, but the "
         "mental model — stable identities, pure renders — still decides "
         "whether it can help."),
        "Filtering 10,000 rows on every keystroke is a useMemo case. "
        "Wrapping a two-item array literal is overhead wearing a "
        "performance costume.",
        "function Results({ items, query }) {\n"
        "  const visible = React.useMemo(\n"
        "    () => items.filter(i => i.name.includes(query)),\n"
        "    [items, query]);\n"
        "  return React.createElement(\"ul\", null,\n"
        "    visible.map(i => React.createElement(\"li\",\n"
        "      { key: i.id }, i.name)));\n"
        "}",
        "javascript",
        ("The dependency array is the contract: items and query are the "
         "only inputs, so the filter reruns exactly when they change.",
         "Keys use stable ids, so React reconciles rows instead of "
         "recreating them."),
        ("Inline object or array props defeating React.memo on every "
         "render.",
         "Memoizing trivial computations and paying comparison costs "
         "for nothing."),
        ("Profile before memoizing anything",
         "Keep prop identities stable",
         "Memoize expensive derivations only",
         "Keys from ids, never indexes"),
        "Renders stay boring and fast, with memoization where it pays.",
        "Server Components move rendering to the server, so client "
        "memoization matters only for the interactive islands that remain.",
    ),
    _lesson(
        "react-effects", "useEffect Rules",
        ("useeffect", "use effect", "effect dependency"),
        "useEffect Is for Synchronising With External Systems — Nothing Else",
        "Most useEffect bugs are data transformations hiding in an effect.",
        "Effects that derive state from props cause extra renders, stale "
        "values, and loops. The dependency array then becomes a bug "
        "generator instead of a contract.",
        ("An effect synchronises React state with something outside "
         "React: a subscription, a timer, a network connection.",
         "Values computable from props or state belong in render, "
         "optionally memoized — not in an effect that sets more state.",
         "Every reactive value the effect reads belongs in the "
         "dependency array, and cleanup must undo whatever setup did."),
        "Filtering a list in an effect: render, effect, setState, "
        "re-render. Computing it during render: one pass, always current.",
        "function ChatRoom({ roomId }) {\n"
        "  React.useEffect(() => {\n"
        "    const conn = connect(roomId);\n"
        "    conn.subscribe();\n"
        "    return () => conn.disconnect();\n"
        "  }, [roomId]);\n"
        "  return React.createElement(\"div\", null, roomId);\n"
        "}",
        "javascript",
        ("Setup and cleanup are mirror images, so changing roomId tears "
         "down the old connection before opening the new one.",
         "roomId is the only reactive input, and it is declared — no "
         "stale closure over an old room."),
        ("Deriving state in effects, guaranteeing an extra render and a "
         "flash of stale UI.",
         "Omitting dependencies to stop refiring, trading a visible bug "
         "for an invisible stale one."),
        ("Effects synchronise external systems",
         "Derive values during render",
         "Declare every reactive dependency",
         "Cleanup mirrors setup exactly"),
        "Fewer effects, each with a clear external job. Bugs drop fast.",
        "Strict Mode double-invokes effects in development precisely to "
        "expose missing cleanup before production does.",
    ),
    _lesson(
        "typescript-narrowing", "TypeScript Narrowing",
        ("typescript narrowing", "union type narrowing", "discriminated union",
         "type guard",
         "unknown versus any", "strict null"),
        "Discriminated Unions Make Illegal States Unrepresentable",
        "A status string plus optional fields allows states that cannot exist.",
        "Loading flags, optional data, and optional errors combine into "
        "dozens of states, most of them nonsense. Every consumer then "
        "defends against combinations the type system should have banned.",
        ("A discriminated union gives each state its own shape, tagged by "
         "a literal field TypeScript can narrow on.",
         "Narrowing refines the type inside each branch, so data exists "
         "exactly where the status guarantees it.",
         "An exhaustive switch with a never check turns adding a new "
         "state into compile errors everywhere it must be handled."),
        "Idle, loading, success with data, error with message: four "
        "states, zero impossible combinations, no defensive optional "
        "chaining scattered through the UI.",
        "type FetchState =\n"
        "  | { status: \"loading\" }\n"
        "  | { status: \"success\"; data: string[] }\n"
        "  | { status: \"error\"; message: string };\n\n"
        "function label(state: FetchState): string {\n"
        "  switch (state.status) {\n"
        "    case \"loading\": return \"Loading\";\n"
        "    case \"success\": return state.data.join(\", \");\n"
        "    case \"error\": return state.message;\n"
        "  }\n"
        "}",
        "typescript",
        ("Inside the success branch, data is known to exist — narrowing "
         "did that, not a runtime check.",
         "Adding a fourth status makes this function fail to compile "
         "until it is handled, which is the point."),
        ("Reaching for any to silence the compiler, deleting the safety "
         "the union provided.",
         "Boolean flag soup: isLoading, isError, and data all set at "
         "once, with no rule for who wins."),
        ("Model states as a discriminated union",
         "Narrow on the literal tag",
         "Add a never exhaustiveness check",
         "Ban any at the boundaries"),
        "Impossible states stop compiling. Reviews get shorter.",
        "TypeScript is structural: compatibility depends on shape, not "
        "on declared class names.",
    ),
    _lesson(
        "sql-injection", "SQL Injection Prevention",
        ("sql injection", "parameterized quer", "parameterised quer"),
        "SQL Injection Still Works — Parameterized Queries Still Stop It",
        "One concatenated string can hand an attacker your whole database.",
        "Building queries by string interpolation lets user input change "
        "the query's structure. The classic payload closes the string, "
        "adds a condition that is always true, and reads rows it should "
        "never see.",
        ("Parameterized queries send SQL structure and values separately, "
         "so input can never become syntax.",
         "Placeholders cover values, not identifiers: table and column "
         "names need an allowlist, never raw input.",
         "Least-privilege database users bound the blast radius when "
         "some other layer fails."),
        "A login lookup with a parameter treats the attack string as a "
        "weird username that matches nobody. Concatenated, it matches "
        "the first user in the table.",
        "async function findUser(db, email) {\n"
        "  const { rows } = await db.query(\n"
        "    \"SELECT id, email FROM users WHERE email = $1\",\n"
        "    [email]);\n"
        "  return rows[0] ?? null;\n"
        "}",
        "javascript",
        ("The placeholder is the entire defence: the driver binds email "
         "as data, never as SQL text.",
         "No escaping function to forget, no quoting rule to get subtly "
         "wrong."),
        ("Escaping quotes by hand and missing one encoding edge case.",
         "Parameterizing values but interpolating the sort column from "
         "the request."),
        ("Parameterize every value, always",
         "Allowlist identifiers like sort columns",
         "Least-privilege database credentials",
         "Test with a classic injection payload"),
        "Injection becomes a non-event instead of a breach headline.",
        "Prepared statements also let the database reuse query plans, "
        "so the safe way is often the faster way.",
    ),
    _lesson(
        "xss", "Cross-Site Scripting Defence",
        ("cross site scripting", "cross-site scripting", "xss",
         "output encoding", "content security policy"),
        "XSS: When User Input Becomes Someone Else's JavaScript",
        "Stored XSS runs attacker code in every visitor's browser, with their session.",
        "Rendering user content as HTML lets an attacker store a script "
        "that executes for everyone who views the page — stealing "
        "sessions, defacing content, or acting as the victim.",
        ("The core defence is context-aware output encoding: text "
         "inserted as text, never parsed as markup.",
         "Frameworks escape by default; danger lives in escape hatches "
         "like innerHTML and dangerouslySetInnerHTML.",
         "A Content Security Policy is defence in depth, blocking inline "
         "scripts even if an injection slips through."),
        "A comment containing a script tag renders as visible text when "
        "encoded. Inserted as HTML, it runs for the next thousand "
        "readers.",
        "function renderComment(el, comment) {\n"
        "  const p = document.createElement(\"p\");\n"
        "  p.textContent = comment.body; // encoded as text\n"
        "  el.appendChild(p);\n"
        "}",
        "javascript",
        ("textContent never parses markup, so the payload is displayed, "
         "not executed.",
         "No sanitizer configuration to drift out of date on this path."),
        ("Sanitizing on input and then rendering in a different context "
         "where the encoding is wrong.",
         "Trusting a markdown renderer without checking its raw-HTML "
         "setting."),
        ("Encode on output, per context",
         "Avoid innerHTML with user content",
         "Ship a Content Security Policy",
         "Treat rich text as a security feature"),
        "User content stays content. Browsers stop executing strangers.",
        "HttpOnly cookies limit session theft via XSS, but the script "
        "can still act as the user while the page is open.",
    ),
    _lesson(
        "cors", "CORS",
        ("cors", "cross origin", "preflight"),
        "CORS Is a Browser Rule, Not API Security — and That Matters",
        "CORS never stopped a server-side attacker. It was never meant to.",
        "Teams add permissive CORS to make errors disappear, then believe "
        "the API is protected. Meanwhile any script outside a browser "
        "calls the API freely, because CORS only governs browsers "
        "reading responses.",
        ("Browsers block a page from reading cross-origin responses "
         "unless the server opts in with Access-Control-Allow-Origin.",
         "Non-simple requests trigger a preflight OPTIONS call asking "
         "permission for the method and headers before the real request.",
         "Credentialed requests require an explicit origin, never a "
         "wildcard, plus Access-Control-Allow-Credentials."),
        "A dashboard on app.example.com reading api.example.com needs "
        "CORS. A curl command with a stolen token does not care — "
        "authentication is the actual gate.",
        "function cors(allowedOrigins) {\n"
        "  return (req, res, next) => {\n"
        "    const origin = req.headers.origin;\n"
        "    if (allowedOrigins.includes(origin)) {\n"
        "      res.setHeader(\"Access-Control-Allow-Origin\", origin);\n"
        "      res.setHeader(\"Vary\", \"Origin\");\n"
        "    }\n"
        "    if (req.method === \"OPTIONS\") return res.status(204).end();\n"
        "    next();\n"
        "  };\n"
        "}",
        "javascript",
        ("The origin is echoed only when allowlisted, and Vary: Origin "
         "stops caches serving one origin's permission to another.",
         "Preflight is answered before authentication, because browsers "
         "send it without credentials."),
        ("Wildcard origin with credentials, which browsers reject and "
         "auditors flag.",
         "Treating CORS as authorization and skipping real auth checks."),
        ("Allowlist exact origins",
         "Vary: Origin on every response",
         "Answer preflight before auth",
         "Authenticate regardless of CORS"),
        "Browsers get their rule, attackers get real authentication. "
        "Both jobs done properly.",
        "CORS failures hide the response from JavaScript, but the "
        "request may still have reached the server and taken effect.",
    ),
    _lesson(
        "websockets", "WebSockets",
        ("websocket", "server sent events", "long polling", "realtime channel"),
        "WebSockets vs Server-Sent Events: Pick the Simpler Pipe That Fits",
        "Polling every second wastes requests and still feels broken.",
        "Naive polling burns bandwidth on empty responses. "
        "Jumping straight to WebSockets adds connection state, scaling "
        "pain, and auth complexity that one-way streams never needed.",
        ("Server-Sent Events stream server-to-client over plain HTTP, "
         "with automatic reconnection built into the browser.",
         "WebSockets give a full-duplex channel for genuinely two-way "
         "traffic like chat, games, and collaborative editing.",
         "Either way, connections are state: load balancers, heartbeats, "
         "and reconnect storms must be designed, not discovered."),
        "Live scores and notifications: SSE, done by lunch. Multiplayer "
        "cursors: WebSockets earn their complexity.",
        "function streamScores(req, res) {\n"
        "  res.writeHead(200, {\n"
        "    \"Content-Type\": \"text/event-stream\",\n"
        "    \"Cache-Control\": \"no-cache\",\n"
        "  });\n"
        "  const timer = setInterval(() => {\n"
        "    res.write(`data: ${JSON.stringify(currentScore())}\\n\\n`);\n"
        "  }, 1000);\n"
        "  req.on(\"close\", () => clearInterval(timer));\n"
        "}",
        "javascript",
        ("The content type is the whole protocol handshake; the browser's "
         "EventSource handles parsing and reconnection.",
         "Cleanup on close prevents timers leaking for every "
         "disconnected viewer."),
        ("No heartbeat, so proxies silently kill idle connections and "
         "clients never notice.",
         "Broadcasting to every socket from one instance and forgetting "
         "the other nine instances exist."),
        ("One-way updates: start with SSE",
         "Two-way traffic: WebSockets",
         "Heartbeat and reconnect by design",
         "Plan fan-out across instances"),
        "Realtime that matches the actual traffic shape. Simpler wins.",
        "HTTP/2 multiplexing makes SSE cheap enough that many former "
        "WebSocket use cases moved back to plain HTTP streams.",
    ),
    _lesson(
        "transactions", "Database Transactions",
        ("transaction isolation", "acid properties", "database transaction",
         "deadlock detection", "mvcc"),
        "Transactions: The All-or-Nothing Guarantee Money Depends On",
        "A transfer that debits without crediting is not a bug report. It is a loss.",
        "Multi-step writes fail halfway: process crashes, constraint "
        "violations, deadlocks. Without a transaction, the database "
        "keeps the half that succeeded and the books stop balancing.",
        ("A transaction groups statements so they commit together or "
         "roll back together — atomicity is the headline guarantee.",
         "Isolation levels decide what concurrent transactions can see; "
         "read committed is the common default, serializable is the "
         "strictest and slowest.",
         "Deadlocks are normal under contention: the database aborts one "
         "transaction, and the application must retry it whole."),
        "Debit account A, credit account B, insert the ledger row: three "
        "writes, one commit, or none of them happened.",
        "BEGIN;\n"
        "UPDATE accounts SET balance = balance - 100 WHERE id = 1;\n"
        "UPDATE accounts SET balance = balance + 100 WHERE id = 2;\n"
        "INSERT INTO ledger (from_id, to_id, amount)\n"
        "VALUES (1, 2, 100);\n"
        "COMMIT;",
        "sql",
        ("If any statement fails, the whole unit rolls back — there is "
         "no state where money left one account and arrived nowhere.",
         "Updating rows in a consistent order across code paths is the "
         "classic deadlock-avoidance habit."),
        ("Holding a transaction open across user think-time or external "
         "API calls, blocking everyone else.",
         "Catching a deadlock error and continuing inside the aborted "
         "transaction instead of retrying from the start."),
        ("Group multi-write invariants in one transaction",
         "Keep transactions short",
         "Retry whole transactions on deadlock",
         "Lock rows in a consistent order"),
        "Half-finished writes stop existing. Data you can reconcile.",
        "MVCC lets readers see a consistent snapshot without blocking "
        "writers, which is why modern databases feel so concurrent.",
    ),
    _lesson(
        "circuit-breaker", "Circuit Breakers",
        ("circuit breaker", "timeout budget", "graceful shutdown"),
        "Circuit Breakers Stop One Sick Dependency From Eating Your Threads",
        "Waiting on a dead dependency is how healthy services fall over.",
        "When a downstream hangs, callers pile up threads and connections "
        "waiting for timeouts. The sick service recovers; the callers "
        "are now the outage.",
        ("A circuit breaker counts failures and, past a threshold, fails "
         "fast without calling the dependency at all.",
         "After a cooldown, a trial request probes recovery; success "
         "closes the circuit, failure reopens it.",
         "Timeouts bound every call, because a breaker cannot help if a "
         "single request waits forever."),
        "Recommendations service dies: the breaker opens, pages render "
        "without recommendations in milliseconds, checkout never notices.",
        "async function callWithBreaker(breaker, fn) {\n"
        "  if (breaker.openUntil > Date.now()) {\n"
        "    throw new Error(\"circuit open\");\n"
        "  }\n"
        "  try {\n"
        "    const result = await fn();\n"
        "    breaker.failures = 0;\n"
        "    return result;\n"
        "  } catch (err) {\n"
        "    breaker.failures += 1;\n"
        "    if (breaker.failures >= 5) {\n"
        "      breaker.openUntil = Date.now() + 30000;\n"
        "    }\n"
        "    throw err;\n"
        "  }\n"
        "}",
        "javascript",
        ("Failing fast is the feature: callers get an instant error they "
         "can degrade around, instead of a 30-second hang.",
         "The cooldown gives the dependency quiet time to actually "
         "recover."),
        ("Breakers with no fallback, turning degraded service into hard "
         "errors everywhere.",
         "Thresholds tuned so tight that normal blips open the circuit "
         "daily."),
        ("Timeout every downstream call",
         "Open after repeated failures",
         "Probe recovery with trial requests",
         "Design the fallback experience"),
        "One failure stays one failure. Cascades need your permission.",
        "The pattern is named after electrical breakers for a reason: "
        "sacrifice the circuit to save the building.",
    ),
    _lesson(
        "http-caching", "HTTP Caching",
        ("http caching", "cache-control", "cdn caching", "etag"),
        "Cache-Control Headers Decide Whether Your CDN Helps or Hurts",
        "A wrong Cache-Control header can serve one user's page to everyone.",
        "HTTP caching is free performance until a private response is "
        "marked public, or an asset is cached forever with no way to "
        "ship a fix. Headers are the whole control panel.",
        ("max-age sets freshness lifetime; immutable plus fingerprinted "
         "filenames lets browsers cache assets for a year safely.",
         "private keeps shared caches out, no-store keeps everything "
         "out — the difference matters for personalised responses.",
         "ETags let clients revalidate cheaply: unchanged content "
         "returns 304 with no body."),
        "app.a1b2c3.js cached for a year is safe because the name "
        "changes with content. index.html cached for a year is a "
        "deployment you cannot undo.",
        "function assetHeaders(res, fileName) {\n"
        "  if (/\\.[a-f0-9]{8}\\./.test(fileName)) {\n"
        "    res.setHeader(\"Cache-Control\",\n"
        "      \"public, max-age=31536000, immutable\");\n"
        "  } else {\n"
        "    res.setHeader(\"Cache-Control\", \"no-cache\");\n"
        "  }\n"
        "}",
        "javascript",
        ("Fingerprint in the filename earns the year-long cache; the "
         "HTML that references it revalidates every load.",
         "no-cache means revalidate, not never store — ETags make that "
         "check nearly free."),
        ("Marking personalised responses public and letting a CDN share "
         "them.",
         "Long max-age on unfingerprinted files, trapping users on "
         "stale code."),
        ("Fingerprint assets, cache them forever",
         "Revalidate HTML on every load",
         "Private or no-store for personal data",
         "ETags for cheap revalidation"),
        "CDN speed with an undo button. Headers doing their job.",
        "stale-while-revalidate serves the cached copy instantly while "
        "refreshing it in the background — speed and freshness at once.",
    ),
    _lesson(
        "big-o", "Big O Analysis",
        ("big o", "data structures interview", "time complexity"),
        "Big O Is a Growth Rate, Not a Stopwatch — Interviews Test the Difference",
        "The fastest code at 100 items can be the slowest at 100,000.",
        "Nested loops pass every small test and time out in production. "
        "Big O predicts that cliff from the shape of the algorithm, "
        "before real data arrives to prove it.",
        ("Big O describes how work grows as input grows, ignoring "
         "constants: doubling input doubles linear work and quadruples "
         "quadratic work.",
         "A hash map lookup is average O(1), which turns search-inside-"
         "a-loop from O(n squared) into O(n).",
         "Space counts too: trading memory for speed is a deliberate "
         "bargain, stated out loud in good answers."),
        "Finding duplicates by comparing every pair: a million items is "
        "roughly five hundred billion comparisons. A Set does it in one "
        "pass.",
        "function hasDuplicate(items) {\n"
        "  const seen = new Set();\n"
        "  for (const item of items) {\n"
        "    if (seen.has(item)) return true;\n"
        "    seen.add(item);\n"
        "  }\n"
        "  return false;\n"
        "} // O(n) time, O(n) space",
        "javascript",
        ("One pass, constant-time lookups: total work grows linearly "
         "with input size.",
         "The Set is the space-for-speed trade, named explicitly."),
        ("Optimising constants while the algorithm is quadratic.",
         "Quoting average case for hash maps without mentioning "
         "worst-case collisions."),
        ("State time and space together",
         "Replace inner searches with hash lookups",
         "Check growth at 10x input, not 10 items",
         "Name the trade-off out loud"),
        "Algorithms that survive real data, and answers that sound senior.",
        "Big O hides constants, so for tiny inputs the simpler quadratic "
        "code can genuinely win — context is part of the answer.",
    ),
    _lesson(
        "performance-test-types", "Performance Test Types",
        ("performance test types", "load test", "stress test",
         "soak test", "load vs stress", "stress vs soak"),
        "Load, Stress, or Soak? Choose the Test That Finds the Failure",
        "Load, stress, or soak? The wrong test hides the failure.",
        "A checkout survives a ten-minute demo, then dies on sale day. "
        "Or it passes sale day and leaks memory until it crashes at "
        "3 a.m. Those are different failures, and each performance "
        "test exists to expose exactly one of them.",
        ("Choose load when proving the expected peak stays inside "
         "your latency budget.",
         "Choose stress when finding the breaking point beyond "
         "capacity matters most.",
         "Choose soak when sustained hours must expose leaks, "
         "exhaustion, and drift."),
        "Sale-day checkout: load-test the expected peak first, stress "
        "past it to learn how failure looks, then soak overnight to "
        "catch the leak no short test can see.",
        "const profiles = {\n"
        "  load:   { users: 500,  duration: \"10m\" }, // expected peak\n"
        "  stress: { users: 2000, duration: \"10m\" }, // beyond capacity\n"
        "  soak:   { users: 300,  duration: \"4h\"  }, // sustained hours\n"
        "};\n"
        "function chooseTest(risk) {\n"
        "  if (risk === \"peak\") return profiles.load;\n"
        "  if (risk === \"breaking-point\") return profiles.stress;\n"
        "  return profiles.soak; // time-based leaks and drift\n"
        "}",
        "javascript",
        ("Profiles differ by risk: peak, breaking point, sustained "
         "hours.",
         "The chooser keys on the risk you fear, not on habit — that "
         "decision is the whole lesson."),
        ("Empty databases hide slow queries that production-scale "
         "data exposes.",
         "One short load test leaves leaks and breaking points "
         "hidden."),
        ("Load: prove the expected peak",
         "Stress: push beyond capacity",
         "Soak: sustained hours expose leaks",
         "Choose by the failure you fear"),
        "Pick by the failure feared: peak, breaking point, or "
        "sustained hours.",
        "Soak tests reveal memory leaks and resource exhaustion that "
        "short load tests never expose.",
    ),
    _lesson(
        "testing-mocks", "Testing Strategy",
        ("mocking strategy", "flaky test", "unit test isolation",
         "integration test", "test pyramid", "snapshot testing"),
        "Mock Everything and Your Tests Pass While Production Burns",
        "A suite full of mocks tests your assumptions, not your system.",
        "Over-mocked tests stay green through breaking changes because "
        "the mocks encode what developers believed, not what the real "
        "dependency does. Flaky tests then train everyone to ignore red.",
        ("Unit tests isolate logic; integration tests verify real "
         "boundaries like the database and HTTP layer.",
         "Mock at the edges you do not own — payment gateways, clocks, "
         "randomness — and use real implementations inside your system.",
         "Flakiness usually means shared state, real time, or ordering "
         "assumptions; fixing the cause beats retrying the test."),
        "Mocking your own repository proves the service calls the mock. "
        "An integration test against a real database proves the query "
        "works.",
        "test(\"checkout stores the order\", async () => {\n"
        "  const db = await testDatabase();\n"
        "  const result = await checkout(db, fakePayments, cart);\n"
        "  const stored = await db.orders.findById(result.orderId);\n"
        "  expect(stored.total).toBe(cart.total);\n"
        "});",
        "javascript",
        ("Only the payment gateway is faked — the external edge — while "
         "the database path runs for real.",
         "The assertion checks stored state, not mock call counts, so "
         "refactors do not break the test."),
        ("Asserting mock interactions instead of observable behaviour.",
         "Retrying flaky tests in CI instead of removing the shared "
         "state causing them."),
        ("Mock edges, not your own code",
         "Integration-test real boundaries",
         "Assert behaviour, not call counts",
         "Fix flakiness at the cause"),
        "Green means working, not merely consistent with your guesses.",
        "The test pyramid is a cost argument: fast unit tests in bulk, "
        "slow end-to-end tests for the journeys that matter.",
    ),
    _lesson(
        "load-balancing", "Load Balancing and Scaling",
        ("load balancing", "load balancer", "database scaling", "sharding",
         "horizontal scaling", "stateless service"),
        "Stateless Services Scale Horizontally. Sessions in Memory Do Not",
        "The second server is where in-memory sessions go to die.",
        "One server holds sessions in memory and everything works. Add a "
        "second instance behind a load balancer and users randomly lose "
        "their login depending on which machine answers.",
        ("Stateless services keep session data in shared stores or "
         "signed tokens, so any instance can serve any request.",
         "Load balancers spread traffic and health-check instances, "
         "removing sick ones from rotation automatically.",
         "Databases scale differently: read replicas for read load, "
         "sharding by key when writes outgrow one machine."),
        "Ten stateless instances behind a balancer absorb a spike by "
        "adding an eleventh. Stateful ones need sticky sessions and "
        "prayers during deploys.",
        "function pickInstance(instances, requestId) {\n"
        "  const healthy = instances.filter(i => i.healthy);\n"
        "  let hash = 0;\n"
        "  for (const ch of requestId) {\n"
        "    hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;\n"
        "  }\n"
        "  return healthy[hash % healthy.length];\n"
        "}",
        "javascript",
        ("Health filtering happens before selection, so dead instances "
         "receive no traffic.",
         "Hashing the request id spreads load deterministically without "
         "shared counters."),
        ("Sticky sessions as a scaling strategy, unbalancing load and "
         "breaking deploys.",
         "Sharding before exhausting indexes, replicas, and connection "
         "pooling."),
        ("Keep services stateless",
         "Health-check every instance",
         "Replicas for reads, shards for writes",
         "Scale the bottleneck you measured"),
        "Add machines, gain capacity. That is the whole promise, kept.",
        "Consistent hashing minimises remapping when nodes join or "
        "leave, which is why caches and shards use it.",
    ),
    _lesson(
        "webhooks", "Webhook Reliability",
        ("webhook",),
        "Webhooks Fail, Duplicate, and Arrive Out of Order. Design for It",
        "A webhook handler that assumes exactly-once delivery will double-process.",
        "Providers retry webhooks when your endpoint is slow or down, "
        "deliver duplicates, and send events out of order. Handlers "
        "written for the happy path corrupt state on the first retry.",
        ("Verify the signature over the raw body before trusting any "
         "field, or anyone can forge events.",
         "Acknowledge fast, process asynchronously: slow handlers cause "
         "timeouts, which cause retries, which cause duplicates.",
         "Deduplicate on the provider's event id and make processing "
         "idempotent, so redelivery is harmless."),
        "Payment succeeded arrives twice: deduplication turns the second "
        "delivery into a no-op instead of a second fulfilment.",
        "async function handleWebhook(req, res, store, queue) {\n"
        "  const event = verifySignature(req.rawBody,\n"
        "    req.headers[\"x-signature\"]);\n"
        "  if (!event) return res.status(400).end();\n"
        "  const fresh = await store.markSeen(event.id);\n"
        "  if (fresh) await queue.publish(\"webhooks\", event);\n"
        "  res.status(200).end();\n"
        "}",
        "javascript",
        ("Signature verification uses the raw body, because re-serialised "
         "JSON changes bytes and breaks the signature.",
         "The response returns after enqueueing, keeping the provider's "
         "timeout comfortably out of reach."),
        ("Processing synchronously inside the request and timing out "
         "under load.",
         "Trusting the payload's amount instead of re-fetching state "
         "from the provider."),
        ("Verify signatures on the raw body",
         "Ack fast, process async",
         "Deduplicate on event id",
         "Re-fetch critical state"),
        "Duplicates and retries become boring. Money events stay exact.",
        "Providers document at-least-once delivery; exactly-once is a "
        "property your handler builds, not one the network offers.",
    ),
    _lesson(
        "debounce-throttle", "Debounce and Throttle",
        ("debounce", "throttle"),
        "Debounce vs Throttle: One Waits for Silence, One Caps the Rate",
        "Search-as-you-type without debounce fires a request per keystroke.",
        "Typing a ten-letter query can fire ten API calls, nine of them "
        "wasted and racing each other. Responses arriving out of order "
        "then show results for a query the user already replaced.",
        ("Debounce waits for a quiet period after the last event, then "
         "runs once — right for search inputs and resize handlers.",
         "Throttle runs at most once per interval during continuous "
         "events — right for scroll and mousemove handlers.",
         "Cancelling or ignoring stale responses completes the fix, "
         "because even debounced requests can race."),
        "Type 'pagination' with a 300ms debounce: one request after the "
        "pause, not ten during the typing.",
        "function debounce(fn, waitMs) {\n"
        "  let timer;\n"
        "  return (...args) => {\n"
        "    clearTimeout(timer);\n"
        "    timer = setTimeout(() => fn(...args), waitMs);\n"
        "  };\n"
        "}\n"
        "const search = debounce(q => fetchResults(q), 300);",
        "javascript",
        ("Every keystroke resets the timer; only the final pause lets "
         "the call through.",
         "The closure over timer is the entire state — one pending call "
         "at a time."),
        ("Debouncing scroll handlers that need continuous feedback, "
         "making the UI feel stuck.",
         "Forgetting stale-response handling, so slow earlier results "
         "overwrite fresh ones."),
        ("Debounce for pause-then-act inputs",
         "Throttle for continuous event streams",
         "Ignore or cancel stale responses",
         "Tune the delay with real typing"),
        "Fewer requests, fresher results, calmer servers.",
        "AbortController cancels the underlying fetch, saving bandwidth "
        "that ignoring responses still spends.",
    ),
    _lesson(
        "microfrontends", "Microfrontends",
        ("microfrontend", "micro-frontend", "module federation",
         "federated module", "shared dependencies", "remote entry"),
        "Microfrontends: Module Federation Without the Version Skew Trap",
        "One remote ships a second copy of React, and hooks break in "
        "the host that never changed.",
        "A checkout team deploys its remote independently — the whole "
        "point of microfrontends — but the remote bundles its own React "
        "while the host provides another. Components from the remote "
        "now call hooks on a different React instance, and the page "
        "fails with an invalid hook call that neither team reproduced "
        "alone.",
        ("Module federation lets a host load a remote's exposed modules "
         "at runtime from its remote entry, so each team deploys on its "
         "own schedule instead of rebuilding one giant bundle.",
         "Shared dependencies are negotiated at load time: mark React "
         "as a singleton so host and remotes agree on one copy, with a "
         "required version range each side can actually satisfy.",
         "Boundaries follow teams and domains, and remotes talk "
         "through a small contract — exposed components, props, and "
         "namespaced events — never by importing each other's internals "
         "or sharing one global store."),
        "The host loads checkout's remote entry, federation resolves "
        "the shared React singleton once, and checkout deploys a fix "
        "that evening without the host rebuilding or redeploying at all.",
        "new ModuleFederationPlugin({\n"
        "  name: \"host\",\n"
        "  remotes: {\n"
        "    checkout: \"checkout@https://cdn.example.com/\" +\n"
        "      \"checkout/remoteEntry.js\",\n"
        "  },\n"
        "  shared: {\n"
        "    react: { singleton: true,\n"
        "             requiredVersion: \"^18.0.0\" },\n"
        "  },\n"
        "});",
        "javascript",
        ("The remote entry is fetched at runtime, so checkout ships "
         "independently; the host only knows the exposed contract.",
         "singleton plus requiredVersion is the guardrail: one React "
         "copy, and a loud warning instead of silent version skew."),
        ("Sharing React without the singleton flag, so two copies load "
         "and hooks break across the boundary.",
         "Coupling remotes through one global store or internal "
         "imports, recreating the monolith with network latency.",
         "No fallback when a remote is down or slow, so one team's "
         "outage blanks the whole page."),
        ("Mark framework deps as singletons",
         "Expose components, never internals",
         "Version the event and props contract",
         "Render a fallback if a remote fails"),
        "Independent deploys, one shared framework copy, no skew.",
        "Microfrontends entered the ThoughtWorks Technology Radar in "
        "2016, borrowing the microservices idea for the browser.",
    ),
    _lesson(
        "nextjs-data-fetching-caching", "Next.js Data Fetching Caching",
        ("data fetching caching", "next.js data fetching",
         "nextjs data fetching", "fetch caching", "cache revalidation",
         "revalidate tag", "cache tags", "server component fetch"),
        "Next.js Cache Serving Stale Data? Revalidate and Tag It",
        "Your Next.js data looks fresh, but the cache can keep "
        "serving stale responses.",
        "A Server Component fetches posts once and Next.js caches the "
        "response. The database changes, the page still renders, and "
        "users keep seeing yesterday's posts because nobody told the "
        "cache when the data expires or which mutation invalidates it.",
        ("Fetch requests in Server Components can be cached, "
         "revalidated on an interval, or opted out per request, so "
         "freshness is a per-fetch decision.",
         "Time-based revalidation with next.revalidate serves the "
         "cached copy until the interval passes, then refreshes it "
         "in the background.",
         "Cache tags group related fetches, so one revalidateTag "
         "call after a mutation invalidates every tagged response "
         "together."),
        "Posts change every minute but tolerate sixty seconds of "
        "staleness: revalidate 60 plus the posts tag gives fast "
        "cached reads and an instant refresh after publishing.",
        "async function getPosts() {\n"
        "  const res = await fetch(\"https://api.example.com/posts\", {\n"
        "    next: { revalidate: 60, tags: [\"posts\"] },\n"
        "  });\n"
        "  if (!res.ok) throw new Error(\"fetch failed\");\n"
        "  return res.json();\n"
        "}",
        "javascript",
        ("revalidate 60 caps staleness at sixty seconds instead of "
         "caching the response forever.",
         "The posts tag names this cache entry, so publishing can "
         "call revalidateTag and refresh it immediately."),
        ("Assuming data is fresh while a cached fetch keeps serving "
         "stale responses across deployments.",
         "Caching a personalised response with shared tags, so one "
         "user's data can be served to another visitor."),
        ("Set revalidate on every cached fetch",
         "Tag related fetches for invalidation",
         "Invalidate tags after each mutation",
         "Opt out when data must be live"),
        "Cached for speed, revalidated on purpose, tagged for "
        "mutations — fresh where it matters.",
        "Next.js extends the standard fetch API on the server with "
        "caching and revalidation options per request.",
    ),
    _lesson(
        "microservices", "Microservices",
        ("microservice", "microservices", "saga pattern",
         "transactional outbox", "outbox pattern", "service boundary",
         "service boundaries"),
        "Microservices: Sagas and the Outbox Pattern, Without Lost Events",
        "Commit the order, crash before publishing, and downstream "
        "services never hear about it.",
        "An order service writes to its database, then publishes an "
        "OrderPlaced event. Crash between those two writes and the "
        "order exists while inventory and payment never start — a dual "
        "write with no transaction spanning both systems. Across "
        "services there is no single commit to hide behind, so "
        "consistency has to be designed, not assumed.",
        ("Service boundaries follow business capabilities, and each "
         "service owns its data; other services ask through APIs or "
         "events instead of reaching into its tables.",
         "A saga replaces one distributed transaction with local "
         "transactions per step, plus compensating actions that "
         "semantically undo earlier steps when a later step fails.",
         "The transactional outbox writes the event into an outbox "
         "table in the same local transaction as the order; a relay "
         "publishes it afterwards, at least once, so consumers dedupe "
         "by event id."),
        "Order placed, inventory reserved, payment declined: the saga "
        "runs its compensation, releases the reservation, and marks "
        "the order cancelled — visible intermediate states, no lost "
        "event, no phantom charge.",
        "await db.transaction(async (tx) => {\n"
        "  await tx.insert(\"orders\", order);\n"
        "  await tx.insert(\"outbox\", {\n"
        "    eventId: order.id,\n"
        "    type: \"OrderPlaced\",\n"
        "    payload: order,\n"
        "  });\n"
        "}); // relay publishes from outbox later",
        "javascript",
        ("Both inserts commit together or not at all, so the event "
         "can never be lost after the order is saved.",
         "The relay may publish twice after a crash, which is why "
         "consumers treat the event id as an idempotency key."),
        ("Dual-writing to the database and the broker, losing events "
         "whenever the process crashes between the two writes.",
         "Boundaries drawn by technical layer instead of capability, "
         "producing a distributed monolith of chatty synchronous calls.",
         "Treating compensation as rollback: intermediate states are "
         "visible to users and must be designed for, not hidden."),
        ("One service owns its data outright",
         "Write events to a transactional outbox",
         "Make consumers idempotent by event id",
         "Design compensations and pending states"),
        "Local transactions, honest compensation, no lost events.",
        "The saga pattern dates to a 1987 paper by Garcia-Molina and "
        "Salem, decades before microservices made it fashionable.",
    ),
)


# Bad-example counterparts for canonical lessons: the mistake, in code.
BAD_CODE = {
    'cursor-pagination': 'const rows = await db.query(\n  `SELECT id, title FROM posts\n    ORDER BY created_at DESC LIMIT 20 OFFSET ${page * 20}`);',
    'offset-pagination': 'const rows = await db.query(\n  `SELECT * FROM posts LIMIT 20 OFFSET ${page * 10000}`);',
    'database-indexing': 'SELECT id, total FROM orders\nWHERE user_id = 42; -- full table scan',
    'caching': 'await cache.set("dashboard", JSON.stringify(userData));\n// one shared key for every user',
    'queues': 'await mailer.sendReceipt(order); // inside the request\nconst status = "confirmed";',
    'rate-limiting': 'app.use((req, res, next) => next()); // no limit at all',
    'jwt-auth': 'const payload = JSON.parse(atob(token.split(".")[1]));\nreq.user = payload; // decoded, never verified',
    'idempotency': 'await payments.charge(amount); // retry = second charge',
    'retries-backoff': 'async function load(url) {\n  for (let i = 0; i < 10; i++) {\n    try { return await fetch(url); }\n    catch { await sleep(1000); } // lockstep retries\n  }\n}',
    'n-plus-one': 'for (const post of posts) {\n  post.author = await db.users.findById(post.author_id);\n}',
    'connection-pooling': 'const client = await connect(); // fresh connection per request\nconst rows = await client.query(sql);',
    'closures': 'for (var i = 0; i < 3; i++) {\n  setTimeout(() => console.log(i), 0); // prints 3, 3, 3\n}',
    'event-loop': 'setTimeout(() => save(state), 0);\nPromise.resolve().then(() => mutate(state)); // runs first',
    'react-memoization': "const Row = React.memo(RowView);\n// <Row style={{ color: 'red' }} /> new object every render",
    'react-effects': 'React.useEffect(() => {\n  setVisible(items.filter(matches)); // derived state in effect\n}, [items]);',
    'typescript-narrowing': 'type State = { loading: boolean; data?: string[];\n               error?: string }; // impossible states allowed',
    'sql-injection': "const sql = `SELECT * FROM users WHERE email = '${email}'`;\nawait db.query(sql); // input becomes syntax",
    'xss': 'el.innerHTML = comment.body; // user input parsed as markup',
    'cors': 'res.setHeader("Access-Control-Allow-Origin", "*");\nres.setHeader("Access-Control-Allow-Credentials", "true");',
    'websockets': 'setInterval(() => fetch("/scores"), 1000); // polling storm',
    'transactions': 'await debit(from, 100);\nawait credit(to, 100); // crash between = money gone',
    'circuit-breaker': 'const res = await fetch(sickService); // no timeout, ever',
    'http-caching': 'res.setHeader("Cache-Control", "public, max-age=86400");\n// on a personalised response',
    'big-o': 'for (const a of items) for (const b of items) {\n  if (a === b) found = true; // O(n squared)\n}',
    'performance-test-types': 'await runLoadTest({ users: 10, duration: "1m" });\n// empty database, tiny traffic: proves nothing about sale day',
    'testing-mocks': 'const db = mockDb(); const api = mockApi();\n// every boundary mocked: tests the mocks',
    'load-balancing': 'const sessions = {}; // in-memory: dies on instance two',
    'webhooks': 'app.post("/webhook", async (req, res) => {\n  await fulfil(req.body); // unverified, duplicates included\n  res.end();\n});',
    'debounce-throttle': 'input.oninput = e => fetchResults(e.target.value);\n// one request per keystroke',
    'microfrontends': 'import { cartStore } from "checkout/src/internal/store";\n// host coupled to remote internals',
    'microservices': 'await db.insert("orders", order);\nawait bus.publish("OrderPlaced", order); // crash = lost event',
    'nextjs-data-fetching-caching': 'const res = await fetch("https://api.example.com/posts");\n// cached with no expiry, no tag: stale forever',
}


def canonical_for_text(text: str, title_text: str = "",
                       require_title: bool = False) -> CanonicalLesson | None:
    """Best canonical lesson for free text, or None.

    Title phrase hits outrank body hits; longer (more specific) keyword
    phrases outrank short ones, so 'cursor pagination' beats 'pagination'
    style generics and 'http caching' beats plain caching.
    """
    body = f" {(text or '').lower()} "
    title = f" {(title_text or '').lower()} "
    best: CanonicalLesson | None = None
    best_score = 0.0
    for index, lesson in enumerate(CANONICAL_LESSONS):
        score = 0.0
        for keyword in lesson.keywords:
            kw = keyword.lower()
            specificity = 1.0 + len(kw.split()) * 0.6
            pattern = r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])"
            if re.search(pattern, title):
                score = max(score, 10 * specificity)
            elif not require_title and re.search(pattern, body):
                # A lone generic word in body text ("never", "cache")
                # must not hijack an unrelated lesson: relevant code
                # only. Multi-word phrases in body still ground it.
                score = max(score, 6 * specificity
                            if len(kw.split()) > 1 else 3.9)
            elif all(re.search(rf"\b{re.escape(w)}\b", title)
                     for w in kw.split()):
                # 'Pagination Cursor Approach' still finds cursor pagination.
                score = max(score, 4 * specificity)
        score -= index * 0.001  # stable tie-break toward specific entries
        if score >= 4.0 and score > best_score:
            best, best_score = lesson, score
    return best


def extract_concept_keywords(text: str, limit: int = 6) -> tuple[str, ...]:
    """Distinctive concept words from a headline/summary, junk removed."""
    cleaned = clean_lesson_text(text) or (text or "")
    stop = frozenset(
        "the a an and or of to in for with on how why what when i my me "
        "lost built using use used your you this that from into about "
        "disclosure claude chatgpt article written author blog post "
        "after before over under more most one two".split())
    seen: list[str] = []
    for word in re.findall(r"[a-z][a-z0-9.+#-]{2,}", cleaned.lower()):
        word = word.strip("-.")
        if word and word not in stop and word not in seen:
            seen.append(word)
        if len(seen) >= limit:
            break
    return tuple(seen)


def rewrite_channel_title(raw_title: str, context: str = "",
                          category: str = "",
                          concept_title_for_short: bool = False,
                          require_title: bool = False) -> str:
    """Channel-voice title: specific, curiosity-driven, never first-person.

    A canonical concept match generates the title from the concept, not
    from the source headline. Clean curated titles pass through (minus
    evergreen level suffixes). First-person/blog titles are rebuilt from
    their concept keywords.
    """
    raw = strip_level_suffix(" ".join((raw_title or "").split()))
    lesson = canonical_for_text(f"{raw} {context}", title_text=raw,
                                require_title=require_title)
    blog_voice = (not raw or is_first_person_title(raw)
                  or has_first_person_voice(raw) or is_junk_text(raw))
    if lesson is not None and (blog_voice or (
            concept_title_for_short and len(raw.split()) <= 6)):
        return lesson.title[:100].rstrip()
    if not blog_voice:
        return raw[:100].rstrip()
    keywords = [k for k in extract_concept_keywords(f"{raw} {context}")
                if k not in ("rows", "row")]
    if lesson is not None:
        return lesson.title[:100].rstrip()
    if len(keywords) >= 2:
        concept = " ".join(k.title() if k not in ("api", "sql", "jwt",
                             "css", "html", "ai") else k.upper()
                             for k in keywords[:3])
        return f"{concept} Explained: The Mechanism and the Trap"[:100]
    label = category or "Tech"
    return f"{label} Explained: The Mechanism and the Trap"[:100]


# Editorial angles: a returning topic is re-taught from the next angle with
# a different title, hook framing and elaboration rotation.
ANGLES = {
    "core": {"label": "Core idea", "title_suffix": "",
             "opener": None,
             "pitfall_lead": "Watch out. ",
             "frame": "Mechanism first, then code, then the failure mode."},
    "common-mistake": {"label": "Common mistake",
             "title_suffix": ": The Common Mistake",
             "opener": "Most developers learn this backwards. ",
             "pitfall_lead": "Here is the mistake. ",
             "frame": "Start from the mistake, watch it fail, rebuild it right."},
    "interview": {"label": "Interview answer",
             "title_suffix": " — Interview Answer",
             "opener": "Interviewers love this question. ",
             "pitfall_lead": "The mark-losing answer: ",
             "frame": "Mechanism first, trade-offs second, examples throughout."},
    "real-world": {"label": "Real-world scenario",
             "title_suffix": " in Real Projects",
             "opener": "In production, this bites hard. ",
             "pitfall_lead": "The real-project trap: ",
             "frame": "Follow it through a production scenario, messy data included."},
    "comparison": {"label": "Comparison",
             "title_suffix": ": What to Choose and When",
             "opener": "The question is when, not how. ",
             "pitfall_lead": "Choosing blindly is the trap. ",
             "frame": "Compare the realistic options: gains, costs, and when to pick each."},
    "myth-busting": {"label": "Myth vs reality",
             "title_suffix": ": Myth vs Reality",
             "opener": "A popular myth is costing developers time. ",
             "pitfall_lead": "The myth sounds plausible. ",
             "frame": "Separate myth from mechanism with evidence you can reproduce."},
    "performance": {"label": "Performance guide",
             "title_suffix": " — Performance Guide",
             "opener": "This is quietly costing you performance. ",
             "pitfall_lead": "The performance trap is subtle. ",
             "frame": "Measure first: what to change, and what to leave alone."},
    "security": {"label": "Security guide",
             "title_suffix": " — Security Guide",
             "opener": "This is where security bugs hide. ",
             "pitfall_lead": "The security trap looks harmless. ",
             "frame": "Threat model first, then the safe default and the checklist."},
    "career": {"label": "Career guide",
             "title_suffix": " — Career Guide",
             "opener": "Senior developers treat this differently. ",
             "pitfall_lead": "The career-limiting habit: ",
             "frame": "Connect the mechanism to interviews, reviews, and promotion cases."},
    "checklist": {"label": "Practical checklist",
             "title_suffix": ": The Practical Checklist",
             "opener": "Save this checklist. ",
             "pitfall_lead": "The skipped item: ",
             "frame": "Turn it into checks you run before shipping, each earning its place."},
}


def angle_spec(angle: str) -> dict:
    return ANGLES.get(angle, ANGLES["core"])


CURIOSITY_TITLE_SUFFIXES = {
    "core": "",
    "common-mistake": " The Common Mistake",
    "real-world": " in Real Life",
    "comparison": " What to Choose and When",
    "myth-busting": " Myth vs Reality",
    "checklist": " The Simple Checklist",
}


def angle_title(topic: Topic, angle: str) -> str:
    if getattr(topic, "content_kind", "coding") == "curiosity":
        # Curiosity question stays the title; returning episodes get
        # a generic-safe suffix (never Interview/Career framing).
        suffix = CURIOSITY_TITLE_SUFFIXES.get(angle, "")
        base = topic.title.rstrip("?")
        title = f"{base}?{suffix}" if suffix else topic.title
        return title[:100].rstrip()
    context = " ".join(topic.points) + " " + " ".join(topic.tags)
    base = rewrite_channel_title(
        topic.title, context, topic.category,
        concept_title_for_short=topic.origin != "curated",
        require_title=topic.origin in {"curated", "evergreen"})
    suffix = angle_spec(angle)["title_suffix"]
    # Canonical titles already carry their angle; stacking suffixes reads
    # like keyword stuffing, so only suffix plain curated titles.
    lesson = canonical_for_text(
        f"{topic.title} {context}", title_text=topic.title,
        require_title=topic.origin in {"curated", "evergreen"})
    if suffix and not (lesson is not None and base == lesson.title):
        if len(base) + len(suffix) <= 100:
            base = base + suffix
    return base[:100].rstrip()


# ---------------------------------------------------------------------------
# Lesson extraction: sanitise a Topic into teachable material.

@dataclass
class _Lesson:
    name: str
    hook: str
    problem: str
    points: list[str]
    example: str
    code: str
    language: str
    walkthrough: list[str]
    pitfalls: list[str]
    checklist: list[str]
    payoff: str
    fact: str
    technical: bool
    canonical: CanonicalLesson | None
    bad_code: str = ""
    misconception: str = ""




def _clean_points(topic: Topic) -> list[str]:
    points: list[str] = []
    for raw in topic.points:
        cleaned = clean_lesson_text(raw)
        if len(cleaned.split()) < 5:
            continue
        if any(re.search(p, cleaned.lower())
               for p in GENERIC_POINT_PATTERNS):
            continue  # template filler, not a teaching point
        if any(_similar(cleaned, p) >= 0.7 for p in points):
            continue
        points.append(_sentence(cleaned))
    return points


def _lesson_for(topic: Topic) -> _Lesson:
    if getattr(topic, "content_kind", "coding") == "curiosity":
        # Generic curiosity: authored points/tradeoff/bridge only.
        # No canonical-lesson grounding (that would inject coding
        # content/code into an everyday-tech episode) and no code.
        points = [_sentence(clean_lesson_text(pt) or pt)
                  for pt in topic.points]
        checklist = [_bullet(pt, 7) for pt in points[:3]]
        if topic.tradeoff:
            checklist.append(_bullet(topic.tradeoff, 7))
        name = topic.domain or "Everyday Tech"
        return _Lesson(
            name=name, hook=_sentence(topic.hook),
            problem=_sentence(topic.hook) + " "
            + _sentence(topic.misconception),
            points=points,
            example=" then ".join(topic.diagram) + "." if topic.diagram
            else _sentence(topic.fact),
            code="", language="",
            walkthrough=[_sentence(topic.tradeoff)] if topic.tradeoff
            else [],
            pitfalls=[_sentence(topic.misconception)],
            checklist=checklist[:4],
            payoff=_sentence(topic.bridge or topic.fact),
            fact=_sentence(topic.fact), technical=False,
            canonical=None, bad_code="",
            misconception=topic.misconception)
    context = " ".join([topic.title, topic.slug.replace("-", " "),
                        *topic.points, *topic.tags])
    canonical = canonical_for_text(
        context, title_text=topic.title,
        require_title=topic.origin in {"curated", "evergreen"})
    technical = (topic.category not in NON_TECHNICAL_CATEGORIES
                 or canonical is not None)
    name = (canonical.name if canonical else
            strip_level_suffix(topic.title).split(":")[0].strip()
            or topic.category)

    points = _clean_points(topic)
    if canonical is not None:
        # Canonical mechanism grounds trending/evergreen lessons; curated
        # points (already real teaching) stay first when there are enough.
        mechanism = [_sentence(m) for m in canonical.mechanism]
        if len(points) >= 3 and topic.origin == "curated":
            for m in mechanism:
                if all(_similar(m, p) < 0.7 for p in points):
                    points.append(m)
        else:
            # Canonical mechanism IS the lesson; evergreen/trending
            # definition restatements must not become a duplicate
            # point 4. Derived decision/boundary points fill below.
            points = list(mechanism)
    points = points[:5]
    target_points = 4
    if len(points) < target_points:
        derived = [
            f"Name the exact {name} behaviour your code depends on, "
            f"then add a test that fails when that behaviour changes",
            f"Measure {name} with production-shaped data before "
            f"optimising, because demo-sized inputs hide the real cost",
            f"Log the {name} decision together with its inputs, so a "
            f"wrong result can be traced instead of guessed at",
            f"Review {name} at its boundary values first, where "
            f"empty, duplicate, and late data expose weak assumptions",
        ]
        for candidate in derived:
            if len(points) >= target_points:
                break
            if all(_similar(candidate, pt) < 0.65 for pt in points):
                points.append(_sentence(candidate))

    hook_clean = clean_lesson_text(topic.hook)
    hook_usable = (len(hook_clean.split()) >= 6
                   and not has_first_person_voice(hook_clean)
                   and topic.origin == "curated")
    if canonical is not None and not hook_usable:
        hook = canonical.hook
    elif hook_usable:
        hook = _sentence(_cap_words(hook_clean, 15))
        if not _STAKES_RE.search(hook):
            hook = hook + " The failure is silent."
    elif canonical is not None:
        hook = canonical.hook
    else:
        # No generic stakes template: the first mechanism point is
        # the hook claim (sample17 filler review).
        hook = _complete_point_sentence(points[0], 14) if points else \
            f"{name} decides whether this code survives production."

    misconception = clean_lesson_text(topic.misconception)
    pitfalls: list[str] = []
    if canonical is not None:
        pitfalls.extend(_sentence(p) for p in canonical.pitfalls)
    if len(misconception.split()) >= 5 and all(
            _similar(misconception, p) < 0.65 for p in pitfalls):
        pitfalls.append(_sentence(misconception))
    if not pitfalls:
        pitfalls.append(_sentence(
            f"Treating {name} as a detail to fix later, after the "
            f"surrounding code has baked in the wrong assumption"))

    fact = clean_lesson_text(topic.fact)
    if len(fact.split()) < 6 or "trending" in fact.lower():
        fact = canonical.fact if canonical else (
            f"{name} rewards a tiny experiment: predict the output, run "
            f"it, and compare — that gap is where understanding forms")

    if canonical is not None:
        problem, example = canonical.problem, canonical.example
        walkthrough = [_sentence(w) for w in canonical.walkthrough]
        checklist = list(canonical.checklist)
        payoff = canonical.payoff
    else:
        trap = pitfalls[0] if pitfalls else misconception
        problem = (
            f"{name} looks simple in a demo. In production the trap "
            f"is concrete: {trap} The mechanism below is how you "
            f"avoid shipping exactly that failure.")
        example = (
            f"Picture {name} under real traffic, where this failure "
            f"appears: {trap} Work through the mechanism against "
            f"that case and the design choices stop being abstract.")
        walkthrough = [
            f"The code shows {name} at the boundary, "
            "not only the happy path.",
            "Then change one input — empty, late, or malformed — and "
            "predict the output before running it.",
        ]
        checklist = [_bullet(p, 7) for p in points[:4]]
        short_payoff_name = " ".join(name.split()[:3])
        payoff = (
            f"Verify {short_payoff_name} behaviour users see, "
            "then keep the proving test.")

    framing = _sentences(problem) + _sentences(example)
    if canonical is not None and any(
            _similar(h, f) >= 0.65
            for h in _sentences(hook) for f in framing):
        hook = _sentence(canonical.hook)
    deduped = [pt for pt in points
               if all(_similar(pt, f) < 0.65 for f in framing)]
    if len(deduped) >= 3:
        points = deduped
    pitfalls = [pf for pf in pitfalls
                if all(_similar(pf, pt) < 0.65 for pt in points)] or pitfalls
    if any(_similar(fact, pt) >= 0.65 for pt in points) and canonical:
        fact = canonical.fact

    code, language = topic.code.strip(), topic.language
    if not code and canonical is not None:
        code, language = canonical.code, canonical.language
    # Relevant code only: topic-supplied or canonical-lesson code.
    # No category placeholder snippet — generic code under a specific
    # lesson was a named defect in the UDxoj0Q9toQ review. Without
    # relevant code the script teaches with fact/diagram scenes.
    if not technical:
        code = code if topic.code.strip() else ""

    return _Lesson(name=name, hook=_sentence(hook), problem=problem,
                   points=points, example=example, code=code,
                   language=language, walkthrough=walkthrough,
                   pitfalls=pitfalls[:3], checklist=checklist[:4],
                   payoff=_sentence(payoff), fact=_sentence(fact),
                   technical=technical, canonical=canonical,
                   bad_code=BAD_CODE.get(canonical.key, "")
                   if canonical is not None else "",
                   misconception=misconception)


# Elaboration moves: each is a reasoning step applied to the point just
# stated. Twelve distinct moves, rotated by seed/cycle, never reused
# within one script — depth without repeated sentences.
_ELABORATIONS = (
    "Test the boundary, not the middle: empty input, maximum size, and the "
    "value that arrives one step too late are where {name} shows its real "
    "contract, and those are exactly the cases demos never show.",
    "Ask what invariant this protects. When {name} is applied correctly, "
    "some statement about the system stays true under load, retries, and "
    "partial failure — name that statement and the design gets easier to defend.",
    "Follow the cost. Every mechanism moves work somewhere: CPU, memory, "
    "network, or a human's attention at 3 a.m. Knowing which currency "
    "{name} spends tells you when the price stops being worth paying.",
    "Ordering is usually the hidden requirement. Sequence the steps of "
    "{name} on paper, mark which ones may overlap safely, and the race "
    "conditions stop being mysterious and start being visible.",
    "Make the failure observable before you make it rare. A log line, a "
    "metric, or an assertion around {name} converts a silent wrong answer "
    "into a loud, fixable signal while users are still unaffected.",
    "Compare it with the naive version honestly. The simple approach to "
    "{name} is often correct at small scale, so the engineering question "
    "is which measurable threshold — rows, requests, tenants — flips the answer.",
    "Check who else depends on this behaviour. A change to {name} ripples "
    "into callers, stored data, and cached copies, and the blast radius "
    "is usually larger than the diff that caused it.",
    "Write the test that would have caught the last incident. For {name} "
    "that means reproducing the failure shape — the timing, the size, the "
    "duplicate — not just asserting the happy path returns something plausible.",
    "Prefer explicit over clever here. Code that states its assumption "
    "about {name} in a name, a type, or a guard clause survives handover; "
    "code that relies on everyone remembering does not.",
    "Consider the second year, not the second week. Data grows, traffic "
    "shape changes, and {name} chosen for today's scale becomes tomorrow's "
    "migration unless the exit path was designed while it was cheap.",
    "Verify with evidence, not vibes: a query plan, a profile, a load "
    "test, or a failing-then-passing test. Claims about {name} that "
    "cannot be measured cannot be trusted under pressure either.",
    "Document the why in one sentence where the next engineer will look. "
    "The what of {name} is visible in the code; the reason it must stay "
    "this way is the part that evaporates without a note.",
    "Think about who can trigger the bad path. If untrusted input, a "
    "retry, or a second tenant can reach {name} in a state its author "
    "never pictured, that state is part of the design whether it was "
    "planned or not.",
    "Separate the mechanism from the policy around it. {name} answers "
    "how; configuration, limits, and product rules answer how much and "
    "for whom. Mixing the two is how small changes acquire surprising "
    "side effects.",
    "Look for the missing feedback loop. Healthy use of {name} reports "
    "back — counts, timings, rejection reasons — so operators can tell "
    "the difference between working as designed and silently doing nothing.",
    "Rehearse the rollback. If this change to {name} misbehaves in "
    "production, the exit should be a flag flip or a revert, not a data "
    "migration performed under incident pressure at the worst possible hour.",
)

_RESERVE = (
    "A useful review question for {name}: what happens on the second "
    "attempt, after a timeout, when the first attempt may already have "
    "succeeded? Systems that answer that question calmly are systems that "
    "survive real networks.",
    "Notice the pattern underneath {name}: make the safe path the easy "
    "path. Defaults, types, and helper functions should steer the next "
    "developer toward correctness without requiring them to rediscover "
    "this lesson under deadline pressure.",
    "Scale changes the verdict on {name} more often than fashion does. "
    "Revisit the decision when volume grows by an order of magnitude, "
    "and let measurements — not memory — argue for keeping or replacing it.",
    "There is also a team dimension: {name} that only one person "
    "understands is operational risk wearing a technical costume. "
    "Explaining it clearly, as this lesson does, is part of shipping it.",
    "One more angle on {name}: the interface you expose decides how "
    "hard correct use is. Narrow inputs, honest names, and errors that "
    "explain the fix turn a mechanism into something a whole team can "
    "apply without supervision.",
    "Finally, connect {name} back to the user. Nobody outside the team "
    "cares about the mechanism; they care that the page loads, the "
    "charge happens once, and the data they see is the data that exists. "
    "That outcome is the real specification.",
    "Watch the interaction with caching and retries around {name}. "
    "Individually each layer looks harmless; composed carelessly they "
    "serve stale answers faster and repeat side effects with confidence.",
    "And keep the blast radius small: feature flags, gradual rollouts, "
    "and per-tenant limits mean a wrong assumption about {name} affects "
    "a slice of traffic while you learn, not every customer at once.",
    "Probe {name} at its limits: zero items, maximum size, duplicate "
    "delivery, and a clock that jumps. Boundary behaviour is where "
    "the design either proves itself or confesses.",
    "Observability is part of {name}, not an afterthought. If you "
    "cannot see the decision in a log line or a metric, you will debug "
    "it from user reports, which is the most expensive telemetry there is.",
    "Write the rollback before the rollout for {name}. Knowing exactly "
    "how to undo the change is what makes trying it in production a "
    "controlled experiment instead of a leap.",
    "Documentation earns its keep with {name}: one short example of "
    "correct use and one of the classic mistake prevent more incidents "
    "than a long specification nobody opens during an outage.",
    "Performance work on {name} starts with a profile, not a hunch. "
    "Measure where the time actually goes, fix the largest term, and "
    "measure again before touching anything else.",
    "Security review for {name} asks who can trigger it, what they can "
    "reach, and what happens when the input is hostile. Answer those "
    "three questions explicitly and most surprises disappear.",
    "Migration is the hidden cost of {name}: existing data, old "
    "clients, and in-flight work all have to cross the bridge while "
    "traffic keeps flowing, so plan the crossing before building it.",
    "And remember the maintenance tail of {name}. Every mechanism you "
    "add is a promise to future developers; keep the promise small, "
    "named clearly, and covered by a test that fails when it breaks.",
)

_CTAS_SHORT = (
    "Save this for your next project. Which part surprised you? Comment "
    "below, and follow ScaleWithTech for one clear tech idea every day.",
    "Have you hit this in real code? Comment below, share it with a "
    "developer who needs it, and follow ScaleWithTech for daily lessons.",
    "That is the mechanism. Save it, share it, and follow ScaleWithTech — "
    "tomorrow we go one level deeper.",
)

_HOOK_OPENERS = (
    "Stop scrolling. ",
    "Quick test. ",
    "Here is the trap. ",
    "Watch this closely. ",
)


_HOOK_WORDS = {
    "common-mistake": "STOP.", "security": "NEVER.",
    "performance": "SLOW.", "myth-busting": "MYTH.",
    "interview": "WAIT.", "checklist": "CHECK.",
    "real-world": "BROKEN.", "comparison": "WHICH?",
    "career": "SENIOR.", "core": "STOP.",
}


def hook_word(angle: str, seed_text: str = "") -> str:
    """Huge first-second hook word for the hook scene heading."""
    if angle in _HOOK_WORDS and angle != "core":
        return _HOOK_WORDS[angle]
    return _pick(("STOP.", "WAIT.", "LOOK.", "WRONG."), seed_text or "core")


def _bad_language(bad_code: str) -> str:
    head = bad_code.strip().upper()
    if head.startswith(("SELECT", "UPDATE", "INSERT", "DELETE")):
        return "sql"
    if bad_code.strip().startswith("type "):
        return "typescript"
    return "javascript"


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip())
            if s.strip()]


def _adjust_long(scenes: list[Scene], lesson: _Lesson, seed: int,
                 floor: int = 1420, ceil: int = 1520) -> None:
    """Land long-form in the tier word band without repeating content.

    Floor raised from 1,280: GitHub run 53026603432 voiced 1,302 words
    in 477s, below the 480s premium target. At Eric +3%
    (~155 wpm effective) 1,420 words is ~550s, >=480s even at 175 wpm,
    with scene gaps on top.
    """
    def total() -> int:
        return sum(s.words for s in scenes)

    reserve = [_sentence(r.format(name=lesson.name)) for r in _RESERVE]
    idx = seed % len(reserve)
    guard = 0
    targets = [s for s in scenes if s.kind in
               ("point", "chapter", "diagram", "fact", "exercise")]
    while total() < floor and guard < len(reserve) * 4:
        target = targets[guard % len(targets)]
        if target.words > 230:
            guard += 1
            continue
        sentence = reserve[idx % len(reserve)]
        idx += 1
        guard += 1
        if any(sentence in scene.narration for scene in scenes):
            continue
        target.narration = target.narration.rstrip() + " " + sentence
    while total() > ceil:
        candidates = [s for s in scenes if s.kind in ("point", "diagram",
                                                       "fact", "exercise")]
        if not candidates:
            break
        scene = max(candidates, key=lambda s: s.words)
        parts = _sentences(scene.narration)
        if len(parts) <= 2:
            break
        # Drop the longest non-opening sentence; the teaching claim stays.
        drop = max(range(1, len(parts)), key=lambda i: len(parts[i].split()))
        del parts[drop]
        scene.narration = " ".join(parts)


def _false_belief(lesson: _Lesson) -> str:
    """The myth stated in the Short hook's first two seconds.

    Topic misconceptions are usually written as corrections ("Closures
    do not copy values") or mistake gerunds ("Holding a transaction
    open..."). Invert the correction / complete the gerund so the hook
    names the false belief itself, clearly, before debunking it.
    """
    if lesson.canonical is not None and \
            lesson.canonical.key == "nextjs-data-fetching-caching":
        return ("Your Next.js data looks fresh, but the cache is "
                "serving stale responses.")
    raw = clean_lesson_text(lesson.misconception or "")
    if len(raw.split()) < 4 and lesson.pitfalls:
        raw = lesson.pitfalls[0]
    clause = re.split(r";|,\s+(?:so|which|when|because)\b", raw,
                      maxsplit=1)[0].strip().rstrip(".")
    clause = re.sub(r"^(assuming|thinking|believing|expecting)\s+",
                    "", clause, flags=re.IGNORECASE)
    # Sample17 grammar: "Data is fresh while a cached fetch keeps
    # serving stale responses" asserts X while not-X. Frame the
    # belief as appearance vs reality: "Data looks fresh, but a
    # cached fetch keeps serving stale responses."
    while_match = re.match(r"(.+?)\s+while\s+(.+)", clause,
                           flags=re.IGNORECASE)
    if while_match:
        left, right = while_match.group(1), while_match.group(2)
        left = re.sub(r"\bis (fresh|safe|correct|fast|empty)\b",
                      r"looks \1", left, flags=re.IGNORECASE)
        clause = f"{left}, but {right}"
    inversions = (
        (r"\bdoes not\b", "does"), (r"\bdo not\b", "do"),
        (r"\bis not\b", "is"), (r"\bare not\b", "are"),
        (r"\bcannot\b", "can"), (r"\bcan not\b", "can"),
        (r"\bnever\s+", ""), (r"\bnot\s+", ""),
    )
    inverted = clause
    for pattern, replacement in inversions:
        new = re.sub(pattern, replacement, inverted, count=1,
                     flags=re.IGNORECASE)
        if new != inverted:
            inverted = new
            break
    suffix = ""
    if inverted == clause and clause:
        first = clause.split()[0].lower().strip(".,")
        if first.endswith("ing") and len(first) > 4:
            # Keep "is safe" outside the word cap: capping the joined
            # string used to drop it, leaving the hook stating the
            # mistake itself — verbatim the pitfall sentence the trap
            # scene later repeats (Short #11 reducer repeat).
            suffix = " is safe"
        elif not re.search(r"\b(is|are|was|were|does|do|can|will|"
                           r"means|makes|keeps|handles)\b",
                           clause, re.IGNORECASE):
            inverted = f"{lesson.name} takes care of itself"
    if inverted and len(inverted.split()) > 11:
        clause = re.split(r"\s+(?:that|which|who)\s+", inverted,
                          maxsplit=1)[0]
        inverted = clause if len(clause.split()) >= 5 else inverted
    cap = 11 - len(suffix.split())
    belief = (_complete_phrase(_cap_words(_sentence(inverted), cap))
              + suffix + ".") if inverted else \
        f"{lesson.name} takes care of itself."
    return belief[:1].upper() + belief[1:]


def _code_filename(lesson: _Lesson, topic: Topic, language: str) -> str:
    """Editor tab name matching the lesson/code, never slug fragments.

    Run #10 showed deadlock-detection.sql over transaction SQL because
    the renderer sliced the topic slug. Canonical lesson key wins
    (transactions.sql); otherwise derive from the lesson name.
    """
    ext = {"javascript": "js", "typescript": "ts", "python": "py",
           "sql": "sql", "bash": "sh"}.get(language, "js")
    if lesson.canonical is not None:
        base = lesson.canonical.key
    else:
        words = [w for w in re.findall(r"[a-z0-9]+", lesson.name.lower())
                 if w not in ("the", "a", "an", "and", "of", "in")]
        base = "-".join(words[:2]) or "main"
    return f"{base}.{ext}"


def _trap_for_short(lesson: _Lesson, belief: str,
                    spoken: tuple[str, ...] = ()) -> tuple[str, str]:
    """(source, narration sentence) for the Short trap scene.

    Evergreen topics carry misconception == pitfall, so the hook's
    false belief and the trap can cap to the identical sentence
    (Short #11: the mutating-reducer sentence spoken twice, failing
    repeated-sentence QA). Dedupe here, at generation: prefer a form
    clearly distinct from the belief — the full pitfall, whose
    consequence tail separates correction from myth — and never a
    verbatim/near-duplicate of the belief or of a sentence already
    spoken (points, the no-code fact scene, the code walkthrough).
    A pitfall that merely echoes the myth's wording while correcting
    it ("Assuming ... never ...") still beats falling back to the
    fact, which the fact scene may already have spoken.
    """
    candidates = [*lesson.pitfalls, lesson.fact, *lesson.checklist,
                  "Verify the behaviour users see before shipping."]
    for candidate in candidates:
        full = _sentence(candidate)
        forms = [_complete_point_sentence(full, 15)]
        if len(full.split()) <= 20 and full not in forms:
            forms.append(full)
        usable = [form for form in forms
                  if len(form.split()) >= 5
                  and all(_similar(form, said) < 0.35
                          for said in spoken
                          if len(said.split()) >= 5)]
        for form in usable:
            if _similar(form, belief) < 0.65:
                return candidate, form
        if usable:
            best = min(usable, key=lambda f: _similar(f, belief))
            if _similar(best, belief) < 0.9:
                return candidate, best
    fallback = (f"That assumption breaks {lesson.name} in production, "
                f"silently, until real users report it")
    return fallback, _sentence(fallback)


def _already_spoken(scenes: list[Scene], sentence: str) -> bool:
    """True if a capped padding sentence would repeat narration."""
    return any(_similar(sentence, spoken) >= 0.3
               for scene in scenes
               for spoken in _sentences(scene.narration)
               if len(spoken.split()) >= 5)


def _complete_point_sentence(point: str, limit: int = 16) -> str:
    """A numbered point as a complete teaching sentence, never a
    word-capped fragment. Prefer the full sentence; compress only at
    a clause boundary that stays complete (UDxoj0Q9toQ defect)."""
    sentence = _sentence(_sentences(point)[0] if _sentences(point)
                         else point)
    sentence = re.sub(
        r"\b(?:actually|deliberately|automatically|exactly|simply|"
        r"really|very|just)\s+", "", sentence, flags=re.IGNORECASE)
    sentence = sentence[:1].upper() + sentence[1:]
    if len(sentence.split()) <= limit:
        return sentence
    for sep in ("; ", " — ", ", so ", ", because ", ", when ",
                ", which ", ", and ", ", keeping ", ", while ", ", but ",
                ", not ", " that ", " and ", ", then ", ": "):
        if sep not in sentence:
            continue
        head = sentence.split(sep, 1)[0].rstrip(",;:") + "."
        if sep in (", and ", " and ") and "," in head:
            continue  # "empty, duplicate" list cut before its end
        if (7 <= len(head.split()) <= limit
                and head.rstrip(".").split()[-1].lower()
                not in (DANGLING_ENDINGS - {"all", "any", "each",
                        "every", "one", "two", "three", "first",
                        "second", "third", "single"})
                and is_complete_point(head)):
            return head
        tail = sentence.split(sep, 1)[1].strip()
        if re.match(r"^\w+ed\s+\w+\s+(?:against|for|with|into|on)\b",
                    tail, re.IGNORECASE):
            continue  # participle fragment, not a clause
        tail = tail[:1].upper() + tail[1:]
        if not tail.endswith((".", "!", "?")):
            tail += "."
        if 7 <= len(tail.split()) <= limit and is_complete_point(tail):
            return tail
    for sep in (", ", " everywhere", " without ", " instead of ",
                " rather than ", " before "):
        if sep not in sentence:
            continue
        head = sentence.split(sep, 1)[0].rstrip(",;:") + "."
        if "," in head and sep == " and ":
            continue
        if (7 <= len(head.split()) <= limit
                and head.rstrip(".").split()[-1].lower()
                not in (DANGLING_ENDINGS - {"all", "any", "each",
                        "every", "one", "two", "three", "first",
                        "second", "third", "single"})
                and is_complete_point(head)):
            return head
    # Clause-boundary cap as a last resort (sample22 denser Shorts):
    # accept only if the capped text is still a complete point.
    capped = _complete_phrase(
        " ".join(sentence.split()[:limit])) + "."
    # Reject a cut that strands a subordinate clause ("Choose a
    # battery replacement when the phone."): after when/because/
    # which/so there must be a real clause, not a noun fragment.
    subordinate_ok = True
    for marker in (" when ", " because ", " which ", " so ",
                   " but ", " and "):
        if marker in capped.lower():
            tail = capped.lower().rsplit(marker, 1)[1].rstrip(".")
            tail_words = tail.split()
            if len(tail_words) < 3 or not any(
                    w.endswith(("s", "ed")) or w in
                    ("is", "are", "was", "were", "can", "will")
                    for w in tail_words):
                subordinate_ok = False
    last = capped.rstrip(".").split()[-1].lower() if capped.split() else ""
    if (subordinate_ok and len(capped.split()) <= limit
            and last not in DANGLING_ENDINGS
            and last not in {"actually", "must", "come", "using",
                             "share", "estimate", "long", "ago"}
            and not last.endswith("ly")
            and is_complete_point(capped)):
        return capped
    # Never strand the last content word ("...inside your latency."):
    # a complete sentence over the soft limit beats a fragment.
    return sentence


def _point_heading(point: str, checklist_item: str = "") -> str:
    """Meaningful point heading: checklist takeaway or the point's
    own subject clause, never its first six stranded words."""
    if checklist_item:
        return _bullet(checklist_item, 7)
    head = re.split(r"[:;—]", point, maxsplit=1)[0]
    if 2 <= len(head.split()) <= 7:
        return _complete_phrase(head)
    # Complete first clause beats first-five-words ("Popular
    # services host enormous user bases", not "...enormous user").
    clause = re.split(r",|\s+—\s+", point, maxsplit=1)[0]
    if 3 <= len(clause.split()) <= 7:
        return _complete_phrase(clause)
    return _chip_label(point)


def _compress_tradeoff(text: str, per_rule: int = 8) -> str:
    """Both choose/when rules, denser: cap each rule at a clause
    boundary, keep the pair only if both rules survive complete."""
    sentence = _sentence(text)
    parts = [part.strip() for part in sentence.rstrip(".").split(";")]
    if len(parts) != 2:
        return sentence
    compressed = []
    for part in parts:
        # Clause-complete shortening only: an arbitrary word cap
        # strands the rule ("when only one device.").
        candidate = _complete_point_sentence(part, per_rule)
        compressed.append(candidate.rstrip("."))
    joined = "; ".join(
        [compressed[0], _lower_first(compressed[1])]) + "."
    if (joined.lower().count("choose") >= 2
            and joined.lower().count("when") >= 2
            and len(joined.split()) < len(sentence.split())):
        return joined
    return sentence


def _dense_point(point: str, cap: int, context: str) -> str:
    """Clause-dense point narration, only when the trim stays
    grounded in its heading/title context; otherwise the full
    authored sentence (a consequence-only clause strands the
    mechanism and fails grounding QA)."""
    candidate = _complete_point_sentence(point, cap)
    if len(candidate.split()) >= len(_sentence(point).split()):
        return _sentence(point)
    if content_words(candidate) & content_words(context):
        return candidate
    return _sentence(point)


def _brief_bridge(text: str, cap: int = 12,
                  require_coding: bool = True) -> str:
    """One brief bridge/decision sentence for the Short recap:
    the shortest complete clause that still names coding."""
    sentence = _sentence(text)
    if len(sentence.split()) <= cap:
        return sentence
    coding = ("code", "coding", "developer", "software",
              "programmer", "programming")
    clauses = [c.strip() for c in re.split(
        r";|,\s+(?:while|because|so|which|when|and)\s+|,\s+",
        sentence.rstrip(".")) if c.strip()]
    candidates = []
    for clause in clauses:
        candidate = clause[:1].upper() + clause[1:] + "."
        if (5 <= len(candidate.split()) <= cap
                and (not require_coding or any(
                    word in candidate.lower() for word in coding))
                and not re.match(r"^(?:is|are|was|were)\b",
                                 candidate, re.IGNORECASE)):
            candidates.append(candidate)
    if candidates:
        return min(candidates, key=lambda c: len(c.split()))
    return _complete_point_sentence(sentence, cap)


# Sample23 hook order: the hook is greeting + question/myth + stakes
# only. It must never preview a later numbered point before point 1
# (the old hook ended with a preview of the third takeaway, so the
# numbering taught nothing). Points are then taught 1, 2, 3 in order.
_HOOK_PREVIEW_RE = re.compile(
    r"\b(?:second|third|fourth|fifth)(?:\s*\([^)]*\))?\s*[:.,]"
    r"|\b(?:second|third|fourth|fifth)\s+(?:point|takeaway|step|"
    r"rule|lesson|check|reason|thing|idea|one)\b"
    r"|\bpoint\s+(?:two|three|four|five|[2-9])\b"
    r"|\bnumber\s+(?:two|three|four|five)\b", re.IGNORECASE)
_STAKES_TEMPLATE_MARKERS = (
    "looks simple in a demo", "mechanism below",
    "trap is concrete", "under real traffic",
    "avoid shipping exactly that failure", "here is the roadmap",
    "in this lesson", "in this video", "work through the mechanism",
    "stop being abstract", "hold onto that picture",
    "picture ", "looks simple", "the mechanism below is how")
# A stakes sentence must name a consequence, not just a mechanism
# claim ("The cause is not a framework quirk" is not stakes).
_HOOK_STAKES_RE = re.compile(
    r"(?:\b(?:silently|silent|breaks?|broken|wrong|trap|"
    r"fail(?:s|ure)?|lose|losing|lost|skip(?:s|ped)?|duplicate|"
    r"leak\w*|crash\w*|slow\w*|expensive|cost(?:s|ly)?|hidden|"
    r"surpris\w*|reject\w*|stale|corrupt\w*|vulnerab\w*|attack\w*|"
    r"stolen|breach|downtime|outage|race|deadlock|budget|abuse|"
    r"starve\w*|waste\w*|pitfall\w*|bug\w*|bites|double\w*|"
    r"loss|attacker\w*|impossible|dead|die|never|always|every|"
    r"nobody|most developers|production|users?|feel\w*|annoy\w*|"
    r"tradeoff|decides?|matters?|price|pay\w*|hurt\w*|damage\w*|"
    r"drain\w*|blur\w*|grain\w*|fuzzy|dark|dim|weak\w*|"
    r"frustrat\w*|regret|risk\w*|danger\w*|wobble\w*|"
    r"collid\w*|taken|locked|expires?|missing|empty|full|"
    r"hot|warm|cold|loud|quiet\w*)\b)", re.IGNORECASE)
_STAKES_BAD_ENDINGS = frozenset({
    "bright", "clear", "sharp", "dull", "soft", "grainy", "fuzzy",
    "blurry", "wrong", "right", "safe", "fresh", "stale", "fast",
    "slow", "slower", "faster", "worse", "better", "bigger",
    "smaller", "expensive", "cheap", "free", "full", "empty",
    "invisible", "visible", "real", "true", "false", "impossible",
    "possible", "available", "ready", "alive", "new", "old",
    "same", "different", "certain", "sure", "likely", "unlikely"})
# Finite-verb evidence in the main clause: aux/modal, a third-person
# verb, or a base verb after a plural subject. Noun-phrase fragments
# ("Three base64url chunks and an HMAC signature.") have none.
_STAKES_FINITE = frozenset("""
is are was were can could will would does do has have must should
appear tempt break fail cost make take keep hide leak grow shrink
change move work matter decide depend stay remain become cause
create build send receive check verify compare handle avoid prevent
capture remember spread store hold run choose use need give show
reveal prove catch find measure test save read write return behave
wobble collide expire lock unlock drain waste hurt damage pay feel
look seem turn stretch blur eat fade drop rise fall vanish swallow
consume invite accept reject allow force let help protect validate
load freeze request employ sit stand wait arrive leave enter join
""".split())
_STAKES_NUMBER_STARTS = frozenset({
    "one", "two", "three", "four", "five", "six", "seven",
    "eight", "nine", "ten"})
_STAKES_IMPERATIVE_STARTS = frozenset({
    "verify", "choose", "test", "measure", "log", "review", "work",
    "picture", "start", "keep", "avoid", "use", "add", "check",
    "name", "predict", "compare", "watch", "notice", "remember",
    "steal", "try", "run", "build", "write", "read", "look",
    "think", "ask", "change", "hold", "stay", "wait", "get",
    "hash", "store", "put", "set", "make", "take", "give", "send",
    "show", "hide", "trust", "treat", "ship", "protect",
    "validate", "cache", "fetch", "parse", "render"})
_STAKES_TAIL_STARTS = frozenset({
    "is", "are", "was", "were", "be", "been", "being", "has",
    "have", "had", "do", "does", "did", "can", "could", "will",
    "would", "should", "may", "might", "must", "and", "but", "or",
    "which", "when", "while", "because", "so", "then", "than",
    "into", "onto", "with", "without", "for", "from", "to", "of"})


def _stakes_forms(sentence: str) -> list[str]:
    """Complete forms of an authored sentence: the full sentence or
    a clause-boundary head/tail. Never an arbitrary word cap, which
    strands fragments ("turns a dark room into a bright.")."""
    sentence = _sentence(sentence)
    forms = [sentence]
    for sep in ("; ", " — ", ", but ", ", so ", ", because ",
                ", which ", ", when ", ", while ", ", until ",
                ", and ", ", then ", ", yet ", ": ", ", ",
                " after ", " before ", " until ", " yet ",
                " but "):
        if sep not in sentence:
            continue
        head, tail = sentence.split(sep, 1)
        head = head.strip().rstrip(",;:") + "."
        if head not in forms:
            forms.append(head)
        # A tail is only a sentence when it carries its own subject
        # ("the phone wobbles..."), not a stranded verb phrase
        # ("eats an ear...") or subordinate clause.
        tail = tail.strip().rstrip(".")
        first = tail.split()[0].lower().strip(".,;:") if tail else ""
        if (sep in ("; ", " — ", ", but ", ", so ", ": ")
                and first not in _STAKES_TAIL_STARTS
                and not first.endswith(("ing", "ed", "ly"))):
            form = tail[:1].upper() + tail[1:] + "."
            if form not in forms:
                forms.append(form)
    return forms


def _hook_stakes(candidates, avoid=(), spoken_later=(),
                 target: int = 8, context: str = "",
                 fallback: str = "",
                 stakes_required: bool = True) -> str:
    """One stakes sentence for the hook, grounded in authored
    problem/hook/fact material, previewing no numbered point.

    ``avoid`` holds texts the stakes must not echo (the myth, the
    hook claim, point 3 and its chip label); ``spoken_later`` holds
    material later scenes speak (trap, recap, fact), which the
    stakes may resemble only loosely. Falls back to a caller-built
    stakes sentence when no authored clause stays complete.
    """
    best: tuple[float, str] | None = None
    for priority, source in enumerate(candidates):
        if not source:
            continue
        for sentence in _sentences(str(source)):
            lowered = sentence.lower()
            if any(marker in lowered
                   for marker in _STAKES_TEMPLATE_MARKERS):
                continue
            for form in _stakes_forms(sentence):
                words = len(form.split())
                if not 5 <= words <= target + 4:
                    continue
                tokens = [w.lower().strip(".,;:!?()[]")
                          for w in form.rstrip(".!?").split()]
                last = tokens[-1] if tokens else ""
                # Complete declarative stakes: own subject and verb,
                # no imperative instruction, no pronoun-aux fragment,
                # no stranded adjective ("into a bright.").
                if (last in DANGLING_ENDINGS
                        or last in _STAKES_BAD_ENDINGS
                        or tokens[0] in _STAKES_IMPERATIVE_STARTS
                        or tokens[0] in ("we", "i")
                        or (tokens[0] in ("it", "this", "that", "they")
                            and len(tokens) > 1
                            and tokens[1] in ("is", "are", "was",
                                              "were"))
                        or not any(
                            w in _STAKES_FINITE
                            # Third-person verb, unless the form
                            # opens with a counted noun phrase
                            # ("Three storage options, ..."), where
                            # plural nouns masquerade as verbs.
                            or (tokens[0] not in _STAKES_NUMBER_STARTS
                                and not tokens[0].isdigit()
                                and w.endswith("s") and len(w) > 3
                                and not w.endswith(("ss", "us", "is")))
                            for w in tokens[:next(
                                (i for i, w in enumerate(tokens)
                                 if w in ("that", "which", "who")),
                                len(tokens))])
                        or (form.count(",") >= 2 and not any(
                            w in ("is", "are", "was", "were", "can",
                                  "could", "will", "would", "does",
                                  "has", "have", "must")
                            for w in tokens))
                        or (stakes_required
                            and not _HOOK_STAKES_RE.search(form))
                        or _HOOK_PREVIEW_RE.search(form)
                        or is_junk_text(form)):
                    continue
                # Similarity is sentence-level: a clause lifted from
                # a multi-sentence problem/fact that a later scene
                # speaks in full must not read as a repeat.
                hard = max((_similar(form, sent)
                            for text in avoid if text
                            for sent in _sentences(str(text)) or [text]),
                           default=0.0)
                if hard >= 0.38:
                    continue
                soft = max((_similar(form, sent)
                            for text in spoken_later if text
                            for sent in _sentences(str(text)) or [text]),
                           default=0.0)
                if soft >= 0.62:
                    continue
                score = (
                    -priority * 2.5
                    - max(0, words - target) * 1.6
                    - max(0, target - words) * 0.4
                    + (2.0 if _HOOK_STAKES_RE.search(form) else 0.0)
                    + min(len(content_words(form)
                              & content_words(context)), 3)
                    - hard * 4.0 - soft * 2.0)
                if best is None or score > best[0]:
                    best = (score, form)
    return best[1] if best is not None else fallback


def _short_lesson_name(name: str) -> str:
    cleaned = re.sub(r"^(?:why|how|what|when)\s+", "",
                     (name or "").strip(), flags=re.IGNORECASE)
    short = " ".join(
        cleaned.split(":")[0].split(",")[0].split()[:3])
    return re.sub(r"\s+(?:for|with|and|of|the)$", "", short) \
        or "this"


def _coding_stakes_fallback(name: str, seed_text: str) -> str:
    """Name-grounded stakes when no authored clause qualifies."""
    short = _short_lesson_name(name)
    return _pick((
        f"Get {short} wrong and production users feel it first.",
        "That mistake reaches real users before your tests catch it.",
        "In production, that assumption breaks quietly and "
        "expensively.",
        "The cost lands on real users, not on your demo.",
    ), seed_text)


def _curiosity_stakes_fallback(topic: Topic, angle: str) -> str:
    return _pick((
        "That everyday annoyance is a design tradeoff, not magic.",
        "The reason decides what you feel every day.",
        "Get the mechanism wrong and the annoyance keeps returning.",
        "That tradeoff shapes what you feel in daily use.",
    ), topic.slug + angle)


# ---------------------------------------------------------------------------
# Generic tech-curiosity scripts (30% of Shorts, ~12.5% of long-form).
#
# Arc: relatable curiosity question -> three complete mechanism points
# -> diagram/UI-mock scene carrying the simple tradeoff -> trap
# (misconception correction) -> recap carrying the bridge to coding ->
# standard outro. Code is never forced: the diagram scene is the
# visual, and qa_script() enforces no-code + tradeoff + bridge.

_CURIOSITY_ELABORATIONS = (
    "Notice the order: {label} happens before the result you see, "
    "which is why cause and effect feel disconnected at first.",
    "Change one condition at a time and watch whether {label} "
    "changes with it; that is how you separate cause from coincidence.",
    "This is the step most explanations skip, yet it decides whether "
    "the everyday result feels magical or obvious.",
    "When this step struggles, the symptom appears somewhere else, "
    "which sends people fixing the wrong thing entirely.",
    "Think of {label} as a budget being spent: every choice here "
    "trades something you notice for something you do not.",
    "The design goal is invisibility, so the mechanism only becomes "
    "visible on the day it reaches its limit.",
    "A concrete check: predict what should happen to {label} before "
    "you change a setting, then compare with reality.",
    "Manufacturers tune this balance differently, which is why two "
    "devices can behave differently in the same situation.",
    "None of this needs specialist tools to observe; ordinary use "
    "already shows the pattern once you know where to look.",
    "The failure mode is gradual rather than sudden, so people "
    "blame age or luck instead of the real mechanism.",
    "Software makes the final decision here, following rules "
    "engineers chose long before your device reached your hands.",
    "That rule is a compromise, protecting the common case while "
    "accepting weakness in the unusual one.",
    "Watch {label} during the hardest moment, not the easy one; "
    "limits reveal design choices that comfort hides.",
    "The same pattern appears across {domain}, because the "
    "underlying constraint does not care which brand made the device.",
    "Once you see the mechanism, marketing claims become easier to "
    "judge: ask what was traded away to earn the headline.",
    "Keep the sequence in mind and the next strange behaviour "
    "becomes a clue instead of a mystery.",
    "Ask who benefits from the default setting, because defaults "
    "are decisions made for millions of people at once.",
    "The cheapest fix is often changing the condition, not "
    "replacing the device that revealed the limit.",
    "Compare two situations that differ in one detail, and "
    "{label} usually explains why the outcomes diverged.",
    "Precision matters less than direction here: knowing which "
    "way the tradeoff leans already improves most decisions.",
    "Everyday evidence beats spec sheets, because your rooms, "
    "habits, and network are the environment that counts.",
    "When advice conflicts, check which step of the chain each "
    "piece of advice is actually talking about.",
    "Small margins compound: a slightly weaker signal, older "
    "battery, and busier hour together cross the visible threshold.",
    "The mechanism also explains the exceptions, which is the "
    "test that separates understanding from a memorised slogan.",
)


def _curiosity_hook_word(topic: Topic) -> str:
    first = topic.title.split()[0].lower() if topic.title.split() else ""
    return {"why": "WHY?", "how": "HOW?", "what": "WHAT?",
            "who": "WHO?", "does": "REALLY?", "can": "CAN YOU?",
            "is": "REALLY?"}.get(first, "WHY?")


def _curiosity_chips(topic: Topic) -> tuple[str, ...]:
    # Diagram labels are complete chain steps ("Bigger sensor" ->
    # "More light captured" -> "Cleaner night photo"); checklist
    # bullets clipped from points read as fragments in recap chips.
    source = list(topic.diagram[:3]) or [
        _chip_label(pt) for pt in topic.points[:3]]
    return tuple(f"{i + 1} · {_bullet(text, 7)}"
                 for i, text in enumerate(source))


def build_curiosity_short(topic: Topic, angle: str = "core",
                          cycle: int = 0) -> Script:
    lesson = _lesson_for(topic)
    chips = _curiosity_chips(topic)
    # Hook = greeting + question + stakes only (sample23): the
    # stakes sentence comes from the authored everyday hook/fact,
    # never from point 3 or its diagram label. Shorter stakes
    # variants serve the word-band trims below.
    _stakes_avoid = (
        lesson.points[2] if len(lesson.points) > 2 else "",
        topic.diagram[2] if len(topic.diagram) > 2 else "",
        chips[2] if len(chips) > 2 else "")
    _stakes_later = (topic.misconception, topic.bridge,
                     topic.tradeoff)
    stakes = _hook_stakes(
        (topic.hook, topic.fact), avoid=_stakes_avoid,
        spoken_later=_stakes_later, target=7,
        stakes_required=False,
        context=f"{topic.title} {topic.domain}",
        fallback=_curiosity_stakes_fallback(topic, angle))
    _short_fallback = _pick((
        "That tradeoff shapes your everyday experience.",
        "That tradeoff decides your daily experience.",
        "The mechanism decides what you feel daily.",
        "That everyday tradeoff is not magic at all.",
    ), topic.slug + angle)
    stakes_short = _hook_stakes(
        (topic.hook, topic.fact), avoid=_stakes_avoid,
        spoken_later=_stakes_later, target=6,
        stakes_required=False,
        context=f"{topic.title} {topic.domain}",
        fallback=_short_fallback)
    if len(stakes_short.split()) >= len(stakes.split()):
        stakes_short = _short_fallback
    lead = {"common-mistake": "Common mistake. ",
            "real-world": "Real life. "}.get(angle, "")
    scenes: list[Scene] = [Scene(
        kind="hook", heading=_curiosity_hook_word(topic),
        body=angle_title(topic, angle),
        narration=f"{WARM_INTRO}{lead}{topic.title} {stakes}",
        bullets=chips)]
    leads = ("One. ", "Two. ", "Three. ")
    for i, point in enumerate(lesson.points[:3]):
        # Heading from the point itself, never the diagram label:
        # diagram labels are an input->mechanism->result chain, so
        # label 3 ("New names collide") often names the result while
        # point 3 teaches a different mechanism ("Name-plus-number
        # combinations are limited...") — sample22 QA failed that
        # mismatch as "not grounded in the lesson topic". Diagram
        # labels stay in the diagram scene and recap chips.
        heading = _point_heading(point)
        scenes.append(Scene(
            kind="point", heading=f"{i + 1}. {heading}",
            chapter=f"{i + 1}. {heading}",
            body=_sentence(point),
            narration=leads[i] + _dense_point(
                point, 13, f"{topic.title} {heading}"),
            bullets=(f"{i + 1} / 3",)))
    # Diagram/UI-mock scene carries the tradeoff — the visual a
    # generic episode needs, instead of irrelevant code.
    diagram_lead = "Compare. " if angle == "comparison" else ""
    scenes.append(Scene(
        kind="diagram", heading="See it simply",
        chapter="The tradeoff",
        body=" → ".join(topic.diagram),
        bullets=tuple(topic.diagram),
        narration=diagram_lead + _compress_tradeoff(topic.tradeoff, 7)))
    scenes.append(Scene(
        kind="pitfall", heading="The trap", chapter="The trap",
        body=_bullet(topic.misconception, 11),
        narration="Trap. Actually, " + _lower_first(
            _dense_point(topic.misconception, 11,
                         f"{topic.title} {' '.join(topic.diagram)}"))))
    # Brief recap: ONE bridge sentence (bullets carry the brief
    # labels); never a spoken repeat of all three points.
    recap_bridge = _brief_bridge(topic.bridge, 12)
    if not any(word in recap_bridge.lower() for word in
               ("code", "coding", "developer", "software",
                "programmer", "programming")):
        recap_bridge = _sentence(topic.bridge)
    scenes.append(Scene(
        kind="recap", heading="Recap", bullets=chips,
        narration=recap_bridge))
    scenes.append(Scene(
        kind="cta", heading="Subscribe to ScaleWithTech",
        body=WEBSITE, bullets=chips,
        narration=_short_cta(chips)))
    script = Script(format="short", topic_slug=topic.slug,
                    title=angle_title(topic, angle), scenes=scenes,
                    source="curated", angle=angle, cycle=cycle)
    # Land in the 100-112 word band (Echo 0.94, tight 42-55s,
    # hard <60s, no 50s floor) with real content only:
    # clause-complete trims shrink first; authored fact/hook
    # sentences pad only below the band. No filler, no Remember
    # recap repeats.
    # Trim hook/trap/bridge before touching numbered points, and
    # only accept trims that stay complete sentences (authored
    # points are already concise; fragments are a named defect).
    _trim_dangling = ("onto", "into", "for", "with", "from", "than",
                      "clean", "first", "more", "most", "very")

    def _acceptable(text: str) -> bool:
        words = text.rstrip(".!?").split()
        return bool(words) and is_complete_point(text) \
            and words[-1].lower() not in _trim_dangling

    for cap in (13, 12, 11, 10, 9, 8):
        if script.word_count <= 112:
            break
        trap = next(sc for sc in scenes if sc.kind == "pitfall")
        trimmed = _complete_point_sentence(topic.misconception, cap)
        candidate = "Trap. Actually, " + _lower_first(trimmed)
        if _acceptable(trimmed) and len(candidate.split()) \
                < len(trap.narration.split()):
            trap.narration = candidate
    for cap in (14, 13, 12, 11, 10, 9):
        if script.word_count <= 112:
            break
        recap = next(sc for sc in scenes if sc.kind == "recap")
        trimmed = _complete_point_sentence(topic.bridge, cap)
        candidate = trimmed
        if _acceptable(trimmed) and len(candidate.split()) \
                < len(recap.narration.split()) and any(
                    word in trimmed.lower() for word in
                    ("code", "coding", "developer", "software",
                     "programmer", "programming")):
            recap.narration = candidate
    for cap in (16, 14, 12):
        if script.word_count <= 112:
            break
        diagram = next(sc for sc in scenes if sc.kind == "diagram")
        trimmed = _complete_point_sentence(topic.tradeoff, cap)
        candidate = diagram_lead + trimmed
        # Tradeoff must keep both choose/when rules.
        if _acceptable(trimmed) and trimmed.lower().count("choose") >= 2 \
                and trimmed.lower().count("when") >= 2 and len(
                    candidate.split()) < len(diagram.narration.split()):
            diagram.narration = candidate
    if script.word_count > 112:
        # Shorten CTA labels/thanks before cutting teaching points;
        # CTA bullets still carry the full chip meanings.
        cta = next(sc for sc in scenes if sc.kind == "cta")
        cta.narration = (
            "Thank you. "
            + _comment_choice(_chip_labels(chips), limit=2)
            + f" Subscribe on YouTube. {WEBSITE}. "
              "Instagram: scalewithtech.daily.")
    if script.word_count > 112:
        # Shorter stakes sentence before touching teaching points.
        scenes[0].narration = (
            f"{WARM_INTRO}{lead}{topic.title} {stakes_short}")
    cap = 18
    while script.word_count > 112 and cap > 9:
        cap -= 1
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            trimmed = _complete_point_sentence(lesson.points[i], cap)
            candidate = leads[i] + trimmed
            # A trim that keeps only the consequence clause ("Photos
            # stay cleaner...") strands the heading's mechanism and
            # fails grounding; keep trims sharing heading/title
            # vocabulary with the point they shorten.
            grounded = bool(content_words(trimmed) & content_words(
                f"{topic.title} {scene.heading}"))
            if len(candidate.split()) < len(scene.narration.split()) \
                    and _acceptable(trimmed) and grounded:
                scene.narration = candidate
    # Trims must not delete the why-title cause.
    if "why" in topic.title.lower() and not re.search(
            r"\b(?:because|therefore|so|makes|causes|before|after|"
            r"first)\b|that is why", script.narration.lower()):
        # Cause folded into the one recap sentence, not a second
        # sentence repeating the points.
        recap = next(sc for sc in scenes if sc.kind == "recap")
        if script.word_count + 3 > 112:
            cta = next(sc for sc in scenes if sc.kind == "cta")
            cta.narration = (
                "Thank you. "
                + _comment_choice(_chip_labels(chips), limit=2)
                + f" Subscribe on YouTube. {WEBSITE}. "
                  "Instagram: scalewithtech.daily.")
        if script.word_count + 3 > 112:
            scenes[0].narration = (
                f"{WARM_INTRO}{lead}{topic.title} "
                "That tradeoff matters daily.")
        recap.narration = ("That is why " + _lower_first(
            recap.narration))
    # Trap caps can strip the consequence tail that separated the
    # trap from point 1, recreating a repeated sentence (evergreen
    # guardrails/server-actions). Restore a distinct trap sentence.
    _trap_scene = next((sc for sc in scenes if sc.kind == "pitfall"),
                       None)
    if _trap_scene is not None:
        _point_said = [sent for sc in scenes if sc.kind == "point"
                       for sent in _sentences(sc.narration)]
        if any(_similar(_trap_scene.narration, said) >= 0.35
               for said in _point_said if len(said.split()) >= 5):
            _trap_scene.narration = (
                "Trap. That assumption breaks in production, "
                "silently, until real users report it.")
    # Pad only below the 100-word / 42s floor, with authored
    # fact/hook material in its own fact scene — never recap
    # repeats. Denser, not filler: a script already in band ships
    # as authored.
    pad_candidates = [
        _complete_point_sentence(topic.fact, 16),
        _complete_point_sentence(topic.hook, 14),
        _complete_point_sentence(topic.fact, 11),
    ]
    for extra in pad_candidates:
        if script.word_count >= 100 \
                and script.estimated_seconds() >= 42:
            break
        if script.word_count + len(extra.split()) > 112:
            continue
        if any(_similar(extra, said) >= 0.5
               for sc in scenes for said in _sentences(sc.narration)):
            continue
        fact_scene = next((sc for sc in scenes
                           if sc.kind == "fact"), None)
        if fact_scene is None:
            scenes.insert(len(scenes) - 2, Scene(
                kind="fact", heading="Worth knowing",
                body=_bullet(topic.fact, 10), narration=extra))
        else:
            fact_scene.narration += " " + extra
    if script.word_count > 112:
        # Angle framing words go before teaching words.
        if lead and lead in scenes[0].narration:
            scenes[0].narration = scenes[0].narration.replace(lead, "", 1)
        diagram = next(sc for sc in scenes if sc.kind == "diagram")
        if diagram_lead and diagram.narration.startswith(diagram_lead):
            diagram.narration = diagram.narration[len(diagram_lead):]
    if script.word_count > 112:
        # Last resort: terse complete stakes, angle lead dropped.
        scenes[0].narration = (
            f"{WARM_INTRO}{topic.title} "
            "That tradeoff matters daily.")
    if script.word_count > 112:
        # One-word CTA labels (still labelled 1/2/3) before any
        # teaching sentence is cut further.
        cta = next(sc for sc in scenes if sc.kind == "cta")
        cta.narration = (
            "Thank you. "
            + _comment_choice(_chip_labels(chips), limit=1)
            + f" Subscribe on YouTube. {WEBSITE}. "
              "Instagram: scalewithtech.daily.")
    return script


def build_curiosity_long(topic: Topic, angle: str = "core",
                         cycle: int = 0) -> Script:
    """Calm curiosity long-form: question, mechanism, tradeoff, bridge.

    Mostly-coding channel, occasional generic bridge episode: the
    everyday mechanism is taught properly, then explicitly connected
    to software so viewers have a path into coding lessons. Diagram
    scenes replace code scenes throughout.
    """
    lesson = _lesson_for(topic)
    chips = _curiosity_chips(topic)
    labels = list(topic.diagram) or ["Input", "Mechanism", "Result"]
    seed = _seed_int(topic.slug + angle) + cycle * 7
    elaborations = list(_CURIOSITY_ELABORATIONS)
    offset = seed % len(elaborations)
    elaborations = elaborations[offset:] + elaborations[:offset]
    # Hook = greeting + question + authored hook + stakes; no
    # preview of point 3 / the final diagram label (sample23).
    stakes = _hook_stakes(
        (topic.fact, topic.misconception, topic.bridge),
        avoid=(lesson.hook,
               lesson.points[2] if len(lesson.points) > 2 else "",
               topic.diagram[2] if len(topic.diagram) > 2 else "",
               chips[2] if len(chips) > 2 else ""),
        spoken_later=(topic.misconception, topic.bridge,
                      topic.fact),
        target=13, context=f"{topic.title} {topic.domain}",
        stakes_required=False,
        fallback=_pick((
            "Simple explanations break here, because the answer "
            "is a visible tradeoff.",
            "The simple story breaks here, because every gain "
            "is paid for somewhere.",
            "That tradeoff decides what you feel every day, "
            "not the headline feature.",
            "Get the mechanism wrong and the annoyance keeps "
            "returning in daily use.",
        ), topic.slug + angle))
    scenes: list[Scene] = [
        Scene(kind="hook", heading=_curiosity_hook_word(topic),
              body=angle_title(topic, angle), chapter="Introduction",
              narration=f"{WARM_INTRO_LONG}{topic.title} {lesson.hook} "
                        f"{stakes}",
              bullets=chips),
        Scene(kind="chapter", heading="The everyday puzzle",
              chapter="The everyday puzzle",
              body=_bullet(topic.hook, 14), bullets=tuple(labels),
              narration="Start with the moment everyone recognises: "
                        "the behaviour feels inconsistent until the "
                        "mechanism is visible. The tempting "
                        "explanation is "
                        "simpler than the mechanism, and it quietly "
                        "leads people to wrong fixes. The real "
                        "mechanism explains both the normal behaviour "
                        "and the strange exceptions, so we will "
                        "build it step by step and keep checking it "
                        "against ordinary experience."),
        Scene(kind="diagram", heading="See it simply",
              chapter="See it simply",
              body=" → ".join(labels), bullets=tuple(labels),
              narration=f"Picture it in three steps. First, "
                        f"{labels[0][:1].lower()}{labels[0][1:]}. "
                        f"Then {labels[1][:1].lower()}{labels[1][1:]}. "
                        f"Finally, {labels[2][:1].lower()}{labels[2][1:]}. "
                        "Every point that follows explains one part "
                        "of that chain, so keep the picture in mind "
                        "while the details arrive."),
    ]
    for i, point in enumerate(lesson.points[:4]):
        moves = elaborations[i * 5:(i + 1) * 5]
        label = labels[min(i, len(labels) - 1)]
        narration = _sentence(point) + " " + " ".join(
            move.format(label=label[:1].lower() + label[1:],
                        domain=topic.domain or "everyday tech")
            for move in moves)
        # Same sample22 rule as Short: heading from the point
        # itself (point 4 is the tradeoff sentence, so its heading
        # is that sentence's own clause, not a bare "The tradeoff"
        # the narration never repeats).
        heading = _point_heading(point)
        scenes.append(Scene(
            kind="point", heading=f"{i + 1}. {heading}",
            chapter=f"{i + 1}. {heading}",
            body=_sentence(point), narration=narration,
            bullets=(f"{i + 1} / 4",)))
        if i == 1:
            scenes.append(Scene(
                kind="chapter", heading="Still with me?",
                chapter="Re-hook", body=_bullet(topic.tradeoff, 12),
                bullets=chips,
                narration="Halfway. The mechanism is on the table, "
                          "and the remaining question is the honest "
                          "one: what does this design give up? The "
                          "tradeoff coming next is the part adverts "
                          "skip, and it is the part that helps you "
                          "choose well. Stay for that, and for the "
                          "trap that catches almost everyone."))
    scenes += [
        Scene(kind="chapter", heading="The tradeoff, honestly",
              chapter="The tradeoff",
              body=_bullet(topic.tradeoff, 14), bullets=tuple(labels),
              narration="That decision rule deserves a slower "
                        "look. Neither side "
                        "is the correct choice for everyone, because "
                        "the right answer depends on which cost you "
                        "feel most often. That is why identical "
                        "products can delight one person and frustrate "
                        "another: they bought different sides of the "
                        "same compromise, sometimes without realising "
                        "a compromise was being made at all."),
        Scene(kind="pitfall", heading="The trap that catches everyone",
              chapter="The trap",
              body=_bullet(topic.misconception, 12),
              bullets=tuple(_bullet(p, 9) for p in lesson.pitfalls),
              narration="Now the trap. Actually, "
                        f"{_lower_first(_sentence(topic.misconception))} "
                        "Believing the simpler story leads to wrong "
                        "fixes: changing settings that cannot help, "
                        "blaming the wrong component, or buying a "
                        "replacement with the identical limitation "
                        "built in. Naming the mechanism first makes "
                        "every later decision cheaper and calmer."),
        Scene(kind="fact", heading="Worth knowing", chapter="Context",
              body=topic.fact,
              narration=f"Some context worth knowing. "
                        f"{_sentence(topic.fact)} Details like that "
                        "separate a memorised answer from a working "
                        "mental model, because the model predicts new "
                        "situations instead of only explaining old "
                        "ones after the fact."),
        Scene(kind="diagram", heading="Worked example",
              chapter="Worked example",
              body=" → ".join(labels), bullets=tuple(labels),
              narration=f"Run the chain once more, slowly. "
                        f"{labels[0]} leads to "
                        f"{labels[1][:1].lower()}{labels[1][1:]}, and "
                        f"that produces "
                        f"{labels[2][:1].lower()}{labels[2][1:]}. "
                        "Now change one condition in your head: a "
                        "harder environment, an older device, a "
                        "busier network, a tighter budget. The chain "
                        "still holds, but the weakest step moves. "
                        "Finding that step is the whole skill, and "
                        "it transfers to every gadget you own."),
        Scene(kind="chapter", heading="Choosing well, calmly",
              chapter="Choosing well",
              body=_bullet(topic.tradeoff, 14), bullets=chips,
              narration="So how do you choose well in practice? "
                        "Ask three questions. How often will I feel "
                        "the cost of each side? How expensive is "
                        "being wrong, and can I reverse the choice "
                        "later? And am I buying for my real routine "
                        "or for an imagined one? Most regret comes "
                        "from optimising for rare moments while "
                        "paying daily for the privilege. The calm "
                        "answer is usually boring: match the design "
                        "to the life you actually live, keep the "
                        "receipt of your reasoning, and revisit only "
                        "when your routine genuinely changes."),
        Scene(kind="chapter", heading="What this teaches about software",
              chapter="Bridge to coding",
              body=_bullet(topic.bridge, 14), bullets=chips,
              narration=f"{_sentence(topic.bridge)} That connection "
                        "is deliberate on this channel. Everyday tech "
                        "runs on the same ideas as the code in our "
                        "coding lessons: inputs, constraints, queues, "
                        "caches, tradeoffs, and failure modes. "
                        "Understanding the device in your pocket is a "
                        "genuine first step toward understanding the "
                        "software inside it, and then toward writing "
                        "software yourself."),
        Scene(kind="recap", heading="Simple checklist",
              chapter="Checklist", bullets=tuple(lesson.checklist),
              narration="Steal this checklist. "
                        + " ".join(
                            f"{i + 1}: {_complete_phrase(item)}."
                            for i, item in enumerate(lesson.checklist))
                        + " And remember the decision rule from the "
                          "tradeoff chapter: choose by the cost you "
                          "feel most often, not by the headline "
                          "feature. Four checks, run calmly, beat "
                          "guessing every time."),
        Scene(kind="exercise", heading="Try this today",
              chapter="Exercise",
              body="Observe the chain, change one condition, compare.",
              narration="Your exercise takes five minutes and needs "
                        "nothing new. Watch for the behaviour in "
                        "ordinary use today, name which step of the "
                        f"chain you are seeing — {labels[0].lower()}, "
                        f"{labels[1].lower()}, or {labels[2].lower()} "
                        "— then change exactly one condition and "
                        "observe again. Write down what surprised "
                        "you in one sentence. That note is a working "
                        "mental model, and it will still be useful "
                        "when the next device behaves strangely."),
        Scene(kind="cta", heading="The payoff", chapter="Payoff",
              bullets=chips,
              narration="Everyday tech and coding share the same "
                        "tradeoffs. Thank you for learning with me. "
                        "If this made everyday tech click, subscribe "
                        "to ScaleWithTech for Tech Curiosity, "
                        "Explained and our coding lessons — the "
                        "next lesson builds directly on this one. "
                        + _comment_choice(_chip_labels(chips), 4)[:-1]
                        + ": which beat surprised you most? More "
                        f"lessons at {WEBSITE}. Daily Shorts on "
                        "Instagram: scalewithtech.daily."),
    ]
    return Script(format="long", topic_slug=topic.slug,
                  title=angle_title(topic, angle), scenes=scenes,
                  source="curated", angle=angle, cycle=cycle,
                  duration_tier="standard")


def build_short(topic: Topic, angle: str = "core", cycle: int = 0) -> Script:
    """Myth-first hook, numbered beats, bad -> fix, recap, CTA.

    Opens "My precious viewers." then states the false belief
    ("MYTH. <belief> Wrong.") and one stakes sentence — never a
    preview of a later point (sample23); points run 1, 2, 3.
    Target 100-112 words at Kokoro
    am_echo speed 0.94 (~140 speech-wpm + expressive pauses) to
    land ~46-52s, inside the tight 42-55s target (55-60 warns,
    >=60 hard-fails, no 50s floor). Recap is one brief decision
    sentence; CTA thanks viewers and labels Comment 1/2/3
    meanings. On-screen bodies are short complete phrases.
    """
    if getattr(topic, "content_kind", "coding") == "curiosity":
        return build_curiosity_short(topic, angle=angle, cycle=cycle)
    lesson = _lesson_for(topic)
    spec = angle_spec(angle)
    belief = _false_belief(lesson)
    # Recap/hook chips use checklist takeaways: complete imperative
    # phrases, not first-five-words fragments of mechanism sentences.
    chip_source = (lesson.checklist[:3] if len(lesson.checklist) >= 3
                   else [_chip_label(pt) for pt in lesson.points[:3]])
    chips = tuple(f"{i + 1} · {_bullet(text, 7)}"
                  for i, text in enumerate(chip_source))
    # Canonical hooks often restate the belief ("data looks fresh,
    # but cache serves stale"); speaking both wastes the word budget
    # and forced trims that degraded code/trap narration.
    hook_claim = "" if (_similar(lesson.hook, belief) >= 0.35
                        or any(_similar(lesson.hook, pt) >= 0.35
                               for pt in lesson.points[:3])) \
        else lesson.hook

    def _claim(limit: int) -> str:
        if not hook_claim:
            return ""
        sentence = _complete_point_sentence(hook_claim, limit)
        # Compression returns the full sentence when no clause fits;
        # an over-long claim is omitted, not spoken in full.
        return sentence + " " if len(sentence.split()) <= limit + 4 \
            else ""
    # Hook = greeting + myth + stakes only (sample23). Core angle:
    # an authored stakes sentence from problem/example/hook/fact
    # material, echoing neither the myth/claim nor point 3. Other
    # angles use their angle opener as the stakes framing, which
    # also keeps a returning topic's hook distinct per angle (the
    # old angle tag on the point-3 preview did that job).
    _stakes_avoid = (
        belief, _claim(8).strip(),
        lesson.points[2] if len(lesson.points) > 2 else "",
        chip_source[2] if len(chip_source) > 2 else "")
    _stakes_later = (*lesson.pitfalls, lesson.payoff, lesson.fact,
                     *lesson.points[:2])
    _stakes_pool = (lesson.problem, lesson.example, lesson.hook,
                    lesson.payoff, lesson.fact, *lesson.pitfalls)
    _stakes_context = f"{topic.title} {lesson.name}"
    if angle != "core" and spec.get("opener"):
        stakes = spec["opener"].strip()
    else:
        stakes = _hook_stakes(
            _stakes_pool, avoid=_stakes_avoid,
            spoken_later=_stakes_later, target=8,
            context=_stakes_context,
            fallback=_coding_stakes_fallback(
                lesson.name, topic.slug + angle))
    stakes_short = _hook_stakes(
        _stakes_pool, avoid=_stakes_avoid,
        spoken_later=_stakes_later, target=6,
        context=_stakes_context,
        fallback="Production users feel that mistake first.")
    if len(stakes_short.split()) >= len(stakes.split()):
        stakes_short = "Production users feel that mistake first."
    scenes: list[Scene] = [Scene(
        kind="hook", heading="MYTH.",
        body=f"False belief: {belief}",
        narration=f"{WARM_INTRO}MYTH. {belief} Wrong. " + _claim(8)
                  + stakes,
        bullets=chips,
    )]
    leads = ("One. ", "Two. ", "Three. ")
    for i, point in enumerate(lesson.points[:3]):
        # Heading from the point itself: checklist chips are
        # takeaways in checklist order, not labels for mechanism
        # point i, so chip headings mismatched narration and
        # failed grounding QA (sample22 class, coding included).
        heading = _point_heading(point)
        scenes.append(Scene(
            kind="point", heading=f"{i + 1}. {heading}",
            chapter=f"{i + 1}. {heading}",
            body=_sentence(point),
            narration=leads[i] + _dense_point(
                point, 13, f"{topic.title} {heading}"),
            bullets=(f"{i + 1} / 3",)))
    if lesson.bad_code:
        bad_lang = _bad_language(lesson.bad_code)
        scenes.append(Scene(
            kind="code", heading="✗ Bad: the mistake", body="bad_code",
            chapter="Bad example", code=lesson.bad_code,
            language=bad_lang, filename=_code_filename(
                lesson, topic, bad_lang),
            bullets=("bad_code",),
            narration="Bad: " + _bullet(
                          lesson.pitfalls[0] if lesson.pitfalls else
                          lesson.hook, 8) + "."))
    if lesson.code:
        walk = lesson.walkthrough[0] if lesson.walkthrough else ""
        scenes.append(Scene(
            kind="code", heading="✓ Fix: the mechanism", body="fix_code",
            chapter="The fix", code=lesson.code,
            language=lesson.language, filename=_code_filename(
                lesson, topic, lesson.language),
            bullets=("fix_code",),
            narration="Fix: " + _complete_point_sentence(walk, 11)))
    else:
        fact_text = lesson.fact
        if any(_similar(fact_text, pt) >= 0.35
               for pt in lesson.points[:3]):
            fact_text = next(
                (c for c in [*lesson.points[3:], *lesson.checklist[3:],
                             lesson.payoff]
                 if all(_similar(c, pt) < 0.35
                        for pt in lesson.points[:3])),
                "Verify the behaviour users see before shipping.")
        scenes.append(Scene(
            kind="fact", heading="Worth knowing",
            body=_bullet(fact_text, 10),
            narration=_complete_point_sentence(fact_text, 12)))
    spoken = tuple(sentence for scene in scenes
                   for sentence in _sentences(scene.narration))
    trap_source, trap_sentence = _trap_for_short(lesson, belief, spoken)
    if re.match(r"^[A-Z][a-z]+ing\b", trap_sentence):
        trap_sentence = ("Avoid " + trap_sentence[:1].lower()
                         + trap_sentence[1:])
    scenes.append(Scene(
        kind="pitfall", heading="The trap",
        body=_bullet(trap_source, 11),
        narration="Trap. " + _complete_point_sentence(
            trap_sentence, 12)))
    short_name = " ".join(
        lesson.name.split(":")[0].split(",")[0].split()[:3])
    short_name = re.sub(r"\s+(?:for|with|and|of|the)$", "", short_name)
    _decision_taught = sum(
        "choose" in pt.lower() and "when" in pt.lower()
        for pt in lesson.points[:3]) >= 1 and any(
        "simpler" in pt.lower() for pt in lesson.points[:3])
    if angle == "comparison" and _decision_taught:
        recap_text = ("Simpler path otherwise, when measured cost "
                      "buys nothing.")
    elif angle == "comparison" and not (
            lesson.canonical is not None and sum(
                "choose" in pt.lower() and "when" in pt.lower()
                for pt in lesson.points[:3]) >= 2):
        # Name both title options when the title offers a choice
        # ("JWTs vs Session Cookies"), else the lesson vs simpler.
        head = re.split(r"[:—-]", topic.title, maxsplit=1)[0]
        options = []
        if re.search(r"\bor\b|\bvs\.?\b", head, re.IGNORECASE):
            for part in re.split(r",|\bor\b|\bvs\.?\b", head,
                                 flags=re.IGNORECASE):
                words = [w for w in re.findall(
                    r"[A-Za-z][A-Za-z0-9+#.-]*", part)
                    if w.lower() not in {"the", "a", "an", "what",
                                         "which", "how", "why"}]
                if words:
                    options.append(words[-1])
        if len(options) >= 2:
            recap_text = (
                f"Choose {options[0]} when correctness matters "
                f"most; choose {options[1].lower()} otherwise.")
        else:
            recap_text = (
                f"Choose {' '.join(short_name.split()[:2])} when "
                "correctness matters most; simpler path otherwise.")
    else:
        recap_text = _sentences(lesson.payoff)[0]
    scenes.append(Scene(
        kind="recap", heading="Recap", bullets=chips,
        narration=_brief_bridge(recap_text, 12, require_coding=False) if angle != "comparison" else _complete_point_sentence(recap_text, 12)))
    scenes.append(Scene(
        kind="cta", heading="Subscribe to ScaleWithTech",
        body=WEBSITE,
        bullets=chips,
        narration=_short_cta(chips)))
    script = Script(format="short", topic_slug=topic.slug,
                    title=angle_title(topic, angle), scenes=scenes,
                    source="curated", angle=angle, cycle=cycle)
    # Trim to <=112: clause-complete point trims first, then
    # trap/recap/code/hook/CTA labels. Teaching stays dense.
    cap = 16
    while script.word_count > 112 and cap > 10:
        cap -= 1
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            candidate = leads[i] + _complete_point_sentence(
                lesson.points[i], cap)
            # Trim must stay grounded in its heading/title (a
            # consequence-only clause strands the mechanism).
            if (is_complete_point(candidate)
                    and content_words(candidate) & content_words(
                        f"{script.title} {scene.heading}")
                    and len(candidate.split()) < len(scene.narration.split())):
                scene.narration = candidate
    if script.word_count > 112:
        pitfall = next(sc for sc in scenes if sc.kind == "pitfall")
        trimmed = _complete_point_sentence(trap_source, 11)
        # Never trim the trap back into the hook's belief sentence.
        if _similar(trimmed, belief) < 0.75:
            pitfall.narration = "Trap. " + trimmed
    if script.word_count > 112:
        recap = next(sc for sc in scenes if sc.kind == "recap")
        if angle != "comparison":
            recap.narration = _complete_point_sentence(recap_text, 12)
        else:
            recap.narration = _sentence(recap_text)
    if script.word_count > 112:
        # Shorten CTA labels/thanks before removing scenes; CTA
        # bullets still carry the full chip meanings.
        cta = next(sc for sc in scenes if sc.kind == "cta")
        cta.narration = (
            "Thank you. "
            + _comment_choice(_chip_labels(chips), limit=2)
            + f" Subscribe on YouTube. {WEBSITE}. "
              "Instagram: scalewithtech.daily.")
    if script.word_count > 112 and lesson.code:
        fix = [sc for sc in scenes if sc.kind == "code"][-1]
        walk = lesson.walkthrough[0] if lesson.walkthrough else ""
        fix.narration = "Fix: " + _complete_point_sentence(walk, 11)
    if script.word_count > 112:
        hook = scenes[0]
        hook.narration = (f"{WARM_INTRO}MYTH. {belief} Wrong. "
                          + _claim(7) + stakes)
    if script.word_count > 112:
        hook = scenes[0]
        hook.narration = (f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 9)} "
                          "Wrong. " + _claim(6) + stakes)
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        trap_scene.narration = "Trap. " + _complete_point_sentence(
            trap_sentence, 11)
        recap_scene = next(sc for sc in scenes if sc.kind == "recap")
        if angle != "comparison":
            recap_scene.narration = _complete_point_sentence(
                recap_text, 10)
    if script.word_count > 112:
        # Shorten the bad-code narration before ever removing the
        # bad->fix contrast scene (premium structure).
        for sc in scenes:
            if sc.kind == "code" and sc.body == "bad_code":
                sc.narration = "Bad: " + _bullet(
                    lesson.pitfalls[0] if lesson.pitfalls else
                    lesson.hook, 5) + "."
    if script.word_count > 112:
        for sc in scenes:
            if sc.kind == "code" and sc.body != "bad_code":
                walk = lesson.walkthrough[0] if lesson.walkthrough else ""
                sc.narration = "Fix: " + _complete_point_sentence(walk, 9)
    if script.word_count > 112:
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            candidate = leads[i] + _complete_point_sentence(
                lesson.points[i], 12)
            if (is_complete_point(candidate)
                    and content_words(candidate) & content_words(
                        f"{script.title} {scene.heading}")
                    and len(candidate.split())
                    < len(scene.narration.split())):
                scene.narration = candidate
    if script.word_count > 112:
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 8)} Wrong. "
            + _claim(5) + stakes)
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            candidate = leads[i] + _complete_point_sentence(
                lesson.points[i], 11)
            if (is_complete_point(candidate)
                    and content_words(candidate) & content_words(
                        f"{script.title} {scene.heading}")
                    and len(candidate.split())
                    < len(scene.narration.split())):
                scene.narration = candidate
    if script.word_count > 112:
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        trap_scene.narration = "Trap. " + _complete_point_sentence(
            trap_sentence, 8)
        for sc in scenes:
            if sc.kind == "code" and sc.body != "bad_code":
                walk = lesson.walkthrough[0] if lesson.walkthrough else ""
                sc.narration = "Fix: " + _complete_point_sentence(walk, 8)
    if script.word_count > 112:
        fact_scenes = [sc for sc in scenes if sc.kind == "fact"]
        if fact_scenes:
            scenes.remove(fact_scenes[0])
    if script.word_count > 112:
        for sc in scenes:
            if sc.kind == "code" and sc.body != "bad_code":
                sc.narration = ("Fix: " + _bullet(lesson.checklist[0], 6)
                                + ".") if lesson.checklist else sc.narration
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        if len(trap_scene.narration.split()) > 10:
            trap_scene.narration = (
                "Trap. " + _complete_point_sentence(trap_sentence, 7))
    if script.word_count > 112:
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 7)} Wrong. "
            + _claim(4) + stakes)
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        trap_scene.narration = ("Trap. " +
            _complete_point_sentence(trap_sentence, 6))
    if script.word_count > 112:
        # Last-resort trims that keep complete sentences: shorter
        # stakes, recap, points and trap (word band still wins).
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 7)} Wrong. "
            + _claim(4) + stakes_short)
        recap_scene = next(sc for sc in scenes if sc.kind == "recap")
        recap_scene.narration = _complete_point_sentence(
            recap_text, 9 if angle != "comparison" else 10)
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            candidate = leads[i] + _complete_point_sentence(
                lesson.points[i], 10)
            if (is_complete_point(candidate)
                    and content_words(candidate) & content_words(
                        f"{script.title} {scene.heading}")
                    and len(candidate.split())
                    < len(scene.narration.split())):
                scene.narration = candidate
    if script.word_count > 112:
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        trap_scene.narration = ("Trap. " +
            _complete_point_sentence(trap_sentence, 6))
        fact_scenes = [sc for sc in scenes if sc.kind == "fact"]
        if fact_scenes:
            scenes.remove(fact_scenes[0])
    if script.word_count > 112:
        for sc in scenes:
            if sc.kind == "code" and sc.body != "bad_code":
                walk = lesson.walkthrough[0] if lesson.walkthrough else ""
                sc.narration = "Fix: " + _complete_point_sentence(
                    walk, 6)
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 6)} Wrong. "
            + _claim(3) + stakes_short)
    if script.word_count > 112:
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. {_complete_point_sentence(belief, 6)} Wrong. "
            + stakes_short)
        recap_scene = next(sc for sc in scenes if sc.kind == "recap")
        if angle != "comparison":
            recap_scene.narration = _complete_point_sentence(
                recap_text, 7)
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        trap_scene.narration = ("Trap. " +
            _complete_point_sentence(trap_sentence, 5))
        for i, scene in enumerate(
                [sc for sc in scenes if sc.kind == "point"]):
            candidate = leads[i] + _complete_point_sentence(
                lesson.points[i], 9)
            if (is_complete_point(candidate)
                    and content_words(candidate) & content_words(
                        f"{script.title} {scene.heading}")
                    and len(candidate.split())
                    < len(scene.narration.split())):
                scene.narration = candidate
    # Trap caps can strip the consequence tail that separated the
    # trap from point 1, recreating a repeated sentence (evergreen
    # guardrails/server-actions). Restore a distinct trap sentence.
    _trap_scene = next((sc for sc in scenes if sc.kind == "pitfall"),
                       None)
    if _trap_scene is not None:
        _point_said = [sent for sc in scenes if sc.kind == "point"
                       for sent in _sentences(sc.narration)]
        if any(_similar(_trap_scene.narration, said) >= 0.35
               for said in _point_said if len(said.split()) >= 5):
            _trap_scene.narration = (
                "Trap. That assumption breaks in production, "
                "silently, until real users report it.")
    # Pad only below the 100-word / 42s floor, with authored
    # fact/pitfall/example material — never Remember recap repeats
    # (sample22: denser, not filler; recap stays one sentence).
    def _needs_pad() -> bool:
        return (script.word_count < 100
                or script.estimated_seconds() < 42)

    if _needs_pad():
        fact_sentence = _complete_point_sentence(
            lesson.fact, max(8, 108 - script.word_count))
        if (not _already_spoken(scenes, fact_sentence)
                and script.word_count + len(fact_sentence.split()) <= 112):
            scenes.insert(len(scenes) - 2, Scene(
                kind="fact", heading="Worth knowing",
                body=_bullet(lesson.fact, 10),
                narration=fact_sentence))
    if _needs_pad():
        pitfall_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        for extra in [*lesson.pitfalls[1:], lesson.example,
                      *lesson.points[3:]]:
            extra_sentence = _complete_point_sentence(
                extra, max(8, 108 - script.word_count))
            if (not _already_spoken(scenes, extra_sentence)
                    and script.word_count
                    + len(extra_sentence.split()) <= 112):
                pitfall_scene.narration += " " + extra_sentence
                break
    if _needs_pad():
        fact_scene = next((sc for sc in scenes
                           if sc.kind == "fact"), None)
        for extra in [lesson.example, *lesson.checklist,
                      _sentences(lesson.payoff)[0]]:
            extra_sentence = _complete_point_sentence(
                extra, max(8, 108 - script.word_count))
            if (_already_spoken(scenes, extra_sentence)
                    or script.word_count
                    + len(extra_sentence.split()) > 112):
                continue
            if fact_scene is None:
                scenes.insert(len(scenes) - 2, Scene(
                    kind="fact", heading="Worth knowing",
                    body=_bullet(extra, 10),
                    narration=extra_sentence))
            else:
                fact_scene.narration += " " + extra_sentence
            break
    if ("why" in script.title.lower()
            and not re.search(
                r"\b(?:because|therefore|so|makes|causes)\b|"
                r"that is why", script.narration.lower())):
        # Cause folded into the one recap sentence.
        recap = next(sc for sc in scenes if sc.kind == "recap")
        if script.word_count + 3 > 112:
            removable = [sc for sc in scenes
                         if sc.kind in {"fact"}
                         or (sc.kind == "code" and sc.body == "bad_code")]
            if removable:
                scenes.remove(removable[0])
        recap.narration = ("That is why " + _lower_first(
            recap.narration))
    if script.word_count > 112:
        # Final guard: shorten recap, then CTA labels, never by
        # repeating points or dropping the thank-you/labels.
        recap = next(sc for sc in scenes if sc.kind == "recap")
        if angle != "comparison":
            recap.narration = _complete_point_sentence(recap_text, 9)
    if script.word_count > 112:
        cta = next(sc for sc in scenes if sc.kind == "cta")
        cta.narration = (
            "Thank you. "
            + _comment_choice(_chip_labels(chips), limit=2)
            + f" Subscribe on YouTube. {WEBSITE}. "
              "Instagram: scalewithtech.daily.")
    if script.word_count > 112:
        # Last-resort denser trims before removing any scene:
        # fix walkthrough, trap and recap to their clause cores.
        for sc in scenes:
            if sc.kind == "code" and sc.body != "bad_code":
                walk = lesson.walkthrough[0] if lesson.walkthrough else ""
                candidate = "Fix: " + _complete_point_sentence(walk, 9)
                if len(candidate.split()) < len(sc.narration.split()):
                    sc.narration = candidate
        trap_scene = next(sc for sc in scenes if sc.kind == "pitfall")
        candidate = "Trap. " + _complete_point_sentence(
            trap_sentence, 8)
        if len(candidate.split()) < len(trap_scene.narration.split()):
            trap_scene.narration = candidate
    if script.word_count > 112:
        bad_scenes = [sc for sc in scenes
                      if sc.kind == "code" and sc.body == "bad_code"]
        if bad_scenes and script.word_count - bad_scenes[0].words >= 100:
            scenes.remove(bad_scenes[0])
    if script.word_count > 112:
        # Last resort: terse complete stakes before teaching words.
        scenes[0].narration = (
            f"{WARM_INTRO}MYTH. "
            f"{_complete_point_sentence(belief, 7)} Wrong. "
            "Users feel it first.")
    return script


def _dedupe_scene_sentences(scenes: list[Scene]) -> None:
    """Remove exact/near-duplicate sentences from later scenes.

    Long lessons reuse fact/pitfall/checklist material in several
    chapters; speaking the same sentence twice is the long-form
    version of the 3/10 review's one-definition complaint.
    """
    seen: list[str] = []
    for scene in scenes:
        kept: list[str] = []
        for pos, sentence in enumerate(_sentences(scene.narration)):
            if scene.kind == "point" and pos == 0:
                kept.append(sentence)
                if len(sentence.split()) >= 6:
                    seen.append(sentence)
                continue
            if len(sentence.split()) >= 6 and any(
                    _similar(sentence, prev) >= 0.72 for prev in seen):
                continue
            kept.append(sentence)
            if len(sentence.split()) >= 6:
                seen.append(sentence)
        if kept:
            scene.narration = " ".join(kept)


def build_long(topic: Topic, angle: str = "core", cycle: int = 0) -> Script:
    if getattr(topic, "content_kind", "coding") == "curiosity":
        return build_curiosity_long(topic, angle=angle, cycle=cycle)
    lesson = _lesson_for(topic)
    spec = angle_spec(angle)
    seed = _seed_int(topic.slug + angle) + cycle * 7
    word = hook_word(angle, topic.slug + str(cycle))
    chip_source = (lesson.checklist[:3] if len(lesson.checklist) >= 3
                   else [_chip_label(pt) for pt in lesson.points[:3]])
    chips = tuple(f"{i + 1} · {_bullet(text, 7)}"
                  for i, text in enumerate(chip_source))
    hook_text = lesson.hook
    if any(_similar(hook_text, pt) >= 0.35
           for pt in lesson.points[:3]):
        # Evergreen hook = definition = point 1; state the false
        # belief instead so hook and point do not repeat.
        hook_text = _false_belief(lesson) + " Wrong."
    # Hook = greeting + hook word + claim/myth + stakes only
    # (sample23); no preview of point 3 before points 1, 2, 3.
    stakes = _hook_stakes(
        (lesson.problem, lesson.example, lesson.payoff,
         lesson.fact, *lesson.pitfalls),
        avoid=(hook_text,
               lesson.points[2] if len(lesson.points) > 2 else "",
               chip_source[2] if len(chip_source) > 2 else ""),
        spoken_later=(lesson.problem, lesson.example,
                      *lesson.pitfalls, lesson.fact, lesson.payoff),
        target=11, context=f"{topic.title} {lesson.name}",
        fallback=_coding_stakes_fallback(
            lesson.name, topic.slug + angle))
    scenes: list[Scene] = [
        Scene(kind="hook", heading=word,
              body=angle_title(topic, angle), chapter="Introduction",
              narration=f"{WARM_INTRO_LONG}{word} " + hook_text
              + f" {stakes}",
              bullets=chips),
        Scene(kind="chapter", heading="The problem", chapter="The problem",
              body=_bullet(lesson.problem, 14),
              bullets=tuple(_bullet(p, 8) for p in lesson.pitfalls[:3]),
              narration=spec["frame"] + " " + lesson.problem
              + " No error message saves you here. The system keeps "
                "answering, confidently, and the wrongness compounds "
                "quietly until a user, an auditor, or an incident report "
                "does the detection work your design should have done."),
        Scene(kind="diagram", heading="A concrete case",
              chapter="A concrete case",
              body=_bullet(lesson.example, 14),
              bullets=tuple(lesson.checklist[:3]),
              narration=lesson.example
              + " Hold onto that picture. Every mechanism step that "
                "follows exists to make this exact case behave "
                "predictably, including on the day the data stops being "
                "polite."),
    ]
    elaborations = list(_ELABORATIONS)
    offset = seed % len(elaborations)
    elaborations = elaborations[offset:] + elaborations[:offset]
    for i, point in enumerate(lesson.points[:4]):
        moves = elaborations[i * 5:(i + 1) * 5]
        narration = _sentence(point) + " " + " ".join(
            m.format(name=lesson.name) for m in moves)
        scenes.append(Scene(
            kind="point",
            heading=f"{i + 1}. {_point_heading(point)}",
            chapter=f"{i + 1}. {_point_heading(point)}",
            body=_sentence(point),
            narration=narration,
            bullets=(f"{i + 1} / {min(len(lesson.points), 4)}",)))
    if lesson.bad_code:
        scenes.append(Scene(
            kind="code", heading="✗ Bad: the mistake in code",
            body="bad_code", chapter="Bad example",
            code=lesson.bad_code,
            language=_bad_language(lesson.bad_code),
            filename=_code_filename(lesson, topic,
                                    _bad_language(lesson.bad_code)),
            bullets=("bad_code",),
            narration="First, the bad version. "
                      "Spot the exact line where the guarantee "
                        "breaks: it passes the demo, then fails on "
                        "real data, real timing, or the second attempt."))
    if lesson.code:
        walk = " ".join(lesson.walkthrough)
        scenes.append(Scene(
            kind="code", heading="✓ Fix: code walkthrough",
            body="fix_code",
            chapter="Code walkthrough", code=lesson.code,
            language=lesson.language,
            filename=_code_filename(lesson, topic, lesson.language),
            bullets=("fix_code",),
            narration="Now the relevant code. " + walk
            + " Predict before you run: change one input, say the output "
              "out loud, then check. Prediction is where learning happens."))
        canonical = lesson.canonical
        if canonical is not None and canonical.extra_code:
            scenes.append(Scene(
                kind="code", heading=canonical.extra_heading,
                chapter=canonical.extra_heading,
                code=canonical.extra_code,
                language=canonical.extra_language,
                filename=_code_filename(lesson, topic,
                                        canonical.extra_language),
                narration="One more piece underneath. This is the "
                          "supporting structure that makes the main code "
                          "fast and correct at real scale, and skipping "
                          "it is how demos pass while production crawls. "
                          "Verify it exists in every environment, not "
                          "just the one on a laptop."))
    # Mid-video re-hook near 50% runtime: curiosity gap + chapter tease.
    total_words = sum(sc.words for sc in scenes) or 1
    running, insert_at = 0, len(scenes)
    for idx, scene in enumerate(scenes):
        running += scene.words
        if running >= total_words * 0.45:
            insert_at = idx + 1
            break
    scenes.insert(insert_at, Scene(
        kind="chapter", heading="Still with me?", chapter="Re-hook",
        body=_bullet(lesson.pitfalls[0], 12),
        bullets=chips,
        narration="Halfway. The mechanism is on the table — now the "
                  "expensive part. The trap coming up in the pitfalls "
                  "chapter is the one that survives code review, and "
                  "the checklist at the end is how teams stop shipping "
                  "it. Stay for both; they are the difference between "
                  "knowing this and using it under pressure."))
    scenes += [
        Scene(kind="pitfall", heading="Pitfalls that bite",
              chapter="Pitfalls", body=" ".join(lesson.pitfalls),
              bullets=tuple(_bullet(p, 9) for p in lesson.pitfalls[:3]),
              narration=spec["pitfall_lead"]
              + " ".join(lesson.pitfalls)
              + " Each of these survives code review because it looks "
                "reasonable at a glance. The defence is boring and "
                "effective: make the behaviour explicit, test the "
                "failure shape, and name the assumption in the code."),
        Scene(kind="fact", heading="Worth knowing", chapter="Context",
              body=lesson.fact,
              narration="Some context worth knowing. " + lesson.fact
              + " Knowing where an idea came from tells you which problem "
                "it was solving, and therefore when it is the wrong tool "
                "for the problem in front of you today."),
        Scene(kind="recap", heading="Best-practice checklist",
              chapter="Checklist", bullets=tuple(lesson.checklist),
              narration="Steal this checklist. "
              + " ".join(f"{i + 1}: {_complete_phrase(item)}."
                         for i, item in enumerate(lesson.checklist))
              + " Four checks, run before shipping, every time, until "
                "they are reflex rather than paperwork."),
        Scene(kind="exercise", heading="Try this today",
              chapter="Exercise",
              body="Rebuild the example, then break it on purpose.",
              narration=f"Your exercise takes fifteen minutes. Rebuild "
                        f"the {lesson.name} example without looking, then "
                        f"break it deliberately: feed the edge case, "
                        f"force the retry, remove the safeguard. Write "
                        f"down what surprised you, in your own words. "
                        f"That note is worth more than rewatching any "
                        f"lesson three times."),
        Scene(kind="cta", heading="The payoff", chapter="Payoff",
              bullets=chips,
              narration=lesson.payoff
              + " Thank you for learning with me. "
                f"If this made the mechanism click, subscribe to "
                f"ScaleWithTech for {series_for(topic.category)} — the "
                f"next lesson builds directly on this one, and it "
                f"starts with the edge case most teams get wrong. "
                + _comment_choice(_chip_labels(chips), 4)[:-1]
                + ": which beat should get its own deep dive next? "
                f"More lessons at {WEBSITE}. "
                f"Daily Shorts on Instagram: scalewithtech.daily."),
    ]
    tier = duration_tier_for(topic, angle, cycle)
    if tier == "deep":
        # Lengthy concept: extra substantive scenes (worked trace,
        # trade-offs, failure modes) grounded in the lesson, taking
        # the episode to 12-20 minutes. Never padded filler.
        deep_scenes = [
            Scene(kind="diagram", heading="Worked example, step by step",
                  chapter="Worked example",
                  body=_bullet(lesson.example, 14),
                  bullets=tuple(lesson.checklist[:3]),
                  narration="Let us trace the concrete case slowly, "
                            "step by step, without rushing the "
                            "boundaries. Start from the input on "
                            "screen, apply the mechanism once, and "
                            "watch exactly what changes and what stays "
                            "put. Then run the awkward variation: the "
                            "empty case, the duplicate, the retry. "
                            "Notice where the mechanism earns its "
                              "keep: not on the happy path, where "
                              "everything works anyway, but at the "
                              "boundary where inputs stop being polite. "
                              "Trace one more variation in your head "
                              "before we continue; prediction, checked "
                              "calmly, is the deepest form of practice."),
            Scene(kind="point",
                  heading="5. Trade-offs in production",
                  chapter="5. Trade-offs",
                  body="Every mechanism costs something; name the price.",
                  bullets=("5 / 5",),
                  narration=f"Five. Trade-offs in production. "
                            f"{lesson.name} is not free: it costs "
                            f"complexity, operational attention, and "
                            f"sometimes latency or storage. The senior "
                            f"question is never whether a technique is "
                            f"good in the abstract, but whether its "
                            f"price is worth paying for your traffic, "
                            f"your team, and your failure budget. "
                            f"Measure before and after, write the "
                            f"decision down, and revisit it when the "
                            f"numbers change. Calm engineering is "
                            f"mostly honest accounting."),
            Scene(kind="chapter", heading="Failure modes, calmly",
                  chapter="Failure modes",
                  body=_bullet(lesson.pitfalls[0], 12),
                  bullets=tuple(_bullet(p, 8)
                                for p in lesson.pitfalls[:3]),
                  narration="Failure modes, calmly. The pitfalls on "
                            "screen are the ones that survive code "
                            "review, so treat each as a rehearsal rather "
                            "than a warning label. "
                            "For each one, ask three questions: how "
                              "would we notice, how would we recover, "
                              "and how would we prove it cannot recur? "
                              "Observability, rollback and a regression "
                              "test turn incidents into tuition instead "
                              "of trauma."),
        ]
        insert_at = next((i for i, sc in enumerate(scenes)
                          if sc.kind == "recap"), len(scenes) - 2)
        scenes[insert_at:insert_at] = deep_scenes
        _adjust_long(scenes, lesson, seed, floor=1950, ceil=2350)
    else:
        _adjust_long(scenes, lesson, seed)
    if angle == "comparison":
        recap = next((sc for sc in scenes if sc.kind == "recap"), None)
        if recap is not None and "simpler path otherwise" not in recap.narration:
            short_name = " ".join(
                lesson.name.split(":")[0].split(",")[0].split()[:3])
            recap.narration += (
                f" Choose {short_name} when correctness under real "
                "traffic matters more than simplicity; simpler path "
                "otherwise.")
    _dedupe_scene_sentences(scenes)
    long_script = Script(format="long", topic_slug=topic.slug,
                         title=angle_title(topic, angle), scenes=scenes,
                         source="curated", angle=angle, cycle=cycle,
                         duration_tier=tier)
    if tier == "standard":
        recap = next((sc for sc in scenes if sc.kind == "recap"), None)
        for extra in (
                " Verify the behaviour users actually see, and "
                "measure the result under real traffic.",
                " Compare the behaviour before and after the change, "
                "then keep the rollback path ready.",
                " Log failures with enough context to reproduce the "
                "problem without guessing."):
            if recap is not None and long_script.word_count < 1420:
                recap.narration += extra
    return long_script



# ---------------------------------------------------------------------------
# Coding-demo long-form (demos.py): write code from scratch, then run it.
#
# Calm pacing invariant: demos target 10-12 minutes (deep demos
# 12-20), code types at readable speed in the renderer, output scenes
# hold, and narration leaves breathing room. Length comes from real
# explanation — block walkthroughs, output reading, edge cases — never
# padding. Subscribe CTA is warm, not pushy.

DEEP_DEMO_SLUGS = frozenset({
    "demo-website-authentication", "demo-jwt-from-scratch",
    "demo-express-rest-api", "demo-react-hooks-state-effect",
    "demo-pagination-api", "demo-rate-limiter",
    "demo-password-hashing", "demo-fetch-api-crud",
})

_DEEP_CATEGORIES = frozenset({
    "System Design", "Databases", "Security", "Backend",
    "DevOps & Cloud", "APIs",
})


def duration_tier_for(topic: Topic, angle: str = "core",
                      cycle: int = 0) -> str:
    """Tiered long duration by concept complexity (never padded).

    standard ~9-12 min; deep 12-20 min for lengthy concepts and the
    meatier coding demos. Deterministic per episode.
    """
    from .demos import get_demo
    if get_demo(topic.slug) is not None:
        return "deep" if topic.slug in DEEP_DEMO_SLUGS else "standard"
    lesson = _lesson_for(topic)
    if lesson.canonical is not None and lesson.canonical.extra_code:
        return "deep"
    if topic.category in _DEEP_CATEGORIES:
        seed = _seed_int(topic.slug + angle) + cycle * 7
        return "deep" if seed % 2 == 0 else "standard"
    return "standard"


def _demo_identifiers(code: str, limit: int = 3) -> list[str]:
    names = []
    for name in re.findall(r"(?:function|const|let|class)\s+([A-Za-z_$][\w$]*)",
                           code):
        if name not in names:
            names.append(name)
    return names[:limit]



def _demo_line_walk(block, step: int = 0) -> str:
    """Plain-words walk through a block's significant lines.

    Substantive length: each sentence teaches what that line does in
    this specific block, so deep demos earn their minutes.
    """
    templates = (
        "Look at {what}: it {does}, and everything after it depends "
        "on that being right.",
        "Notice {what} next — it {does}, quietly, every single time "
        "this code runs.",
        "Then {what} {does}; pause on that, because small lines "
        "carry big guarantees.",
        "Watch {what} here: it {does}, which is exactly the "
        "behaviour we planned for this step.",
        "And {what} {does}, completing this piece of the build "
        "before we move on together.",
        "Finally in this block, {what} {does} — re-read it once "
        "slowly and it will stick.",
        "Breathe here, because {what} {does}, and that calm little "
        "guarantee protects the steps ahead.",
        "Here is a quiet hero: {what} {does} without drama, "
        "exactly as good infrastructure should.",
        "Say it plainly and {what} {does}, which means the code "
        "is doing its job.",
        "One more look at {what} — it {does}, which is why the "
        "output later will not surprise us.",
        "Gently now: {what} {does}, and naming that clearly is "
        "half of debugging it later.",
        "This is the line to remember from this step: {what} "
        "{does}, reliably, every run.",
    )
    sentences = []
    for line in block.code.splitlines():
        text = line.strip()
        if not text or text in ("}", "});", ")", "];", "};"):
            continue
        m = re.match(r"(?:async\s+)?function\s+([A-Za-z_$][\w$]*)", text)
        if m:
            what, does = f"the function {m.group(1)}", \
                ("packages one clear responsibility behind a name",
                 "gives this behaviour a name we can call and test",
                 "turns a sequence of steps into one reusable idea")[len(sentences) % 3]
        elif m := re.match(r"(?:const|let)\s+([A-Za-z_$][\w$]*)", text):
            what, does = f"the value {m.group(1)}", \
                ("holds state the rest of the block can trust",
                 "remembers a value so later lines stay simple",
                 "anchors the data this step is responsible for")[len(sentences) % 3]
        elif text.startswith("if "):
            what, does = f"the guard in {block.title.lower()}", \
                ("guards the unhappy path before it can cause harm",
                 "decides early, while the decision is still cheap")[len(sentences) % 2]
        elif text.startswith("return"):
            what, does = f"the return in {block.title.lower()}", \
                ("hands a clear answer back to whoever called us",
                 "ends this piece with an honest result")[len(sentences) % 2]
        elif "console.log" in text:
            what, does = f"the log line in {block.title.lower()}", \
                ("makes the invisible visible when we run the program",
                 "leaves evidence we will read together at the run")[len(sentences) % 2]
        elif text.startswith(("app.", "await", "for ", "while ")):
            what, does = f"the flow in {block.title.lower()}", \
                ("drives the flow forward in a deliberate order",
                 "moves the story one deliberate beat forward")[len(sentences) % 2]
        else:
            continue
        pick = (step * 5 + len(sentences)) % len(templates)
        sentences.append(templates[pick]
                         .format(what=what, does=does,
                                 what_cap=what[:1].upper() + what[1:])
                         .replace("this block", block.title.lower())
                         .replace("this step", block.title.lower())
                         .replace("this piece of the build",
                                  block.title.lower()))
        if len(sentences) >= 5:
            break
    return " ".join(sentences)


def build_demo_long(topic: Topic, angle: str = "core",
                    cycle: int = 0) -> Script:
    """Coding-demo lesson: plan -> write code block by block -> run it
    -> edge cases -> checklist. Output lines are the verified stdout
    of the shown code (demos.py accuracy contract)."""
    from .demos import get_demo
    demo = get_demo(topic.slug)
    if demo is None:
        raise ValueError(f"No coding demo for topic {topic.slug!r}")
    tier = duration_tier_for(topic, angle, cycle)
    deep = tier == "deep"
    word = hook_word(angle, topic.slug + str(cycle))
    chips = tuple(f"{i + 1} · {_chip_label(b.title)}"
                  for i, b in enumerate(demo.blocks[:3]))
    # Hook = greeting + hook word + authored stakes hook + one
    # stakes sentence; no preview of later steps (sample23).
    stakes = _hook_stakes(
        (demo.problem, demo.payoff, demo.fact, *demo.pitfalls),
        avoid=(demo.hook,
               demo.blocks[2].title if len(demo.blocks) > 2 else ""),
        spoken_later=(demo.problem, *demo.pitfalls, demo.payoff,
                      demo.fact),
        target=14, context=demo.title, stakes_required=False,
        fallback="Get this wrong and the same bug ships to real "
                 "users in production.")
    scenes: list[Scene] = [
        Scene(kind="hook", heading=word, body=demo.title,
              chapter="Introduction", bullets=chips,
              narration=f"{WARM_INTRO_LONG}{word} {demo.hook} "
                        f"{stakes}"),
        Scene(kind="chapter", heading="The problem",
              chapter="The problem",
              body=_bullet(demo.problem, 14),
              bullets=tuple(_bullet(x, 8) for x in demo.pitfalls[:3]),
              narration=demo.problem + " We will build the answer "
                        "from an empty file, slowly enough to follow "
                        "every line, and we will not move on until the "
                        "output proves it works. No rushing, no "
                        "hand-waving — just code, then evidence."),
        Scene(kind="diagram", heading="The plan",
              chapter="The plan",
              body="Write it in small pieces, then run the whole thing.",
              bullets=tuple(b.title for b in demo.blocks),
              narration="Here is the plan, in four calm steps. "
                        + " ".join(
                            f"Step {i + 1}: {b.title.lower()}."
                            for i, b in enumerate(demo.blocks))
                        + " Each step adds a few lines to the same "
                          "file, so by the end you have watched the "
                          "whole program grow from nothing. Then we "
                          "run it, read every line of output together, "
                          "and test the edge cases that usually break "
                          "in production. If you are following along "
                          "in your own editor, type each block with "
                          "us and pause whenever you like; the lesson "
                          "will wait. Typing it yourself, even slowly, "
                          "builds memory that watching alone cannot. "
                          "And if a line confuses you, that confusion "
                          "is useful data — note it, keep going, and "
                          "watch the run answer it."),
    ]
    cumulative = ""
    line_no = 0
    leads = ("First, we write", "Next, we add", "Now the heart of it:",
             "Finally, we finish with", "One more piece:")
    for i, block in enumerate(demo.blocks):
        highlight_from = line_no
        cumulative = (cumulative + "\n" + block.code) if cumulative \
            else block.code
        line_no = len(cumulative.splitlines())
        names = _demo_identifiers(block.code)
        name_text = ""
        if names:
            name_text = (
                f" New names in {demo.filename}: "
                + ", ".join(names) + ".",
                f" Say hello to " + ", ".join(names)
                + f", arriving with step {i + 1}.",
                f" The cast grows by " + ", ".join(names)
                + ", each with one clear job.",
                f" Remember " + ", ".join(names)
                + "; the run will call on them soon.",
            )[i % 4]
        deep_text = ""
        if deep:
            deep_text = (
                f" Re-read {block.title.lower()} and predict what the "
                f"run prints because of it; we will check that "
                f"prediction against real output together.",
                f" Inputs, outputs, hostile case — ask those three "
                f"questions of {block.title.lower()} before we write "
                f"another line.",
                f" This is the block reviewers linger on in "
                f"{demo.filename}; linger with it, there is no hurry "
                f"anywhere in this lesson.",
                f" If {block.title.lower()} feels clear, the rest of "
                f"the build will feel like variations on a theme you "
                f"already understand.",
            )[i % 4]
        scenes.append(Scene(
            kind="demo_code",
            heading=f"{i + 1}. {block.title if len(block.title.split()) <= 7 else _bullet(block.title, 7)}",
            chapter=f"Write: {_bullet(block.title, 5)}",
            body=block.title, code=cumulative,
            language="javascript", filename=demo.filename,
            highlight_from=highlight_from,
            bullets=(f"{i + 1} / {len(demo.blocks)}",),
            narration=f"{leads[min(i, len(leads) - 1)]} "
                      f"{block.title.lower()}. {block.explain}"
                      f"{name_text} {_demo_line_walk(block, i)} "
                      + (
                          f"Step {i + 1} glows as it types in, while "
                          f"earlier lines rest calmly above it.",
                          f"Only the newest lines for "
                          f"{block.title.lower()} are lit; the rest of "
                          f"the file waits patiently.",
                          f"Watch {demo.filename} grow: the bright "
                          f"lines are new, the soft ones are history.",
                          f"That completes {block.title.lower()} — "
                          f"highlight fades, understanding stays.",
                      )[i % 4] + deep_text))
    scenes.append(Scene(
        kind="chapter", heading="Still with me?", chapter="Re-hook",
        body="The file is complete. Now we run it.",
        bullets=chips,
        narration="Still with me? The file is complete, and this is "
                  "the satisfying part. Before we run it, predict the "
                  "output in your head, line by line. The trap most "
                  "people hit here is coming right after the run, in "
                  "the edge cases — stay for those, they are where "
                  "demos become production code."))
    output_reading = " ".join(
        f"Line {i + 1} reports {line.rstrip('.')}."
        for i, line in enumerate(demo.output))
    scenes.append(Scene(
        kind="demo_output", heading="Run it: the output",
        chapter="Run it", body=demo.run_command,
        output=demo.output, output_kind=demo.output_kind,
        filename=demo.filename,
        narration=f"Now we run it: {demo.run_command}. Watch the "
                  f"output arrive line by line, and take your time "
                  f"reading it. {output_reading} Every line matches "
                  f"what the code promised — no surprises, because we "
                  f"built each piece deliberately. Let that settle for "
                  f"a moment; this pause after output is where "
                  f"understanding actually forms. Compare it with the "
                  f"prediction you made before the run. Where they "
                  f"match, your mental model is accurate. Where they "
                  f"differ, you have found the exact place to learn "
                  f"next, which is a gift, not a failure."))
    scenes.append(Scene(
        kind="chapter", heading="Verify against the plan",
        chapter="Verify",
        body="Output checked against every step of the plan.",
        bullets=tuple(b.title for b in demo.blocks),
        narration="Let us verify calmly against the plan we made. "
                  + " ".join(
                      (
                          f"Step {i + 1}, {b.title.lower()}, earned "
                          f"its place in the output we just read.",
                          f"Without {b.title.lower()}, one of those "
                          f"output lines simply could not exist.",
                          f"{b.title} checks out against the evidence "
                          f"on screen, exactly as planned.",
                          f"And {b.title.lower()} — verified, not "
                          f"assumed, which is the whole point.",
                      )[i % 4]
                      for i, b in enumerate(demo.blocks))
                  + " That habit — plan, build, run, verify against "
                    "the plan — is the difference between code that "
                    "happens to work and code you understand. If one "
                    "line of output had surprised us, we would stop "
                    "here, shrink the problem, and inspect actual "
                    "values instead of guessing. Nothing surprised us, "
                    "so we earn the right to test the edges next."))
    for i, edge in enumerate(demo.edges):
        scenes.append(Scene(
            kind="demo_output",
            heading=f"Edge case {i + 1}: {_bullet(edge.title, 6)}",
            chapter=f"Edge case {i + 1}",
            body=edge.title, code=edge.code,
            language="javascript", filename=demo.filename,
            output=edge.output, output_kind=demo.output_kind,
            narration=f"Edge case {i + 1}: {edge.title.lower()}. "
                      f"{edge.explain} " + (
                          f"Watch the {edge.title.lower()} snippet "
                          f"run, then read its output slowly.",
                          f"The {edge.title.lower()} test runs now; "
                          f"compare it with your prediction.",
                      )[i % 2] + (
                          " Uncomfortable inputs, tested calmly on "
                          "purpose, keep production boring.",
                          f" That is {edge.title.lower()} handled "
                          f"without drama, exactly as designed.",
                      )[i % 2]))
    scenes += [
        Scene(kind="pitfall", heading="Pitfalls that bite",
              chapter="Pitfalls",
              body=" ".join(demo.pitfalls),
              bullets=tuple(_bullet(p, 9) for p in demo.pitfalls),
              narration="Three pitfalls to carry with you. "
                        + " ".join(_sentence(p) for p in demo.pitfalls)
                        + " Each one looks reasonable in a hurry, "
                          "which is exactly why we name them slowly "
                          "now, while there is no incident clock "
                          "ticking."),
        Scene(kind="fact", heading="Worth knowing", chapter="Context",
              body=demo.fact,
              narration="A little context worth knowing. " + demo.fact
                        + " Knowing where an idea came from tells you "
                          "which problem it was solving, and therefore "
                          "when it is the wrong tool for yours."),
        Scene(kind="recap", heading="Best-practice checklist",
              chapter="Checklist", bullets=tuple(demo.checklist),
              narration="Steal this checklist, and take a screenshot "
                        "if it helps. "
                        + " ".join(f"{i + 1}: {_complete_phrase(item)}."
                                   for i, item in enumerate(demo.checklist))
                        + " Four calm checks before shipping, every "
                          "time, until they are reflex."),
        Scene(kind="exercise", heading="Try this today",
              chapter="Exercise",
              body="Rebuild it from an empty file, then break it gently.",
              narration="Your exercise is unhurried: rebuild this "
                        "from an empty file without looking, run it, "
                        "then break it on purpose with the edge cases "
                        "we tested. Write down what surprised you. "
                        "That small note, in your own words, is worth "
                        "more than rewatching at double speed."),
        Scene(kind="cta", heading="The payoff", chapter="Payoff",
              bullets=chips,
              narration=demo.payoff
                        + " No pressure either way; thank you for "
                          "spending this time learning with us. "
                          "If this calm build-along helped, "
                          "you are "
                          "warmly invited to subscribe to ScaleWithTech "
                          "for the next lesson — it builds directly on "
                          "this one, at the same unhurried pace. "
                          + _comment_choice(
                              _chip_labels(chips), 4)[:-1]
                          + ": which step should get its own deep "
                            f"dive next? More at {WEBSITE}. "
                            "Daily Shorts on Instagram: "
                            "scalewithtech.daily."),
    ]
    script = Script(format="long", topic_slug=topic.slug,
                    title=demo.title, scenes=scenes, source="curated",
                    angle=angle, cycle=cycle,
                    lesson_format="coding-demo", duration_tier=tier)
    # Tier word bands: standard demo 10-12 min, deep demo 12-20 min.
    if True:
        # Substantive deepening: a production-readiness walkthrough
        # scene grounded in this demo's checklist and pitfalls.
        extra = Scene(
            kind="chapter", heading="Making it production-ready",
            chapter="Production-ready",
            body="What changes between this demo and real traffic",
            bullets=tuple(_bullet(c, 8) for c in demo.checklist),
            narration="Before we finish, let us walk the road from "
                      f"this {demo.filename} demo to production, "
                      "slowly. The checklist on screen is the map; "
                      "here is how to travel it. Start with the item "
                      "that protects users, then the one that protects "
                      "data, then the ones that protect your future "
                      "self. None of these change the shape of what we "
                        "built; they harden the edges we deliberately "
                        "kept simple. Add logging where decisions "
                        "happen, so the next engineer can see why the "
                        "system answered the way it did. Add tests "
                        "named after the edge cases we ran today, so "
                        "they can never silently regress. And keep "
                        "the code this readable — the calm structure "
                        "is a feature your future self will thank you "
                        "for during the first real incident.")
        scenes.insert(len(scenes) - 3, extra)
    if deep:
        scenes.insert(len(scenes) - 3, Scene(
            kind="chapter", heading="Deep dive: design decisions",
            chapter="Deep dive",
            body="Why this shape, and what would change at scale",
            bullets=tuple(_bullet(p, 8) for p in demo.pitfalls),
            narration="Because this concept deserves the longer, "
                      "calmer treatment, let us examine the design "
                      "decisions underneath the demo. First, the "
                      "shape: small named pieces, each testable alone, "
                      "composed in one readable file. That shape is "
                      "not an accident; it is what lets a reviewer "
                      "verify behaviour block by block instead of "
                      "trusting a monolith. Second, the defaults: "
                      "every choice we made fails closed and explains "
                      "itself, because production surprises arrive at "
                      "the worst hour and clarity is a form of "
                      "kindness to whoever is on call. Third, scale: "
                      "the first thing that changes under real traffic "
                      "is storage and coordination, not the logic you "
                      "just learned. Swap the in-memory pieces for "
                      "durable ones, add observability at the decision "
                      "points, and load-test the edge cases we ran "
                      "today. Finally, the trade-off we accepted: a "
                      "little more code, written slowly, in exchange "
                      "for behaviour you can predict under pressure. "
                      "That exchange is almost always worth it, and "
                      "recognising when it is not is the mark of a "
                      "senior engineer. Take a moment with that before "
                      "the checklist."))

    return script


def build_script(topic: Topic, fmt: str, angle: str = "core",
                 cycle: int = 0) -> Script:
    if angle not in ANGLE_IDS:
        angle = "core"
    if fmt == "short":
        return build_short(topic, angle=angle, cycle=cycle)
    from .demos import get_demo
    if get_demo(topic.slug) is not None:
        return build_demo_long(topic, angle=angle, cycle=cycle)
    return build_long(topic, angle=angle, cycle=cycle)


# --------------------------------------------------------------------------- QA

@lru_cache(maxsize=512)
def check_code_syntax(code: str, language: str) -> tuple[bool, str]:
    """Syntax-check plain JavaScript snippets with node when available.

    Cached: canonical/category snippets repeat across the catalogue, and
    spawning node per script would dominate QA time.
    """
    if language != "javascript" or not code.strip():
        return True, "skipped (not plain JavaScript)"
    node = shutil.which("node")
    if not node:
        return True, "skipped (node not available)"
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "snippet.js"
        path.write_text(code, encoding="utf-8")
        proc = subprocess.run([node, "--check", str(path)],
                              capture_output=True, text=True, timeout=20)
    if proc.returncode == 0:
        return True, "node --check passed"
    return False, "node --check failed: " + (
        proc.stderr.strip().splitlines() or [""])[0][:200]


def _repeated_sentences(narration: str) -> list[str]:
    sentences = [s for s in _sentences(narration) if len(s.split()) >= 6]
    repeats: list[str] = []
    for i, first in enumerate(sentences):
        for second in sentences[i + 1:]:
            if _similar(first, second) >= 0.75:
                repeats.append(first[:60])
                break
    return repeats


def qa_script(script: Script, topic: Topic) -> dict:
    spec = FORMATS[script.format]
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    words = script.word_count
    tier = getattr(script, "duration_tier", "standard")
    if script.format == "long" and tier == "deep":
        word_band, second_band = (1600, 3200), (600, 1260)
    elif script.format == "long":
        word_band, second_band = (1050, 2000), (480, 900)  # am_echo 0.96
    else:
        word_band = (spec.min_words, spec.max_words)
        second_band = spec.target_seconds  # tight 42-55s
    add("word_count", word_band[0] <= words <= word_band[1],
        f"{words} words (target {word_band[0]}-{word_band[1]}, "
        f"tier={tier})")
    seconds = script.estimated_seconds()
    if script.format == "short":
        # Target 42-55s; 55-60 warns; >=60 hard-fails. No 50 floor.
        duration_ok = second_band[0] <= seconds < 60
        add("estimated_duration", duration_ok,
            f"~{seconds:.0f}s estimated (target "
            f"{second_band[0]}-{second_band[1]}s, warn 55-60, "
            "fail >=60)")
        if duration_ok and seconds > second_band[1]:
            checks[-1]["level"] = "warn"
    else:
        add("estimated_duration",
            second_band[0] <= seconds <= second_band[1],
            f"~{seconds:.0f}s estimated (tier={tier})")

    on_screen = " ".join(
        [script.title]
        + [s.heading for s in script.scenes]
        + [s.body for s in script.scenes]
        + [b for s in script.scenes for b in s.bullets])
    lowered = (script.narration + " " + on_screen).lower()
    banned = [p for p in BANNED_PHRASES if p in lowered]
    add("no_banned_phrases", not banned, ", ".join(banned) or "clean")

    junk = [s[:60] for s in _sentences(script.narration)
            if is_junk_text(s)]
    junk += [b[:60] for s in script.scenes for b in s.bullets
             if is_junk_text(b)]
    add("no_junk_text", not junk, "; ".join(junk[:3]) or "clean")

    add("no_first_person_title",
        not is_first_person_title(script.title)
        and not has_first_person_voice(script.title),
        script.title[:80])

    repeat_text = script.narration
    if script.format == "short" and script.scenes:
        # Hook states the false belief the pitfall later corrects;
        # that deliberate restatement is structure, not filler.
        repeat_text = " ".join(sc.narration for sc in script.scenes[1:])
    repeats = _repeated_sentences(repeat_text)
    add("no_repeated_sentences", not repeats,
        "; ".join(repeats[:3]) or "no near-duplicate sentences")

    truncated = [b for s in script.scenes for b in (*s.bullets, s.heading,
                                                    s.body)
                 if b.strip().endswith(("...", "…"))]
    # A label stranded on a function word ("useMemo caches a") is a
    # mid-phrase cut even without an ellipsis (sample3 defect).
    truncated += [b for s in script.scenes
                  for b in (*(x for x in s.bullets
                              if re.match(r"^\d+\s*·", x)), s.heading)
                  if len(b.split()) > 1
                  and b.split()[-1].strip(".,;:!?").lower()
                  in DANGLING_ENDINGS and "/" not in b]
    truncated += [s.narration[:60] for s in script.scenes
                  if s.narration.strip().endswith(("...", "…"))]
    add("no_truncated_bullets", not truncated,
        "; ".join(truncated[:3]) or "clean")

    roadmap = [s.heading for s in script.scenes
               if s.kind == "roadmap"
               or s.heading.strip().lower() in {"roadmap", "agenda",
                                                "what we will cover"}]
    add("no_roadmap_scene", not roadmap,
        ", ".join(roadmap) or "lesson starts with the problem")

    # Hook: first scene, short opening sentence, real stakes.
    hook_ok, hook_detail = False, "missing hook scene"
    if script.scenes and script.scenes[0].kind == "hook":
        first = script.scenes[0]
        opening = _sentences(first.narration)
        opening_words = len(opening[0].split()) if opening else 99
        scene_cap = 34 if script.format == "short" else 50
        hook_ok = (opening_words <= 18 and first.words <= scene_cap
                   and bool(_STAKES_RE.search(first.narration)))
        hook_detail = (f"opening {opening_words} words, scene "
                       f"{first.words} words, stakes "
                       f"{'yes' if _STAKES_RE.search(first.narration) else 'no'}")
    add("hook_quality", hook_ok, hook_detail)
    add("has_hook", bool(script.scenes)
        and script.scenes[0].kind == "hook", "first scene is hook")
    warm_ok = bool(script.scenes and "my precious viewers" in
                   script.scenes[0].narration.lower())
    add("warm_intro", warm_ok,
        "opens 'my precious viewers'" if warm_ok
        else "missing warm 'my precious viewers' intro")
    add("scene_count",
        len(script.scenes) >= (6 if script.format == "short" else 10),
        f"{len(script.scenes)} scenes")

    code_scenes = [s for s in script.scenes
                   if s.kind in ("code", "demo_code") and len(
                       [ln for ln in s.code.splitlines() if ln.strip()]) >= 3]
    curiosity = getattr(topic, "content_kind", "coding") == "curiosity"
    technical = not curiosity and (
        topic.category not in NON_TECHNICAL_CATEGORIES or bool(
            canonical_for_text(
                f"{topic.title} {' '.join(topic.points)}",
                title_text=topic.title)))
    # Relevant code OR a relevant visual (diagram/point scenes).
    # Generic placeholder code never satisfies this (review defect).
    visual_scenes = [
        s for s in script.scenes
        if s.kind in ("diagram", "demo_output")
        or (s.kind == "point" and is_complete_point(
            _sentences(re.sub(
                r"^(?:one|two|three|four|five)[.:]\s+", "",
                s.narration, flags=re.IGNORECASE))[0]
            if s.narration else ""))]
    add("relevant_code_or_visual",
        bool(code_scenes or visual_scenes) or not technical,
        f"{len(code_scenes)} code scene(s), "
        f"{len(visual_scenes)} visual scene(s)")
    syntax_results = [check_code_syntax(s.code, s.language)
                      for s in code_scenes if s.kind == "code"]
    if script.lesson_format == "coding-demo":
        demo_code = [s for s in script.scenes if s.kind == "demo_code"]
        demo_out = [s for s in script.scenes
                    if s.kind == "demo_output" and s.output]
        grows = all(len(b.code) > len(a.code)
                    for a, b in zip(demo_code, demo_code[1:]))
        add("demo_structure",
            len(demo_code) >= 3 and len(demo_out) >= 3 and grows,
            f"{len(demo_code)} write-code scenes, {len(demo_out)} "
            f"run/output scenes, cumulative={grows}")
    if topic.code.strip():
        syntax_results.append(
            check_code_syntax(topic.code, topic.language))
    syntax_ok = all(ok for ok, _ in syntax_results)
    add("code_syntax", syntax_ok,
        "; ".join(d for ok, d in syntax_results if not ok) or "passed")

    add("title_length", 10 <= len(script.title) <= 100,
        f"{len(script.title)} chars")
    add("scene_narration",
        all(len(s.narration.split()) >= 3 for s in script.scenes),
        "every scene has narration")

    # Engagement structure: open loop, numbered beats, payoff, CTA /
    # re-hook + tease. Retention is a QA gate, not a hope. The open
    # loop is the hook's unanswered question/myth plus stakes
    # (sample23) — never a preview of a later point.
    hook_narration = script.scenes[0].narration if script.scenes else ""
    hook_heading = script.scenes[0].heading if script.scenes else ""
    open_loop = bool(
        (re.search(r"\?|\bmyth\b|\bwrong\b", hook_narration,
                   re.IGNORECASE)
         or hook_heading.strip().endswith((".", "?")))
        and _STAKES_RE.search(hook_narration))
    add("open_loop", open_loop,
        "question/myth + stakes hook" if open_loop else "missing")
    numbered = [sc for sc in script.scenes
                if re.match(r"^\d+\.", sc.heading)]
    add("numbered_beats", len(numbered) >= 3,
        f"{len(numbered)} numbered point scenes")
    payoff = [sc for sc in script.scenes
              if sc.kind == "recap" or "payoff" in sc.heading.lower()]
    add("payoff_scene", bool(payoff), "recap/payoff before the end"
        if payoff else "missing payoff scene")
    hook_heading_words = (len(script.scenes[0].heading.split())
                          if script.scenes else 99)
    add("hook_word", hook_heading_words <= 3,
        f"hook heading {script.scenes[0].heading!r}" if script.scenes
        else "missing")
    if script.format == "short":
        last = script.scenes[-1] if script.scenes else None
        cta_ok = bool(last and last.kind == "cta" and re.search(
            r"comment 1 for .+?, 2 for .+?, (?:or )?3 for ",
            last.narration.lower()))
        add("cta_choice", cta_ok,
            "labelled Comment 1/2/3 meanings last"
            if cta_ok else "comment 1/2/3 meanings not labelled")
        # No loop slogan: sample18's "Myth checked." existed only
        # to echo the hook word. The CTA ends cleanly on Instagram.
        clean_ok = bool(last and not cta_reasons(
            last.narration, "short"))
        add("clean_cta_ending", clean_ok,
            "CTA thank-you, labelled choice, Subscribe, website, "
            "Instagram" if clean_ok else
            "CTA missing thank-you/labels or tail after Instagram")
    else:
        rehook = [sc for sc in script.scenes
                  if sc.chapter == "Re-hook"
                  or "still with me" in sc.heading.lower()]
        add("mid_video_rehook", bool(rehook),
            "re-hook scene present" if rehook else "missing re-hook")
        last = script.scenes[-1] if script.scenes else None
        tease_ok = bool(last and re.search(
            r"next lesson|next video|next episode",
            last.narration.lower()))
        add("next_video_tease", tease_ok,
            "payoff + next-video tease" if tease_ok else "missing tease")

    # Teaching quality (UDxoj0Q9toQ 3/10 review): complete points,
    # title promise delivered, relevant code only, Subscribe+website
    # outro, dense Short teaching. These fail publishing, not warn.
    # Grounding terms mirror quality.qa_script_content (title +
    # scene headings, plus topic identity): including topic.points
    # or scene bodies made grounding tautological — every point
    # "shared vocabulary" with itself — so script QA passed
    # sample22 while video QA failed it. The two gates must agree.
    topic_terms = content_words(
        f"{script.title} {topic.title} {topic.category} "
        f"{topic.slug.replace('-', ' ')} {' '.join(topic.tags)} "
        + " ".join(sc.heading for sc in script.scenes))
    point_scenes = [sc for sc in script.scenes if sc.kind == "point"]
    fragment_reasons = []
    for sc in point_scenes[:4]:
        # Long points append elaborations; judge the opening sentence.
        body = re.sub(r"^(?:one|two|three|four|five)[.:]\s+", "",
                      sc.narration, flags=re.IGNORECASE)
        opening = _sentences(body)[0] if body else ""
        reasons = point_fragment_reasons(opening, topic_terms)
        if reasons:
            fragment_reasons.append(
                f"{sc.heading}: {', '.join(reasons)}")
    add("complete_numbered_points",
        (script.lesson_format == "coding-demo"
         or len(point_scenes) >= 3) and not fragment_reasons,
        "; ".join(fragment_reasons[:3])
        or f"{len(point_scenes)} complete teaching points")
    promise_reasons = title_promise_reasons(
        script.title, script.narration, script.angle)
    add("title_promise_delivered", not promise_reasons,
        "; ".join(promise_reasons) or "title promise taught")
    relevance_reasons = []
    for sc in code_scenes:
        relevance_reasons += code_relevance_reasons(sc.code, topic_terms)
    # Curiosity lessons have no code by design (diagram instead);
    # a canonical match must never force code into them.
    _canon = None if curiosity else canonical_for_text(
        f"{topic.title} {topic.slug.replace('-', ' ')} "
        f"{' '.join(topic.points)} {' '.join(topic.tags)}",
        title_text=topic.title,
        require_title=topic.origin in {"curated", "evergreen"})
    lesson_has_code = bool(topic.code.strip()) or bool(
        _canon is not None and _canon.code.strip())
    add("code_example_required",
        bool(code_scenes) or not lesson_has_code,
        "relevant code example shown" if code_scenes else
        ("lesson has code but no code scene was generated"
         if lesson_has_code else "no lesson code to show"))
    add("relevant_code_only", not relevance_reasons,
        "; ".join(sorted(set(relevance_reasons)))
        or "code relevant or absent")
    outro = script.scenes[-1].narration if script.scenes else ""
    outro_reasons = cta_reasons(outro, script.format)
    add("outro_subscribe_website", not outro_reasons,
        "; ".join(outro_reasons)
        or "Subscribe + website outro, Instagram secondary")
    density_reasons = teaching_density_reasons(
        script.scenes, script.format)
    add("teaching_density", not density_reasons,
        "; ".join(density_reasons) or "dense concrete teaching")

    if curiosity:
        # Generic-episode gates: diagram/UI-mock instead of forced
        # code, simple tradeoff taught, bridge to coding present,
        # curiosity question as the title promise.
        narration_l = script.narration.lower()
        add("curiosity_no_forced_code", not code_scenes
            and not topic.code.strip(),
            "no code scene in generic episode" if not code_scenes
            else "generic episode forced a code scene")
        add("curiosity_diagram_visual",
            any(sc.kind == "diagram" for sc in script.scenes),
            "diagram/UI-mock scene present"
            if any(sc.kind == "diagram" for sc in script.scenes)
            else "generic episode has no diagram scene")
        add("curiosity_tradeoff_taught",
            narration_l.count("choose ") >= 2
            and narration_l.count(" when ") >= 2,
            "choose/when tradeoff taught"
            if narration_l.count("choose ") >= 2 else
            "generic episode missing simple tradeoff")
        add("curiosity_bridge_to_coding",
            bool(topic.bridge) and any(
                word in narration_l for word in
                ("code", "coding", "developer", "software",
                 "programmer", "programming")),
            "bridge to coding present" if topic.bridge else
            "generic episode missing coding bridge")
        add("curiosity_question_title",
            topic.title.endswith("?"),
            topic.title[:80])
    lengths = [len(s.split()) for s in _sentences(script.narration)]
    if script.format == "long" and lengths:
        varied = (sum(1 for n in lengths if n <= 8) >= 3
                  and sum(1 for n in lengths if n >= 18) >= 3
                  and statistics.pstdev(lengths) >= 4)
        add("varied_sentence_length", varied,
            f"{len(lengths)} sentences, stdev "
            f"{statistics.pstdev(lengths):.1f}")
    return {"passed": all(c["ok"] for c in checks), "checks": checks,
            "word_count": words, "estimated_seconds": round(seconds, 1)}


def clean_narration(text: str) -> str:
    """Normalise text for TTS: expand symbols that voices read badly."""
    replacements = {"=>": " arrow ", "===": " strictly equals ",
                    "!==": " not strictly equals ", "&&": " and ",
                    "||": " or ", "`": "", "*": "", "#": " number "}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip()
