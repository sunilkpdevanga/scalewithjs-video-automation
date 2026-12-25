"""Speech forms for common numeric product names and quantities."""
import re

_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def cardinal(n):
    if n < 20:
        return _SMALL[n]
    for scale, name in ((10**9,"billion"),(10**6,"million"),(1000,"thousand"),(100,"hundred")):
        if n >= scale:
            prefix, rest = divmod(n, scale)
            return cardinal(prefix)+" "+name+(" "+cardinal(rest) if rest else "")
    return _TENS[n//10]+(" "+_SMALL[n%10] if n%10 else "")


def speak(text):
    text = text.translate(str.maketrans({"’":"'","‘":"'","“":"","”":"","\"":"","—":", ","–":", ","…":".",";":",",":":",","&":" and "}))
    def render(match):
        whole, decimal, suffix, percent = match.groups()
        digits = whole.replace(",","")
        value = (" ".join(_SMALL[int(i)] for i in digits)
                 if digits.startswith("0") else cardinal(int(digits)))
        if decimal:
            value += " point "+" ".join(_SMALL[int(i)] for i in decimal)
        return " "+value+(" "+suffix.upper() if suffix else "")+(" percent" if percent else "")
    text = re.sub(r"(?<![0-9])([0-9]{1,3}(?:,[0-9]{3}){1,3}|[0-9]{1,12})(?:\.([0-9]+))?([a-zA-Z])?(%)?(?!\w)",render,text)
    return re.sub(r"\s+([,.?!])",r"\1"," ".join(text.split()))
