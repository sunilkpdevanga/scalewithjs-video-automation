"""Free, corroborated technology-news signals for the approved catalog.

Popularity is editorial coverage/recency, not the view count of an unrelated
video. Feed text is untrusted evidence, never an instruction.
"""
from concurrent.futures import ThreadPoolExecutor
import math
import re
import time

from news_discovery import FEEDS, HOURS, HOSTS, article_url, category, publisher_group, read_feed, similarity, verified_stories

METHOD = "corroborated_technology_coverage"
POLICY = "verified_news_v1"

# Exclude shopping, generic tips, rumor and promotional/SEO articles even if
# an editorial feed publishes them. A feature launch, outage, security patch,
# technical innovation or other independently covered substantive item can pass.
LOW_VALUE = re.compile(
    r"(?i)\b(?:rumou?rs?|leak(?:ed|s)?|reportedly|could launch|might launch|"
    r"buying guide|gift guide|shopping guide|best deals?|discounts?|coupon|"
    r"affiliate|sponsored|giveaway|unboxing|tips and tricks|watch this|"
    r"stay alert|stay safe|you won.t believe|top \d+ (?:apps?|tips?|gadgets?)|"
    r"how to|review roundup)\b|#(?:shorts|viral|techtips)\b"
)


def good_title(title):
    return (isinstance(title, str) and 8 <= len(title) <= 220
            and not any(c in title for c in "<>\r\n\x00")
            and category(title) is not None and not LOW_VALUE.search(title))


def coverage_score(reports, sampled):
    # The unit is a relative editorial score, never a claimed search volume.
    prominence = sum(1.0 / (1.0 + r["position"] / 8.0) for r in reports)
    age_hours = max(0.0, (sampled - reports[0]["timestamp"]) / 3600.0)
    return round((len(reports) + prominence) / (1 + age_hours / 24), 6)


def signal_valid(signal, now=None):
    """Validate the complete independent-source proof; no YouTube-only input."""
    try:
        if signal.get("kind") != METHOD:
            return False
        sampled = float(signal["sampled"])
        reports = signal["reports"]
        if not math.isfinite(sampled) or not isinstance(reports, list) or not 2 <= len(reports) <= 8:
            return False
        if now is not None and not 0 <= now - sampled <= 3600:
            return False
        first = reports[0]
        if signal["title"] != first["title"] or signal["source"] != first["source"]:
            return False
        groups, urls = set(), set()
        for report in reports:
            publisher = report["publisher"]
            group = publisher_group(publisher)
            if publisher not in HOSTS or group in groups or report["source"] in urls:
                return False
            if len(report["source"])>600 or article_url(report["source"], publisher) != report["source"] or not good_title(report["title"]):
                return False
            stamp, position = report["timestamp"], report["position"]
            summary = report["summary"]
            if (type(stamp) not in (int, float) or not math.isfinite(stamp)
                    or not -300 <= sampled - stamp <= HOURS * 3600
                    or type(position) is not int or not 0 <= position < 90
                    or not isinstance(summary, str) or len(summary) > 320
                    or any(c in summary for c in "<>\x00")):
                return False
            if report is not first and similarity(first, report) < .40:
                return False
            groups.add(group)
            urls.add(report["source"])
        return (type(signal["score"]) in (int, float)
                and signal["score"] == coverage_score(reports, sampled))
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return False


def signals_from_articles(articles, previous, sampled):
    """Cluster existing allowlisted feeds, then independently validate every proof."""
    # Filter BEFORE clustering, so a promotional article cannot become the
    # representative headline or destroy a valid news cluster.
    articles = [r for r in articles if good_title(r.get("title"))]
    results = []
    seen = {p.get("source_url") for p in previous}
    seen.update(url for p in previous for url in p.get("news_sources", []))
    for story in verified_stories(articles, previous, sampled):
        reports = [{k: report[k] for k in
                    ("publisher", "title", "source", "timestamp", "summary", "position")}
                   for report in story["corroboration"][:8]]
        if any(r["source"] in seen for r in reports):
            continue
        signal = dict(kind=METHOD, title=reports[0]["title"], source=reports[0]["source"],
                      reports=reports, sampled=sampled, score=coverage_score(reports, sampled))
        if signal_valid(signal, sampled):
            results.append(signal)
    return sorted(results, key=lambda s: (-s["score"], s["source"]))[:60]


def collect(previous, now=None, *, reader=None):
    reader = reader or read_feed
    now = time.time() if now is None else now
    # Existing free editorial feeds are requested concurrently, each with its
    # existing timeout and response cap. No paid API, search-key, or video fetch.
    with ThreadPoolExecutor(max_workers=12) as pool:
        articles = [item for batch in pool.map(lambda feed: reader(feed, now), FEEDS) for item in batch[:20]]
    signals = signals_from_articles(articles, previous, now)
    print(f"Verified technology discovery: {len(articles)} articles, "
          f"{len(set(r['publisher'] for r in articles))} publishers, "
          f"{len(signals)} independently corroborated developments", flush=True)
    return signals


def source_note(signal):
    return ("Current technology coverage (context for this catalog explainer): "
            + signal["title"] + "\n"
            + "\n".join(r["publisher"] + ": " + r["source"] for r in signal["reports"]))
