"""Original explanations for corroborated stories. Never quote an untrusted feed into speech."""
import re

# Both reports must contain all anchors. The narration explains a general mechanism,
# without attributing the illustrative failure or fix to a particular vendor.
STORIES = (
    (("iphone","camera"),"Why does a phone camera stick out?",(
        "Why does a camera need that bump on the back of an iPhone?",
        "Lay a smartphone flat and one corner can wobble as you type.",
        "Inside the camera, light has to travel through lenses before reaching the sensor.",
        "One smartphone design puts the extra depth only around the camera.",
        "That keeps the rest of the smartphone thin.",
        "Imagine looking through the camera from the side.",
        "The lens directs incoming light toward the sensor.",
        "The sensor converts that light into electrical signals.",
        "The processor turns those signals into a photograph.",
        "That little wobble is a tradeoff between camera space and a slim smartphone.")),
    (("windows","photos"),"Why can thousands of photos scroll smoothly?",(
        "Open Windows Photos on a laptop with thousands of pictures.",
        "Imagine waiting for every full size image before you could scroll.",
        "Your processor would spend time decoding pictures you might never see.",
        "A common photo browser solution is to save small previews called thumbnails.",
        "The software can display those previews with much less memory.",
        "Imagine opening the same album again.",
        "A local database can list the previews already available.",
        "The software loads the visible rows and prepares a few more.",
        "Select one photo and the laptop opens the full resolution version.",
        "You see the album quickly and still get detail when you zoom.")),
    (("data","breach"),"Why one leaked password can put two accounts at risk",(
        "Does a data breach mean your email account is unsafe too?",
        "Imagine using the same password for two unrelated websites.",
        "If attackers obtain that password from one site, the other account is at risk.",
        "A password manager can create a different password for each website.",
        "That keeps one exposed password from unlocking another account.",
        "Picture opening your email on a laptop.",
        "The password manager checks which website you are visiting.",
        "It offers the saved login for that specific site.",
        "The email server expects its own unique password.",
        "Even if the first password leaks, it cannot open your email.")),
    (("ios","beta"),"Why a beta update belongs on a spare phone",(
        "An iOS beta update sounds exciting until your favorite software stops working.",
        "Imagine your smartphone closing the browser just as you open your boarding pass.",
        "New software can change behavior that an older browser depends on.",
        "Developers can test the iOS beta on a separate smartphone first.",
        "That keeps the everyday smartphone available while they check compatibility.",
        "A developer opens the same boarding pass on both systems.",
        "The laptop collects a crash report from the test smartphone.",
        "The team compares the results and narrows down the failing action.",
        "They test the revised browser on the smartphone again.",
        "The real test is whether your boarding pass opens when you reach the gate.")),
    (("ai","models"),"Why switching AI models can change your answers",(
        "You switch AI models and your chatbot suddenly misses delivery dates.",
        "Imagine a customer asking when a parcel will arrive.",
        "An AI model can produce a fluent answer without knowing the latest tracking status.",
        "One solution is to connect the chatbot to a tracking API.",
        "The software can check the current record before it answers.",
        "A customer types a question on a smartphone.",
        "The server checks that the order belongs to that customer.",
        "It asks the tracking service for the latest delivery estimate.",
        "The chatbot summarizes the returned date or says it is unavailable.",
        "Changing AI models should never mean guessing where your parcel is.")),
)


def matching_stories(trend):
    reports=trend["corroboration"]
    for terms,title,lines in STORIES:
        if len(reports)>=2 and all(all(re.search(r"\b"+term+r"\b",r["title"],re.I)
                                      for term in terms) for r in reports):
            yield title,lines
