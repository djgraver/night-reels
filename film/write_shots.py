"""Night Reels v10 shot writer: a dream description in, a shot list (film/dreams/<id>.json) out. Free and local.

The content rules run first (render/dreamrender/rating.py, rules only): a dream that puts children with sexual or
violent content stops here and no film is made. Then the open Qwen3-4B model (the same file Z-Image uses as its text
encoder) writes the shots with llama.cpp on the CPU. If that fails, a simple sentence-based writer is used instead.
The rules check the finished shots again, so the writer can only make things milder.

Run: python film/write_shots.py --id d_abc --text "I was..." [--me "a man in his 40s..."] [--max-shots 8] > out.json
Exit code 3 = the dream is kept as words (abort); the JSON then holds only the gentle message.
"""
from __future__ import annotations
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "render"))
from dreamrender.rating import rate, _sentences  # noqa: E402

MODELS = os.environ.get("NR_MODELS", "/home/user/models")
STYLE = "Cinematic film still, natural light, realistic, 35mm photograph."
MOODS = ["calm", "joy", "awe", "uncanny", "fear"]
MOVES = ["push", "pull", "pan"]

SYSTEM = """You turn a dream someone tells you into a shot list for an image model. Follow the dream as closely as possible.
Rules:
- One shot per moment, in the order things happened, at most {max_shots} shots. Merge small moments, never drop any.
- First describe each person in the dream once in "cast" (key -> look: age, hair, clothes). Always include "dreamer".{me}
- "picture": one long sentence (30-70 words) describing exactly what the camera sees: who (write {{dreamer}}, {{friend}} etc. for cast members), what they are doing, where, the light, and the camera angle. Use the dreamer's own details (colours, numbers, sizes). Repeat the place in every picture; keep it the same as the previous shot unless the dream moves.
- "after": only when something changes during the shot (a person turns into an animal, a place becomes another place), a second picture showing the result; otherwise "".
- Cast looks are adults unless the dream says someone is a child.
- "words": the part of the dream the shot shows, copied from the dreamer's words.
- "mood": one of calm, joy, awe, uncanny, fear. "move": push, pull or pan.
- Content: {rating}
- Never judge the dream. No text or captions in pictures.
Answer with JSON only.

Example. Dream: "I was on a train with my sister. Then the train turned into a boat on a green sea."
{{"title": "The Train Boat", "cast": {{"dreamer": "a woman in her thirties with long dark hair, wearing a grey coat", "sister": "a woman in her late twenties with short blonde hair, wearing a yellow jumper"}},
 "shots": [{{"words": "I was on a train with my sister.", "picture": "{{dreamer}} and {{sister}} sitting opposite each other by the window inside an old passenger train carriage, fields rushing past outside, soft daylight, medium shot from the aisle.", "after": "", "mood": "calm", "move": "push"}},
  {{"words": "Then the train turned into a boat on a green sea.", "picture": "Inside the train carriage, sea water begins to pour across the floor around {{dreamer}} and {{sister}}, the windows filling with green waves.", "after": "{{dreamer}} and {{sister}} sitting in a small wooden boat on a bright green sea, train seats still in the boat, wide shot.", "mood": "uncanny", "move": "pull"}}]}}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "cast": {"type": "object", "additionalProperties": {"type": "string"}},
        "shots": {"type": "array", "items": {"type": "object", "properties": {
            "words": {"type": "string"},
            "picture": {"type": "string"},
            "after": {"type": "string"},
            "mood": {"type": "string", "enum": MOODS},
            "move": {"type": "string", "enum": MOVES}},
            "required": ["words", "picture", "after", "mood", "move"]}},
    },
    "required": ["title", "cast", "shots"],
}


def rating_of(text):
    ss = _sentences(text)
    return rate({"scenes": [{"text": s} for s in ss], "input": {"transcript": text}}, use_llm=False), ss


def rating_rules(cr):
    if cr["target"] == "PG":
        return "PG: children are or may be present, so nothing sexual and only harmless peril."
    return ("Australian M: nudity or sex no further than swimwear; violence no stronger than an action movie. "
            "Blood, wounds or death are never shown: show a close-up of the dreamer's shocked face instead.")


def llm_shots(text, me, max_shots, cr, log=sys.stderr):
    from llama_cpp import Llama
    llm = Llama(model_path=f"{MODELS}/Qwen3-4B-Q8_0.gguf", n_ctx=6144, n_threads=os.cpu_count() or 4, verbose=False)
    sys_p = SYSTEM.format(max_shots=max_shots, rating=rating_rules(cr),
                          me=f' The dreamer looks like this: "{me}".' if me else " If the dream doesn't say what the dreamer looks like, choose one plausible adult look.")
    r = llm.create_chat_completion(
        messages=[{"role": "system", "content": sys_p}, {"role": "user", "content": "The dream:\n" + text + "\n/no_think"}],
        response_format={"type": "json_object", "schema": SCHEMA}, temperature=0.4, max_tokens=4096)
    raw = r["choices"][0]["message"]["content"]
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
    j = json.loads(raw)
    for sh in j.get("shots") or []:
        sh["keys"] = [k for k in (sh.get("picture"), sh.get("after")) if k and k.strip()]
    return j


PLACE = re.compile(r"\b(?:in|at|on|into|inside|onto|through|over|by|under)\s+(?:a|an|the|my|our|his|her|their)\s+[\w' -]{2,40}?(?=[,.;]|\s+(?:and|but|with|where|when|then)\b|$)", re.I)


def rule_shots(text, me, max_shots):
    """Fallback: the dreamer's sentences, first person turned into the dreamer, places carried forward."""
    ss = _sentences(text)
    n = min(max_shots, len(ss)) or 1
    groups = [ss[int(i * len(ss) / n):int((i + 1) * len(ss) / n)] for i in range(n)]
    shots, place = [], ""
    for g in groups:
        words = " ".join(g)
        m = PLACE.findall(words)
        if m:
            place = m[-1]
        t = re.sub(r"\bI\b|\bme\b|\bmyself\b", "{dreamer}", words)
        t = re.sub(r"\bmy\b", "{dreamer}'s", t, flags=re.I)
        t = re.sub(r"\b(?:was|were) (?:at|in|on)\b", "is in", t)
        pic = t + ("" if m or not place else f" This happens {place}.")
        low = words.lower()
        mood = "fear" if re.search(r"chas|scar|monster|dark|trapped|drown|ghost|fall", low) else \
               "joy" if re.search(r"happy|laugh|fly|flying|warm|love", low) else "uncanny"
        shots.append({"words": words, "keys": [pic], "mood": mood, "move": "push"})
    return {"title": " ".join(text.split()[:5]).rstrip(".,") + "…",
            "cast": {"dreamer": me or "a person in their thirties with short brown hair, wearing a dark jacket and jeans"},
            "shots": shots}


def finish(plan, cr, me=""):
    """Clean up the writer's output and apply the content rules to every shot."""
    cast = {re.sub(r"\W", "", k).lower(): v for k, v in (plan.get("cast") or {}).items() if v}
    cast.setdefault("dreamer", "a person in their thirties with short brown hair, wearing a dark jacket and jeans")
    if me:
        cast["dreamer"] = me          # what the dreamer said they look like always wins
    shots = []
    for sh in plan.get("shots") or []:
        keys = [k for k in (sh.get("keys") or []) if isinstance(k, str) and len(k.split()) >= 8][:2]
        if not keys:
            if not (sh.get("words") or "").strip():
                continue
            keys = rule_shots(sh["words"], "", 1)["shots"][0]["keys"]
        keys = [re.sub(r"\{(\w+)\}", lambda m: "{" + m.group(1).lower() + "}" if m.group(1).lower() in cast else m.group(1), k) for k in keys]
        sh = {"words": (sh.get("words") or "").strip(), "keys": keys,
              "mood": sh.get("mood") if sh.get("mood") in MOODS else "uncanny",
              "move": sh.get("move") if sh.get("move") in MOVES else "push"}
        one, _ = rating_of(sh["words"] + " " + " ".join(keys))
        if one["outcome"] == "abort":
            return None
        kinds = {m["kind"] for m in one["mitigations"]}
        if "reaction_cut" in kinds:
            sh["keys"] = sh["keys"][:1] + ["Close-up of {dreamer}'s shocked, frightened face, reacting to something terrible happening just off-screen, same place and light."]
            sh["mood"] = "fear"
        if "censor_bar" in kinds:
            sh["keys"] = [k + " Framed from the shoulders up, everyone covered." for k in sh["keys"]]
            sh["bar"] = True
        if kinds & {"dark_fog", "fade_to_fog"}:
            sh["mood"] = "fear"
        if cr["target"] == "PG" or one["target"] == "PG":
            sh["keys"] = [k + " Family-friendly." for k in sh["keys"]]
        shots.append(sh)
    if not shots:
        return None
    return {"title": (plan.get("title") or "").strip()[:60], "cast": cast, "style": STYLE, "shots": shots,
            "rating": {"target": cr["target"], "outcome": cr["outcome"], "message": cr.get("dreamer_message")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True); ap.add_argument("--text", required=True)
    ap.add_argument("--me", default=""); ap.add_argument("--max-shots", type=int, default=8)
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    text = " ".join(a.text.split())
    cr, _ = rating_of(text)
    if cr["outcome"] == "abort":
        print(json.dumps({"id": a.id, "abort": True, "message": cr.get("dreamer_message")}, indent=1)); sys.exit(3)
    plan, by = None, "rules"
    if not a.no_llm:
        try:
            plan, by = llm_shots(text, a.me, a.max_shots, cr), "qwen3-4b"
            plan["shots"] = plan["shots"][:a.max_shots]
        except Exception as e:  # noqa: BLE001
            print("shot writer fell back to rules:", e, file=sys.stderr)
    out = finish(plan, cr, a.me) if plan else None
    if out is None and plan is not None:
        out = finish(rule_shots(text, a.me, a.max_shots), cr, a.me); by = "rules"
    if out is None:
        out = finish(rule_shots(text, a.me, a.max_shots), cr, a.me); by = "rules"
    if out is None:
        print(json.dumps({"id": a.id, "abort": True, "message": cr.get("dreamer_message")}, indent=1)); sys.exit(3)
    out.update(id=a.id, text=text, writer=by)
    out["title"] = out["title"] or " ".join(text.split()[:5]).rstrip(".,") + "…"
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
