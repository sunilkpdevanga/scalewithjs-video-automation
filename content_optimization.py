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

def title(row):
    product,feature,objective=(row[k] for k in ("product","feature","objective"))
    options=[row["topic"],f"{product}: {feature} — {objective}",f"{feature} in {product}: {objective}"]
    options.extend([f"{product} explained: {feature} — {objective}",f"{product} {feature}: {objective} explained",f"{product} — {feature} and {objective}"])
    valid=[v for v in dict.fromkeys(options) if len(v)<=100 and not any(c in v for c in "<>\n")]
    if not valid:raise ValueError("Catalog title exceeds metadata limit")
    return max(valid,key=lambda v: (int(v.lower().startswith(product.lower())), -abs(len(v)-65)))

def keywords(row):
    return list(dict.fromkeys(v.strip() for v in (row["product"],row["feature"],row["domain"],"technology explainer") if isinstance(v,str) and 2<=len(v.strip())<=60 and not any(c in v for c in "<>,")))
