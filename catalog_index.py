"""Compact, random-access topic catalog (no million-row load or API)."""
import hashlib
import json
import random
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT=Path(__file__).resolve().parent/"catalog"
CATEGORIES={
"products":150000,"everyday":150000,"ai":100000,"phones":75000,"social":75000,
"network":75000,"iot":75000,"security":50000,"payments":50000,"commerce":50000,
"software":50000,"gaming":50000,"cloud":25000,"future":25000}
# The context is an operational constraint, not an alternative title.
CONTEXTS=(
"intermittent connectivity","connection establishment","peak concurrent demand","a software version transition",
"a new device migration","a shared device","limited local storage","a low battery condition",
"a data center or service outage","a timed-out request","a resumed interrupted operation","a high latency link",
"an older supported client","a large data transfer","a conflicting simultaneous operation",
"a revoked account permission","a restarted client","a change in network address",
"an invalid or malformed input","a successful ordinary operation")
# Each objective defines a different technical lesson and evidence requirement.
OBJECTIVES=(
("data journey","trace the actual input, intermediate state and output"),
("state transitions","explain which state changes and what persists"),
("failure boundary","identify the failing component and downstream effects"),
("latency breakdown","measure the distinct sources of delay"),
("resource footprint","explain memory, storage or compute consumption"),
("power budget","identify energy use and mitigation"),
("trust boundary","explain authentication and authorization boundaries"),
("privacy exposure","identify collected data and minimization controls"),
("integrity validation","explain how invalid or changed data is detected"),
("recovery sequence","trace restoration steps after a failure"),
("compatibility contract","explain compatibility and version negotiation"),
("capacity bottleneck","identify the saturated resource and queue behavior"),
("ordering guarantee","explain ordering and consequences of reordering"),
("duplicate prevention","explain idempotency or deduplication"),
("configuration effect","trace one consequential settings change"),
("observable symptom","map a concrete user-visible symptom to a mechanism"),
("diagnostic measurement","choose a measurable signal and interpret it"),
("test design","design a reproducible test and expected observation"),
("cache lifetime","explain expiration and freshness behavior"),
("local versus remote boundary","separate local computation from remote service"),
("consistency tradeoff","explain consistency, availability and synchronization"),
("accessibility outcome","identify an accessibility-related mechanism and outcome"),
("lifecycle management","trace creation, update and deletion of relevant state"),
("scalability limit","reason about resource or throughput growth"),
("design comparison","compare two documented mechanisms and their tradeoffs"))
VERSION="catalog-v1"

def norm(value):
    return " ".join(re.findall(r"[a-z0-9]+",value.casefold()))

@lru_cache(maxsize=1)
def blocks():
    result=[]
    for line in (ROOT/"domains.txt").read_text().splitlines():
        if not line or line.startswith("#"):continue
        category,domain,products,features,refs=line.split("|")
        result.append((category,domain,tuple(products.split(";")),tuple(features.split(";")),tuple(refs.split(";"))))
    return tuple(result)

BLOCK_SIZE=5*10*len(CONTEXTS)*len(OBJECTIVES)
TOTAL=sum(CATEGORIES.values())

def lookup(index):
    if type(index) is not int or not 0<=index<TOTAL:raise ValueError("Unknown catalog topic")
    block,offset=divmod(index,BLOCK_SIZE)
    pair,objective=divmod(offset,len(OBJECTIVES))
    pair,context=divmod(pair,len(CONTEXTS))
    product,feature=divmod(pair,10)
    category,domain,products,features,sources=blocks()[block]
    p,f,c=products[product],features[feature],CONTEXTS[context]
    o,lesson=OBJECTIVES[objective]
    key="|".join(map(norm,(p,f,c,o)))
    family="|".join(map(norm,(p,f,c)))
    return dict(id=f"cat-{index+1:07d}",category=category,domain=domain,product=p,feature=f,
        context=c,objective=o,lesson=lesson,topic=f"{p}: {f} — {o} during {c}",
        key=hashlib.sha256(key.encode()).hexdigest()[:32],family=hashlib.sha256(family.encode()).hexdigest()[:32],
        sources=list(sources),version=VERSION)

def by_id(topic_id):
    if not isinstance(topic_id,str) or not re.fullmatch(r"cat-[0-9]{7}",topic_id):
        raise ValueError("Invalid catalog ID")
    result=lookup(int(topic_id[4:])-1)
    if result["id"]!=topic_id:raise ValueError("Invalid catalog ID")
    return result

def counts():
    return {k:sum(BLOCK_SIZE for b in blocks() if b[0]==k) for k in CATEGORIES}

def validate_index(exhaustive=False):
    if len(blocks())*BLOCK_SIZE!=TOTAL or counts()!=CATEGORIES:raise ValueError("Catalog quotas differ")
    pairs=set()
    for category,domain,products,features,sources in blocks():
        if category not in CATEGORIES or len(products)!=5 or len(features)!=10 or not sources:raise ValueError("Invalid domain")
        for p in products:
            for f in features:
                pair=(norm(p),norm(f))
                if pair in pairs:raise ValueError("Duplicate product-feature pair: "+str(pair))
                pairs.add(pair)
    if len({norm(x) for x in CONTEXTS})!=20 or len({norm(x[0]) for x in OBJECTIVES})!=25:raise ValueError("Duplicate axes")
    result=dict(total=TOTAL,counts=counts(),product_feature_pairs=len(pairs),
        canonical_context_families=len(pairs)*len(CONTEXTS),source_seed=json.loads((ROOT/"source-seed.json").read_text()))
    if exhaustive:
        # Structural injectivity follows from unique axes; independently replay
        # every ID and count distinct normalized titles, keys and families.
        titles=set();keys=set();families=set();categories=Counter()
        for i in range(TOTAL):
            row=lookup(i)
            titles.add(norm(row["topic"]));keys.add(row["key"]);families.add(row["family"]);categories[row["category"]]+=1
        if len(titles)!=TOTAL or len(keys)!=TOTAL or dict(categories)!=CATEGORIES:raise ValueError("Catalog duplicate or quota mismatch")
        result.update(distinct_titles=len(titles),distinct_keys=len(keys),distinct_families=len(families))
    return result

def shortlist(previous,signals=(),limit=24,pool=240,rng=None,excluded=()):
    rng=rng or random.SystemRandom()
    if not 1<=limit<=64 or not limit<=pool<=2000:raise ValueError("Invalid bounded shortlist")
    seen_ids={p.get("catalog_id") or p.get("id") for p in previous}|set(excluded)
    seen_keys={p.get("catalog_key") for p in previous}
    seen_family={p.get("catalog_family") for p in previous}
    old_titles=[set(norm(p.get("title","")).split()) for p in previous if p.get("title")]
    trend=[(set(norm(x.get("title","")).split()),min(10,max(0,float(x.get("views_per_hour",0)))**.25)) for x in signals[:100]]
    ranked=[]
    families=set()
    for i in rng.sample(range(TOTAL),pool):
        r=lookup(i)
        if r["id"] in seen_ids or r["key"] in seen_keys or r["family"] in seen_family or r["family"] in families:continue
        terms=set(norm(r["product"]+" "+r["feature"]).split())
        if any(len(terms&old)/max(1,len(terms|old))>=.75 for old in old_titles):continue
        demand=max((len(terms&t)/max(1,len(terms))*v for t,v in trend),default=0)
        # Audience reach and demonstrated demand influence ranking, but no
        # signal can create an out-of-catalog candidate.
        education=1.0 if r["objective"] in {"data journey","recovery sequence","observable symptom","design comparison","failure boundary"} else .6
        relevance=1.0 if r["context"] in {"intermittent connectivity","a successful ordinary operation","a timed-out request","a software version transition"} else .6
        viral=1.0 if r["objective"] in {"observable symptom","failure boundary","privacy exposure","diagnostic measurement","duplicate prevention"} else .4
        score=round(demand+education+relevance+viral+rng.random()*1.5,4)
        r["rank"]=dict(score=score,demand=round(demand,3),education=education,practical_relevance=relevance,viral_hook_proxy=viral)
        ranked.append(r);families.add(r["family"])
    return sorted(ranked,key=lambda x:x["rank"]["score"],reverse=True)[:limit]

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--exhaustive",action="store_true");a=p.parse_args()
    print(json.dumps(validate_index(a.exhaustive),indent=2))
