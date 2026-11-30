"""Run every audit dream through the full v4 pipeline (rating gate -> literal -> weird -> dream)."""
import json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1]; only = sys.argv[2:]
args = ["--frames", os.environ.get("FRAMES", "10"), "--res", os.environ.get("RES", "960x540"), "--samples", os.environ.get("SPP", "24"), "--rules-only"]
APP = {"hallway": "d_1pyxr9f", "noir": "d_1poy5kg", "field": "d_1qiwynd"}
for d in json.load(open(os.path.join(os.path.dirname(__file__), "dreams.json"))):
    if only and d["id"] not in only: continue
    t0 = time.time()
    od = os.path.join(out, d["id"])
    if d["id"] in APP:
        cmd = [sys.executable, "-m", "dreamrender.pipeline", "--app-spec", os.path.join(HERE, "app_examples", APP[d["id"]] + ".json"), "--out", od] + args
    else:
        cmd = [sys.executable, "-m", "dreamrender.pipeline", "--text", d["text"], "--out", od, "--seed", "1"] + args
    r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    print(d["id"], round(time.time() - t0), r.stdout.strip()[-300:], r.stderr.strip()[-1500:] if r.returncode else "", flush=True)
