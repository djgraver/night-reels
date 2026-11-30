"""Audit: render one raw frame per audit dream with the v3 text path (parse -> template scene)."""
import json, os, subprocess, sys
from dataclasses import asdict
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dreamrender.parse import parse
out = sys.argv[1]
for d in json.load(open(os.path.join(os.path.dirname(__file__), "dreams.json"))):
    s = parse(d["text"], seed=1)
    od = os.path.join(out, d["id"]); os.makedirs(od, exist_ok=True)
    json.dump(asdict(s), open(os.path.join(od, "spec.json"), "w"))
    subprocess.run([sys.executable, "-m", "dreamrender.scenes", os.path.join(od, "spec.json"), od, "--frames", "1",
                    "--res", "640x360", "--samples", "16"], check=True, stdout=subprocess.DEVNULL)
    print(d["id"], s.setting, flush=True)
