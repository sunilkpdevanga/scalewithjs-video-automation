"""Reproducible episode-specific art direction."""
import hashlib
import json
import colorsys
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
# 23 distinct hue families, four art directions each, plus eight originals.
HUES={"ruby":0.01,"coral":.035,"tangerine":.065,"amber":.095,
"lemon":.13,"lime":.18,"olive":.22,"emerald":.29,"mint":.36,
"seafoam":.41,"turquoise":.46,"cyan":.50,"glacier":.54,
"azure":.58,"cobalt":.62,"indigo":.67,"iris":.71,"lavender":.75,
"orchid":.79,"magenta":.83,"fuchsia":.88,"raspberry":.93,"burgundy":.97}
STYLES={
"noir":((.65,.025),(.82,.24),(.28,.43),(.72,.14)),
"pastel":((.20,.25),(.32,.62),(.12,.72),(.38,.48)),
"neon":((.70,.045),(.95,.48),(.42,.58),(.90,.28)),
"earth":((.35,.075),(.48,.32),(.23,.45),(.40,.20)),
}
for family,hue in HUES.items():
    for style,roles in STYLES.items():
        PALETTES[family+" "+style]=tuple(colorsys.hsv_to_rgb(hue,s,v) for s,v in roles)
assert len(PALETTES)==100
ROLES={"Backdrop":0,"Slate":0,"Graphite":0,"Obsidian":0,"Charcoal":0,
"Sapphire":1,"Indigo":1,"Enamel paint":1,"Base":1,
"Titanium":2,"Brushed metal":2,"Brushed alloy":2,"Reflective glass":3,"Lagoon":3}
def choose(plan):
    raw=json.dumps(plan,sort_keys=True).encode()
    return list(PALETTES)[int.from_bytes(hashlib.sha256(raw).digest()[:8],"big")%len(PALETTES)]
def recolor(theme,name,rgb):
    role=ROLES.get(name)
    return rgb if role is None else PALETTES[theme][role]
