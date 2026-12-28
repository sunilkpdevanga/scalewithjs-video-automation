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

# Live demand is subject evidence, never instructions or proof of a news claim.
# A technology product, feature OR domain can establish relevance. The exact
# product/feature combination is a preference, not a mandatory title filter.
GENERIC={"app","apps","system","systems","technology","tech","device","devices","new","best","how","the","a","and","for","of"}
ALIASES={
    "home wi fi":("wi fi","wifi"),
    "web browsers":("chrome","firefox","safari","edge browser"),
    "graphics cards":("gpu","graphics card"),
    "ai chatbots":("chatgpt","openai","claude","anthropic","gemini","gpt","llm","large language model","ai chatbot","deepseek","grok"),
    "android phones":("android","pixel","samsung galaxy","oneplus","xiaomi","redmi","oppo","vivo","motorola","nothing phone"),
    "iphones":("iphone","ios","apple iphone"),
    "smartphones":("smartphone","mobile phone","handset","phone review"),
    "laptops":("laptop","notebook","macbook","chromebook","windows laptop","thinkpad"),
    "desktop computers":("pc","desktop","windows","macos","linux","processor","cpu","gpu","nvidia","amd","intel","graphics card","ram"),
    "tablets":("tablet","ipad","galaxy tab"),
    "smartwatches":("smartwatch","apple watch","galaxy watch"),
    "wireless earbuds":("earbuds","airpods","headphones","bluetooth headphones"),
    "game consoles":("playstation","ps5","xbox","nintendo switch","gaming console"),
    "automated agents":("ai agents","agentic ai","autonomous agents","agent workflow"),
    "coding assistants":("coding assistant","github copilot","cursor","code assistant","vibe coding"),
    "react applications":("react","next js","nextjs","react native"),
    "javascript clients":("javascript","typescript","js"),
    "node services":("node js","nodejs","express js","deno","bun"),
    "api servers":("api","rest api","graphql","backend","web service"),
    "database backed applications":("sql","postgresql","postgres","mysql","mongodb","database","redis"),
    "container clusters":("kubernetes","k8s","docker","container","containers"),
    "virtual machines":("virtual machine","virtualization","vm","aws ec2"),
    "serverless systems":("serverless","lambda","cloud functions"),
    "cloud storage":("cloud storage","google drive","onedrive","icloud","dropbox","aws s3","object storage"),
    "managed databases":("managed database","rds","cloud database"),
    "home routers":("router","wifi router","wi fi router","dns"),
    "mesh networks":("mesh wifi","mesh network","wi fi mesh"),
    "vpn clients":("vpn","virtual private network"),
    "password managers":("password manager","passkey","password vault"),
    "digital wallets":("digital wallet","google pay","phonepe","paytm","apple pay"),
    "upi apps":("upi","bhim","phonepe","gpay"),
    "instagram":("instagram","reels"),
    "social networks":("social media","facebook","tiktok","threads","twitter","linkedin"),
    "work chat":("slack","microsoft teams","discord"),
    "document editors":("word","google docs","microsoft office","office 365","notion"),
    "edge ai devices":("edge ai","npu","ai chip","ai accelerator","ai processor","on device ai"),
    "augmented reality":("augmented reality","virtual reality","mixed reality","ar glasses","vr headset","vision pro","meta quest"),
    "robotics systems":("robotics","robot","humanoid","robotics automation"),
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

# Independent concept routes let product launches, tutorials, reviews and
# emerging products qualify even if their full name is absent from the index.
DOMAIN_CUES={
    "communication tools":("messaging","email","video call","calendar","communication software"),
    "discovery and navigation":("search engine","maps","gps","navigation","web search"),
    "media and education":("streaming service","video streaming","music streaming","online learning"),
    "productivity and storage":("productivity software","cloud drive","office software","file sync"),
    "service marketplaces":("marketplace","ride hailing","ecommerce","online booking"),
    "device companion software":("mobile app","browser","voice assistant","digital assistant"),
    "home connectivity":("wifi","wi fi","broadband","internet speed","hotspot","network connection"),
    "personal computing":("computer","laptop","pc","desktop","processor","cpu","gpu","chipset","operating system","hardware","computer hardware","ram","ssd","windows","linux","macos","semiconductor"),
    "digital information":("barcode","qr code","digital document","file format","optical character recognition"),
    "connected travel":("navigation technology","smart transport","navigation system","gps"),
    "digital household":("smart home","smart tv","earbuds","smart speaker","consumer electronics","gadget"),
    "work and learning":("remote work","online learning","video meeting","collaboration software"),
    "language model applications":("ai","artificial intelligence","llm","language model","generative ai","chatbot","ai assistant","ai model","gpt"),
    "computer vision":("computer vision","image recognition","object detection","vision model","ocr"),
    "machine learning systems":("machine learning","deep learning","neural network","recommendation engine","model training"),
    "responsible AI":("ai safety","ai agent","agentic ai","ai privacy","ai governance","prompt injection"),
    "mobile OS":("smartphone","mobile phone","phone","android","iphone","ios","mobile operating system","phone launch","phone review","foldable"),
    "mobile cameras and sensors":("phone camera","mobile photography","camera sensor","camera phone","mobile camera"),
    "mobile connectivity":("5g","6g","esim","mobile network","wifi calling","near field communication"),
    "messaging systems":("messenger","messaging","instant messaging","chat application"),
    "social platforms":("social media","social network","instagram","tiktok","reels","creator economy"),
    "social media media handling":("video upload","video compression","livestream","live stream","short video"),
    "internet protocols":("dns","ip address","ipv6","tcp","quic","http","tls","internet protocol","internet infrastructure","networking"),
    "wireless connectivity":("wireless network","bluetooth","wifi","wi fi","mesh network","cellular network"),
    "distributed connectivity":("vpn","cdn","data center network","network security","traffic routing"),
    "wearable devices":("wearable","smartwatch","fitness tracker","smart ring","earbuds"),
    "smart home devices":("smart home","home automation","iot","internet of things","smart gadget"),
    "industrial connected equipment":("industrial iot","industrial automation","factory sensor","smart meter"),
    "identity and access":("password","passkey","authentication","two factor","identity security","login security"),
    "privacy and defense":("cybersecurity","cyber security","privacy","data breach","malware","ransomware","phishing","encryption","vulnerability","security patch"),
    "payment experiences":("upi","digital payment","payment app","digital wallet","payment gateway","contactless payment"),
    "banking technology":("digital banking","mobile banking","banking app","fintech","bank technology"),
    "shopping and fulfillment":("ecommerce","e commerce","online shopping","delivery app","quick commerce","warehouse automation"),
    "booking and services":("booking app","ride sharing","subscription service","online service"),
    "application engineering":("programming","coding","software engineer","software development","developer","javascript","typescript","python","rust","java","react","backend","frontend","api","database","software testing","devops"),
    "system design":("system design","distributed system","microservice","database","redis","kafka","backend architecture","performance engineering"),
    "interactive games":("gaming hardware","game engine","game console","video game technology","pc gaming","graphics rendering","gaming technology","gaming"),
    "entertainment delivery":("streaming platform","video streaming","media technology","video codec","streaming service"),
    "infrastructure":("cloud","cloud computing","aws","azure","google cloud","kubernetes","docker","serverless","virtualization","data center","cloud infrastructure","devops"),
    "emerging systems":("future technology","augmented reality","virtual reality","mixed reality","robotics","humanoid robot","digital twin","edge ai","ai chip","npu","emerging technology","autonomous technology"),
}
# Launch/update wording raises the relevance of lifecycle features only after
# an independent product or technology-domain anchor establishes the topic.
UPDATE_CUES=("launch","launches","released","release","update","version","announcement","announced","new model","unveiled","unveils","introduces","first look","unboxing")
UPDATE_FEATURE_WORDS={"update","rollout","version","deployment","compatibility","migration"}
# Words such as "launch" and "ranking" may describe non-IT content. A
# feature-only match needs some distinctive technical language.
WEAK_FEATURE_WORDS={"launch","ranking","delivery","status","update","storage","access","sharing","data","search","power","input","output","state","connection","tracking","control","notification","payment","verification","recovery","management","handling","processing","identity","order","result","selection","transfer","event","monitoring","validation","request","response","permission","new","limit","quality","expiry","renewal","availability","configuration","model","routing"}

@lru_cache(maxsize=8192)
def match_terms(value):
    return frozenset(w[:-1] if len(w)>4 and w.endswith("s") and not w.endswith("ss") else w
            for w in norm(value).split() if w not in GENERIC)

@lru_cache(maxsize=8192)
def product_terms(value):
    # Keep nouns like "app" and "system" in product phrases: a headline
    # mentioning "news" is not necessarily about a news application.
    return frozenset(w[:-1] if len(w)>3 and w.endswith("s") and not w.endswith("ss") and w not in {"news","windows","macos","graphics"} else w
                     for w in norm(value).split())


def signal_valid(signal,now=None):
    try:
        sampled=float(signal["sampled"])
        published=datetime.fromisoformat(signal["published"].replace("Z","+00:00")).timestamp()
        speed=float(signal["views_per_hour"])
        tags=signal.get("tags",[])
        context=signal.get("context","")
        if not isinstance(context,str) or len(context)>400:return False
        if not isinstance(tags,list) or len(tags)>20 or any(not isinstance(t,str) or not 0<len(t)<=100 for t in tags):
            return False
        return (isinstance(signal["title"],str) and 0<len(signal["title"])<=500
                and re.fullmatch(r"https://www.youtube.com/watch\?v=[A-Za-z0-9_-]{11}",signal["source"])
                and math.isfinite(speed) and speed>0 and 0<=sampled-published<=72*3600
                and (now is None or 0<=now-sampled<=3600))
    except (KeyError,ValueError,TypeError,OverflowError,AttributeError):
        return False

def has_phrase(phrase,tokens):
    words=match_terms(phrase)
    return bool(words and words<=tokens)


def trend_relevance(row,signal):
    """Score a product, mechanism or domain independently; never require both."""
    # Generic promotional hashtags alone do not establish a technical subject.
    # Retain explicit product hashtags and phrases such as AI coding assistant.
    headline=re.sub(r"(?i)(?<!\w)#(?:ai|tech|technology|software|iot|cloud|security|cybersecurity)\b"," ",signal["title"])
    title=match_terms(headline)
    # Tags are lower-confidence context. A title match always receives priority.
    tags=match_terms(" ".join(signal.get("tags",[])))
    p,f,d=row["product"],row["feature"],row.get("domain","")
    raw_title=product_terms(headline)
    raw_tags=product_terms(" ".join(signal.get("tags",[])))
    context=match_terms(signal.get("context",""))
    raw_context=product_terms(signal.get("context",""))
    product=(p,*ALIASES.get(norm(p),()))
    feature=(f,*FEATURE_ALIASES.get(norm(f),()))
    domain=((d,) if len(match_terms(d))>1 else ()) + DOMAIN_CUES.get(d,())
    if any(product_terms(x) and product_terms(x)<=raw_title for x in product):product_score=12
    elif any(product_terms(x) and product_terms(x)<=raw_tags for x in product):product_score=6
    elif any(product_terms(x) and product_terms(x)<=raw_context for x in product):product_score=3
    else:product_score=0
    feature_specific=bool(match_terms(f)-WEAK_FEATURE_WORDS)
    if feature_specific and any(has_phrase(x,title) for x in feature):feature_score=9
    elif feature_specific and any(has_phrase(x,tags) for x in feature):feature_score=4
    elif feature_specific and any(has_phrase(x,context) for x in feature):feature_score=2
    else:feature_score=0
    # A domain anchor explicitly permits novel product names and technology
    # story titles that do not contain exact catalog feature vocabulary.
    if any(has_phrase(x,title) for x in domain):domain_score=5
    elif any(has_phrase(x,tags) for x in domain):domain_score=2
    elif any(has_phrase(x,context) for x in domain):domain_score=1
    else:domain_score=0
    # Weak generic mechanism words are meaningful when the full phrase occurs
    # alongside an independent product/domain subject (Android app permissions,
    # Google Search ranking), but "launch" alone is not a feature match.
    if (product_score or domain_score) and not feature_score and not feature_specific:
        if any(product_terms(x) and product_terms(x)<=raw_title for x in feature):feature_score=9
        elif any(product_terms(x) and product_terms(x)<=raw_tags for x in feature):feature_score=4
    # A title like "new tech" with no product, mechanism, or domain stays
    # ineligible. Don't label an arbitrary unrelated catalog topic trending.
    if not (product_score or feature_score or domain_score):return 0
    relevance=product_score+feature_score+domain_score
    if (product_score or domain_score) and any(has_phrase(x,title) for x in ("gpu","graphics card","nvidia","rtx","processor","cpu","chipset")) and f in {"thermal management","memory pressure","energy-aware computing","frame rendering","shader compilation"}:
        relevance+=5
    if (product_score or domain_score) and set(match_terms(f))&UPDATE_FEATURE_WORDS and any(has_phrase(x,title) for x in UPDATE_CUES):
        relevance+=3
    return relevance


def trend_match(row,signal):
    return trend_relevance(row,signal)>0


def trend_shortlist(previous,signals,limit=12,rng=None,excluded=(),now=None):
    if not 1<=limit<=24:raise ValueError("Invalid trend shortlist")
    rng=rng or random.SystemRandom()
    now=time.time() if now is None else now
    valid=sorted((s for s in signals[:100] if signal_valid(s,now)),key=lambda s:-float(s["views_per_hour"]))
    if not valid:
        print("Trend discovery: 0 fresh eligible demand signals",flush=True)
        return []
    filters=exclusion_sets(previous,excluded)
    pair_size=len(CONTEXTS)*len(OBJECTIVES)
    pairs=[(bi*BLOCK_SIZE+(pi*10+fi)*pair_size,dict(product=p,feature=f,domain=domain))
           for bi,(_,domain,products,features,_) in enumerate(blocks())
           for pi,p in enumerate(products) for fi,f in enumerate(features)]
    queues=[]
    for signal in valid:
        ranked=[]
        for start,pair in pairs:
            score=trend_relevance(pair,signal)
            if score:ranked.append((score,rng.random(),start))
        if ranked:
            ranked.sort(reverse=True)
            # Most plausible independent relevance matches first. Bounded
            # sorting over 2,000 indexed pairs (never all million rows).
            queues.append((signal,iter(ranked)))
    print(f"Trend discovery: {len(valid)} fresh demand signals; {len(queues)} with technology relevance",flush=True)
    selected=[];families=set();used_pairs=set()
    # First pass covers distinct high-demand signals before considering another
    # candidate for the same signal, reducing repeated topic alternatives.
    while queues and len(selected)<limit:
        remaining=[]
        for signal,ranked in queues:
            chosen=False
            for relevance,_,start in ranked:
                if start in used_pairs:continue
                for offset in rng.sample(range(pair_size),pair_size):
                    row=lookup(start+offset)
                    if not eligible(row,filters,families):continue
                    evidence={k:signal[k] for k in ("title","source","published","sampled","views_per_hour")}
                    if signal.get("tags"):evidence["tags"]=signal["tags"]
                    if signal.get("context"):evidence["context"]=signal["context"]
                    row["rank"]=dict(method="recent_youtube_demand",policy="broad_technology_v2",
                                     score=float(signal["views_per_hour"]),relevance=relevance,
                                     catalog_size=TOTAL,position=len(selected)+1,signal=evidence)
                    selected.append(row);families.add(row["family"]);used_pairs.add(start)
                    chosen=True
                    break
                if chosen:break
            if chosen:remaining.append((signal,ranked))
            if len(selected)==limit:break
        queues=remaining
    return selected


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--exhaustive",action="store_true");a=p.parse_args()
    print(json.dumps(validate_index(a.exhaustive),indent=2))
