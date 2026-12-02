"""Night Reels v10 film job: one dream from the app -> a finished film published in the repo.

Runs on the free film computer (GitHub Actions, .github/workflows/film.yml) or on any computer with the models.
  1. reads the request (the GitHub issue the app opened, or --text), 2. writes the shots (film/write_shots.py),
  3. renders the film (film/make_film.py), posting progress on the issue, 4. copies it to renders/<id>/ and lists
  it in renders/films.json, which the app watches, 5. commits and pushes (with --push).

Request format (the app writes this as the issue body):
    id: d_abc123
    me: a man in his 40s, short brown hair      (optional)
    shots: 8                                    (optional)
    ---
    the dream, in the dreamer's words
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable


def parse_request(body):
    head, _, text = (body or "").partition("\n---")
    if not text.strip():
        head, text = "", body or ""
    f = dict(re.findall(r"^\s*(\w+)\s*:\s*(.*?)\s*$", head, re.M))
    rid = re.sub(r"[^\w-]", "", f.get("id", "")) or "d_" + hex(int(time.time()))[2:]
    shots = max(1, min(12, int(f.get("shots", "8") or 8)))
    return rid, f.get("me", "")[:300], shots, text.strip()[:6000]


class Issue:
    """Progress notes on the GitHub issue (one comment, edited as the film is made). Silent when not on GitHub."""
    def __init__(self, number):
        self.n, self.cid, self.repo = number, None, os.environ.get("GITHUB_REPOSITORY")
        self.on = bool(number and self.repo and os.environ.get("GH_TOKEN"))

    def api(self, *args, data=None):
        cmd = ["gh", "api", *args]
        for k, v in (data or {}).items():
            cmd += ["-f", f"{k}={v}"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None

    def say(self, text):
        print("STATUS", text, flush=True)
        if not self.on:
            return
        body = text + "\n\n---\n_Night Reels film computer_"
        if self.cid:
            self.api("-X", "PATCH", f"repos/{self.repo}/issues/comments/{self.cid}", data={"body": body})
        else:
            r = self.api("-X", "POST", f"repos/{self.repo}/issues/{self.n}/comments", data={"body": body})
            self.cid = r and r.get("id")

    def close(self):
        if self.on:
            self.api("-X", "PATCH", f"repos/{self.repo}/issues/{self.n}", data={"state": "closed"})


def update_index(rid, entry):
    p = os.path.join(ROOT, "renders", "films.json")
    try:
        idx = json.load(open(p))
    except Exception:  # noqa: BLE001
        idx = {"films": {}}
    idx["films"][rid] = entry
    json.dump(idx, open(p, "w"), indent=1)


def push(rid, msg):
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, check=False, capture_output=True, text=True)
    git("config", "user.name", "Night Reels film computer"); git("config", "user.email", "night-reels@users.noreply.github.com")
    git("add", *[p for p in ("renders/films.json", f"renders/{rid}", f"film/dreams/{rid}.json") if os.path.exists(os.path.join(ROOT, p))])
    git("commit", "-m", msg)
    for _ in range(4):
        git("pull", "--rebase", "-X", "theirs", "origin", "main")
        if git("push", "origin", "HEAD:main").returncode == 0:
            repo = os.environ.get("GITHUB_REPOSITORY")
            if repo:   # make sure GitHub Pages republishes the app with the new film (best effort)
                subprocess.run(["gh", "api", "-X", "POST", f"repos/{repo}/pages/builds"], capture_output=True)
            return True
        time.sleep(5)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issue", type=int, default=0); ap.add_argument("--body-file", default="")
    ap.add_argument("--text", default=""); ap.add_argument("--id", default=""); ap.add_argument("--me", default="")
    ap.add_argument("--shots", type=int, default=8); ap.add_argument("--push", action="store_true")
    ap.add_argument("--steps", default="6"); ap.add_argument("--size", default="640x352")
    a = ap.parse_args()
    if a.body_file:
        rid, me, shots, text = parse_request(open(a.body_file).read())
    else:
        rid, me, shots, text = (a.id or "d_" + hex(int(time.time()))[2:]), a.me, a.shots, a.text
    issue = Issue(a.issue)
    if not text:
        issue.say("There was no dream in this request, so nothing was filmed."); issue.close(); return
    t0 = time.time()
    issue.say("Reading the dream and writing the shots…")
    dream_json = os.path.join(HERE, "dreams", f"{rid}.json")
    w = subprocess.run([PY, os.path.join(HERE, "write_shots.py"), "--id", rid, "--text", text, "--me", me,
                        "--max-shots", str(shots)], capture_output=True, text=True)
    sys.stderr.write(w.stderr)
    plan = json.loads(w.stdout)
    pub = os.path.join(ROOT, "renders", rid)
    if plan.get("abort"):
        os.makedirs(pub, exist_ok=True)
        json.dump({"id": rid, "abort": True, "message": plan.get("message")}, open(f"{pub}/shots.json", "w"), indent=1)
        update_index(rid, {"state": "words", "message": plan.get("message"), "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        issue.say(plan.get("message") or "This dream stays in your journal as words.")
        if a.push:
            push(rid, f"Night Reels: {rid} kept as words")
        issue.close(); return
    os.makedirs(os.path.dirname(dream_json), exist_ok=True)
    json.dump(plan, open(dream_json, "w"), indent=1)
    n_pics = sum(len(s["keys"]) for s in plan["shots"])
    shot_list = "\n".join(f"{i + 1}. {s['words']}" for i, s in enumerate(plan["shots"]))
    issue.say(f"**{plan['title']}**: {len(plan['shots'])} shots, {n_pics} pictures. About {round(n_pics * 8)} minutes to go.\n\n{shot_list}")
    p = subprocess.Popen([PY, os.path.join(HERE, "make_film.py"), dream_json, "--publish", pub, "--steps", a.steps,
                          "--size", a.size], stdout=subprocess.PIPE, text=True)
    last = 0
    for line in p.stdout:
        sys.stdout.write(line)
        m = re.match(r"PROGRESS pictures (\d+)/(\d+)", line)
        if m:
            k, n = int(m.group(1)), int(m.group(2))
            per = (time.time() - t0) / max(k, 1)
            if time.time() - last > 60 or k == n:
                issue.say(f"**{plan['title']}**: picture {k} of {n} done. About {max(1, round((n - k) * per / 60) + 2)} minutes to go.\n\n{shot_list}")
                last = time.time()
        elif line.startswith("shot 1:"):
            issue.say(f"**{plan['title']}**: all pictures done, putting the film together…")
    if p.wait() != 0:
        update_index(rid, {"state": "failed", "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        issue.say("Something went wrong while making the film. Open the run log from the Actions tab for details.")
        if a.push:
            push(rid, f"Night Reels: {rid} failed")
        sys.exit(1)
    update_index(rid, {"state": "ready", "title": plan["title"], "shots": len(plan["shots"]), "writer": plan.get("writer"),
                       "minutes": round((time.time() - t0) / 60), "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    ok = push(rid, f"Night Reels film: {plan['title']} ({rid})") if a.push else True
    issue.say(f"**{plan['title']}** is ready" + (" and will appear in the app in a minute or two." if ok else ", but saving it to the repo failed.")
              + f" Made in {round((time.time() - t0) / 60)} minutes.")
    issue.close()


if __name__ == "__main__":
    main()
