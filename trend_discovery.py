"""Discover recent developer discussions without paid APIs."""
import json
import time
import urllib.parse
import urllib.request

CONCEPTS = {
    "retry": ("exponential backoff", "retry storm"),
    "limit": ("rate limiting", "rate limiter"),
    "replica": ("read replica", "database replication"),
    "jobs": ("message queue", "background jobs", "async worker", "task queue"),
    "balance": ("load balancing", "load balancer", "traffic spike"),
    "edge": ("cdn", "edge cache", "content delivery"),
    "lock": ("distributed lock", "concurrency", "race condition"),
    "hit": ("redis", "cache hit", "caching"),
}

def discover():
    cutoff = int(time.time()) - 7 * 86400
    results = []
    for concept, terms in CONCEPTS.items():
        for term in terms:
            query = urllib.parse.urlencode(dict(query=term, tags="story",
                numericFilters=f"created_at_i>{cutoff}", hitsPerPage=10))
            req = urllib.request.Request("https://hn.algolia.com/api/v1/search?" + query,
                headers={"User-Agent": "ScaleWithJS trend research"})
            try:
                with urllib.request.urlopen(req, timeout=8) as response:
                    hits = json.load(response)["hits"]
            except (OSError, ValueError, KeyError):
                continue
            for hit in hits:
                if not hit.get("title") or not hit.get("objectID"):
                    continue
                results.append(dict(concept=concept, title=hit["title"],
                    source="https://news.ycombinator.com/item?id=" + hit["objectID"],
                    score=(hit.get("points") or 0) + 2 * (hit.get("num_comments") or 0),
                    timestamp=hit["created_at_i"]))
    results=list({r["source"]:r for r in results}.values())
    return sorted(results, key=lambda x: (x["score"], x["timestamp"]), reverse=True)

if __name__ == "__main__":
    print(json.dumps(discover(), indent=2))

