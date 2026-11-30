import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dreamrender.literal import from_rules
for d in json.load(open(os.path.join(os.path.dirname(__file__), "dreams.json"))):
    if len(sys.argv) > 1 and d["id"] not in sys.argv[1:]: continue
    L=from_rules(d["text"])
    print("=====",d["id"])
    for s in L.shots:
        print(" SHOT", s["place"], s["time_of_day"], "dreamer", s["dreamer"], "cam", s["camera"]["view"], "weather", s["weather"], s["sky_colour"], "|", s["text"][:60])
        for e in s["entities"]:
            print("   ", e["kind"], e["what"], repr(e["said"]), {k:e[k] for k in ("colour","garment","scale","count","action","target","state","on","relation","head","primary") if e[k] not in (None,1,1.0,[],False)})
        for ev in s["events"]: print("    EV", ev["kind"], ev["args"])
    print("  missing:", [c["phrase"] for c in L.coverage if c["status"]=="missing"])
