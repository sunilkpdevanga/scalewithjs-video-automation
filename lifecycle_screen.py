"""Speech-timed software lifecycle states for an existing physical display.

A lifecycle cue is never an excuse to replace a relationship shot with a phone.
Bind only a single grounded device, and keep absolute timestamps across shards.
"""
import math

UPDATE={"updating","update","updates","upgraded","upgrading","upgrade","installing","installs"}
CRASH={"crash","crashes","crashed","crashing","malfunction","malfunctions","freezes","frozen"}
RESTART={"reboot","reboots","rebooting","rebooted","restart","restarts","restarting","restarted"}
LOOP={"loop","loops","looping","endless","endlessly","repeatedly"}
RECOVERY={"restored","recovered","recovers","resolved","fixed","completed"}
NEG={"not","never","without","prevent","prevents","avoid","avoids","cannot","doesn","don","didn"}
DEVICES={"phone","tablet","laptop"}
# Require lifecycle evidence, not e.g. updating a contact or a database record.
CONTEXT={"software","firmware","operating","system","os","android","ios","windows","macos","update","updates","updating","upgrade","upgrading"}


def beats(words, *, active=False):
    tokens=[w.lower() for w,_ in words]
    scope=set(tokens)
    if not scope & (CRASH|RESTART) and not (scope & UPDATE and (scope & (CONTEXT-UPDATE) or active)) and not (active and scope & RECOVERY):
        return []
    if scope & NEG or any(a in {"can","couldn","wouldn","shouldn","won","isn","wasn","doesn","don","didn"} and b=="t" for a,b in zip(tokens,tokens[1:])):
        return []
    result=[]
    for i,(word,t) in enumerate(words):
        w=word.lower()
        state=None
        if w in CRASH:state="crashed"
        elif w in RESTART:
            state="loop" if scope & LOOP and any(x in LOOP for x in tokens[:i+1]) else "restarting"
        elif w in LOOP and scope & RESTART and any(x in RESTART|UPDATE for x in tokens[:i]):
            state="loop"
        elif w in UPDATE:
            # "crashes when updating" describes a failure during an update, not
            # a successful new update after the crash. Keep the adverse state.
            if result and result[-1][0] in {"crashed","loop"} and set(tokens[:i]) & {"when","while","during"}:
                continue
            state="updating"
        elif w in RECOVERY and (active or result):
            state="recovered"
        if state and (not result or result[-1][0]!=state):
            if state=="restarting" and result and result[-1][0]=="loop":
                continue
            result.append((state,t))
    return result


def pose(cue,t):
    state,when=cue.get("initial",("idle",cue["at"]))
    for s,at in cue["beats"]:
        if at<=t:state,when=s,at
    return "lifecycle",state,t-when,None


def build(box,cylinder,paint,label):
    navy=paint("Lifecycle panel",(.012,.023,.051),.48)
    white=paint("Ivory lifecycle",(.92,.96,1),.55)
    teal=paint("Aqua lifecycle",(.04,.82,.69),.4)
    red=paint("Error lifecycle",(.98,.022,.045),.4)
    amber=paint("Sunlight lifecycle",(1,.61,.08),.4)
    muted=paint("Lifecycle track",(.14,.22,.32),.62)
    box("LifePanel",(0,-.177,1.70),(1.33,.024,2.45),navy,.05)
    labels={"idle":"SOFTWARE","updating":"UPDATING","crashed":"SYSTEM ERROR","restarting":"RESTARTING","loop":"REBOOT LOOP","recovered":"RECOVERED"}
    for state,title in labels.items():
        label("LifeTitle"+state,title,0,2.42,.123,red if state=="crashed" else white)
    for j in range(12):
        angle=j*math.tau/12
        o=box("LifeSpinner",(.29*math.sin(angle),-.214,1.82+.29*math.cos(angle)),(.067,.015,.18),teal,.022)
        o.rotation_euler.y=angle
        o["segment"]=j
    box("LifeTrack",(0,-.213,1.20),(1.03,.018,.095),muted,.016)
    box("LifeProgress",(0,-.235,1.20),(1.03,.018,.071),teal,.014)
    for side in (-1,1):
        o=box("LifeCross",(0,-.227,1.84),(.12,.027,.63),red,.035)
        o.rotation_euler.y=side*math.pi/4
    for j in range(3):
        o=box("LifeErrorLine",(0,-.225,1.34-j*.115),(.80-j*.14,.018,.036),red,.009)
    # Physical retry segments distinguish repeated restart from update progress.
    for j in range(3):
        o=box("LifeRetry",(-.27+j*.27,-.228,1.04),(.15,.02,.085),amber,.019)
        o["segment"]=j
    for x,z,angle,length in [(-.12,1.77,.86,.26),(.13,1.88,-.70,.47)]:
        o=box("LifeCheck",(x,-.228,z),(.10,.021,length),teal,.025)
        o.rotation_euler.y=angle
    # Idle state resembles an ordinary status interface, not a blank screen.
    for j in range(3):
        box("LifeIdle",(-.03,-.221,1.99-j*.32),(.93,.025,.21),muted,.025)


def animate(o,p,info):
    _,state,dt,_=info
    name=o.get("part",o.name)
    show=False
    if name=="LifePanel":show=True
    elif name.startswith("LifeTitle"):show=name[9:]==state
    elif name=="LifeSpinner":
        tick=int(max(0,dt)*10)
        show=state in {"updating","restarting","loop"} and (o["segment"]-tick)%12<7
    elif name=="LifeTrack":show=state in {"updating","restarting","loop","recovered"}
    elif name=="LifeProgress":
        show=state in {"updating","restarting","loop","recovered"}
        q=max(0,dt)
        fraction={"updating":min(.92,.10+q*.34),"restarting":min(.94,.06+q*.80),"loop":.08+.84*((q%1.0)/1.0),"recovered":1}.get(state,0)
        o.scale.x=max(.001,fraction)
        o.location.x-=.515*(1-fraction)
    elif name in {"LifeCross","LifeErrorLine"}:show=state=="crashed"
    elif name=="LifeRetry":show=state=="loop" and o["segment"]<=int(max(0,dt))%3
    elif name=="LifeCheck":show=state=="recovered"
    elif name=="LifeIdle":show=state=="idle"
    if not show:o.location.y=5


def description(state):
    return {"idle":"software status interface","updating":"software update with a spinning indicator and progress bar",
            "crashed":"software crash with a red error cross and warning message",
            "restarting":"restarting with a spinning loading indicator","loop":"repeated restart cycle with spinner and resetting progress bar",
            "recovered":"successful recovery with a green checkmark"}[state]
