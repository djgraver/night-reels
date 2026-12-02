"""Night Reels v10 film maker: a dream description in, a video out, with free tools only.

  1. Shots     film/dreams/<id>.json: one shot per moment of the dream, each with 1-2 key pictures written out in
               full (who, what they look like, where, what is happening), the same cast description in every shot.
  2. Pictures  Z-Image-Turbo (Apache-2.0 open model, Docker's official model registry) run on this computer's CPU
               with stable-diffusion.cpp. Nothing paid, nothing leaves the machine.
  3. Motion    MiDaS depth for each picture, then a 2.5D camera move (push, pull or pan with parallax); shots with
               two pictures dissolve from one to the other (a friend turning into a fish, a beach becoming a city).
               -> literal.mp4: the dream as described, no dream effects.
  4. Dream     the v4 dream filter (render/dreamrender/stylize.py: depth fog, pale or dark by mood, warp, bloom,
               grain, vignette) and a low frame rate, with fog dissolves between shots. -> dream.mp4

Run:  python film/make_film.py film/dreams/long_dream.json [--only-keys] [--steps 6] [--size 640x352]
Needs: models/ with z-image-turbo-Q4_K_M.gguf, vae.safetensors, Qwen3-4B-Q8_0.gguf, midas_small.onnx and an sd-cli
build (see film/README.md). Pictures are cached, so re-running only renders what is missing.
"""
from __future__ import annotations
import argparse, json, math, os, subprocess, sys, time
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "render"))
from dreamrender.stylize import stylize, look_from_spec  # noqa: E402

MODELS = os.environ.get("NR_MODELS", "/home/user/models")
SD_CLI = os.environ.get("NR_SD_CLI", "/home/user/build/stable_diffusion_cpp_python-0.4.7/vendor/stable-diffusion.cpp/build/bin/sd-cli")
FPS = 24

MOOD_LOOK = {   # clarity (1 = crystal clear) and fog tone (0 pale .. 0.5 scene colour .. 1 black smoke)
    "calm": (0.62, 0.35), "joy": (0.66, 0.3), "awe": (0.55, 0.4), "uncanny": (0.45, 0.55), "fear": (0.38, 0.85),
}


def prompt_of(dream, text):
    out = text
    for k, v in dream["cast"].items():
        out = out.replace("{" + k + "}", v)
    return out[0].upper() + out[1:] + " " + dream.get("style", "")


def render_key(prompt, path, seed, w, h, steps, log):
    if os.path.exists(path):
        return
    cmd = [SD_CLI, "--diffusion-model", f"{MODELS}/z-image-turbo-Q4_K_M.gguf", "--vae", f"{MODELS}/vae.safetensors",
           "--llm", f"{MODELS}/Qwen3-4B-Q8_0.gguf", "-p", prompt, "--cfg-scale", "1.0", "--steps", str(steps),
           "-W", str(w), "-H", str(h), "-s", str(seed), "-t", str(os.cpu_count() or 4), "--diffusion-fa", "-o", path]
    t0 = time.time()
    with open(log, "a") as lf:
        lf.write("\n# " + prompt + "\n"); lf.flush()
        subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, check=True)
    print(f"  picture {os.path.basename(path)} in {time.time() - t0:.0f} s", flush=True)


class Depth:
    def __init__(self, path):
        import onnxruntime as ort
        self.s = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        self.inp = self.s.get_inputs()[0].name

    def __call__(self, rgb):  # rgb float 0..1 -> inverse depth 0 (far) .. 1 (near)
        x = cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_AREA)
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        y = self.s.run(None, {self.inp: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0]
        y = cv2.resize(y, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_CUBIC)
        lo, hi = np.percentile(y, 2), np.percentile(y, 98)
        return np.clip((y - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)


def camera(img, near, u, move, seed):
    """2.5D camera: near things move more than far things. u 0..1 through the shot."""
    h, w = img.shape[:2]
    e = 0.5 - 0.5 * math.cos(math.pi * u)            # ease in/out
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w / 2, h / 2
    par = 0.35 + 0.65 * cv2.GaussianBlur(near, (0, 0), 3)
    if move == "push":
        z = 1.0 + 0.13 * e * par
        sx, sy = cx + (xx - cx) / z, cy + (yy - cy) / z
    elif move == "pull":
        z = 1.13 - 0.13 * e * par
        sx, sy = cx + (xx - cx) / np.maximum(z, 1.0), cy + (yy - cy) / np.maximum(z, 1.0)
    else:                                             # pan, drifting sideways (direction from the seed)
        d = 1 if seed % 2 else -1
        z = 1.08
        sx = cx + (xx - cx) / z + d * (e - 0.5) * 0.07 * w * par
        sy = cy + (yy - cy) / z
    return cv2.remap(img, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def censor(img):
    """The comic censor bar from the content rules: a tilted black CENSORED bar across the middle of the frame."""
    h, w = img.shape[:2]
    out = (np.clip(img, 0, 1) * 255).astype(np.uint8).copy()
    bar = np.array([[-0.22, -0.075], [0.22, -0.075], [0.22, 0.075], [-0.22, 0.075]]) * [w, h]
    a = math.radians(-4); rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    pts = (bar @ rot.T + [w / 2, h * 0.52]).astype(np.int32)
    cv2.fillPoly(out, [pts], (0, 0, 0))
    txt, fs = "C E N S O R E D", h / 420
    (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_DUPLEX, fs, 2)
    cv2.putText(out, txt, (int(w / 2 - tw / 2), int(h * 0.52 + th / 2)), cv2.FONT_HERSHEY_DUPLEX, fs, (255, 255, 255), 2, cv2.LINE_AA)
    return out.astype(np.float32) / 255


def writer(path, w, h, fps=FPS):
    return subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                             "-movflags", "+faststart", path], stdin=subprocess.PIPE)


def put(p, img):
    p.stdin.write((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dream"); ap.add_argument("--only-keys", action="store_true")
    ap.add_argument("--steps", type=int, default=6); ap.add_argument("--size", default="640x352")
    ap.add_argument("--out", default=os.path.join(HERE, "out")); ap.add_argument("--shots", default="")
    ap.add_argument("--publish", default="", help="folder to copy the finished film into, e.g. renders/<id>")
    a = ap.parse_args()
    dream = json.load(open(a.dream))
    W, H = map(int, a.size.split("x"))
    out = os.path.join(a.out, dream["id"]); os.makedirs(out, exist_ok=True)
    pick = [int(x) for x in a.shots.split(",") if x != ""] or range(len(dream["shots"]))
    base_seed = sum(map(ord, dream["id"])) * 7

    # 2. pictures
    total = sum(len(dream["shots"][i]["keys"]) for i in pick); done = 0
    for i in pick:
        for j, key in enumerate(dream["shots"][i]["keys"]):
            render_key(prompt_of(dream, key), f"{out}/s{i:02d}_k{j}.png", base_seed + i, W, H, a.steps, f"{out}/sd.log")
            done += 1
            print(f"PROGRESS pictures {done}/{total}", flush=True)
    if a.only_keys:
        return

    # 3. motion (literal film) and 4. dream film, written together
    depth = Depth(f"{MODELS}/midas_small.onnx")
    lit, drm = writer(f"{out}/literal.mp4", W, H), writer(f"{out}/dream.mp4", W, H)
    held = None
    for n, i in enumerate(pick):
        sh = dream["shots"][i]
        keys = [cv2.cvtColor(cv2.imread(f"{out}/s{i:02d}_k{j}.png"), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
                for j in range(len(sh["keys"]))]
        nears = [depth(k) for k in keys]
        secs = 4.0 + 1.5 * (len(keys) - 1)
        N = int(secs * FPS)
        clarity, tone = MOOD_LOOK.get(sh.get("mood", "uncanny"), MOOD_LOOK["uncanny"])
        look = look_from_spec({"clarity": clarity, "fog_tone": tone, "mood": sh.get("mood", "eerie")})
        hold = max(2, round(FPS / look["fps"]))      # dream film: new picture every `hold` frames (low frame rate)
        print(f"shot {i + 1}: {sh['words']}  ({len(keys)} picture(s), {secs:.1f} s, fog {look['fog']:.2f})", flush=True)
        for f in range(N):
            u = f / (N - 1)
            if len(keys) == 1:
                fr = camera(keys[0], nears[0], u, sh.get("move", "push"), base_seed + i); nr = nears[0]
            else:                                    # dissolve between the pictures in the middle of the shot
                seg = min(len(keys) - 2, int(u * (len(keys) - 1)))
                v = u * (len(keys) - 1) - seg
                mix = float(np.clip((v - 0.3) / 0.4, 0, 1)); mix = mix * mix * (3 - 2 * mix)
                a_ = camera(keys[seg], nears[seg], u, sh.get("move", "push"), base_seed + i)
                b_ = camera(keys[seg + 1], nears[seg + 1], u, sh.get("move", "push"), base_seed + i)
                fr = a_ * (1 - mix) + b_ * mix; nr = nears[seg] * (1 - mix) + nears[seg + 1] * mix
            if sh.get("bar"):
                fr = censor(fr)
            put(lit, fr)
            if f % hold == 0 or held is None:
                dm = 1.2 + 38.0 * (1 - nr) ** 2          # inverse depth -> metres for the fog
                edge = min(f / (0.5 * FPS), (N - 1 - f) / (0.5 * FPS), 1.0)
                held = stylize(fr, dm.astype(np.float32), look, t=(n * 10 + f / FPS), seed=base_seed + i,
                               frame_index=f, fade=0.55 * (1 - edge))
                if sh.get("bar"):
                    held = censor(held)
            if n == 0 and f == N // 2:
                cv2.imwrite(f"{out}/poster.jpg", cv2.cvtColor((np.clip(held, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 85])
            put(drm, held)
    for p in (lit, drm):
        p.stdin.close(); p.wait()
    print("wrote", f"{out}/literal.mp4", f"{out}/dream.mp4")
    if a.publish:
        import shutil
        os.makedirs(a.publish, exist_ok=True)
        for f in ("dream.mp4", "literal.mp4", "poster.jpg"):
            shutil.copy(f"{out}/{f}", f"{a.publish}/{f}")
        keep = {k: dream[k] for k in ("id", "title", "shots", "writer", "rating") if k in dream}
        json.dump(keep, open(f"{a.publish}/shots.json", "w"), indent=1)
        print("published to", a.publish)


if __name__ == "__main__":
    main()
