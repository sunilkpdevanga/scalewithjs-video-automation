"""Reproducible episode-specific art direction."""
import hashlib
import json
PALETTES={
"midnight teal":((.008,.025,.035),(.025,.20,.23),(.27,.42,.43),(.035,.19,.21)),
"violet studio":((.035,.014,.065),(.22,.075,.38),(.40,.32,.53),(.17,.08,.31)),
"warm copper":((.065,.025,.012),(.38,.16,.065),(.53,.34,.21),(.25,.12,.06)),
"arctic silver":((.16,.21,.27),(.34,.46,.58),(.58,.65,.73),(.16,.32,.45)),
"forest jade":((.012,.045,.023),(.045,.26,.12),(.30,.43,.32),(.07,.22,.15)),
"rose quartz":((.065,.022,.038),(.35,.12,.23),(.53,.35,.43),(.27,.10,.19)),
"solar gold":((.065,.045,.012),(.36,.26,.06),(.53,.45,.25),(.25,.20,.07)),
"monochrome":((.025,.025,.025),(.20,.20,.20),(.45,.45,.45),(.13,.13,.13)),
}
ROLES={"Backdrop":0,"Slate":0,"Graphite":0,"Obsidian":0,"Charcoal":0,
"Sapphire":1,"Indigo":1,"Enamel paint":1,"Base":1,
"Titanium":2,"Brushed metal":2,"Brushed alloy":2,"Reflective glass":3,"Lagoon":3}
def choose(plan):
    raw=json.dumps(plan,sort_keys=True).encode()
    return list(PALETTES)[int.from_bytes(hashlib.sha256(raw).digest()[:8],"big")%len(PALETTES)]
def recolor(theme,name,rgb):
    role=ROLES.get(name)
    return rgb if role is None else PALETTES[theme][role]
