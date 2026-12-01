"""Stage 1 of 3: what the dreamer described, as a literal scene graph.

    dream text (+ app spec)  ->  LiteralDream { shots: [ Shot{ place, dreamer, people, things, events, camera } ],
                                                coverage: [ every phrase we drew, approximated, or could not draw ] }

The scene graph is what `compose.py` builds in Blender. It is deliberately literal: the people, the place, the
objects and what everyone is doing, at real-world scale, with the colours and sizes the dreamer named. Making it
strange is stage 2 (`weird.py`); fog, low frame rate and memory colour are stage 3 (`stylize.py`, `animate.py`).

Two ways to fill it, same schema:
  * `from_claude()` asks Claude to read the dream and answer in this schema, using only the vocabulary below
    (nearest match for anything else, recorded as an approximation). Used when an API key is available.
  * `from_rules()` is the offline floor: lexicons, nearest-noun verb attachment, colour/size/count modifiers and a
    few relations (on, under, around, full of, turned into). Always runs, and checks Claude's answer for content.

Content rules are not decided here: `rating.py` runs first and can abort or mitigate. This stage only ever
builds clothed figures, and marks anyone who is or might be a child (`minor`) so later stages can keep them PG.
"""
from __future__ import annotations
import json, re
from dataclasses import dataclass, field, asdict

# ------------------------------------------------------------------ vocabulary
# place kind -> words. `base` says which builder draws it: a hand-built template from scenes.py, or the kit.
PLACES = {
    # templates (detailed hand-built scenes)
    "hallway":      dict(base="template", indoor=True, words=["hallway", "corridor", "hall way", "landing"]),
    "beach":        dict(base="template", indoor=False, words=["beach", "sea", "ocean", "shore", "seaside", "coast", "waves"]),
    "mountain":     dict(base="template", indoor=False, words=["mountain", "mountains", "ridge", "summit", "peak", "cliff", "valley"]),
    "station":      dict(base="template", indoor=False, words=["station", "platform", "railway", "subway", "underground"]),
    "flooded_city": dict(base="template", indoor=False, words=["flooded city", "flooded street", "flooded town", "underwater city"]),
    "forest":       dict(base="template", indoor=False, words=["forest", "woods", "woodland", "jungle", "trees"]),
    "clouds":       dict(base="template", indoor=False, words=["clouds", "staircase into the sky", "stairs into the sky", "heaven"]),
    "street":       dict(base="template", indoor=False, words=["street", "city", "town", "road", "alley", "downtown", "streets"]),
    "field":        dict(base="template", indoor=False, words=["field", "meadow", "grass", "farm", "paddock", "prairie"]),
    # kit interiors
    "house":        dict(base="room", indoor=True, words=["house", "home", "living room", "lounge", "flat", "apartment", "grandmother's house", "grandma's house", "nan's house"]),
    "kitchen":      dict(base="room", indoor=True, words=["kitchen"]),
    "bedroom":      dict(base="room", indoor=True, words=["bedroom", "my room", "bed room"]),
    "bathroom":     dict(base="room", indoor=True, words=["bathroom", "toilet", "shower"]),
    "classroom":    dict(base="room", indoor=True, words=["school", "classroom", "class room", "exam", "lecture", "university"]),
    "office":       dict(base="room", indoor=True, words=["office", "work", "meeting", "cubicle"]),
    "shop":         dict(base="room", indoor=True, words=["supermarket", "shop", "store", "mall", "aisle", "grocery"]),
    "great_hall":   dict(base="room", indoor=True, words=["wedding", "ballroom", "big hall", "hall", "party", "church", "reception", "concert", "theatre", "theater"]),
    "hospital":     dict(base="room", indoor=True, words=["hospital", "ward", "clinic", "doctor's"]),
    "restaurant":   dict(base="room", indoor=True, words=["restaurant", "cafe", "café", "bar", "pub", "diner"]),
    "lift":         dict(base="room", indoor=True, words=["lift", "elevator"]),
    "plane_cabin":  dict(base="room", indoor=True, words=["on a plane", "on the plane", "plane", "aeroplane", "airplane", "flight", "cabin"]),
    "train_car":    dict(base="room", indoor=True, words=["on a train", "on the train", "train carriage", "carriage", "tram", "bus"]),
    # kit exteriors
    "desert":       dict(base="land", indoor=False, words=["desert", "dunes", "sand dunes", "sahara"]),
    "space":        dict(base="land", indoor=False, words=["space", "outer space", "the moon's surface", "orbit", "galaxy"]),
    "river":        dict(base="land", indoor=False, words=["river", "lake", "stream", "canal", "pond"]),
    "bridge":       dict(base="land", indoor=False, words=["bridge"]),
    "park":         dict(base="land", indoor=False, words=["park", "garden", "backyard", "back yard", "playground", "yard"]),
    "underwater":   dict(base="land", indoor=False, words=["underwater", "under the water", "under water", "bottom of the sea", "seabed"]),
    "snow":         dict(base="land", indoor=False, words=["snow", "snowy", "ice", "arctic", "frozen"]),
    "rooftop":      dict(base="land", indoor=False, words=["rooftop", "roof", "top of a building", "skyscraper"]),
    "sky":          dict(base="land", indoor=False, words=["in the sky", "above the city", "over the city", "over my town", "over the town"]),
}
# a few words are places only when nothing more specific is said ("I was flying" -> sky)
WEAK_PLACES = {"street", "field", "house", "sky", "bridge", "river", "snow"}

# people: who -> words and how they are dressed by default. `minor` is True for children.
PEOPLE = {
    "mother":      dict(words=["mum", "mom", "mother", "mummy", "mommy", "my mum", "my mom"], body="woman", age="adult"),
    "father":      dict(words=["dad", "father", "daddy", "my dad", "papa"], body="man", age="adult"),
    "grandmother": dict(words=["grandmother", "grandma", "nan", "nana", "granny", "gran", "nanna", "grandmother's", "grandma's", "nan's"], body="woman", age="old"),
    "grandfather": dict(words=["grandfather", "grandpa", "grandad", "granddad", "pop"], body="man", age="old"),
    "sister":      dict(words=["sister", "sis"], body="woman", age="adult"),
    "brother":     dict(words=["brother"], body="man", age="adult"),
    "partner":     dict(words=["wife", "husband", "partner", "girlfriend", "boyfriend", "fiance", "fiancee", "fiancé"], body="any", age="adult"),
    "ex":          dict(words=["ex", "ex-girlfriend", "ex-boyfriend", "ex-wife", "ex-husband"], body="any", age="adult"),
    "friend":      dict(words=["friend", "best friend", "mate", "friends"], body="any", age="adult"),
    "boss":        dict(words=["boss", "manager", "coworker", "colleague", "co-worker"], body="any", age="adult", dress="suit"),
    "teacher":     dict(words=["teacher", "professor", "headmaster", "principal"], body="any", age="adult", dress="suit"),
    "doctor":      dict(words=["doctor", "nurse", "surgeon", "dentist"], body="any", age="adult", dress="scrubs"),
    "pilot":       dict(words=["pilot", "captain"], body="any", age="adult", dress="uniform"),
    "police":      dict(words=["police", "policeman", "policewoman", "cop", "officer", "soldier", "guard"], body="any", age="adult", dress="uniform"),
    "child":       dict(words=["child", "kid", "little girl", "little boy", "son", "daughter", "baby", "toddler", "children", "kids"], body="any", age="child", minor=True),
    "bride":       dict(words=["bride", "groom"], body="any", age="adult", dress="formal"),
    "stranger":    dict(words=["someone", "somebody", "a man", "a woman", "the man", "the woman", "stranger", "person", "figure", "a guy", "a lady", "shadow man", "old man", "old woman"], body="any", age="adult", dress="coat"),
    "crowd":       dict(words=["everyone", "everybody", "crowd", "people", "guests", "strangers", "audience", "students", "passengers", "shoppers"], body="any", age="adult", crowd=True),
}

# props: id -> words. Every id has a builder in compose.py.
PROPS = {
    "door": ["door", "doors", "doorway", "gate"], "window": ["window", "windows"],
    "stairs": ["stairs", "staircase", "steps", "stairway"], "table": ["table", "tables", "dining table"],
    "chair": ["chair", "chairs", "seat", "seats", "stool"], "desk": ["desk", "desks"],
    "bed": ["bed", "beds"], "sofa": ["sofa", "couch", "settee"], "shelf": ["shelf", "shelves", "bookcase", "bookshelf"],
    "clock": ["clock", "clocks", "watch"], "lamp": ["lamp", "lamps", "streetlight", "streetlights", "lantern"],
    "mirror": ["mirror", "mirrors"], "tv": ["tv", "television", "screen", "computer", "laptop"],
    "phone": ["phone", "mobile", "telephone"], "book": ["book", "books", "exam paper", "paper", "papers", "letter", "test"],
    "cup": ["cup", "mug", "glass", "teacup"], "plate": ["plate", "pancakes", "pancake", "food", "dinner", "breakfast"],
    "cake": ["cake", "birthday cake", "wedding cake"], "candle": ["candle", "candles"],
    "car": ["car", "cars", "taxi", "van", "truck"], "bus": ["bus", "school bus"], "boat": ["boat", "ship", "canoe", "rowboat", "little boat", "yacht"],
    "plane": ["plane", "aeroplane", "airplane", "jet"], "train": ["train", "trains"], "bicycle": ["bicycle", "bike"],
    "tree": ["tree", "trees"], "house_ext": ["a house", "houses", "cottage", "cabin in the woods"],
    "bridge": ["bridge"], "pyramid": ["pyramid", "pyramids"], "rock": ["rock", "rocks", "boulder", "stone"],
    "moon": ["moon"], "sun": ["sun"], "earth": ["earth", "planet", "the world below"], "stars": ["stars", "star"],
    "fire": ["fire", "flames", "on fire", "burning"], "water": ["water", "flood", "flooding"],
    "rain": ["rain", "raining", "rainy", "storm"], "snowfall": ["snowing", "snowflakes", "snowfall"],
    "ball": ["ball", "balls"], "balloon": ["balloon", "balloons"], "flower": ["flower", "flowers", "roses", "rose"],
    "piano": ["piano"], "ladder": ["ladder"], "umbrella": ["umbrella"], "suitcase": ["suitcase", "bag", "luggage"],
    "key": ["key", "keys"], "bath": ["bath", "bathtub", "tub"], "blackboard": ["blackboard", "whiteboard", "board"],
    "fridge": ["fridge", "refrigerator"], "counter": ["counter", "bench", "kitchen bench"],
    "teeth": ["teeth", "tooth"], "hands": ["hands", "my hands", "hand"],
    # animals (quadrupeds share one parameterised builder)
    "dog": ["dog", "dogs", "puppy", "hound"], "cat": ["cat", "cats", "kitten"], "horse": ["horse", "horses", "pony"],
    "bear": ["bear", "bears"], "wolf": ["wolf", "wolves"], "lion": ["lion", "tiger", "lions", "tigers"],
    "deer": ["deer", "stag"], "cow": ["cow", "cows"], "fish": ["fish", "fishes", "shark", "whale", "dolphin"],
    "bird": ["bird", "birds", "crow", "crows", "seagull", "seagulls", "owl", "pigeon", "pigeons"],
    "snake": ["snake", "snakes"], "spider": ["spider", "spiders"],
}
ANIMALS = {"dog", "cat", "horse", "bear", "wolf", "lion", "deer", "cow", "fish", "bird", "snake", "spider"}
GARMENTS = {"dress": ["dress", "gown", "wedding dress"], "suit": ["suit", "tuxedo", "blazer"], "coat": ["coat", "jacket", "raincoat", "hoodie"],
            "uniform": ["uniform"], "scrubs": ["scrubs"], "shirt": ["shirt", "t-shirt", "jumper", "sweater"]}

COLOURS = {
    "red": (0.75, 0.06, 0.05), "crimson": (0.55, 0.02, 0.05), "orange": (0.9, 0.35, 0.06), "yellow": (0.9, 0.75, 0.1),
    "gold": (0.85, 0.6, 0.15), "golden": (0.85, 0.6, 0.15), "green": (0.08, 0.45, 0.12), "blue": (0.05, 0.15, 0.7),
    "teal": (0.04, 0.4, 0.4), "purple": (0.3, 0.08, 0.55), "violet": (0.4, 0.12, 0.65), "pink": (0.9, 0.35, 0.5),
    "white": (0.85, 0.85, 0.82), "black": (0.02, 0.02, 0.02), "grey": (0.3, 0.3, 0.3), "gray": (0.3, 0.3, 0.3),
    "silver": (0.6, 0.6, 0.62), "brown": (0.25, 0.12, 0.05),
}
BIG = {"giant": 3.0, "huge": 2.6, "enormous": 3.0, "massive": 2.8, "gigantic": 3.2, "big": 1.5, "tall": 1.4, "towering": 3.0, "massive,": 2.8}
SMALL = {"tiny": 0.3, "little": 0.6, "small": 0.65, "miniature": 0.25, "short": 0.8}
NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "a few": 3, "several": 4, "lots of": 7,
           "loads of": 7, "hundreds of": 12, "thousands of": 14, "dozens of": 10, "many": 7, "a pair of": 2, "full of": 8}

# actions: verb forms -> action id. Attached to the nearest preceding subject in the same clause.
ACTIONS = {
    "walk": ["walking", "walked", "wandering", "wandered", "strolling"],
    "run": ["running", "ran", "sprinting", "fleeing", "running away", "ran away"],
    "chase": ["chasing", "chased", "following", "followed", "after me", "hunting"],
    "fall": ["falling", "fell", "dropping", "plummeting"],
    "fly": ["flying", "flew", "floating", "floated", "hovering", "levitating"],
    "swim": ["swimming", "swam", "diving"],
    "sit": ["sitting", "sat", "seated", "sitting a", "taking an exam", "sat an exam"],
    "stand": ["standing", "stood", "waiting"],
    "lie": ["lying", "lay", "sleeping", "asleep"],
    "wave": ["waving", "waved"],
    "dance": ["dancing", "danced"],
    "drive": ["driving", "drove"],
    "cook": ["cooking", "making pancakes", "baking", "making dinner", "making breakfast"],
    "reach": ["reaching", "reach", "reached", "couldn't reach", "trying to get to"],
    "climb": ["climbing", "climbed"],
    "hide": ["hiding", "hid"],
    "talk": ["talking", "talked", "telling", "said", "saying", "shouting", "yelling", "calling"],
    "cry": ["crying", "cried", "sobbing"],
    "laugh": ["laughing", "laughed", "smiling", "smiled"],
    "point": ["pointing", "pointed"],
    "rise": ["going up", "went up", "rising", "rose", "kept going up"],
    "watch": ["watching", "staring", "stared", "looking at me", "looked at me"],
    "kiss": ["kissing", "kissed"],
    "hug": ["hugging", "hugged"],
    "fight": ["fighting", "fought", "punching", "punched"],
}
EVENT_PATTERNS = [
    (r"(?:the )?(\w+) (?:turned|changed|morphed|transformed) into (?:a |an |the )?(\w+)", "transform"),
    (r"(?:the )?(\w+) became (?:a |an |the )?(\w+)", "transform"),
    (r"(\w+) (?:kept getting|got|grew|was getting) (longer|bigger|smaller|taller|further|darker)", "stretch"),
    (r"(?:started |kept )?(?:filling|filled) (?:up )?with (water|smoke|sand)", "fill"),
    (r"\b(?:it|the \w+) (?:was|were) (?:all )?(?:full of|flooded with) (water)\b|\b(?:was|were) (?:all )?flooded\b", "flooded"),
    (r"(\w+) (?:started|were|was|kept) falling out", "fall_out"),
    (r"(\w+) (?:doors?|door) opened", "open"),
    (r"doors? opened (?:into|onto|to) (\w+)", "open_into"),
    (r"nobody noticed|no one noticed|no-one noticed|nobody cared", "indifference"),
]
TIMES = {"night": ["night", "midnight", "moonlight", "in the dark"], "dusk": ["dusk", "sunset", "evening", "twilight"],
         "dawn": ["dawn", "sunrise"], "day": ["morning", "afternoon", "noon", "midday", "sunny", "daytime", "daylight"]}
STOP = {"a", "an", "the", "my", "his", "her", "their", "our", "some", "this", "that", "of", "all", "with", "was", "were", "and"}


# ------------------------------------------------------------------ schema
@dataclass
class Entity:
    id: str
    kind: str                       # "person" | "animal" | "prop"
    what: str                       # PEOPLE key or PROPS key
    said: str                       # the dreamer's word for it ("my mum", "a black dog")
    colour: str | None = None       # named colour of the thing / clothing
    garment: str | None = None      # dress | suit | coat | uniform | scrubs | shirt
    scale: float = 1.0              # 1 = real size; giant 3, tiny 0.3
    count: int = 1
    action: str | None = None       # ACTIONS key
    target: str | None = None       # entity id or "dreamer" the action is aimed at ("waving at me" -> dreamer)
    state: list = field(default_factory=list)   # on_fire, floating, glowing, upside_down, broken
    on: str | None = None           # entity id it sits on / in ("on the table", "full of clocks")
    relation: str | None = None     # on | under | around | in | behind_dreamer | far | near | in_hands
    head: str | None = None         # person drawn with an animal head ("my teacher was a giant cat")
    minor: bool = False
    known: bool = False             # someone the dreamer knows (faces.py can give them a face)
    primary: bool = False           # the thing the shot is about (attention island, stage 2 protection)


@dataclass
class Shot:
    text: str
    place: str = "street"
    place_said: str | None = None
    indoor: bool = False
    time_of_day: str = "night"
    weather: list = field(default_factory=list)
    sky_colour: str | None = None
    dreamer: dict = field(default_factory=lambda: dict(action="stand", with_=[], view="pov"))
    entities: list = field(default_factory=list)
    events: list = field(default_factory=list)
    camera: dict = field(default_factory=dict)
    duration_s: float = 6.0
    src_scene: int | None = None     # index of the app scene this shot came from (None: text only)
    gone: list = field(default_factory=list)   # ids that left or changed into something else; not carried on


@dataclass
class LiteralDream:
    text: str
    shots: list
    coverage: list                  # [{phrase, drawn_as, status: drawn|approx|missing, shot}]
    source: str = "rules"           # rules | claude
    seed: int = 0

    def to_dict(self):
        return asdict(self)


# ------------------------------------------------------------------ helpers
def _norm(t):
    return re.sub(r"\s+", " ", t.lower().replace("’", "'").replace("“", '"').replace("”", '"')).strip()


def _find_all(t, phrase):
    return [m.start() for m in re.finditer(r"(?<![a-z'])" + re.escape(phrase) + r"(?![a-z])", t)]


def _words_before(t, pos, n=4):
    return re.findall(r"[a-z'\-]+", t[:pos])[-n:]


def _lexicon_hits(t, lex):
    """Longest-first phrase hits, no overlaps. -> [(start, end, key, phrase)]"""
    pairs = sorted(((w, k) for k, ws in lex.items() for w in ws), key=lambda p: -len(p[0]))
    taken, hits = [], []
    for w, k in pairs:
        for p in _find_all(t, w):
            e = p + len(w)
            if any(a < e and p < b for a, b in taken):
                continue
            taken.append((p, e)); hits.append((p, e, k, w))
    return sorted(hits)


MAX_SHOTS = 12          # a reel is a sequence of shots; past this, neighbouring beats share a shot (nothing is dropped)


def split_beats(text: str) -> list[str]:
    """Every beat of the dream is its own shot, in order, like a film: sentence ends, 'then' / 'suddenly' turns,
    a change of place, and transformations all cut. Only a preamble with no subject ("it was all in black and white")
    joins the next beat. Past MAX_SHOTS the shortest neighbouring pair in the same place is merged, so nothing is lost."""
    from .parse import _segments
    segs = _segments(_norm(text)) or [_norm(text)]
    out = []
    for s in segs:
        if out and not re.search(r"\b(?:i|we|my|me)\b", out[-1]) and _place_of(out[-1]) is None and len(out) == 1:
            out[-1] = out[-1] + " " + s                      # preamble joins the first real beat
        else:
            out.append(s)
    # transformations ("the bridge turned into a river") cut even mid-sentence
    final = []
    for s in out:
        m = re.search(r"[^.]*\b(?:turned|changed|morphed|transformed) into\b", s) or re.search(r"\b(?:and )?the doors? opened (?:into|onto)\b", s)
        if m and m.start() > 20:
            final.append(s[:m.start()].strip()); final.append(s[m.start():].strip())
        else:
            final.append(s)
    final = [re.sub(r"[\s,]*\b(?:and|but|so)$", ".", s.strip()).strip() for s in final]
    final = [s for s in final if s and s != "."]
    return _fit(final, MAX_SHOTS)


def _fit(beats: list[str], n: int) -> list[str]:
    """Merge neighbours until there are at most n beats, preferring short pairs that stay in the same place."""
    beats = list(beats)
    while len(beats) > n:
        places = [_place_of(b) for b in beats]
        def cost(i):
            same = places[i + 1] is None or places[i + 1] == places[i]
            return (0 if same else 1, len(beats[i]) + len(beats[i + 1]))
        i = min(range(len(beats) - 1), key=cost)
        beats[i:i + 2] = [beats[i] + " " + beats[i + 1]]
    return beats


def _place_of(t):
    hits = _lexicon_hits(t, {k: v["words"] for k, v in PLACES.items()})
    if not hits:
        return None
    strong = [h for h in hits if h[2] not in WEAK_PLACES]
    return (strong or hits)[0][2]


# ------------------------------------------------------------------ rules reader
def _modifiers(t, start, end):
    before = [w for w in _words_before(t, start, 2) if w not in ("and", "but", "then")]
    if re.search(r"(?:,|\band\b|\bbut\b)\s*(?:\w+\s+){0,1}$", t[max(0, start - 30):start]):
        before = before[-1:]
    after = t[end:end + 40]
    colour = next((w for w in reversed(before) if w in COLOURS), None)
    scale = 1.0
    for w in before:
        scale = BIG.get(w, SMALL.get(w, scale))
    m = re.match(r"\s+(?:was|were|looked|seemed)\s+(?:so |really |very |absolutely )?(\w+)", after)
    if m:
        w = m.group(1)
        if w in BIG or w in SMALL:
            scale = BIG.get(w, SMALL.get(w, scale))
        if w in COLOURS:
            colour = w
    count = 1
    pre = t[max(0, start - 16):start]
    for k, v in NUMBERS.items():
        if pre.rstrip().endswith(k):
            count = v
    state = []
    if re.match(r"\s+(?:was |were |is |caught )?(?:on fire|burning|in flames)", after):
        state.append("on_fire")
    if re.match(r"\s+(?:was |were )?(?:floating|hovering)", after):
        state.append("floating")
    if re.match(r"\s+(?:was |were )?(?:glowing|shining)", after) or "glowing" in before:
        state.append("glowing")
    if re.match(r"\s+(?:was |were )?upside down", after):
        state.append("upside_down")
    return colour, scale, count, state


def _plural(phrase):
    return phrase.endswith("s") and not phrase.endswith("'s") and not phrase.endswith(("ss", "us", "glass")) and phrase not in ("bus", "pancakes")


def _clauses(t):
    return [c for c in re.split(r"[.!?;]|,\s*(?:and |but |then |so )?|\s+(?:and then|but|then|while|when)\s+", t) if c and c.strip()]


def from_rules(text: str, app: dict | None = None, seed: int = 0) -> LiteralDream:
    full = _norm(text)
    beats = split_beats(text)
    src = [None] * len(beats)          # which app scene each shot came from (content mitigations are per app scene)
    durs = [None] * len(beats)
    if app and app.get("scenes"):
        # the app's scenes are coarse (one per place); every beat inside each scene still becomes its own shot
        b2, src2, d2 = [], [], []
        for k, sc in enumerate(app["scenes"]):
            sub = split_beats(sc.get("text") or "") if (sc.get("text") or "").strip() else []
            for b in sub:
                b2.append(b); src2.append(k); d2.append(float(sc.get("duration_s", 6)) if len(sub) == 1 else 5.0)
        if b2:
            # keep the beats in film order, merging only if the whole dream runs past MAX_SHOTS
            while len(b2) > MAX_SHOTS:
                i = min(range(len(b2) - 1), key=lambda j: (src2[j] != src2[j + 1], len(b2[j]) + len(b2[j + 1])))
                b2[i:i + 2] = [b2[i] + " " + b2[i + 1]]; d2[i:i + 2] = [d2[i] + d2[i + 1]]; del src2[i + 1]
            beats, src, durs = b2, src2, d2
    coverage, shots = [], []
    from .parse import parse as fog_parse
    base_tod = None
    for k, ws in TIMES.items():
        if any(_find_all(full, w) for w in ws):
            base_tod = k; break
    prev_place = None
    known_people = {}
    for si, beat in enumerate(beats):
        shot = Shot(text=beat)
        place = _place_of(beat) or prev_place
        tr = re.search(r"(?:turned|changed|morphed|transformed) into (?:a |an |the )?(\w+)", beat)
        if tr:
            into = next((k for k, v in PLACES.items() if tr.group(1) in v["words"]), None)
            if into:
                place = into         # "the bridge turned into a river": this shot is the river
        if place is None:
            fp = fog_parse(beat).setting
            place = {"stairs": "clouds"}.get(fp, fp)
            coverage.append(dict(phrase="(no place named)", drawn_as=f"{place} (guessed)", status="approx", shot=si))
        else:
            ph = next((h[3] for h in _lexicon_hits(beat, {k: v["words"] for k, v in PLACES.items()}) if h[2] == place), place)
            shot.place_said = ph
            if place != prev_place:
                coverage.append(dict(phrase=ph, drawn_as=place.replace("_", " "), status="drawn", shot=si))
        # flying with no named place -> sky over a town; "flooded"/"underwater" street -> flooded city
        if re.search(r"\b(flood|flooded|underwater|under water)\b", beat) and place in ("street", "flooded_city"):
            place = "flooded_city"
        if place == "river" and "bridge" in beat and not tr:
            place = "bridge"
        shot.place = place
        shot.indoor = PLACES[place]["indoor"]
        prev_place = place
        tod = None
        for k, ws in TIMES.items():
            if any(_find_all(beat, w) for w in ws):
                tod = k; break
        shot.time_of_day = tod or base_tod or ("day" if shot.indoor and place != "hallway" else "night" if place in ("beach", "street", "hallway", "space") else "day" if place in ("desert", "park", "field", "snow", "bridge", "river") else "dusk")
        sky = re.search(r"the sky (?:was|turned|looked|went) (?:all |bright |deep |dark )?(\w+)", beat)
        if sky and sky.group(1) in COLOURS:
            shot.sky_colour = sky.group(1)
            coverage.append(dict(phrase=sky.group(0), drawn_as=f"{sky.group(1)} sky", status="drawn", shot=si))

        ents, by_pos = [], []
        # people
        for s, e, who, ph in _lexicon_hits(beat, {k: v["words"] for k, v in PEOPLE.items()}):
            # "a man"/"the woman" etc. are already strangers; skip possessive place words ("grandmother's house" also counts as her)
            info = PEOPLE[who]
            colour, scale, count, state = _modifiers(beat, s, e)
            if info.get("crowd"):
                count = max(count, 6)
            elif _plural(ph):
                count = max(count, 3)
            eid = known_people.get(who) or f"p{si}_{len(ents)}"
            if who != "stranger" and who != "crowd":
                known_people[who] = eid
            if any(x.id == eid for x in ents):
                continue
            garment = info.get("dress")
            g = re.search(r"(?:in|wearing) (?:a |an |her |his |their )?(\w+ )?(" + "|".join(sum(GARMENTS.values(), [])) + r")\b",
                          re.split(r"[.,;]| and ", beat[e:e + 60])[0])
            if g:
                garment = next(k for k, v in GARMENTS.items() if g.group(2) in v)
                if g.group(1) and g.group(1).strip() in COLOURS:
                    colour = g.group(1).strip()
            ent = Entity(id=eid, kind="person", what=who, said=ph, colour=colour, garment=garment, scale=scale,
                         count=count, state=state, minor=bool(info.get("minor")), known=who not in ("stranger", "crowd", "child"))
            if ph.endswith("'s") and who in ("grandmother", "grandfather", "mother", "father"):
                ent.relation = "far"   # "my grandmother's house": she is there, somewhere
            ents.append(ent); by_pos.append((s, ent))
        head_animals = set()
        # identity: "my teacher was a giant cat (in a suit)" -> person with an animal head
        for m in re.finditer(r"(\w+) was (?:a |an |my |the |his |her )?(giant |huge |tiny |little |big )?(\w+)(?: in a (\w+ )?(\w+))?", beat):
            subj = next((x for x in ents if x.kind == "person" and m.group(1) in x.said), None)
            animal = next((k for k in ANIMALS if m.group(3) in PROPS[k]), None)
            if subj and animal:
                subj.head = animal
                head_animals.add(animal)
                if m.group(2):
                    subj.scale = BIG.get(m.group(2).strip(), SMALL.get(m.group(2).strip(), 1.0))
                if m.group(5) and any(m.group(5) in v for v in GARMENTS.values()):
                    subj.garment = next(k for k, v in GARMENTS.items() if m.group(5) in v)
                coverage.append(dict(phrase=m.group(0), drawn_as=f"{subj.what} with a {animal}'s head", status="drawn", shot=si))
            # "the pilot was my boss": the boss is drawn as the pilot
            other = next((x for x in ents if x.kind == "person" and x is not subj and m.group(3) in x.said), None)
            if subj and other:
                other.garment = subj.garment or other.garment
                ents.remove(subj); by_pos = [(p, x) for p, x in by_pos if x is not subj]
                other.said = f"{other.said} (as {subj.said})"
        # things and animals
        used_people_words = {x.said for x in ents}
        for s, e, pid, ph in _lexicon_hits(beat, PROPS):
            if pid == "plane" and place == "plane_cabin" or pid == "bridge" and place == "bridge":
                continue          # the place already is the thing
            if pid in ("water",) and place in ("beach", "river", "underwater", "flooded_city"):
                continue
            if pid == "book" and ph == "test" and "exam" not in beat:
                continue
            if any(ph in u for u in used_people_words):
                continue
            if any(x.what == pid for x in ents) or pid in head_animals:
                continue
            if pid == "teeth" and not re.search(r"teeth|tooth", beat):
                continue
            colour, scale, count, state = _modifiers(beat, s, e)
            if count == 1 and re.match(r"\s+(?:were|are)\b", beat[e:e + 6]) and pid in ANIMALS | {"clock", "book", "flower", "balloon"}:
                count = 4                    # "fish were swimming"
            if _plural(ph) and count == 1:
                count = 3 if pid not in ("stars", "teeth", "hands", "rain", "flower") else count
            if pid == "fire":
                # "the cake was on fire": fire is a state of the cake, not its own thing
                owner = next((x for x in reversed(ents) if x.kind == "prop" and x.what != "fire"), None)
                if owner and re.search(re.escape(owner.said) + r"\s+(?:was|were) on fire", beat):
                    owner.state = sorted(set(owner.state) | {"on_fire"})
                    coverage.append(dict(phrase=f"{owner.said} on fire", drawn_as=f"{owner.what} in flames", status="drawn", shot=si))
                    continue
            ent = Entity(id=f"t{si}_{len(ents)}", kind="animal" if pid in ANIMALS else "prop", what=pid, said=ph,
                         colour=colour, scale=scale, count=count, state=sorted(set(state)))
            if re.match(r"[^.,]{0,12}\b(?:at the (?:far )?end|in the distance|far away|far off|on the horizon)\b", beat[e:e + 40]):
                ent.relation = "far"
            ents.append(ent); by_pos.append((s, ent))
        # "the moon was red": a colour said after the thing
        for m in re.finditer(r"\b(?:the |a |my |her |his )?(\w+) (?:was|were|turned|looked|went) (?:all |bright |deep |dark )?(\w+)\b", beat):
            x = next((x for x in ents if m.group(1) in x.said.split()), None)
            if x and m.group(2) in COLOURS and x.kind != "person":
                x.colour = m.group(2)
        # relations: X on/under/around Y, Y full of X, X in my hands
        for m in re.finditer(r"(\w+) (?:were |was |are |is )?(?:\w+ing )?(on|under|around|beside|next to|on top of|in|into) (?:the |a |my |her |his )?(\w+)", beat):
            a = next((x for x in ents if m.group(1) in x.said.split()), None)
            b = next((x for x in ents if m.group(3) in x.said.split()), None)
            if a and b and a is not b:
                a.on, a.relation = b.id, {"next to": "beside", "on top of": "on", "into": "in"}.get(m.group(2), m.group(2))
            if a and m.group(3) in ("hands", "hand") and m.group(2) in ("in", "into"):
                a.relation = "in_hands"
        for m in re.finditer(r"(\w+) (?:were |was )?full of (\w+)", beat):
            a = next((x for x in ents if m.group(1) in x.said.split()), None)
            b = next((x for x in ents if m.group(2) in x.said.split()), None)
            if a and b:
                b.on, b.relation, b.count = a.id, "on", max(b.count, 8)
                a.count = max(a.count, 2 if "all the" in beat else a.count)
        # actions: nearest preceding subject in the clause; "I"/"we" are the dreamer
        dreamer = dict(action=None, with_=[], view="pov")
        pos = 0
        for clause in _clauses(beat):
            cstart = beat.find(clause, pos); pos = max(pos, cstart)
            for s, e, act, ph in _lexicon_hits(clause, ACTIONS):
                head = clause[:s]
                subj_pos = [(beat.find(x.said, cstart), x) for _, x in by_pos if 0 <= beat.find(x.said, cstart) < cstart + s]
                i_pos = max([m.start() for m in re.finditer(r"\b(i|we|i'm|i've)\b", head)] or [-1])
                subj = max(subj_pos, key=lambda p: p[0])[1] if subj_pos else None
                subj_rel = (beat.find(subj.said, cstart) - cstart) if subj else -1
                if i_pos > subj_rel or (subj is None and re.search(r"\b(i|we)\b", head)) or (subj is None and si == 0 and not head.strip()):
                    if dreamer["action"] is None or act in ("fall", "fly", "run", "drive", "swim", "sit", "rise"):
                        dreamer["action"] = act
                    if re.search(r"\bwe\b", head) or re.search(r"\w+ and i\b|\bi and \w+", clause):
                        for _, x in by_pos:
                            last = re.escape(x.said.split()[-1])
                            if x.kind == "person" and x.id not in dreamer["with_"] and (re.search(r"\bwe\b", head)
                                    or re.search(last + r" and i\b|\bi and (?:my )?" + last, clause)):
                                dreamer["with_"].append(x.id)
                                x.action = x.action or act
                elif subj is not None:
                    if subj.action is None or act in ("chase", "wave", "dance", "fall", "fly", "swim"):
                        subj.action = act
                    if re.search(r"\b(me|at me|after me|towards me|toward me)\b", clause[s:]) or act == "chase":
                        subj.target = "dreamer"
                        if act == "chase":
                            subj.relation = subj.relation or "behind_dreamer"
                if act in ("reach",):
                    tgt = next((x for x in reversed(ents) if x.kind == "prop" and beat.find(x.said) < cstart + s + 60), None)
                    if tgt and (subj is None or i_pos > subj_rel):
                        dreamer["reach"] = tgt.id
        # "my sister and I were driving a red car": the dreamer's company sits in the car
        if re.search(r"\b(\w+) and i\b|\bi and (?:my )?(\w+)", beat):
            for x in ents:
                if x.kind == "person" and x.id not in dreamer["with_"] and re.search(re.escape(x.said.split()[-1]) + r" and i\b", beat):
                    dreamer["with_"].append(x.id)
        if re.search(r"\bwe\b", beat) and not dreamer["with_"] and shots:
            for pid in shots[-1].dreamer.get("with_", []):          # "we" carries the company over from the last shot
                prev = next((e for e in shots[-1].entities if e["id"] == pid), None)
                if prev:
                    ents.append(Entity(**{**prev, "action": None, "primary": False})); dreamer["with_"].append(pid)
        _carry_over(shots, ents, dreamer, place, beat, tr)
        _pronoun_actions(beat, ents)
        # "with my best friend": they are the dreamer's company
        for x in ents:
            if x.kind == "person" and x.id not in dreamer["with_"] and re.search(
                    r"\bwith (?:my |our |her |his )?(?:\w+ )?" + re.escape(x.said.split()[-1]) + r"\b", beat) and re.search(r"\b(?:i|we)\b", beat):
                dreamer["with_"].append(x.id)
        dreamer["action"] = dreamer["action"] or ("sit" if place in ("plane_cabin", "train_car", "classroom") else "stand")
        if dreamer["action"] == "drive" or any(x.what in ("car", "boat", "bus") and re.search(r"\b(in|driving|drove|rowing|in a)\b.{0,12}" + x.said, beat) for x in ents):
            veh = next((x for x in ents if x.what in ("car", "boat", "bus", "bicycle", "horse")), None)
            if veh:
                dreamer["vehicle"] = veh.id; veh.primary = True
                if veh.what == "boat" and dreamer["action"] == "drive":
                    dreamer["action"] = "sit"
        if tr:          # "the bridge turned into a river": the bridge is gone in this shot
            ents = [x for x in ents if x.said.split()[-1] != re.search(r"(\w+) (?:turned|changed|morphed|transformed) into", beat).group(1)]
            # "my friend jumped in and turned into a fish": the person becomes the thing
            into_ent = next((x for x in ents if x.kind != "person" and tr.group(1) in x.said.split()), None)
            if into_ent:
                before = beat[:tr.start()]
                who = [x for x in ents if x.kind == "person" and x.what != "crowd" and x.said in before]
                if who:
                    p_ = max(who, key=lambda x: before.rfind(x.said))
                    ents.remove(p_); into_ent.said = f"{into_ent.said} (was {p_.said})"; into_ent.primary = True
                    dreamer["with_"] = [i for i in dreamer["with_"] if i != p_.id]
                    shot.gone = shot.gone + [p_.id]
            by_pos = [(p_, x) for p_, x in by_pos if x in ents]
        if re.search(r"doors? opened (?:into|onto)", beat):
            ents = [x for x in ents if x.what != "door"]; by_pos = [(p_, x) for p_, x in by_pos if x.what != "door"]
        # weather is a property of the shot, not a thing
        for x in list(ents):
            if x.what in ("rain", "snowfall"):
                shot.weather.append(x.what); ents.remove(x)
                coverage.append(dict(phrase=x.said, drawn_as=x.what, status="drawn", shot=si))
        # events
        for pat, kind in EVENT_PATTERNS:
            for m in re.finditer(pat, beat):
                ev = dict(kind=kind, said=m.group(0), args=[g for g in m.groups() if g])
                if kind == "open" and (not ev["args"] or ev["args"][0] in STOP):
                    continue
                if kind == "stretch" and m.group(1) in ("hallway", "corridor", "road", "street", "it", "room", "stairs"):
                    ev["target"] = "place"
                shot.events.append(ev)
                coverage.append(dict(phrase=m.group(0), drawn_as=_event_desc(ev), status="drawn" if kind in ("stretch", "fill", "flooded", "fall_out", "transform", "open_into", "indifference") else "approx", shot=si))
        # once a place has flooded it stays flooded for the rest of the scene
        if shots and shots[-1].place == place and any(ev["kind"] in ("fill", "flooded") for ev in shots[-1].events) \
                and not any(ev["kind"] in ("fill", "flooded") for ev in shot.events):
            shot.events.append(dict(kind="flooded", said="(still flooded)", args=["water"]))
        if any(ev["kind"] in ("fill", "flooded") for ev in shot.events):
            ents = [x for x in ents if x.what != "water"]
        # who the shot is about
        _pick_primary(ents, dreamer)
        shot.entities = [asdict(x) for x in ents]
        shot.dreamer = dreamer
        shot.camera = _camera_for(shot, dreamer, ents)
        # coverage: the nth shot in a row in the same place cuts to a new angle (compose.py reads "cut")
        run_len = 0
        for p_ in reversed(shots):
            if p_.place != place:
                break
            run_len += 1
        shot.camera["cut"] = run_len
        for x in ents:
            desc = (f"{x.colour} " if x.colour else "") + ("giant " if x.scale >= 2 else "tiny " if x.scale <= 0.4 else "") + x.what.replace("_ext", "")
            if x.kind == "person":
                desc = f"figure: {x.what}" + (f" in a {x.colour + ' ' if x.colour else ''}{x.garment}" if x.garment else "") + (f", {x.action}" if x.action else "")
            if x.count > 1:
                desc += f" ×{x.count}"
            coverage.append(dict(phrase=x.said, drawn_as=desc, status="drawn", shot=si))
        if dreamer["action"] not in ("stand",):
            coverage.append(dict(phrase=f"I was {dreamer['action']}…", drawn_as=f"camera: {shot.camera['move']}", status="drawn", shot=si))
        shots.append(shot)
    for sh, k, d in zip(shots, src, durs):
        sh.src_scene = k
        if d:
            sh.duration_s = round(d, 2)
    coverage += _missing_nouns(full, coverage)
    return LiteralDream(text=text.strip(), shots=[asdict(s) for s in shots], coverage=coverage, seed=seed)


NO_CARRY = {"hands", "teeth", "fire"}


def _carry_over(shots, ents, dreamer, place, beat, tr):
    """Continuity between shots, as in a film: in the same place, whoever and whatever was there is still there.
    After a cut to a new place, a person comes along only if the beat points back at them ("she", "he", "they")."""
    if not shots:
        return
    prev = shots[-1]
    have_ids = {x.id for x in ents}
    have_what = {x.what for x in ents if x.kind != "person"}
    gone = set()
    if re.search(r"\b(?:left|disappeared|vanished|was gone|were gone)\b", beat):
        gone |= set(re.findall(r"(\w+) (?:left|disappeared|vanished|was gone|were gone)\b", beat))
    same_place = prev.place == place
    # a pronoun, "we", or a transformation (the world changed around the same people) brings people along
    pronoun = re.search(r"\b(?:she|her|he|him|they|them|we|us)\b", beat) or tr
    gone_ids = set(prev.gone)
    for p_ in shots:
        gone_ids |= set(p_.gone)
    for e in prev.entities:
        if e["id"] in gone_ids:
            continue
        if e["id"] in have_ids or e["what"] in NO_CARRY or e.get("relation") == "in_hands":
            continue
        if any(g in e["said"].split() or g == e["what"] for g in gone):
            continue
        if e["kind"] != "person" and e["what"] in have_what:
            continue
        if same_place or (pronoun and e["kind"] == "person" and e["what"] not in ("crowd",)):
            c = dict(e, primary=False)
            if not same_place:
                c.update(relation=None, on=None, action=None, target=None)
            ents.append(Entity(**c)); have_ids.add(c["id"])
    if same_place:
        if dreamer["action"] is None and prev.dreamer.get("action") not in (None, "stand", "reach"):
            dreamer["action"] = prev.dreamer["action"]          # still doing what they were doing
        if prev.dreamer.get("vehicle") and not dreamer.get("vehicle") and any(x.id == prev.dreamer["vehicle"] for x in ents) \
                and not re.search(r"\b(?:got out|stopped|left the|jumped out)\b", beat):
            dreamer["vehicle"] = prev.dreamer["vehicle"]
    if same_place or pronoun:
        for pid in prev.dreamer.get("with_", []):
            if pid not in dreamer["with_"] and any(x.id == pid for x in ents):
                dreamer["with_"].append(pid)


def _pronoun_actions(beat, ents):
    """'he looked up and waved at me': the action belongs to the person the pronoun points back to."""
    people = [x for x in ents if x.kind == "person" and x.what not in ("crowd",)]
    if not people:
        return
    for clause in _clauses(beat):
        m = re.match(r"\s*(?:and |but |then )?(she|he|they)\b", clause)
        if not m:
            continue
        who = people[0] if len(people) == 1 else next((x for x in people if x.action is None), people[0])
        for s_, e_, act, ph in _lexicon_hits(clause, ACTIONS):
            if who.action is None or act in ("chase", "wave", "dance", "fall", "fly", "swim"):
                who.action = act
            if re.search(r"\b(me|at me|after me|towards me|toward me)\b", clause[s_:]) or act == "chase":
                who.target = "dreamer"


def _event_desc(ev):
    a = list(ev.get("args") or []) + ["it", "something"]
    k = ev["kind"]
    if k == "stretch": return "the space stretches away as you look"
    if k == "fill": return f"{a[0]} rises through the shot"
    if k == "flooded": return f"the place is flooded with {a[0] if a[0] not in ('it', 'something') else 'water'}"
    if k == "fall_out": return f"{a[0]} falling into your hands"
    if k == "transform": return f"{a[0]} into {a[1]} (dissolve between shots)"
    if k == "open_into": return f"doors open onto {a[0]}"
    if k == "indifference": return "nobody reacts (everyone keeps doing what they were doing)"
    return k.replace("_", " ")


def _pick_primary(ents, dreamer):
    if any(x.primary for x in ents):
        return
    order = sorted(ents, key=lambda x: (
        -(x.target == "dreamer") * 3 - (x.head is not None) * 3 - (x.scale >= 2) * 2 - (x.kind == "person") * 2
        - (x.kind == "animal") * 1.5 - bool(x.state) * 1.5 - (x.id == dreamer.get("reach")) * 3 + (x.what in ("hands", "stars")) * 4))
    if order:
        order[0].primary = True


def _camera_for(shot, dreamer, ents):
    """Shot grammar. Dreams are mostly first person; we step outside the dreamer when their body *is* the event."""
    a = dreamer["action"]
    if dreamer.get("vehicle"):
        return dict(view="follow", move="follows behind the vehicle you're in")
    if any(x.get("relation") == "behind_dreamer" if isinstance(x, dict) else x.relation == "behind_dreamer" for x in ents):
        return dict(view="look_back", move="backs away, looking back at whoever is following")
    return {
        "walk": dict(view="pov", move="walks forward at eye height"),
        "run": dict(view="pov", move="runs forward, shaking"),
        "fall": dict(view="fall", move="falls slowly, looking up as the scene pulls away"),
        "fly": dict(view="fly", move="glides high above the place"),
        "swim": dict(view="pov", move="drifts forward low in the water"),
        "sit": dict(view="pov_seated", move="seated eye height, barely moving"),
        "lie": dict(view="pov_lying", move="lying down, looking up"),
        "rise": dict(view="pov", move="rises straight up"),
        "reach": dict(view="pov", move="pushes toward what you reach for, which stays out of reach"),
        "hide": dict(view="pov_low", move="crouched low, peeking"),
        "climb": dict(view="pov", move="climbs, looking up"),
        "cook": dict(view="pov", move="stands at the counter"),
        "dance": dict(view="pov", move="sways among the dancers"),
    }.get(a, dict(view="pov", move="stands and looks, slow drift"))


_COMMON = set("""i me my we us our you he she they him her them it its was were is are be been being am have had has
do did does going went go get got make made kept keep started start could couldn't can can't would wouldn't
should then suddenly really very just like so and but or because when while there here this that these those what
which who whom where how all any some every no not nothing something everything someone everyone back away out up down
over under into onto through around about at by for from in of off on to with without again still even
time way thing things bit kind sort lot dream dreamt dreamed remember felt feel feeling seemed looked look saw see
end first last next long longer little big huge giant tiny old new same other another each one two three
outside inside behind front side top bottom middle far near past ago later before after once never always below above
film photo photograph movie video face faces colour color colours colors
""".split())


def _missing_nouns(full, coverage):
    """Nouns we have no way to draw yet, so the coverage report is honest rather than flattering."""
    covered = " ".join(c["phrase"] for c in coverage)
    known = set(sum(PROPS.values(), [])) | set(sum((v["words"] for v in PLACES.values()), [])) | \
        set(sum((v["words"] for v in PEOPLE.values()), [])) | set(sum(ACTIONS.values(), [])) | set(COLOURS) | set(BIG) | set(SMALL) \
        | set(sum(GARMENTS.values(), [])) | {w for ws in TIMES.values() for w in ws}
    out = []
    for m in re.finditer(r"\b(?:a|an|the|my|some|his|her|their|of)\s+([a-z]{3,})(?:\s+([a-z]{3,}))?\b", full):
        for w in (m.group(1), m.group(2)):
            if not w or w in _COMMON or w in known or w.rstrip("s") in known or w in covered or w.endswith(("ly", "ing", "ed")):
                continue
            if any(o["phrase"] == w for o in out) or w in COLOURS or w in BIG or w in SMALL:
                continue
            out.append(dict(phrase=w, drawn_as=None, status="missing", shot=None))
    return out[:12]


# ------------------------------------------------------------------ Claude reader
CLAUDE_MODEL = "claude-opus-5-5"


def claude_prompt(text: str) -> str:
    vocab = dict(places=list(PLACES), people=list(PEOPLE), props=list(PROPS), actions=list(ACTIONS),
                 garments=list(GARMENTS), colours=list(COLOURS))
    return (
        "Read this dream and describe, literally, what a camera would need to show. Answer with JSON only, "
        "matching this shape: {\"shots\": [{\"text\", \"place\", \"time_of_day\", \"weather\": [], \"sky_colour\", "
        "\"dreamer\": {\"action\", \"with_\": [entity ids], \"vehicle\"}, \"entities\": [{\"id\", \"kind\": person|animal|prop, "
        "\"what\", \"said\", \"colour\", \"garment\", \"scale\", \"count\", \"action\", \"target\", \"state\": [], \"on\", "
        "\"relation\", \"head\", \"minor\", \"known\", \"primary\"}], \"events\": [{\"kind\", \"said\", \"args\"}]}], "
        "\"coverage\": [{\"phrase\", \"drawn_as\", \"status\": drawn|approx|missing}]}.\n"
        "Use only these vocabulary values for place, what, action, garment and colour; when something isn't listed, "
        "use the nearest one and add a coverage row with status approx, or status missing if nothing is close. "
        "At most 4 shots, one per change of place or transformation. Mark minor true for anyone who is or might be "
        "under 18. Describe without judging the dreamer. Clothing is always present.\n"
        f"Vocabulary: {json.dumps(vocab)}\n\nDream:\n{text}"
    )


def from_claude(text: str, client=None, app=None, seed: int = 0) -> LiteralDream | None:
    try:
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        msg = client.messages.create(model=CLAUDE_MODEL, max_tokens=4000,
                                     messages=[{"role": "user", "content": claude_prompt(text)}])
        raw = "".join(getattr(b, "text", "") for b in msg.content)
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        return _validated(text, data, seed)
    except Exception:
        return None


def _validated(text, data, seed):
    shots = []
    for i, sh in enumerate(data.get("shots", [])[:4]):
        place = sh.get("place") if sh.get("place") in PLACES else "street"
        ents = []
        for j, e in enumerate(sh.get("entities", [])):
            what = e.get("what")
            kind = e.get("kind")
            if kind == "person" and what not in PEOPLE:
                what = "stranger"
            elif kind != "person" and what not in PROPS:
                continue
            ent = Entity(id=str(e.get("id") or f"e{i}_{j}"), kind="person" if kind == "person" else "animal" if what in ANIMALS else "prop",
                         what=what, said=str(e.get("said") or what)[:60],
                         colour=e.get("colour") if e.get("colour") in COLOURS else None,
                         garment=e.get("garment") if e.get("garment") in GARMENTS else None,
                         scale=float(min(4, max(0.2, e.get("scale") or 1))), count=int(min(14, max(1, e.get("count") or 1))),
                         action=e.get("action") if e.get("action") in ACTIONS else None, target=e.get("target"),
                         state=[s for s in (e.get("state") or []) if s in ("on_fire", "floating", "glowing", "upside_down", "broken")],
                         on=e.get("on"), relation=e.get("relation"), head=e.get("head") if e.get("head") in ANIMALS else None,
                         minor=bool(e.get("minor")) or (what == "child"), known=bool(e.get("known")), primary=bool(e.get("primary")))
            ents.append(ent)
        d = sh.get("dreamer") or {}
        dreamer = dict(action=d.get("action") if d.get("action") in ACTIONS else "stand", with_=list(d.get("with_") or []),
                       view="pov", vehicle=d.get("vehicle"))
        shot = Shot(text=str(sh.get("text") or ""), place=place, indoor=PLACES[place]["indoor"],
                    time_of_day=sh.get("time_of_day") if sh.get("time_of_day") in TIMES else "dusk",
                    weather=[w for w in (sh.get("weather") or []) if w in ("rain", "snowfall")],
                    sky_colour=sh.get("sky_colour") if sh.get("sky_colour") in COLOURS else None,
                    dreamer=dreamer, events=list(sh.get("events") or []))
        _pick_primary(ents, dreamer)
        shot.entities = [asdict(x) for x in ents]
        shot.camera = _camera_for(shot, dreamer, ents)
        # coverage: the nth shot in a row in the same place cuts to a new angle (compose.py reads "cut")
        run_len = 0
        for p_ in reversed(shots):
            if p_.place != place:
                break
            run_len += 1
        shot.camera["cut"] = run_len
        shots.append(asdict(shot))
    if not shots:
        return None
    return LiteralDream(text=text, shots=shots, coverage=list(data.get("coverage") or []), source="claude", seed=seed)


def read_dream(text: str, app: dict | None = None, use_llm=None, client=None, seed: int = 0) -> LiteralDream:
    """Claude when available (use_llm None = try), rules otherwise. Minor flags from the rules reader always win."""
    rules = from_rules(text, app, seed)
    if use_llm is False:
        return rules
    got = from_claude(text, client=client, app=app, seed=seed)
    if got is None:
        return rules
    if any(e["minor"] for s in rules.shots for e in s["entities"]):     # the floor: never lose a child flag
        for s in got.shots:
            for e in s["entities"]:
                if e["kind"] == "person" and e["what"] in ("child", "stranger", "crowd"):
                    e["minor"] = e["minor"] or e["what"] == "child"
    return got


if __name__ == "__main__":
    import sys
    d = from_rules(" ".join(sys.argv[1:]) or "My sister and I were driving a red car across a huge bridge.")
    print(json.dumps(d.to_dict(), indent=1))
