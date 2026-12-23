"""Align speech to an extensible visual catalog without network calls."""
from collections import Counter
import json
from pathlib import Path
import re
import wave

def terms(text):
    return re.findall(r"[^\W_]+",text.casefold())

def imported(out,audio,word_file):
    from render import run
    run('ffmpeg','-v','error','-y','-i',audio,'-vn','-ar',48000,'-ac',1,'-c:a','pcm_s16le',out/'voice.wav')
    with wave.open(str(out/'voice.wav')) as w:
        duration=w.getnframes()/48000
    rows=json.loads(Path(word_file).read_text())
    rows=rows.get('words',[]) if isinstance(rows,dict) else rows
    cues=[]
    line=[]
    end=0
    for row in rows:
        a,b,w=float(row['start']),float(row['end']),row['word'].strip()
        if not w or not end<=a<b<=duration+.04 or any(c in w for c in '{}\\\n'):
            raise ValueError('Inconsistent transcript at '+str(a))
        if line and (len(line)>=8 or a-end>.52):
            cues.append((line[0][0],end,line))
            line=[]
        line.append((a,b,w))
        end=b
        if w.endswith(('.','!','?','。','！','？')):
            cues.append((line[0][0],end,line))
            line=[]
    if line:
        cues.append((line[0][0],end,line))
    if not cues:
        raise ValueError('Missing timestamped words')
    return [0,duration],cues

# Each tag is a possible spoken phrase. More specific matches win.
catalog={
 'cache':['cache hit','cached response','redis','cache','cached product'],
 'miss':['cache miss','key expires','cache expiry','expired key'],
 'load':['database overload','database','queries','latency','cache stampede'],
 'share':['coalesce','coalescing','one worker','single flight','distributed lock'],
 'recover':['timeout','timeouts','jitter','stale','expiry','recovery'],
 'aisle':['server room','server','servers','datacenter','data center'],
 'tap':['shopper','shoppers','shopping','open the listing','taps','tap'],
 'product':['watch','wristwatch','timepiece','automatic watch'],
 'crowd':['many shoppers','thousands of shoppers','thousands of users','many phones'],
 'delay':['loading screen','page stalls','slow checkout'],
 'queue':['customers wait','shoppers wait','waiting shoppers'],
 'release':['orders load','everyone receives','all shoppers'],
 'resolved':['product page','watch listing','product listing']
}

def automatic(out,cues,duration,library=None,diagrams=True):
    library=library or {}
    from architecture import TAGS
    options={k:dict(tags=tags) for k,tags in catalog.items()}
    if diagrams:
        options.update({'arch_'+k:dict(tags=v) for k,v in TAGS.items()})
    for name,entry in library.items():
        if name in options or name.startswith('arch_') or name in ('commerce','servers','architecture'):
            raise ValueError('Reserved scene name '+name)
        if not entry.get('tags') or not entry.get('path'):
            raise ValueError('Each custom scene needs tags and a clip path')
        options[name]=entry
    events=[]
    gaps=[]
    for a,b,group in cues:
        text=' '.join(x[2] for x in group)
        items=terms(text)
        scores=Counter()
        for name,entry in options.items():
            for phrase in entry['tags']:
                key=terms(phrase)
                if not key:
                    continue
                for i in range(len(items)-len(key)+1):
                    if items[i:i+len(key)]==key:
                        scores[name]+=len(key)**2+(1 if name in library else 0)
        if not scores:
            gaps.append(dict(start=a,end=b,words=text))
            continue
        shot=scores.most_common(1)[0][0]
        entry=options[shot]
        if shot.startswith('arch_'):
            kind=shot[5:]
            shot='architecture'
            entry=dict(title={'balance':'Load balancing','jobs':'Message queue','edge':'CDN delivery','hit':'Cache hit','single':'One shared fetch','lock':'Distributed lock','burst':'Duplicate reads'}[kind])
        else:
            kind=None
        if events and events[-1]['shot']==shot and events[-1].get('topology')==kind and a-events[-1]['start']<5:
            continue
        events.append(dict(start=max(0,a-.08),at=a,phrase=text,shot=shot,topology=kind,
                           label=entry.get('title',shot.replace('_',' ').capitalize()),
                           detail=entry.get('detail',''),color='FFE363'))
    (out/'missing-scenes.json').write_text(json.dumps(gaps,indent=2,ensure_ascii=False))
    if gaps or not events:
        raise ValueError('Missing visuals. See missing-scenes.json before rendering.')
    events[0]['start']=0
    for i,e in enumerate(events):
        e['end']=events[i+1]['start'] if i+1<len(events) else duration
    return events
