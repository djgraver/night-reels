"""Stage 2 of 3: make the literal render obtuse, abstract and weird, without losing what the dreamer described.

Two layers, both driven by one dial, `weird` (0..1):

  scene layer (before rendering, on the stage 1 scene graph)    image layer (after rendering, on frames + depth)
    giant       one ordinary thing is far too big                  bend      far geometry shears sideways, as if the room bends
    multiply    one thing repeats into the distance                melt      the background sags and drips along depth edges
    float       things hover and turn slowly                       mirror    one side of the world is folded into the other
    residue     something from the previous shot is still here     smear     the periphery smears through time (slit scan)
    off_colour  one thing is the wrong colour                      breathe   the background slowly swells and shrinks
    tilt        the horizon slowly leans                           double    the subject is seen twice, slightly apart
    stretch     the space stretches as you look (dolly zoom)       flatten   the periphery flattens into painted patches

What the dream is about stays legible: every image op is masked by the stage 1 entity boxes (the primary thing,
people and animals), and scene ops never touch children (PG) or change what a person is doing.

Defaults come from the dream's own words: "weird", "strange", "didn't make sense", nightmares push it up;
"like real life", "normal", "crystal clear", lucid dreams pull it down. The app's `look.weird` overrides.
Stage 3 (stylize.py + animate.py: fog, low frame rate, echo, memory colour) runs on this stage's frames.
"""
from __future__ import annotations
import copy, glob, json, math, os, random, re, shutil
import numpy as np
import cv2

SCENE_OPS = ("giant", "multiply", "float", "residue", "off_colour", "tilt", "stretch")
IMAGE_OPS = ("bend", "melt", "mirror", "smear", "breathe", "double", "flatten", "shards")
UP = ["weird", "strange", "bizarre", "surreal", "didn't make sense", "made no sense", "nonsense", "impossible", "crazy",
      "trippy", "random", "kept changing", "turned into", "morphed", "somehow", "for some reason", "nightmare", "melting"]
DOWN = ["like real life", "real life", "normal", "realistic", "crystal clear", "lucid", "exactly like", "ordinary", "just like"]
MOOD_OPS = {   # which image ops suit which mood, first is most likely
    "scary": ["melt", "bend", "double", "shards", "smear"], "eerie": ["bend", "mirror", "shards", "double", "breathe"],
    "calm": ["breathe", "mirror", "flatten", "smear"], "joyful": ["breathe", "flatten", "mirror", "shards"],
}


def weirdness_from(text: str, mood: str = "eerie", clarity: float = 0.35) -> tuple[float, list]:
    t = text.lower()
    ev = []
    w = 0.45
    for c in UP:
        if c in t:
            w += 0.12; ev.append("+" + c)
    for c in DOWN:
        if c in t:
            w -= 0.15; ev.append("-" + c)
    w += {"scary": 0.1, "eerie": 0.05, "calm": -0.05, "joyful": 0.0}.get(mood, 0)
    w -= max(0.0, clarity - 0.6) * 0.5
    return float(np.clip(w, 0.05, 0.95)), ev


# ------------------------------------------------------------------ scene layer
def plan_scene(shots: list, weird: float, mood: str = "eerie", seed: int = 0) -> tuple[list, list]:
    """Returns (new shots, applied ops). Shots are literal.py dicts; nothing is removed, only made strange."""
    rng = random.Random(seed * 31 + 7)
    out, applied = [], []
    n_ops = int(round(weird * 3.2))
    for si, shot in enumerate(shots):
        sh = copy.deepcopy(shot)
        ents = sh["entities"]
        has_minor = any(e.get("minor") for e in ents)
        ride = sh.get("dreamer", {}).get("vehicle")
        # the dreamer's own vehicle carries the camera, so making it strange hides the whole scene
        props = [e for e in ents if e["kind"] == "prop" and e["id"] != ride
                 and e["what"] not in ("hands", "teeth", "water", "stars", "earth", "sun")]
        cands = []
        if props and not any(e.get("scale", 1) >= 2 for e in props):
            cands.append("giant")
        if props:
            cands += ["multiply", "float", "off_colour"]
        if si > 0:
            cands.append("residue")
        cands.append("tilt")
        if not any(ev["kind"] == "stretch" for ev in sh["events"]) and sh["indoor"]:
            cands.append("stretch")
        rng.shuffle(cands)
        for op in cands[:n_ops]:
            note = _apply_scene_op(op, sh, props, shots, si, rng, has_minor)
            if note:
                applied.append(dict(shot=si, layer="scene", op=op, note=note))
        out.append(sh)
    return out, applied


def _apply_scene_op(op, sh, props, shots, si, rng, has_minor):
    if op == "giant" and props:
        e = rng.choice([p for p in props if not p.get("primary")] or props)
        e["scale"] = round(e.get("scale", 1) * rng.uniform(2.2, 3.2), 2)
        return f"{e['said']}: far too big"
    if op == "multiply" and props:
        e = rng.choice(props)
        if e["what"] in ("table", "bed", "sofa", "piano", "car", "boat", "door", "clock", "lamp", "chair", "tree", "cake", "plate", "cup", "book"):
            e["count"] = max(e.get("count", 1), rng.randint(5, 9))
            e.setdefault("state", [])
            return f"{e['said']}: more of them than there should be"
        return None
    if op == "float" and props:
        picks = rng.sample(props, min(len(props), rng.randint(1, 2)))
        for e in picks:
            if "floating" not in e.setdefault("state", []) and e["what"] not in ("car", "bus", "boat", "plane", "train", "pyramid", "house_ext"):
                e["state"].append("floating")
        return "some things hover a little off the ground"
    if op == "off_colour" and props:
        e = rng.choice(props)
        if e.get("colour"):
            return None            # the dreamer named its colour; keep it
        e["colour"] = rng.choice(["teal", "violet", "pink", "orange", "green"])
        return f"{e['said']}: an odd {e['colour']}"
    if op == "residue" and si > 0:
        prev = [e for e in shots[si - 1]["entities"] if e["kind"] in ("prop", "animal") and not e.get("minor")
                and e["what"] not in ("hands", "teeth", "water", "stars", "earth", "sun", "moon", "pyramid", "plane", "train")]
        if not prev:
            return None
        e = copy.deepcopy(rng.choice(prev))
        e.update(id=f"res{si}_{e['id']}", primary=False, on=None, relation="far", count=1)
        e.setdefault("state", []).append("floating") if rng.random() < 0.5 else None
        sh["entities"].append(e)
        return f"{e['said']}: still here from the last scene"
    if op == "tilt":
        sh.setdefault("camera", {})["tilt"] = rng.choice((-1, 1)) * rng.uniform(4, 9)
        return "the horizon slowly leans"
    if op == "stretch":
        sh["events"].append(dict(kind="stretch", said="(dream logic)", args=["room", "longer"], target="place"))
        return "the room stretches away as you look"
    return None


# ------------------------------------------------------------------ image layer
def plan_image(weird: float, mood: str = "eerie", seed: int = 0) -> list:
    rng = random.Random(seed * 17 + 3)
    n = 0 if weird < 0.1 else int(round(weird * 3.0 + 0.5))
    if n == 0:
        return []
    order = MOOD_OPS.get(mood, MOOD_OPS["eerie"]) + [o for o in IMAGE_OPS if o not in MOOD_OPS.get(mood, [])]
    picks = []
    for o in order:
        if len(picks) >= n:
            break
        if rng.random() < 0.75 or len(order) - order.index(o) <= n - len(picks):
            picks.append(o)
    return [dict(op=o, strength=round(float(np.clip(weird * rng.uniform(0.8, 1.2), 0.1, 1.0)), 3), seed=rng.randint(0, 9999)) for o in picks]


def protect_mask(h, w, boxes: dict, entities: dict, focus=None) -> np.ndarray:
    """1 where the literal content must stay legible: the primary thing, people and animals (soft ellipses)."""
    m = np.zeros((h, w), np.float32)
    for eid, b in (boxes or {}).items():
        info = entities.get(eid, {})
        if not (info.get("primary") or info.get("kind") in ("person", "animal")):
            continue
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2 * w, (y0 + y1) / 2 * h
        ax, ay = max(8, (x1 - x0) * w * 0.65), max(8, (y1 - y0) * h * 0.62)
        if ax * ay > 0.5 * w * h:
            continue           # something that fills the frame can't be protected without disabling stage 2
        cv2.ellipse(m, (int(cx), int(cy)), (int(ax), int(ay)), 0, 0, 360, 1.0 if info.get("primary") else 0.55, -1)
    if focus and m.max() == 0:
        cv2.ellipse(m, (int(focus[0] * w), int(focus[1] * h)), (int(w * 0.12), int(h * 0.2)), 0, 0, 360, 0.7, -1)
    return cv2.GaussianBlur(m, (0, 0), max(4, w / 60))


def _remap(img, dep, mx, my):
    out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    d = cv2.remap(dep, mx, my, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT)
    return out, d


def _grid(h, w):
    return np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))


def _blend_geo(img, dep, mx, my, keep):
    """Geometric op, then put the protected region back so the subject keeps its true shape."""
    o, d = _remap(img, dep, mx, my)
    k = keep[..., None]
    return o * (1 - k) + img * k, np.where(keep > 0.5, dep, d)


def _far(dep):
    """0 near .. 1 far, relative to this frame (so rooms and landscapes both use the whole range)."""
    ld = np.log1p(np.minimum(dep, 2000))
    lo, hi = np.percentile(ld, 5), np.percentile(ld, 97)
    return np.clip((ld - lo) / max(hi - lo, 1e-3), 0, 1).astype(np.float32)


def op_bend(img, dep, u, st, keep, rng):
    h, w = dep.shape
    X, Y = _grid(h, w)
    far = _far(dep)
    ph = rng.uniform(0, 6)
    shear = st * w * 0.16 * (0.6 + 0.4 * math.sin(u * 2.2 + ph)) * far ** 1.3
    bow = st * h * 0.14 * np.sin(X / w * math.pi + ph) * far * (0.6 + 0.4 * math.cos(u * 1.7))
    return _blend_geo(img, dep, (X + shear * (Y / h - 0.5) * 2).astype(np.float32), (Y + bow).astype(np.float32), keep)


def op_melt(img, dep, u, st, keep, rng):
    h, w = dep.shape
    X, Y = _grid(h, w)
    cols = cv2.GaussianBlur(np.random.default_rng(rng.randint(0, 9999)).random((1, w)).astype(np.float32), (0, 0), w / 90)
    cols = (cols - cols.min()) / (np.ptp(cols) + 1e-6)
    edges = cv2.GaussianBlur(np.abs(cv2.Sobel(np.log1p(np.minimum(dep, 300)).astype(np.float32), cv2.CV_32F, 0, 1)), (0, 0), 3)
    edges = np.clip(edges / (edges.max() + 1e-6) * 4, 0, 1)
    sag = st * h * 0.26 * (0.35 + 0.65 * u) * cols * (Y / h) ** 1.1 * (0.4 + 0.6 * edges)
    return _blend_geo(img, dep, X, (Y - sag).astype(np.float32), keep)


def op_mirror(img, dep, u, st, keep, rng):
    h, w = dep.shape
    side = rng.choice((0, 1))
    seam = int(w * (0.3 + 0.06 * math.sin(u * 1.3)))
    o, d = img.copy(), dep.copy()
    a = np.linspace(0, 1, seam, dtype=np.float32)[None, :, None] ** 0.8
    if side == 0:
        src = img[:, seam:2 * seam][:, ::-1]; sd = dep[:, seam:2 * seam][:, ::-1]
        mix = st * (1 - a)
        o[:, :seam] = img[:, :seam] * (1 - mix) + src * mix
        d[:, :seam] = np.where(mix[..., 0] > 0.5, sd, dep[:, :seam])
    else:
        src = img[:, w - 2 * seam:w - seam][:, ::-1]; sd = dep[:, w - 2 * seam:w - seam][:, ::-1]
        mix = st * a
        o[:, w - seam:] = img[:, w - seam:] * (1 - mix) + src * mix
        d[:, w - seam:] = np.where(mix[..., 0] > 0.5, sd, dep[:, w - seam:])
    k = keep[..., None]
    return o * (1 - k) + img * k, np.where(keep > 0.5, dep, d)


def op_breathe(img, dep, u, st, keep, rng):
    h, w = dep.shape
    X, Y = _grid(h, w)
    sc = 1 + st * 0.16 * math.sin(u * 6.28 * 0.9 + 0.8)
    far = _far(dep)
    cx, cy = w / 2, h * 0.45
    k = 1 + (sc - 1) * far
    return _blend_geo(img, dep, ((X - cx) / k + cx).astype(np.float32), ((Y - cy) / k + cy).astype(np.float32), keep)


def op_double(img, dep, u, st, keep, rng):
    """The subject seen twice: a faint copy of the protected region, offset sideways."""
    h, w = dep.shape
    if keep.max() < 0.2:
        return img, dep
    dx = int(w * 0.13 * st * (1 if rng.random() < 0.5 else -1) * (0.6 + 0.4 * math.sin(u * 3)))
    M = np.float32([[1, 0, dx], [0, 1, 0]])
    ghost = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)
    gk = cv2.warpAffine(keep, M, (w, h))
    a = (0.55 * st * gk * (1 - keep * 0.7))[..., None]
    return img * (1 - a) + ghost * a, dep


def op_flatten(img, dep, u, st, keep, rng):
    """Periphery flattens into soft painted patches (edge-preserving smoothing + gentle posterise)."""
    src = (np.clip(img, 0, 1) * 255).astype(np.uint8)
    p = cv2.pyrMeanShiftFiltering(cv2.resize(src, None, fx=0.5, fy=0.5), 9, 22)
    p = cv2.resize(p, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
    p = np.round(p * 10) / 10 * 0.5 + p * 0.5
    h, w = dep.shape
    yy, xx = np.mgrid[0:h, 0:w]
    edge = np.clip(np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) - 0.25, 0, 1)
    a = (st * np.clip(edge * 2.2 + 0.25, 0, 1) * (1 - keep))[..., None]
    return img * (1 - a) + p * a, dep


def op_shards(img, dep, u, st, keep, rng):
    """The world breaks into a few large panes, each slightly out of register, drifting over the shot."""
    h, w = dep.shape
    k = rng.randint(5, 9)
    pts = np.array([[rng.uniform(0, w), rng.uniform(0, h)] for _ in range(k)], np.float32)
    gx, gy = _grid(h, w)
    lab = np.argmin((gx[..., None] - pts[:, 0]) ** 2 + (gy[..., None] - pts[:, 1]) ** 2, -1).astype(np.uint8)
    offs = np.array([[rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.85, 1.15)] for _ in range(k)], np.float32)
    drift = 0.5 + 0.5 * math.sin(u * 3.1 + rng.uniform(0, 6))
    X, Y = _grid(h, w)
    mx = X + offs[lab, 0] * w * 0.05 * st * (0.5 + drift)
    my = Y + offs[lab, 1] * h * 0.05 * st * (0.5 + drift)
    o, d = _remap(img, dep, mx.astype(np.float32), my.astype(np.float32))
    o = o * (1 + (offs[lab, 2] - 1) * st)[..., None]
    edge = cv2.morphologyEx(lab, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    o[edge] = o[edge] * 0.8 + 0.12
    kk = keep[..., None]
    return np.clip(o, 0, 1) * (1 - kk) + img * kk, np.where(keep > 0.5, dep, d)


IMAGE_FN = {"shards": op_shards, "bend": op_bend, "melt": op_melt, "mirror": op_mirror, "breathe": op_breathe, "double": op_double, "flatten": op_flatten}


def apply_image_ops(frames_dir: str, out_dir: str, ops: list, seed: int = 0) -> dict:
    """Read stage 1 frames (f###.png + f###_depth.exr + render_meta.json), write stage 2 frames in the same layout."""
    from .stylize import load_beauty, load_depth
    os.makedirs(out_dir, exist_ok=True)
    pngs = sorted(glob.glob(os.path.join(frames_dir, "f*.png")))
    try:
        meta = json.load(open(os.path.join(frames_dir, "render_meta.json")))
    except Exception:
        meta = dict(frames=[{}] * len(pngs), entities={})
    n = len(pngs)
    imgs = [load_beauty(p) for p in pngs]
    deps = [load_depth(p[:-4] + "_depth.exr") for p in pngs]
    for i in range(n):
        u = i / max(n - 1, 1)
        img, dep = imgs[i].copy(), deps[i].copy()
        fm = meta["frames"][i] if i < len(meta.get("frames", [])) else {}
        keep = protect_mask(*dep.shape, fm.get("boxes"), meta.get("entities", {}), fm.get("focus"))
        for o in ops:
            rng = random.Random(o["seed"])
            if o["op"] == "smear":
                img = _smear(imgs, i, img, o["strength"], keep, rng)
                continue
            img, dep = IMAGE_FN[o["op"]](img, dep, u, o["strength"], keep, rng)
        _save_like_beauty(os.path.join(out_dir, os.path.basename(pngs[i])), img)
        _save_depth(os.path.join(out_dir, os.path.basename(pngs[i])[:-4] + "_depth.exr"), dep, pngs[i][:-4] + "_depth.exr")
    meta["stage2"] = ops
    json.dump(meta, open(os.path.join(out_dir, "render_meta.json"), "w"), indent=1)
    return meta


def _smear(imgs, i, img, st, keep, rng):
    """Slit-scan: columns away from the subject show earlier moments, so the edges of the world lag behind."""
    h, w = img.shape[:2]
    n = len(imgs)
    lag = int(round(st * 3))
    if lag == 0 or n < 2:
        return img
    xs = np.abs(np.linspace(-1, 1, w, dtype=np.float32))
    out = img.copy()
    for k in range(1, lag + 1):
        j = max(0, i - k)
        band = np.clip((xs - (1 - k / (lag + 1))) * 4, 0, 1)[None, :, None]
        out = out * (1 - band * 0.7) + imgs[j] * band * 0.7
    kk = keep[..., None]
    return out * (1 - kk) + img * kk


def _save_like_beauty(path, img):
    """Same encoding as the stage 1 beauty PNG (16-bit display-referred), so stylize.load_beauty reads it unchanged."""
    a = (np.clip(img, 0, 1) * 65535).astype(np.uint16)
    cv2.imwrite(path, cv2.cvtColor(a, cv2.COLOR_RGB2BGR))


def _save_depth(path, dep, src_path=None):
    """Depth in the stage 1 layout: RGBA, RGB = camera distance, alpha 0 where only sky is visible."""
    import OpenEXR
    sky = dep >= 1e8
    z = np.where(sky, 0, dep).astype(np.float32)
    rgba = np.dstack([z, z, z, (~sky).astype(np.float32)])
    OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}, {"RGBA": rgba}).write(path)


def run(literal_shots: list, text: str, mood: str = "eerie", clarity: float = 0.35, weird: float | None = None, seed: int = 0):
    """Scene layer for all shots + the image plan. -> (shots for compose, image ops, report)"""
    w, ev = (weird, ["app override"]) if weird is not None else weirdness_from(text, mood, clarity)
    shots, applied = plan_scene(literal_shots, w, mood, seed)
    img_ops = plan_image(w, mood, seed)
    report = dict(weird=round(w, 3), because=ev, scene_ops=applied, image_ops=[o["op"] for o in img_ops])
    return shots, img_ops, report
