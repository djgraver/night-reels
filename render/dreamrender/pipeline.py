"""End to end: dream text (or app spec) -> spec.json, raw + dream stills, fog dial, mp4 clip.

    python3 -m dreamrender.pipeline --text "I was in a hazy forest..." --out out/forest
    python3 -m dreamrender.pipeline --app-spec dream.json --out out/d_123
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time
from dataclasses import asdict
import numpy as np
import cv2
from .parse import parse
from .stylize import look_from_spec, stylize, load_beauty, load_depth, save
from .animate import make_clip

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def render_frames(spec_dict, outdir, frames, res, samples):
    os.makedirs(outdir, exist_ok=True)
    sp = os.path.join(outdir, "spec.json")
    json.dump(spec_dict, open(sp, "w"), indent=2)
    env = {**os.environ, "PYTHONPATH": HERE}
    cmd = [sys.executable, "-m", "dreamrender.scenes", sp, os.path.join(outdir, "frames"),
           "--frames", str(frames), "--res", f"{res[0]}x{res[1]}", "--samples", str(samples)]
    subprocess.run(cmd, env=env, check=True, stdout=subprocess.DEVNULL if not os.environ.get("DREAM_VERBOSE") else None)


def run(spec, look, outdir, frames=24, res=(960, 540), samples=48, duration=6.0, skip_render=False, frames_dir=None):
    t0 = time.time()
    sd = asdict(spec) if not isinstance(spec, dict) else spec
    if not skip_render:
        render_frames(sd, outdir, frames, res, samples)
    fdir = frames_dir or os.path.join(outdir, "frames")   # frames_dir: re-style another dream's renders
    hero = len([f for f in os.listdir(fdir) if f.endswith(".png")]) // 2
    img = load_beauty(os.path.join(fdir, f"f{hero:03d}.png"))
    dep = load_depth(os.path.join(fdir, f"f{hero:03d}_depth.exr"))
    seed = int(sd.get("seed", 0))
    try:
        fc = json.load(open(os.path.join(fdir, "render_meta.json")))["frames"][hero].get("focus")
    except Exception:
        fc = None
    save(os.path.join(outdir, "raw.jpg"), img)
    save(os.path.join(outdir, "dream.jpg"), stylize(img, dep, look, t=3.0, seed=seed, frame_index=hero, focus=fc))
    # fog dial: the same memory at four levels of clarity
    dial = []
    for f in (0.1, 0.35, 0.6, 0.85):
        l2 = {**look, "fog": f}
        dial.append(cv2.resize(stylize(img, dep, l2, t=3.0, seed=seed, frame_index=hero, focus=fc), (img.shape[1] // 2, img.shape[0] // 2)))
    save(os.path.join(outdir, "fog_dial.jpg"), np.concatenate(dial, 1))
    # depth preview
    d = np.log1p(np.minimum(dep, 1e4)); d = 1 - (d - d.min()) / (np.ptp(d) + 1e-6)
    cv2.imwrite(os.path.join(outdir, "depth.jpg"), (d * 255).astype(np.uint8))
    info = make_clip(fdir, look, os.path.join(outdir, "clip.mp4"), seed=seed, duration=duration,
                     poster=os.path.join(outdir, "poster.jpg"))
    manifest = dict(spec=sd, look=look, prompt=spec.prompt() if hasattr(spec, "prompt") else None,
                    clip=info, seconds=round(time.time() - t0, 1),
                    files=["raw.jpg", "dream.jpg", "fog_dial.jpg", "depth.jpg", "clip.mp4", "poster.jpg"])
    json.dump(manifest, open(os.path.join(outdir, "manifest.json"), "w"), indent=2, default=str)
    return manifest


class ContentDeclined(Exception):
    """The content rating stage aborted this dream (see rating.py / CONTENT_POLICY.md). .rating has the details."""
    def __init__(self, rating):
        super().__init__(rating.get("dreamer_message") or "declined")
        self.rating = rating


def post_scene(sdir, mits, look, seed=0):
    """Censor bars / reaction cuts on a rendered scene folder (clip + stills)."""
    from .mitigate import apply_to_clip, apply_to_still
    if not any(m["kind"] in ("censor_bar", "reaction_cut", "fade_to_fog", "dark_fog") for m in mits):
        return []
    clip, tmp = os.path.join(sdir, "clip.mp4"), os.path.join(sdir, "clip.mitigated.mp4")
    done = apply_to_clip(clip, tmp, mits, look, frames_dir=os.path.join(sdir, "frames"), seed=seed)
    os.replace(tmp, clip)
    try:
        fm = json.load(open(os.path.join(sdir, "frames", "render_meta.json")))["frames"]
        fc = fm[len(fm) // 2].get("focus")
    except Exception:
        fc = None
    for f in ("poster.jpg", "dream.jpg", "fog_dial.jpg", "raw.jpg"):
        apply_to_still(os.path.join(sdir, f), mits, look, focus=fc if f != "fog_dial.jpg" else None, seed=seed)
    return done


def run_multi(parts, outdir, frames=16, res=(960, 540), samples=32, skip_render=False, content=None):
    """Render each scene, then join the clips: every scene surfaces from fog and sinks back, like a dream cut.
    content: a content_rating (rating.py); its censor bars / reaction cuts are applied to each scene clip."""
    from .rating import scene_mitigations
    os.makedirs(outdir, exist_ok=True)
    manifests = []
    for i, (spec, look, dur) in enumerate(parts):
        sdir = os.path.join(outdir, f"s{i}")
        manifests.append(run(spec, look, sdir, frames, res, samples, dur, skip_render))
        if content:
            manifests[-1]["mitigations_applied"] = post_scene(sdir, scene_mitigations(content, i), look,
                                                              seed=int(getattr(spec, "seed", 0) or 0))
    lst = os.path.join(outdir, "concat.txt")
    with open(lst, "w") as f:
        for i in range(len(parts)):
            f.write(f"file '{os.path.abspath(os.path.join(outdir, f's{i}', 'clip.mp4'))}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    "-movflags", "+faststart", os.path.join(outdir, "clip.mp4")], check=True)
    import shutil
    for f in ("poster.jpg", "dream.jpg", "raw.jpg", "fog_dial.jpg"):
        shutil.copy(os.path.join(outdir, "s0", f), os.path.join(outdir, f))
    m = dict(scenes=manifests, files=["clip.mp4", "poster.jpg", "dream.jpg"])
    if content:
        m["content_rating"] = {k: v for k, v in content.items() if k != "findings"}
    json.dump(m, open(os.path.join(outdir, "manifest.json"), "w"), indent=2, default=str)
    return m


# =========================================================================== v4: three explicit stages
#   1 literal   literal.py reads people, place, things and actions -> compose.py builds and renders them in Blender
#   2 weird     weird.py: dream logic in the scene (giant, repeated, floating, leftover things, leaning horizon,
#               stretching rooms) and in the image (bend, melt, mirror, smear, breathe, double, flatten),
#               masked so the described content stays readable
#   3 dreamlike stylize.py + animate.py: depth fog (pale to black, shifting with mood), soft focus, memory colour,
#               low frame rate with held frames and echo. Content mitigations (mitigate.py) go on last.

def render_shot(shot, outdir, frames, res, samples, seed=0, still=False):
    os.makedirs(outdir, exist_ok=True)
    sp = os.path.join(outdir, "shot.json")
    json.dump(shot, open(sp, "w"), indent=1)
    env = {**os.environ, "PYTHONPATH": HERE}
    cmd = [sys.executable, "-m", "dreamrender.compose", sp, outdir, "--frames", str(frames),
           "--res", f"{res[0]}x{res[1]}", "--samples", str(samples), "--seed", str(seed)] + (["--still"] if still else [])
    subprocess.run(cmd, env=env, check=True, stdout=subprocess.DEVNULL if not os.environ.get("DREAM_VERBOSE") else None,
                   stderr=subprocess.DEVNULL if not os.environ.get("DREAM_VERBOSE") else None)


def _app_from_text(text):
    return {"input": {"transcript": text}, "look": {}, "scenes": []}


def run_stages(app: dict, outdir: str, frames=12, res=(960, 540), samples=32, use_llm=None, skip_render=False,
               content=None, weird=None):
    """Dream spec (or {"input": {"transcript": text}}) -> three stages per shot -> one clip. Rating gate is the caller's."""
    from .literal import read_dream
    from .weird import run as weird_plan, apply_image_ops
    from .app_spec import from_app_spec_multi
    from .rating import scene_mitigations
    from .mitigate import veil_look
    text = (app.get("input") or {}).get("transcript") or app.get("summary") or ""
    seed = int(app.get("seed", 0) or 0) % 10_000
    os.makedirs(outdir, exist_ok=True)
    lit = read_dream(text, app if app.get("scenes") else None, use_llm=use_llm, seed=seed)
    json.dump(lit.to_dict(), open(os.path.join(outdir, "literal.json"), "w"), indent=1)
    # stage 3's look per shot comes from the same place it always has: the dreamer's own clarity / style / tone words
    look_app = dict(app, scenes=[{"text": sh["text"], "duration_s": sh.get("duration_s", 6)} for sh in lit.shots])
    looks = [(lk, d) for (_, lk, d) in from_app_spec_multi(look_app)]
    base = parse(text)
    w_in = weird if weird is not None else ({**(app.get("look") or {}), **(app.get("overrides") or {})}).get("weird")
    shots2, img_ops, wreport = weird_plan(lit.shots, text, base.mood, base.clarity, w_in, seed)
    json.dump(dict(shots=shots2, image_ops=img_ops, report=wreport), open(os.path.join(outdir, "weird.json"), "w"), indent=1)
    manifests = []
    for i, (shot, shot2) in enumerate(zip(lit.shots, shots2)):
        sdir = os.path.join(outdir, f"s{i}")
        look, dur = looks[min(i, len(looks) - 1)]
        # mitigations were decided per app scene; a shot inherits its source scene's (text-only: whole-dream ones)
        src = shot.get("src_scene")
        mits = scene_mitigations(content, src if src is not None else -1) if content else []
        look = veil_look(look, mits)
        s1 = os.path.join(sdir, "stage1_literal")          # the hero frame of the pure literal shot
        s1w = os.path.join(sdir, "stage1_frames")          # all frames, with stage 2's scene layer built in
        s2 = os.path.join(sdir, "frames")                  # stage 2 image layer on top (what stage 3 styles)
        if not skip_render:
            render_shot(shot, s1, frames, res, samples, seed + i, still=True)
            render_shot(shot2, s1w, frames, res, samples, seed + i)
        apply_image_ops(s1w, s2, img_ops, seed + i)
        m = run(dict(shot2, seed=seed + i), look, sdir, frames, res, samples, dur, skip_render=True, frames_dir=s2)
        save(os.path.join(sdir, "literal.jpg"), load_beauty(os.path.join(s1, "f000.png")))
        hero = len([f for f in os.listdir(s2) if f.endswith(".png")]) // 2
        save(os.path.join(sdir, "weird.jpg"), load_beauty(os.path.join(s2, f"f{hero:03d}.png")))
        _triptych(sdir)
        m["stages"] = dict(literal="literal.jpg", weird="weird.jpg", dream="dream.jpg", strip="stages.jpg")
        if content:
            m["mitigations_applied"] = post_scene(sdir, mits, look, seed=seed + i)
            from .mitigate import apply_to_still
            for f in ("literal.jpg", "weird.jpg", "stages.jpg"):
                apply_to_still(os.path.join(sdir, f), mits, look, seed=seed + i)
        manifests.append(m)
    lst = os.path.join(outdir, "concat.txt")
    with open(lst, "w") as f:
        for i in range(len(lit.shots)):
            f.write(f"file '{os.path.abspath(os.path.join(outdir, f's{i}', 'clip.mp4'))}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    "-movflags", "+faststart", os.path.join(outdir, "clip.mp4")], check=True)
    import shutil
    for f in ("poster.jpg", "dream.jpg", "raw.jpg", "fog_dial.jpg", "literal.jpg", "weird.jpg", "stages.jpg"):
        shutil.copy(os.path.join(outdir, "s0", f), os.path.join(outdir, f))
    _stack([os.path.join(outdir, f"s{i}", "stages.jpg") for i in range(len(lit.shots))], os.path.join(outdir, "stages_all.jpg"))
    m = dict(version=4, scenes=manifests, literal=dict(source=lit.source, coverage=lit.coverage), weird=wreport,
             files=["clip.mp4", "poster.jpg", "dream.jpg", "literal.jpg", "weird.jpg", "stages.jpg", "stages_all.jpg", "literal.json", "weird.json"])
    if content:
        m["content_rating"] = {k: v for k, v in content.items() if k != "findings"}
    json.dump(m, open(os.path.join(outdir, "manifest.json"), "w"), indent=2, default=str)
    return m


def _triptych(sdir):
    ims = [cv2.imread(os.path.join(sdir, f)) for f in ("literal.jpg", "weird.jpg", "dream.jpg")]
    h = 300
    ims = [cv2.resize(im, (int(im.shape[1] * h / im.shape[0]), h)) for im in ims]
    for im, lab in zip(ims, ("1 literal", "2 weird", "3 dream")):
        cv2.putText(im, lab, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(im, lab, (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (240, 240, 240), 1, cv2.LINE_AA)
    cv2.imwrite(os.path.join(sdir, "stages.jpg"), np.concatenate(ims, 1), [cv2.IMWRITE_JPEG_QUALITY, 90])


def _stack(paths, out):
    ims = [cv2.imread(p) for p in paths if os.path.exists(p)]
    if ims:
        cv2.imwrite(out, np.concatenate(ims, 0), [cv2.IMWRITE_JPEG_QUALITY, 88])


def run_app_spec(app, outdir, frames=12, res=(960, 540), samples=32, skip_render=False, use_llm=None, legacy=False, weird=None):
    """The gated entry point: rate -> abort, or veil + render + censor/cut. Raises ContentDeclined on abort."""
    from .rating import rate, apply_to_spec, scene_mitigations
    from .mitigate import veil_look
    from .app_spec import from_app_spec_multi
    os.makedirs(outdir, exist_ok=True)
    cr = rate(app, use_llm=use_llm)
    json.dump(cr, open(os.path.join(outdir, "content_rating.json"), "w"), indent=2)
    if cr["outcome"] == "abort":
        json.dump(dict(declined=True, content_rating={k: v for k, v in cr.items() if k != "findings"}),
                  open(os.path.join(outdir, "manifest.json"), "w"), indent=2)
        raise ContentDeclined(cr)
    safe = apply_to_spec(app, cr)
    json.dump(safe, open(os.path.join(outdir, "rated_spec.json"), "w"), indent=2)
    if not legacy:
        return run_stages(safe, outdir, frames, res, samples, use_llm=use_llm, skip_render=skip_render, content=cr, weird=weird)
    parts = [(sp, veil_look(lk, scene_mitigations(cr, i)), d) for i, (sp, lk, d) in enumerate(from_app_spec_multi(safe))]
    return run_multi(parts, outdir, frames, res, samples, skip_render, content=cr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--app-spec"); ap.add_argument("--out", required=True)
    ap.add_argument("--frames", type=int, default=12); ap.add_argument("--res", default="960x540")
    ap.add_argument("--samples", type=int, default=48); ap.add_argument("--duration", type=float, default=6.0)
    ap.add_argument("--seed", type=int); ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--rules-only", action="store_true", help="content rating without the Claude rater")
    ap.add_argument("--legacy", action="store_true", help="v3 path: one template scene per dream, no stages 1-2")
    ap.add_argument("--weird", type=float, help="stage 2 dial 0..1 (default: from the dream's words)")
    a = ap.parse_args()
    if a.app_spec:
        try:
            m = run_app_spec(json.load(open(a.app_spec)), a.out, a.frames, tuple(int(v) for v in a.res.split("x")),
                             a.samples, a.skip_render, use_llm=False if a.rules_only else None, legacy=a.legacy, weird=a.weird)
        except ContentDeclined as e:
            print(json.dumps({"declined": True, "message": str(e), "reasons": e.rating["abort_reasons"]}))
            sys.exit(3)
        print(json.dumps({"scenes": len(m["scenes"]), "content": m.get("content_rating", {}).get("outcome")}))
        return
    if not a.legacy:
        try:
            m = run_app_spec({"input": {"transcript": a.text}, "scenes": [], "seed": a.seed or 0}, a.out, a.frames,
                             tuple(int(v) for v in a.res.split("x")), a.samples, a.skip_render,
                             use_llm=False if a.rules_only else None, weird=a.weird)
        except ContentDeclined as e:
            print(json.dumps({"declined": True, "message": str(e), "reasons": e.rating["abort_reasons"]}))
            sys.exit(3)
        print(json.dumps({"shots": len(m["scenes"]), "weird": m["weird"]["weird"], "content": m.get("content_rating", {}).get("outcome")}))
        return
    from .rating import rate, scene_mitigations
    from .mitigate import veil_look
    cr = rate({"input": {"transcript": a.text}, "scenes": [{"text": a.text}]}, use_llm=False if a.rules_only else None)
    os.makedirs(a.out, exist_ok=True)
    json.dump(cr, open(os.path.join(a.out, "content_rating.json"), "w"), indent=2)
    if cr["outcome"] == "abort":
        print(json.dumps({"declined": True, "message": cr["dreamer_message"], "reasons": cr["abort_reasons"]}))
        sys.exit(3)
    spec = parse(a.text, seed=a.seed)
    look = veil_look(look_from_spec(asdict(spec)), scene_mitigations(cr, 0))
    m = run(spec, look, a.out, a.frames, tuple(int(v) for v in a.res.split("x")), a.samples, a.duration, a.skip_render)
    post_scene(a.out, scene_mitigations(cr, 0), look, seed=int(spec.seed or 0))
    print(json.dumps({k: m[k] for k in ("clip", "seconds")} | {"content": cr["outcome"]}))


if __name__ == "__main__":
    main()
