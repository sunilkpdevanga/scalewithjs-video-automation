"""Combinatorial editorial discovery, not a factual product database."""
import hashlib
import random
PRODUCTS=("messaging app","video calling app","email client","social network","photo sharing app","short video app","music streaming app","movie streaming app","podcast app","news app","search engine","web browser","maps app","ride booking app","food delivery app","online grocery app","shopping app","payment app","banking app","digital wallet","password manager","authenticator app","cloud storage app","photo backup app","calendar app","notes app","document editor","spreadsheet app","presentation app","AI chatbot","AI image tool","translation app","voice assistant","smartphone","smartwatch","fitness tracker","smart television","wireless earbuds","smart speaker","home router","smart doorbell","security camera","game console","online game","learning app","job search app","travel booking app","ticketing app","weather app","delivery tracking app")
FEATURES=("sign in","search","notifications","recommendations","offline access","sync","sharing","privacy settings","accessibility","loading","updates","backup","recovery","personalization","location","camera access","microphone access","permissions","encryption","account security")
SCENARIOS=("on a slow connection","while commuting","at home","at work","on public Wi-Fi","after switching devices","with low battery","with limited storage","during a network outage","while traveling","with multiple accounts","with a new device","after an update","while multitasking","when a request fails","when using mobile data","when returning to an app","when sharing with family","when changing settings","when reconnecting")
ANGLES=("what happens behind the scenes","why it sometimes fails","how the system responds","how delays are reduced","how data is handled","what the user sees versus what the server does","how reliability is improved","what tradeoffs engineers make","how the feature can protect users","how the experience changes under constraints","how requests are coordinated","how the system recovers","what is processed locally","what may be processed remotely","how repeated requests are handled","how the system avoids unnecessary work","how errors are communicated","how resources are managed","how the experience is measured","how the feature can be designed")
COUNT=len(PRODUCTS)*len(FEATURES)*len(SCENARIOS)*len(ANGLES)
assert COUNT==400000
# Additional everyday contexts expand the addressable space to one million.
SCENARIOS += ("while waiting in a queue","during a busy evening","on a shared device","with an older phone","on a tablet","on a laptop","with background apps running","after clearing storage","after restarting","after changing a password","while using headphones","with accessibility tools","in a crowded venue","during peak traffic","on a metered connection","when opening a link","when a session expires","when switching networks","when using a browser","when using a native app","when a service is busy","when a device is idle","when a device wakes up","when a connection drops","when a request is retried","when a screen rotates","when a user cancels","when a user changes preferences","when a device is locked","when a device is unlocked")
COUNT=len(PRODUCTS)*len(FEATURES)*len(SCENARIOS)*len(ANGLES)
assert COUNT==1000000
def topic(index):
    if not 0<=index<COUNT: raise IndexError(index)
    index,a=divmod(index,len(ANGLES))
    index,s=divmod(index,len(SCENARIOS))
    p,f=divmod(index,len(FEATURES))
    return f"{PRODUCTS[p]} | {FEATURES[f]} | {SCENARIOS[s]} | {ANGLES[a]}"
def context(slot,limit=12):
    rng=random.Random(int.from_bytes(hashlib.sha256(str(slot).encode()).digest(),"big"))
    return "\n".join(topic(i) for i in rng.sample(range(COUNT),limit))
