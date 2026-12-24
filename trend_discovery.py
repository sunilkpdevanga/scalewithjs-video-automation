"""Discover recent developer discussions without paid APIs."""
import re
import json
import time
import urllib.parse
import urllib.request

CONCEPTS = {
    "retry": ("exponential backoff", "retry storm", "retries", "backoff"),
    "limit": ("rate limiting", "rate limiter", "rate limits", "429"),
    "replica": ("read replica", "database replication", "replication", "replicas"),
    "jobs": ("message queue", "background jobs", "async worker", "task queue", "queues", "job queue"),
    "balance": ("load balancing", "load balancer", "traffic spike", "load balancers"),
    "edge": ("cdn", "edge cache", "content delivery", "cloudflare", "CDNs"),
    "lock": ("distributed lock", "concurrency", "race condition"),
    "hit": ("redis", "cache hit", "caching", "cache"),
}

def relevant(title,concept):
    return any(re.search(r"(?<!\w)"+re.escape(term)+r"(?!\w)",title,re.I)
               for term in CONCEPTS[concept])

def discover():
    cutoff = int(time.time()) - 7 * 86400
    results = []
    for concept, terms in CONCEPTS.items():
        for term in terms:
            query = urllib.parse.urlencode(dict(query=term, tags="story",restrictSearchableAttributes="title",
                numericFilters=f"created_at_i>{cutoff}", hitsPerPage=10))
            req = urllib.request.Request("https://hn.algolia.com/api/v1/search?" + query,
                headers={"User-Agent": "ScaleWithJS trend research"})
            try:
                with urllib.request.urlopen(req, timeout=8) as response:
                    hits = json.load(response)["hits"]
            except (OSError, ValueError, KeyError):
                continue
            for hit in hits:
                if not hit.get("title") or not hit.get("objectID") or not relevant(hit["title"],concept):
                    continue
                results.append(dict(concept=concept, title=hit["title"],
                    source="https://news.ycombinator.com/item?id=" + hit["objectID"],
                    score=(hit.get("points") or 0) + 2 * (hit.get("num_comments") or 0),
                    timestamp=hit["created_at_i"]))
    results=list({r["source"]:r for r in results}.values())
    return sorted(results, key=lambda x: (x["score"], x["timestamp"]), reverse=True)

if __name__ == "__main__":
    print(json.dumps(discover(), indent=2))


def rank(trends, previous, now=None):
    """Prefer fresh, active discussions and rotate topics across releases."""
    now=time.time() if now is None else now
    seen={p.get('source_url') for p in previous}
    recent=sorted(previous,key=lambda p:p.get('slot',''),reverse=True)[:6]
    ranked=[]
    for t in trends:
        age=(now-t['timestamp'])/3600
        if not 0<=age<=168 or t['source'] in seen or t['score']<5:
            continue
        overlap=sum(p.get('concept')==t['concept'] for p in recent)
        relevance=1.4 if any(w in t['title'].lower() for w in
            ('payment','outage','shopping','login','video','slow','traffic','delay','ticket','chat')) else 1
        score=t['score']*relevance/((1+age/12)**1.25*(1+overlap)**2)
        ranked.append(dict(t,priority=round(score,4)))
        seen.add(t['source'])
    ranked.sort(key=lambda t:t['priority'],reverse=True)
    first={}
    for t in ranked:
        first.setdefault(t['concept'],t)
    return list(first.values())+[t for t in ranked if t!=first[t['concept']]]
