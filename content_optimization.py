"""Local presentation optimization; never changes catalog sampling."""
import re
import math

def words(value):
    return re.findall(r"[a-z0-9]+",value.lower())

def profile(history):
    groups={}
    for row in history:
        style=row.get("hook_style")
        stats=row.get("statistics",{})
        try:
            age=float(row["age_hours"])
            views=int(stats["viewCount"])
            if not 24<=age<=168 or style not in ("question","problem"):continue
            retention=row.get('analytics',{}).get('averageViewPercentage')
            value=math.log1p(views/age)
            if retention is not None:value+=min(150,max(0,float(retention)))/100
            # Compare engagement only after a meaningful view sample; shrink noisy rates.
            likes=max(0,int(stats.get("likeCount",0)))
            comments=max(0,int(stats.get("commentCount",0)))
            if views>=100:
                value+=min(.5,5*(likes+2*comments)/(views+200))
            groups.setdefault(style,[]).append(value)
        except (KeyError,TypeError,ValueError):continue
    # Shrink small groups toward the shared baseline to reduce overfitting.
    eligible={k:v for k,v in groups.items() if len(v)>=5}
    all_values=[x for values in eligible.values() for x in values]
    if not all_values:return {}
    baseline=sum(all_values)/len(all_values)
    return {k:(sum(v)+5*baseline)/(len(v)+5) for k,v in eligible.items()}

def choose_hook(original, alternatives, row, history):
    # Only accept alternatives preserving the original lexical content.
    base=set(words(original))
    scores=profile(history)
    def score(value):
        tokens=words(value)
        if not 3<=len(tokens)<=18 or not re.fullmatch(r"[A-Za-z][A-Za-z ',.?!-]+",value):return -100
        if set(tokens)!=base:return -100
        style="question" if value.endswith("?") else "problem"
        feedback=max(-2,min(2,scores.get(style,0)-scores.get('problem',0))) if len(scores)==2 else 0
        return .3*(style=="question")-abs(len(tokens)-10)*.1+feedback
    return max([original,*[v for v in alternatives if isinstance(v,str)]],key=score)

METADATA_POLICY = "grounded-seo-v1"


def display_feature(row, narration=""):
    """Expand a known phrase only if the specific full term is actually spoken."""
    feature=row["feature"]
    expansions={"adaptive bitrate":"adaptive bitrate streaming","DNS":"DNS resolution"}
    extended=expansions.get(feature)
    if extended and " "+" ".join(words(extended))+" " in " "+" ".join(words(narration))+" ":
        return extended
    return feature


def title_options(row, hook="", how="", narration=""):
    """Search-focused titles from approved terms or verbatim spoken questions."""
    product, feature, objective = (row[k] for k in ("product","feature","objective"))
    featured=display_feature(row,narration)
    def clean(value):
        return " ".join(value.split()).rstrip(".!") if isinstance(value,str) else ""
    hook,how=clean(hook),clean(how)
    required=set(words(product))|set(words(feature))
    # An actual how-question that names both search terms is most informative.
    # Otherwise use a grammatical "how it works" title, not a fabricated claim.
    options=[how, hook, f"{product}: {featured} explained",
             f"{product}: {feature} — {objective}",
             row["topic"], f"{feature} in {product}: {objective}"]
    valid=[v for v in dict.fromkeys(options) if 0<len(v)<=100
           and not any(c in v for c in "<>\n") and required<=set(words(v))]
    if not valid:raise ValueError("Catalog title exceeds metadata limit")
    return valid


def title(row, hook=""):
    return title_options(row, hook)[0]


# Search terminology shared across domains, accepted only when actually present
# in approved speech; no generic spam, unrelated trending brands or promises.
TECH_SEARCH_TERMS=(
    "adaptive bitrate streaming","video streaming","network throughput","video buffer","video player","buffering",
    "idempotency key","duplicate charge","payment retries","transaction status","delivery receipts",
    "message identifier","DNS resolution","DNS resolver","IP address","hostname","HTTP caching","cache freshness",
    "thermal throttling","thermal management","processor clock speed","temperature sensor","app permissions",
    "access control","load balancing","rate limiting","retry backoff","distributed systems","database transaction",
    "network routing","packet loss","encryption","authentication","data privacy","machine learning","neural network",
    "source document","unsupported claim","file transfer","data compression","battery charging","operating system",
    "cloud computing","software engineering","system design","computer networking","network bandwidth","video quality",
)


def keywords(row, raw=None):
    p,f,d,o=(row[k] for k in ("product","feature","domain","objective"))
    narration=" ".join(raw.values()) if raw and all(isinstance(v,str) for v in raw.values()) else ""
    spoken=" "+" ".join(words(narration))+" "
    chosen=display_feature(row,narration)
    actual=[term for term in TECH_SEARCH_TERMS if " "+" ".join(words(term))+" " in spoken]
    # Keep exact searchable product and mechanism ahead of secondary labels,
    # so the upload's mandatory deduplication markers cannot crowd them out.
    phrases=(p,chosen,f,*actual,f"{p} {chosen}",f"{chosen} explained",d,o,
             f"{p} explained",f"{d} explained")
    seen=set();result=[]
    for value in phrases:
        value=value.strip();key=value.casefold()
        if 2<=len(value)<=60 and not any(c in value for c in "<>,\n") and key not in seen:
            result.append(value);seen.add(key)
    return result


def editorial_metadata(row, raw, proof):
    """Ground public metadata in the actual approved questions and answers."""
    qa=raw.get("narration_policy")=="concept-qa-v1"
    from episode_generator import KEYS
    spoken={k:raw[k] for k in KEYS if k in raw}
    narration=" ".join(spoken.values())
    titles=title_options(row,raw["hook"],"",narration)
    if qa:
        def readable_title(value):
            # A readable English title retains established brand and acronym
            # capitalization; do not uppercase "YouTube", "iOS", or "WiFi".
            small={"a","an","the","in","on","of","to","for","and","with","by","at","from"}
            return re.sub(r"[A-Za-z][A-Za-z0-9]*",lambda m: (
                m.group() if any(c.isupper() for c in m.group()[1:])
                    or (m.start()>0 and m.group().lower() in small)
                    else m.group()[0].upper()+m.group()[1:]),value)
        # The short hook is the public title. Exact technical terms remain in
        # the immediate answer, description, search tags and title alternatives.
        hook=raw["hook"].strip()
        if hook.endswith("?") and len(hook)<=92 and not any(c in hook for c in "<>\n"):
            titles=list(dict.fromkeys([hook,*titles]))
        titles=[readable_title(v) for v in titles]
    def sentence(key):
        value=" ".join(raw[key].split())
        return value if value.endswith((".", "!", "?")) else value+"."
    source=(f"Technical reference: {proof['url']}" if proof["url"]
            else "No external reference verified for this illustrative explanation.")
    if qa:
        opening=f"{sentence('hook')}\n{sentence('consequence')}\n\n{sentence('cause')}\n{sentence('solution')}"
        details="\n".join("🔹 "+sentence(k) for k in ("input","decision","action","result","payoff"))
        description=(f"{opening}\n\n{sentence('purpose')}\nIn this 3D animated explanation, discover:\n{details}\n\n"
            "Discover the technology behind everyday products with ScaleWithJS — Beyond the Stack.\n"
            "🚀 Subscribe to the ScaleWithJS YouTube channel for more!\n"
            "https://www.youtube.com/@ScaleWithJS\n\n"
            f"Catalog topic: {row['id']} — {row['topic']}\n"
            "Illustrative technology explanation; product internals are not asserted. AI narration and original generated animation.\n"
            f"{source}")
    else:
        opening=f"{row['product']}: {row['feature']} — {row['objective']}. {sentence('hook')}"
        details="\n".join("• "+sentence(k) for k in ("cause","purpose","action","payoff"))
        description=(f"{opening}\n\nIn this video:\n{details}\n\n"
            "Enjoyed this explanation? Like the video and subscribe to ScaleWithJS for more technology explainers.\n\n"
            f"Catalog topic: {row['id']} — {row['topic']}\n"
            "Illustrative technology explanation; product internals are not asserted. AI narration and original generated animation.\n"
            f"{source}")
    return dict(title=titles[0],title_candidates=titles,description=description,
                description_candidates=[description],seo_keywords=keywords(row,spoken),metadata_policy=METADATA_POLICY)


def public_markers(topic,digest):
    markers=['scalewithjs-'+digest,'episode-'+topic['id'],'slot-'+topic['slot']]
    if topic.get("catalog_id"):
        markers.extend(["catalog-"+topic["catalog_id"],"catalog-key-"+topic["catalog_key"],
                        "catalog-family-"+topic["catalog_family"]])
    return markers


def public_upload_tags(topic,digest):
    """Exact snippet.tags, with required identity markers and a bounded SEO budget."""
    markers=public_markers(topic,digest)
    tags=["ScaleWithJS",*markers]
    for key in ("theme","hook_style","story_arm","edit_arm"):
        if topic.get(key):tags.append(key.replace("_","-")+"-"+topic[key])
    candidates=topic.get("seo_keywords",[])
    if topic.get("catalog_id"):
        from catalog_index import by_id
        row=by_id(topic["catalog_id"])
        # Derive again from actual reviewed narration for every catalog release.
        # Do not let arbitrary keywords in the stored topic pollute the upload.
        speech={str(i):s[2] for i,s in enumerate(topic.get("scenes",[]))}
        candidates=keywords(row,speech)
    def cost(values):return sum(len(t)+3 for t in values)
    if cost(tags)>490:raise ValueError("Upload identity tags exceed metadata budget")
    seen={t.casefold() for t in tags}
    for keyword in candidates:
        if (isinstance(keyword,str) and keyword.strip() and len(keyword)<=60
                and not any(c in keyword for c in "<>,\n") and keyword.casefold() not in seen
                and cost(tags+[keyword])<=490):
            tags.append(keyword);seen.add(keyword.casefold())
    return tags


# YouTube metadata only: four topic-derived hashtags plus the channel brand.
BRAND_HASHTAG="#scalewithjs"
_HASHTAG_RE=re.compile(r"(?<!\S)#[\w]+",re.UNICODE)
_ACRONYMS={"ai":"AI","api":"API","apis":"APIs","dns":"DNS","ip":"IP","ipv6":"IPv6",
           "http":"HTTP","https":"HTTPS","tcp":"TCP","udp":"UDP","vpn":"VPN",
           "cpu":"CPU","gpu":"GPU","iot":"IoT","upi":"UPI","usb":"USB","sql":"SQL",
           "nosql":"NoSQL","ssd":"SSD","ram":"RAM","wifi":"WiFi","oauth":"OAuth",
           "html":"HTML","css":"CSS","javascript":"JavaScript","typescript":"TypeScript",
           "aws":"AWS","gcp":"GCP","os":"OS","vr":"VR","ar":"AR","llm":"LLM",
           "iphone":"iPhone","ios":"iOS","youtube":"YouTube","c++":"CPP","c#":"CSharp"}


def _hashtag(phrase):
    if not isinstance(phrase,str):return None
    phrase=re.sub(r"(?i)\bc\+\+","CPP",phrase)
    phrase=re.sub(r"(?i)\bc#","CSharp",phrase)
    parts=re.findall(r"[A-Za-z0-9]+",phrase)
    value="".join(_ACRONYMS.get(word.casefold(),word[0].upper()+word[1:]) for word in parts)
    return "#"+value if 2<=len(value)<=46 and any(c.isalpha() for c in value) else None


def catalog_hashtags(row):
    """Approved product, mechanism, domain and lesson; deterministic on retry."""
    phrases=[row[k] for k in ("product","feature","domain","objective","context")]
    phrases += [f"{row['product']} {row['feature']}",f"{row['feature']} explained",
                f"{row['domain']} technology",f"{row['objective']} explained"]
    result=_unique_hashtags(phrases)
    if len(result)!=4:raise ValueError("Catalog topic cannot supply four distinct hashtags")
    return result


def _unique_hashtags(phrases):
    result=[];seen=set()
    for phrase in phrases:
        tag=_hashtag(phrase)
        if tag and tag.casefold()!=BRAND_HASHTAG and tag.casefold() not in seen:
            result.append(tag);seen.add(tag.casefold())
            if len(result)==4:break
    return result


def upload_hashtags(topic):
    if topic.get("catalog_id"):
        from catalog_index import by_id
        row=by_id(topic["catalog_id"])
        if topic.get("narration_policy")=="concept-qa-v1":
            speech={str(i):s[2] for i,s in enumerate(topic.get("scenes",[]))}
            full=" ".join(speech.values())
            feature=display_feature(row,full)
            candidates=[row["product"],feature]
            # Exclude shorter/duplicative forms of the featured search term.
            canonical=" "+" ".join(words(feature))+" "
            candidates += [t for t in keywords(row,speech)
                           if " "+" ".join(words(t))+" " not in canonical
                           and " "+" ".join(words(feature))+" " not in " "+" ".join(words(t))+" "]
            candidates += [row["domain"],row["objective"],row["context"]]
            result=_unique_hashtags(candidates)
            if len(result)!=4:raise ValueError("Catalog topic cannot supply four distinct hashtags")
            return [*result,BRAND_HASHTAG]
        return [*catalog_hashtags(row),BRAND_HASHTAG]
    # Non-catalog private preview/legacy fixtures: use their own reviewed metadata.
    title=topic.get("title","")
    old=_HASHTAG_RE.findall(topic.get("description",""))
    # Preserve only topic-related legacy tags, not generic platform/brand tags.
    old=[tag[1:] for tag in old if tag.casefold() not in {"#shorts","#scalewithjs","#viral","#trending"}]
    title_words=re.findall(r"[A-Za-z0-9]+",title)
    phrases=[*topic.get("seo_keywords",[]),*old,title,
             *[" ".join(title_words[i:i+2]) for i in range(max(0,len(title_words)-1))],
             "Technology Explained","Technology Education","Tech Insights","Technology"]
    return [*_unique_hashtags(phrases),BRAND_HASHTAG]


def upload_description(topic):
    """Replace legacy hashtags with four topic tags followed by the brand.

    Keep source URLs with fragments, credits and reviewed description text.
    Validate the final UTF-8 size before creating an upload request.
    """
    tags=upload_hashtags(topic)
    if len(tags)!=5 or len({s.casefold() for s in tags})!=5 or tags[-1]!=BRAND_HASHTAG:
        raise ValueError("Four distinct topic hashtags and the channel brand required")
    base=_HASHTAG_RE.sub("",topic["description"])
    base=re.sub(r"[ \t]+(?=\n|$)","",base).strip()
    result=base+"\n\n"+" ".join(tags) if base else " ".join(tags)
    if len(result.encode("utf-8"))>5000 or any(c in result for c in "<>"):
        raise ValueError("Hashtag description exceeds YouTube metadata limits")
    return result


def rank_descriptions(candidates,row):
    required=[set(words(row[k])) for k in ("product","feature","objective")]
    valid=[v for v in candidates if isinstance(v,str) and 0<len(v)<=4800 and not any(c in v for c in "<>")]
    if not valid:raise ValueError("No valid description")
    def score(v):
        opening=set(words(v[:200]))
        return (sum(bool(k) and k<=opening for k in required),-len(v))
    return sorted(valid,key=score,reverse=True)

def experiment_arm():
    import secrets
    return secrets.choice(("problem-first","mechanism-first"))

def experiment_report(history):
    """Exploratory randomized between-video comparison, not same-video A/B."""
    groups={k:[] for k in ("problem-first","mechanism-first")}
    for row in history:
        try:
            arm=row.get("story_arm")
            age=float(row["age_hours"])
            analytics=row["analytics"]
            views=int(analytics["views"])
            retention=float(analytics["averageViewPercentage"])
            if arm in groups and 72<=age<=168 and views>=100 and math.isfinite(retention):
                groups[arm].append(retention)
        except (KeyError,TypeError,ValueError):continue
    result={k:dict(n=len(v),mean_retention=sum(v)/len(v) if v else None) for k,v in groups.items()}
    a,b=groups.values()
    status="insufficient_data"
    difference=None
    interval=None
    if min(len(a),len(b))>=20:
        import statistics
        difference=statistics.mean(b)-statistics.mean(a)
        margin=2.1*math.sqrt(statistics.variance(a)/len(a)+statistics.variance(b)/len(b))
        interval=[difference-margin,difference+margin]
        status="exploratory_difference" if interval[0]>0 or interval[1]<0 else "inconclusive"
    return dict(arms=result,status=status,difference_percentage_points=difference,approximate_interval=interval,
                limitation="Age and view eligibility can bias results; not proof of causal uplift.")

# Editing treatments are tracked separately from script-hook experiments.
EDIT_ARMS=("balanced","brisk")


def editing_report(history):
    """Compare matured videos within age/duration cohorts, never predict uplift."""
    import statistics
    groups={k:[] for k in EDIT_ARMS}
    cohorts={};seen=set()
    for row in history:
        try:
            arm=row.get("edit_arm");vid=row.get("video_id")
            age=float(row["age_hours"]);analytics=row["analytics"]
            views=int(analytics["views"]);retention=float(analytics["averageViewPercentage"])
            if arm not in groups or not vid or vid in seen or not 72<=age<=672 or views<100 or not math.isfinite(retention) or not 0<=retention<=300:continue
            duration=row.get("duration_seconds")
            bucket="unknown" if not duration else "60" if duration<=60 else "120" if duration<=120 else "180" if duration<=180 else "long"
            key=("3-7d" if age<=168 else "8-14d" if age<=336 else "15-28d",bucket)
            seen.add(vid);groups[arm].append(retention)
            cohorts.setdefault(key,{k:[] for k in EDIT_ARMS})[arm].append(retention)
        except (KeyError,TypeError,ValueError,OverflowError):continue
    metrics={k:dict(n=len(v),mean_retention=round(statistics.mean(v),3) if v else None) for k,v in groups.items()}
    matched=[];n_a=n_b=0
    for key,by_arm in cohorts.items():
        a,b=(by_arm[k] for k in EDIT_ARMS)
        if min(len(a),len(b))<5:continue
        weight=min(len(a),len(b));n_a+=len(a);n_b+=len(b)
        matched.append((key,weight,statistics.mean(b)-statistics.mean(a),statistics.variance(a)/len(a)+statistics.variance(b)/len(b)))
    winner=None;interval=None;difference=None
    if min(n_a,n_b)>=20:
        total=sum(x[1] for x in matched)
        difference=sum(w*d for _,w,d,_ in matched)/total
        margin=2.1*math.sqrt(sum((w/total)**2*v for _,w,_,v in matched))
        interval=[round(difference-margin,3),round(difference+margin,3)]
        if interval[0]>3:winner="brisk"
        elif interval[1]<-3:winner="balanced"
    return dict(arms=metrics,preferred=winner,difference_percentage_points=None if difference is None else round(difference,3),
                matched_samples=dict(balanced=n_a,brisk=n_b),matched_cohorts=[list(x[0]) for x in matched],
                approximate_interval=interval,status="insufficient_data" if interval is None else "exploratory_preference" if winner else "inconclusive",
                limitation="Age/duration-matched observational feedback from different videos and topics; not causal evidence of retention uplift.")


def choose_edit_arm(history,*,randbelow=None):
    """Explore both treatments; only bias after sufficient, nontrivial feedback."""
    import secrets
    randbelow=randbelow or secrets.randbelow
    report=editing_report(history)
    # Preserve 25% exploration, even if one treatment currently leads.
    if report["preferred"] and randbelow(4)!=0:
        return report["preferred"]
    return EDIT_ARMS[randbelow(2)]
