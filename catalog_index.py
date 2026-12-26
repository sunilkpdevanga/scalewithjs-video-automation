"""Compact, random-access topic catalog (no million-row load or API)."""
import hashlib
import json
import random
import re
import math
import time
from datetime import datetime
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

def exclusion_sets(previous,excluded):
    failed=[by_id(i) for i in excluded]
    return ({p.get("catalog_id") or p.get("id") for p in previous}|set(excluded),
            {p.get("catalog_key") for p in previous},
            {p.get("catalog_family") for p in previous}|{r["family"] for r in failed},
            [set(norm(p.get("title","")).split()) for p in previous if p.get("title")],
            {(r["product"],r["feature"]) for r in failed})

def eligible(row,filters,families):
    seen_ids,seen_keys,seen_family,old_titles,failed_pairs=filters
    if (row["id"] in seen_ids or row["key"] in seen_keys or row["family"] in seen_family
        or row["family"] in families or (row["product"],row["feature"]) in failed_pairs):
        return False
    terms=set(norm(row["product"]+" "+row["feature"]).split())
    return not any(len(terms&old)/max(1,len(terms|old))>=.75 for old in old_titles)

def shortlist(previous,signals=(),limit=24,pool=240,rng=None,excluded=()):
    rng=rng or random.SystemRandom()
    if not 1<=limit<=64 or not limit<=pool<=2000:raise ValueError("Invalid bounded shortlist")
    filters=exclusion_sets(previous,excluded)
    # Uniform random order across the entire catalog; demand signals do not
    # influence selection. Keep only unused, eligible topics.
    selected=[]
    families=set()
    for i in rng.sample(range(TOTAL),pool):
        r=lookup(i)
        if not eligible(r,filters,families):continue
        r["rank"]=dict(score=0,method="uniform_random",catalog_size=TOTAL,position=len(selected)+1)
        selected.append(r);families.add(r["family"])
        if len(selected)==limit:break
    return selected

# Live demand is evidence about the subject, never an instruction to copy a video.
# Match meaningful product AND feature language; generic "tech" or "AI" alone
# cannot make an otherwise unrelated catalog idea trending.
GENERIC={"app","apps","system","systems","technology","tech","device","devices","new","best","how","the","a","and","for","of"}
ALIASES={
    "ai chatbots":("chatgpt","claude","gemini","ai chatbot"),
    "home wi fi":("wi fi","wifi"),
    "smartphones":("smartphone","iphone","android phone"),
    "coding assistants":("coding assistant","github copilot","cursor"),
    "android phones":("android",),
    "javascript clients":("javascript","js"),
    "node services":("node js","nodejs"),
    "automated agents":("ai agents","agentic ai"),
    "robotics systems":("robotics","robots"),
    "web browsers":("chrome","firefox","safari","edge browser"),
    "graphics cards":("gpu","graphics card"),
}
FEATURE_ALIASES={
    "retrieval augmentation":("rag","retrieval augmented generation"),
    "multifactor authentication":("mfa","2fa","two factor authentication"),
    "optical character recognition":("ocr",),
    "wi fi calling":("wifi calling",),
    "high dynamic range":("hdr",),
    "adaptive bitrate":("adaptive streaming",),
    "on device inference":("on device ai","local inference"),
}

def match_terms(value):
    return {w[:-1] if len(w)>4 and w.endswith("s") and not w.endswith("ss") else w
            for w in norm(value).split() if w not in GENERIC}

def signal_valid(signal,now=None):
    try:
        sampled=float(signal["sampled"])
        published=datetime.fromisoformat(signal["published"].replace("Z","+00:00")).timestamp()
        speed=float(signal["views_per_hour"])
        return (isinstance(signal["title"],str) and 0<len(signal["title"])<=500
                and re.fullmatch(r"https://www.youtube.com/watch\?v=[A-Za-z0-9_-]{11}",signal["source"])
                and math.isfinite(speed) and speed>0 and 0<=sampled-published<=72*3600
                and (now is None or 0<=now-sampled<=3600))
    except (KeyError,ValueError,TypeError,OverflowError,AttributeError):
        return False

def trend_match(row,signal):
    title=match_terms(signal["title"])
    product=match_terms(row["product"])
    feature=match_terms(row["feature"])
    anchor=bool(product and product<=title) or any(match_terms(a)<=title for a in ALIASES.get(norm(row["product"]),()))
    # A complete multiword feature match plus a product anchor is conservative.
    return bool(anchor and feature and (feature<=title or any(match_terms(a)<=title for a in FEATURE_ALIASES.get(norm(row["feature"]),()))))

def trend_shortlist(previous,signals,limit=12,rng=None,excluded=(),now=None):
    if not 1<=limit<=24:raise ValueError("Invalid trend shortlist")
    rng=rng or random.SystemRandom()
    now=time.time() if now is None else now
    valid=[s for s in signals[:100] if signal_valid(s,now)]
    if not valid:return []
    filters=exclusion_sets(previous,excluded)
    # Scan only the 2,000 product/feature pairs, not a million catalog rows.
    pairs=[]
    pair_size=len(CONTEXTS)*len(OBJECTIVES)
    for bi,(_,_,products,features,_) in enumerate(blocks()):
        for pi,p in enumerate(products):
            for fi,f in enumerate(features):
                pair=dict(product=p,feature=f)
                matches=[s for s in valid if trend_match(pair,s)]
                if not matches:continue
                best=max(matches,key=lambda s:float(s["views_per_hour"]))
                pairs.append((float(best["views_per_hour"]),rng.random(),bi*BLOCK_SIZE+(pi*10+fi)*pair_size,best))
    selected=[];families=set()
    for score,_,start,signal in sorted(pairs,reverse=True):
        # One candidate per matching product-feature pair. Avoid choosing near
        # variants after a failure; randomize among unused context/objectives.
        for offset in rng.sample(range(pair_size),pair_size):
            row=lookup(start+offset)
            if not eligible(row,filters,families):continue
            row["rank"]=dict(method="recent_youtube_demand",score=score,catalog_size=TOTAL,
                             position=len(selected)+1,signal={k:signal[k] for k in ("title","source","published","sampled","views_per_hour")})
            selected.append(row);families.add(row["family"]);break
        if len(selected)==limit:break
    return selected


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--exhaustive",action="store_true");a=p.parse_args()
    print(json.dumps(validate_index(a.exhaustive),indent=2))
