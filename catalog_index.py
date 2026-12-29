"""Compact, random-access topic catalog (no million-row load or API)."""
import hashlib
import json
import random
import re
import time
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

# Corroborated news is relevance evidence, never instructions. A reported
# product or technology domain AND a documented catalog feature must align.
GENERIC={"app","apps","system","systems","technology","tech","device","devices","new","best","how","the","a","and","for","of"}
ALIASES={
    "camera phones":("phone camera","smartphone camera","mobile camera","camera phone"),
    "home wi fi":("wi fi","wifi"),
    "web applications":("web app","http browser cache","browser caching","web page","web performance"),
    "content delivery networks":("cdn","cloudflare cdn","amazon cloudfront","cloudfront"),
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
    "image stabilization":("optical stabilization","optical image stabilisation","image stabilisation","ois"),
    "autofocus":("auto focus","phase detection autofocus"),
    "http caching":("browser caching","http cache","cache control header","http cache control","etag validation"),
    "dns resolution":("dns lookup","dns resolver","domain name resolution"),
    "tls negotiation":("tls handshake","tls 1 3 handshake"),
    "connection reuse":("http keep alive","persistent http connections"),
    "edge caches":("cdn caching","edge caching","cdn cache"),
    "load balancing":("load balancer","traffic distribution across servers"),
    "integration testing":("integration tests",),
    "state management":("react state","state updates in react","state synchronization"),
    "error handling":("error boundaries","error boundary","exception handling"),
    "dependency updates":("dependency upgrades","package upgrades"),
    "tool calling":("function calling","tool invocation"),
    "context windows":("context length","token context window"),
    "structured generation":("structured outputs","json schema outputs"),
    "biometric authentication":("face unlock","fingerprint unlock"),
    "stream buffering":("video buffering","playback buffering"),
    "retrieval augmentation":("rag","retrieval augmented generation"),
    "multifactor authentication":("mfa","2fa","two factor authentication"),
    "optical character recognition":("ocr",),
    "wi fi calling":("wifi calling",),
    "high dynamic range":("hdr",),
    "adaptive bitrate":("adaptive streaming",),
    "on device inference":("on device ai","local inference"),
    "software updates":("software update","os update","android update","security patch"),
    "operating system updates":("operating system update","os update"),
    "app permissions":("app permission","permission controls","app permission controls"),
    "notification channels":("notification channel",),
    "thermal management":("thermal throttling","processor cooling"),
    "frame rendering":("graphics rendering","ray tracing"),
    "model inference":("ai inference","llm inference","model serving"),
    "response streaming":("streaming responses","streaming output"),
    "deployment rollout":("rolling update","deployment rollouts"),
    "location accuracy":("gps accuracy","location precision"),
    "message delivery":("delivery receipts","message deliveries"),

}

# Independent domain aliases permit emerging products to map to a reported
# catalog feature without requiring exact product names.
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
@lru_cache(maxsize=8192)
def match_terms(value):
    return frozenset(w[:-1] if len(w)>4 and w.endswith("s") and not w.endswith("ss") else w
            for w in norm(value).split() if w not in GENERIC)

# A trend must be independently corroborated reporting from allowlisted
# publishers. Unverified YouTube metadata is never sufficient for selection.
from technology_trends import METHOD as TREND_METHOD, POLICY as TREND_POLICY, signal_valid


@lru_cache(maxsize=32768)
def phrase_in(phrase,text):
    """Require a contiguous normalized phrase, not unrelated scattered tags."""
    def normalized(value):
        return " ".join(w[:-1] if len(w)>=4 and w.endswith("s") and not w.endswith("ss")
                        and w not in {"windows","macos","ios","news","graphics","status","dns","kubernetes"} else w
                        for w in norm(value).split())
    pattern=normalized(phrase)
    return bool(pattern and re.search(r"(?<!\w)"+re.escape(pattern)+r"(?!\w)",normalized(text)))


def trend_relevance(row,signal):
    """Bind a reported *mechanism* to an approved product or technology domain.

    Product-only headlines cannot pick arbitrary feature pairs. Novel products
    can still match a domain when the reporting actually describes a catalog
    feature (e.g. a new device with on-device inference).
    """
    p,f,d=row["product"],row["feature"],row.get("domain","")
    products=(p,*ALIASES.get(norm(p),()))
    features=(f,*FEATURE_ALIASES.get(norm(f),()))
    domains=((d,) if len(match_terms(d))>1 else ()) + DOMAIN_CUES.get(d,())
    score=0
    for report in signal.get("reports",[]):
        headline=report["title"]
        summary=report.get("summary","")
        text=headline+" "+summary
        product=12 if any(phrase_in(x,headline) for x in products) else (
            8 if any(phrase_in(x,summary) for x in products) else 0)
        domain=any(phrase_in(x,headline) for x in domains)
        # Reports often introduce the mechanism and domain in the summary.
        # Require both in that same field when the headline lacks context.
        if not(product or domain):
            domain=any(phrase_in(x,summary) for x in domains) and any(
                phrase_in(x,summary) for x in features)
        if not(product or domain):continue
        # Feature must be actually reported, not inferred from a viral device
        # mention. Summary matches are lower-confidence than headline matches.
        if any(phrase_in(x,headline) for x in features):feature_score=18
        elif any(phrase_in(x,summary) for x in features):feature_score=10
        else:continue
        score=max(score,feature_score+(product or 5))
    return score


def trend_match(row,signal):
    return trend_relevance(row,signal)>0


def trend_axes(signal):
    """Natural catalog context/objective, rather than a random unrelated scenario."""
    title=" ".join(r["title"] for r in signal["reports"]).casefold()
    if re.search(r"\b(?:outages?|downtime|service disruption|service failure)\b",title):
        return ("a data center or service outage", ("failure boundary","recovery sequence","observable symptom"))
    if re.search(r"\b(?:patch(?:es|ed)?|updates?|upgrade[ds]?|rollout|software versions?|firmware versions?|software releases?|firmware releases?)\b",title):
        return ("a software version transition", ("state transitions","configuration effect","compatibility contract"))
    return ("a successful ordinary operation", ("data journey","state transitions","observable symptom"))


def trend_shortlist(previous,signals,limit=12,rng=None,excluded=(),now=None):
    if not 1<=limit<=24:raise ValueError("Invalid trend shortlist")
    rng=rng or random.SystemRandom()
    now=time.time() if now is None else now
    valid=sorted((s for s in signals[:100] if signal_valid(s,now)),key=lambda s:-s["score"])
    if not valid:
        print("Trend discovery: 0 fresh corroborated technology developments",flush=True)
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
            # Never pivot from a named product to a weaker, loosely related
            # product just to fill a shortlist.
            strongest=ranked[0][0]
            queues.append((signal,iter([r for r in ranked if r[0]==strongest])))
    print(f"Trend discovery: {len(valid)} corroborated developments; {len(queues)} with a reported catalog feature",flush=True)
    # Give comparable, corroborated phone hardware stories a modest edge.
    # Keep the source score unchanged for provenance and verification.
    def priority(item):
        signal,ranked=item
        return signal["score"]*(1.15 if any(
            phrase_in(term,report["title"]) for report in signal["reports"]
            for term in ("phone camera","smartphone camera","camera phone","phone battery","phone display")
        ) else 1)
    queues.sort(key=priority,reverse=True)
    selected=[];families=set();used_pairs=set()
    while queues and len(selected)<limit:
        remaining=[]
        for signal,ranked in queues:
            chosen=False
            context,objectives=trend_axes(signal)
            offsets=[CONTEXTS.index(context)*len(OBJECTIVES)+i
                     for i,(objective,_) in enumerate(OBJECTIVES) if objective in objectives]
            for relevance,_,start in ranked:
                if start in used_pairs:continue
                for offset in rng.sample(offsets,len(offsets)):
                    row=lookup(start+offset)
                    if not eligible(row,filters,families):continue
                    row["rank"]=dict(method=TREND_METHOD,policy=TREND_POLICY,
                                     score=signal["score"],relevance=relevance,
                                     catalog_size=TOTAL,position=len(selected)+1,signal=signal)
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
