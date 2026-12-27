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
# Nine additional art directions across 100 evenly spaced hues.
# Role-specific hue offsets create coordinated analogous and complementary colors.
EXTRA_STYLES={
"cinematic":((0,.55,.035),(.04,.72,.36),(-.04,.23,.58),(.04,.60,.24)),
"luxury":((0,.35,.045),(.50,.55,.34),(.10,.28,.66),(.50,.35,.22)),
"daylight":((0,.18,.48),(.05,.50,.65),(-.05,.15,.80),(.05,.42,.40)),
"retro":((0,.45,.16),(.12,.62,.55),(-.12,.30,.65),(.12,.48,.34)),
"frost":((0,.15,.36),(.08,.28,.54),(-.08,.10,.76),(.08,.30,.42)),
"industrial":((0,.18,.065),(.50,.38,.29),(.02,.12,.49),(.50,.30,.20)),
"sunset":((0,.60,.09),(.16,.75,.47),(-.08,.30,.62),(.16,.60,.28)),
"velvet":((0,.72,.028),(-.10,.65,.25),(.10,.36,.48),(-.10,.54,.16)),
"pop":((0,.42,.20),(.33,.88,.72),(-.33,.40,.80),(.33,.75,.46)),
}
for i in range(100):
    for style,roles in EXTRA_STYLES.items():
        PALETTES[f"{style}-{i:02d}"]=tuple(
            colorsys.hsv_to_rgb((i/100+offset)%1,s,v) for offset,s,v in roles)
# Expand each coordinated art direction with finer hue variations.
for i in range(1000):
    for style,roles in EXTRA_STYLES.items():
        PALETTES[f"{style}-extended-{i:04d}"]=tuple(
            colorsys.hsv_to_rgb(((i+.5)/1000+offset)%1,s,v) for offset,s,v in roles)
assert len(PALETTES)==10000
assert len(set(PALETTES.values()))==10000
ROLES={"Backdrop":0,"Slate":0,"Graphite":0,"Obsidian":0,"Charcoal":0,
"Sapphire":1,"Indigo":1,"Enamel paint":1,"Base":1,
"Titanium":2,"Brushed metal":2,"Brushed alloy":2,"Reflective glass":3,"Lagoon":3,
"Graphite body":0,"Satin titanium":2,"Deep display glass":3,"Dark concrete floor":0,
"Brushed workstation":1,"Midnight architectural panels":0,"Soft matte polymer":1}
def choose(plan):
    raw=json.dumps(plan,sort_keys=True).encode()
    return list(PALETTES)[int.from_bytes(hashlib.sha256(raw).digest()[:8],"big")%len(PALETTES)]
def recolor(theme,name,rgb):
    role=ROLES.get(name)
    # Bound the reflected light of hardware independently of set decoration.
    if name in {"Graphite body","Satin titanium","Deep display glass","Soft matte polymer"}:
        return tuple(.88*v+.12*min(1,2*v)*tone for v,tone in zip(rgb,PALETTES[theme][role]))
    if name.startswith(("Automotive painted","Adaptive teal","Cyan indicator")):
        # Keep varying painted accents on physical objects, not skin or grass.
        return tuple(.03+.52*v for v in PALETTES[theme][1])
    if name.startswith("Story architectural charcoal"):
        return tuple(.035+.25*v for v in PALETTES[theme][0])
    return rgb if role is None else PALETTES[theme][role]


def choose_cinematic(plan):
    """Select a stable episode palette from all 10,000 existing art directions."""
    return choose(plan)


def select_episode_theme(previous=(), existing=None):
    """Choose once at preparation; never independently in a render worker."""
    import secrets
    if existing is not None:
        if existing not in PALETTES:
            raise ValueError("Unknown episode theme")
        return existing
    excluded={p.get("theme") for p in previous}
    available=[name for name in PALETTES if name not in excluded]
    return secrets.choice(available or list(PALETTES))

def accent(theme):
    import colorsys
    h,s,_=colorsys.rgb_to_hsv(*PALETTES[theme][1])
    return colorsys.hsv_to_rgb(h,min(.55,s),1)

def ass_accent(theme):
    return "".join(f"{round(v*255):02X}" for v in reversed(accent(theme)))


def contrast_ratio(a,b):
    def luminance(rgb):
        linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
        return sum(v*w for v,w in zip(linear,(.2126,.7152,.0722)))
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

def readable_foreground(background):
    """Select black or white text for a known solid sRGB background."""
    return max(((0.,0.,0.),(1.,1.,1.)),key=lambda c:contrast_ratio(c,background))
