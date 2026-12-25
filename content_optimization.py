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
            groups.setdefault(style,[]).append(math.log1p(views/age))
        except (KeyError,TypeError,ValueError):continue
    return {k:sum(v)/len(v) for k,v in groups.items() if len(v)>=5}

def choose_hook(original, alternatives, row, history):
    # Only accept alternatives preserving the original lexical content.
    base=set(words(original))
    scores=profile(history)
    def score(value):
        tokens=words(value)
        if not 3<=len(tokens)<=18 or not re.fullmatch(r"[A-Za-z][A-Za-z ',.?!-]+",value):return -100
        if set(tokens)!=base:return -100
        style="question" if value.endswith("?") else "problem"
        return 2*(style=="question")-abs(len(tokens)-10)*.1+max(-1,min(1,scores.get(style,0)-scores.get("problem",0)))
    return max([original,*[v for v in alternatives if isinstance(v,str)]],key=score)

def title(row):
    product,feature,objective=(row[k] for k in ("product","feature","objective"))
    options=[row["topic"],f"{product}: {feature} — {objective}",f"{feature} in {product}: {objective}"]
    valid=[v for v in options if len(v)<=100 and not any(c in v for c in "<>\n")]
    if not valid:raise ValueError("Catalog title exceeds metadata limit")
    return max(valid,key=lambda v: (int(v.lower().startswith(product.lower())), -abs(len(v)-65)))

def keywords(row):
    return list(dict.fromkeys(v.strip() for v in (row["product"],row["feature"],row["domain"],"technology explainer") if isinstance(v,str) and 2<=len(v.strip())<=60 and not any(c in v for c in "<>,")))
