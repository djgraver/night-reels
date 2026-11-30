"""Audit: render the middle frame of every shot of every audit dream through stage 1 (literal.py + compose.py)."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dreamrender.literal import from_rules
out = sys.argv[1]; only = sys.argv[2:]
res = os.environ.get("RES", "640x360"); spp = os.environ.get("SPP", "16")
for d in json.load(open(os.path.join(os.path.dirname(__file__), "dreams.json"))):
    if only and d["id"] not in only: continue
    L = from_rules(d["text"], seed=1)
    for i, sh in enumerate(L.shots):
        od = os.path.join(out, d["id"], f"s{i}"); os.makedirs(od, exist_ok=True)
        json.dump(sh, open(os.path.join(od, "shot.json"), "w"), indent=1)
        r = subprocess.run([sys.executable, "-m", "dreamrender.compose", os.path.join(od, "shot.json"), od, "--frames", "12",
                        "--res", res, "--samples", spp, "--still"], capture_output=True, text=True)
        if r.returncode:
            print(d["id"], i, "FAILED\n", r.stderr[-2500:], flush=True)
        else:
            print(d["id"], i, sh["place"], "ok", flush=True)
    json.dump(L.to_dict(), open(os.path.join(out, d["id"], "literal.json"), "w"), indent=1)
