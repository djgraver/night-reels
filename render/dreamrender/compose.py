"""Stage 1 renderer: build the literal scene graph (literal.py) in Blender and render it.

    python3 -m dreamrender.compose shot.json outdir --frames 12 --res 960x540 --samples 32

Places come from two sources:
  * the nine hand-built templates in scenes.py (hallway, beach, mountain, station, flooded city, forest, clouds,
    street, field), used as backdrops when the dream names one of them;
  * a kit for everything else: rooms (kitchen, classroom, supermarket aisle, wedding hall, plane cabin, lift...)
    and open land (desert, space, river, bridge, park, snow, rooftop, sky over a town, underwater).
On top go the dream's people (posable figures with clothes, hair and an optional animal head; faces stay vague,
as they are in most dreams), animals and props at real scale, placed by a small layout solver that knows "on",
"in my hands", "far away", "following me" and "around the table". The camera follows the dreamer's action.

Per frame it writes the beauty PNG, the depth EXR (as scenes.py does) and, in render_meta.json, each entity's
screen box, so stage 2 can keep what the dreamer described recognisable and mitigate.py can put a censor bar on
the right thing.
"""
from __future__ import annotations
import json, math, os, random, sys, time
import bpy
from mathutils import Vector, Euler
from . import scenes as S
from .scenes import mat, emissive, box, cyl, sphere, plane, grid, displace, point_light, area_light, sun_light, \
    world_sky, world_flat, sky_for_time, camera, look_at

R = random.Random(0)
COLOURS = {
    "red": (0.75, 0.06, 0.05), "crimson": (0.55, 0.02, 0.05), "orange": (0.9, 0.35, 0.06), "yellow": (0.9, 0.75, 0.1),
    "gold": (0.85, 0.6, 0.15), "golden": (0.85, 0.6, 0.15), "green": (0.08, 0.45, 0.12), "blue": (0.05, 0.15, 0.7),
    "teal": (0.04, 0.4, 0.4), "purple": (0.3, 0.08, 0.55), "violet": (0.4, 0.12, 0.65), "pink": (0.9, 0.35, 0.5),
    "white": (0.85, 0.85, 0.82), "black": (0.02, 0.02, 0.02), "grey": (0.3, 0.3, 0.3), "gray": (0.3, 0.3, 0.3),
    "silver": (0.6, 0.6, 0.62), "brown": (0.25, 0.12, 0.05),
}
GROUND = set()          # names of objects people and props may stand on
ANIMATORS = []          # callables f(t, i) run before each frame
CELESTIAL = {"moon", "sun", "earth", "stars"}


def col(name, default):
    return COLOURS.get(name, default) if name else default


def _ground(o):
    GROUND.add(o.name)
    return o


def empty(name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    e = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(e)
    e.parent = parent; e.location = loc; e.rotation_euler = rot
    e.empty_display_size = 0.1
    return e


def child(obj, parent, loc=(0, 0, 0), rot=None):
    """Re-home a primitive (created at the origin) under a joint empty, in the joint's frame."""
    obj.parent = parent
    obj.location = loc
    if rot is not None:
        obj.rotation_euler = rot
    return obj


def p_cyl(parent, r, h, m, loc=(0, 0, 0), r2=None, rot=None, verts=16):
    return child(cyl((0, 0, 0), r, h, m, verts=verts, r2=r2), parent, loc, rot)


def p_sphere(parent, r, m, loc=(0, 0, 0), scale=(1, 1, 1), seg=20):
    return child(sphere((0, 0, 0), r, m, scale=scale, seg=seg), parent, loc)


def p_box(parent, size, m, loc=(0, 0, 0), rot=None, bevel=0.0):
    return child(box((0, 0, 0), size, m, bevel=bevel), parent, loc, rot)


def objects_under(root):
    out = [root]
    for c in root.children_recursive:
        out.append(c)
    return [o for o in out if o.type == "MESH"]


# ------------------------------------------------------------------ people
SKIN = [(0.62, 0.42, 0.32), (0.45, 0.3, 0.2), (0.75, 0.55, 0.43), (0.3, 0.19, 0.12), (0.68, 0.5, 0.38)]
HAIR = [(0.05, 0.03, 0.02), (0.2, 0.11, 0.05), (0.45, 0.3, 0.12), (0.02, 0.02, 0.02), (0.35, 0.18, 0.08)]
GARMENT_COL = {"suit": (0.04, 0.045, 0.06), "uniform": (0.05, 0.07, 0.16), "scrubs": (0.2, 0.45, 0.5), "coat": (0.09, 0.08, 0.07),
               "formal": (0.85, 0.84, 0.8), "dress": (0.35, 0.1, 0.12), "shirt": (0.4, 0.45, 0.55)}

# joint angles in degrees: shoulder (x fwd-/back+, y out), elbow x, hip x, knee x, spine x
POSES = {
    "stand": dict(shL=(0, 8), shR=(0, -8), elL=-8, elR=-8, hipL=0, hipR=0, knL=0, knR=0, spine=0),
    "walk":  dict(shL=(20, 6), shR=(-20, -6), elL=-15, elR=-15, hipL=-22, hipR=20, knL=10, knR=25, spine=-3),
    "run":   dict(shL=(50, 10), shR=(-55, -10), elL=-85, elR=-85, hipL=-50, hipR=30, knL=40, knR=95, spine=-14),
    "wave":  dict(shL=(0, 8), shR=(0, -150), elL=-8, elR=-35, hipL=0, hipR=0, knL=0, knR=0, spine=0),
    "sit":   dict(shL=(-20, 6), shR=(-20, -6), elL=-50, elR=-50, hipL=-88, hipR=-88, knL=88, knR=88, spine=3),
    "dance": dict(shL=(-40, 70), shR=(30, -120), elL=-60, elR=-40, hipL=-15, hipR=10, knL=25, knR=10, spine=-4),
    "reach": dict(shL=(-85, 8), shR=(-90, -8), elL=-5, elR=-5, hipL=-12, hipR=8, knL=8, knR=12, spine=-10),
    "fall":  dict(shL=(-30, 120), shR=(-30, -120), elL=-30, elR=-30, hipL=-40, hipR=-10, knL=60, knR=30, spine=10),
    "cook":  dict(shL=(-40, 10), shR=(-45, -10), elL=-70, elR=-75, hipL=0, hipR=0, knL=0, knR=0, spine=-8),
    "drive": dict(shL=(-55, 12), shR=(-55, -12), elL=-35, elR=-35, hipL=-85, hipR=-85, knL=75, knR=75, spine=5),
    "point": dict(shL=(0, 8), shR=(-90, -10), elL=-8, elR=0, hipL=0, hipR=0, knL=0, knR=0, spine=0),
    "talk":  dict(shL=(-25, 12), shR=(-35, -12), elL=-60, elR=-70, hipL=0, hipR=0, knL=0, knR=0, spine=0),
    "hug":   dict(shL=(-70, 30), shR=(-70, -30), elL=-70, elR=-70, hipL=0, hipR=0, knL=0, knR=0, spine=-6),
    "cry":   dict(shL=(-60, 20), shR=(-60, -20), elL=-130, elR=-130, hipL=0, hipR=0, knL=0, knR=0, spine=-18),
    "laugh": dict(shL=(-10, 15), shR=(-10, -15), elL=-30, elR=-30, hipL=0, hipR=0, knL=0, knR=0, spine=8),
    "fight": dict(shL=(-70, 20), shR=(-30, -20), elL=-110, elR=-120, hipL=-15, hipR=15, knL=20, knR=15, spine=-10),
    "watch": dict(shL=(0, 6), shR=(0, -6), elL=-5, elR=-5, hipL=0, hipR=0, knL=0, knR=0, spine=2),
    "climb": dict(shL=(-150, 10), shR=(-120, -10), elL=-20, elR=-40, hipL=-60, hipR=-10, knL=80, knR=20, spine=-5),
    "hide":  dict(shL=(-50, 15), shR=(-50, -15), elL=-100, elR=-100, hipL=-100, hipR=-100, knL=130, knR=130, spine=-30),
    "swim":  dict(shL=(-160, 20), shR=(-20, -20), elL=-10, elR=-10, hipL=10, hipR=-10, knL=10, knR=20, spine=0),
}
POSE_ALIAS = {"chase": "run", "lie": "stand", "fly": "fall", "kiss": "hug", "rise": "stand"}
CYCLIC = {"walk": 1.0, "run": 1.8, "wave": 2.0, "dance": 1.4, "swim": 1.0, "chase": 1.8, "cook": 0.8, "talk": 0.9, "fight": 1.5, "laugh": 1.0}


def person(loc, facing=0.0, height=1.75, body="any", age="adult", garment=None, colour=None, action="stand", head=None,
           minor=False, name="person", seed=0):
    """A posable, clothed figure. Front is local -Y. Faces are left vague on purpose."""
    rr = random.Random(seed)
    if minor or age == "child":
        height = min(height, 1.25)
    s = height / 1.75
    if body == "any":
        body = rr.choice(["man", "woman"])
    skin = mat(f"{name}_skin", rr.choice(SKIN), 0.55, subsurface=0.05)
    hair_c = (0.55, 0.55, 0.53) if age == "old" else rr.choice(HAIR)
    hair = mat(f"{name}_hair", hair_c, 0.7)
    g = garment or ("dress" if body == "woman" and rr.random() < 0.45 else "shirt")
    top_c = col(colour, GARMENT_COL.get(g, (0.3, 0.3, 0.35)) if garment else tuple(rr.uniform(0.08, 0.5) for _ in range(3)))
    top = mat(f"{name}_top", top_c, 0.75, noise_var=0.2, noise_scale=30)
    legs_c = top_c if g in ("suit", "uniform", "scrubs") else (0.06, 0.07, 0.1) if rr.random() < 0.6 else (0.25, 0.2, 0.15)
    legsm = mat(f"{name}_legs", legs_c, 0.8)
    shoe = mat(f"{name}_shoe", (0.02, 0.02, 0.02), 0.4)
    root = empty(name, loc=loc, rot=(0, 0, facing))
    hips = empty(f"{name}_hips", root, (0, 0, 0.95 * s))
    spine = empty(f"{name}_spine", hips, (0, 0, 0))
    torso_r = 0.17 * s if body == "man" else 0.15 * s
    p_cyl(spine, torso_r * 0.95, 0.56 * s, top, loc=(0, 0, 0.28 * s), r2=torso_r * 1.18)
    p_sphere(hips, torso_r * 1.05, legsm if g not in ("dress", "coat") else top, loc=(0, 0, 0.02 * s), scale=(1.1, 0.8, 0.6))
    if g == "dress":
        p_cyl(hips, 0.3 * s, 0.62 * s, top, loc=(0, 0, -0.3 * s), r2=0.16 * s)
    elif g == "coat":
        p_cyl(hips, 0.24 * s, 0.5 * s, top, loc=(0, 0, -0.18 * s), r2=0.19 * s)
    if g in ("suit", "uniform"):
        p_box(spine, (0.06 * s, 0.02 * s, 0.3 * s), mat(f"{name}_shirtfront", (0.85, 0.85, 0.85), 0.6), loc=(0, -torso_r * 1.05, 0.38 * s))
    neck = empty(f"{name}_neck", spine, (0, 0, 0.56 * s))
    p_cyl(neck, 0.05 * s, 0.1 * s, skin, loc=(0, 0, 0.04 * s))
    headj = empty(f"{name}_head", neck, (0, 0, 0.1 * s))
    if head:
        animal_head(headj, head, s, name)
    else:
        p_sphere(headj, 0.11 * s, skin, loc=(0, 0, 0.11 * s), scale=(0.88, 0.95, 1.1))
        long_hair = body == "woman" and age != "old" or rr.random() < 0.1
        p_sphere(headj, 0.118 * s, hair, loc=(0, 0.018 * s, 0.135 * s), scale=(0.92, 0.95, 0.85 if not long_hair else 1.0))
        if long_hair:
            p_cyl(headj, 0.1 * s, 0.24 * s, hair, loc=(0, 0.06 * s, 0.02 * s), r2=0.085 * s)
        p_sphere(headj, 0.018 * s, skin, loc=(0, -0.1 * s, 0.1 * s))           # a nose, so we know which way they face
    joints = dict(root=root, hips=hips, spine=spine)
    for side, sx in (("L", -1), ("R", 1)):
        sh = empty(f"{name}_sh{side}", spine, (sx * (torso_r + 0.05 * s), 0, 0.5 * s))
        p_sphere(sh, 0.06 * s, top, scale=(1, 1, 0.9))
        p_cyl(sh, 0.048 * s, 0.3 * s, top, loc=(0, 0, -0.15 * s), r2=0.042 * s)
        el = empty(f"{name}_el{side}", sh, (0, 0, -0.3 * s))
        p_sphere(el, 0.042 * s, top)
        p_cyl(el, 0.04 * s, 0.27 * s, top if g in ("suit", "coat", "uniform") else skin, loc=(0, 0, -0.135 * s), r2=0.034 * s)
        p_sphere(el, 0.045 * s, skin, loc=(0, 0, -0.3 * s), scale=(0.7, 1, 1.2))
        hp = empty(f"{name}_hip{side}", hips, (sx * 0.09 * s, 0, 0))
        p_sphere(hp, 0.08 * s, legsm if g != "dress" else top)
        p_cyl(hp, 0.075 * s, 0.45 * s, legsm if g != "dress" else skin, loc=(0, 0, -0.225 * s), r2=0.06 * s)
        kn = empty(f"{name}_kn{side}", hp, (0, 0, -0.45 * s))
        p_sphere(kn, 0.06 * s, legsm if g != "dress" else skin)
        p_cyl(kn, 0.058 * s, 0.45 * s, legsm if g != "dress" else skin, loc=(0, 0, -0.225 * s), r2=0.045 * s)
        p_box(kn, (0.09 * s, 0.24 * s, 0.07 * s), shoe, loc=(0, -0.06 * s, -0.47 * s), bevel=0.02)
        joints.update({f"sh{side}": sh, f"el{side}": el, f"hip{side}": hp, f"kn{side}": kn})
    pose_name = POSE_ALIAS.get(action, action) if action else "stand"
    if pose_name not in POSES:
        pose_name = "stand"
    apply_pose(joints, pose_name, 0.0, s)
    if action == "lie":
        root.rotation_euler = (math.radians(-90), 0, facing); root.location.z += 0.25
    if action in CYCLIC or pose_name in CYCLIC:
        speed = CYCLIC.get(action, CYCLIC.get(pose_name, 1.0))
        ph = rr.uniform(0, 6.28)
        ANIMATORS.append(lambda t, i, j=joints, p=pose_name, sp=speed, ph=ph, sc=s: apply_pose(j, p, (i * 0.55 * sp) + ph, sc))
    return root, joints


def apply_pose(j, pose, phase, s):
    P = POSES[pose]
    sw = math.sin(phase)
    cyc = pose in ("walk", "run")
    def r(v):
        return math.radians(v)
    for side, sgn in (("L", 1), ("R", -1)):
        shx, shy = P[f"sh{side}"]
        hip, kn, el = P[f"hip{side}"], P[f"kn{side}"], P[f"el{side}"]
        if cyc:     # legs and arms swing in opposition
            amp = 1.0
            shx = shx * sw * sgn; hip = hip * (sw * sgn if side == "L" else -sw * sgn)
            hip = (P["hipL"] if side == "L" else P["hipR"]) * (sw if side == "L" else -sw)
            kn = abs(kn) * (0.5 + 0.5 * math.sin(phase + (0 if side == "L" else math.pi)))
        elif pose == "wave" and side == "R":
            el = el + 25 * sw
        elif pose == "dance":
            shy = shy + 20 * sw * sgn; shx = shx + 15 * math.cos(phase)
        elif pose == "swim":
            shx = shx + 80 * math.sin(phase + (0 if side == "L" else math.pi))
        elif pose in ("cook", "talk", "fight", "laugh"):
            el = el + 12 * math.sin(phase * 1.3 + (0 if side == "L" else 1.0))
        j[f"sh{side}"].rotation_euler = (r(shx), r(shy), 0)
        j[f"el{side}"].rotation_euler = (r(el), 0, 0)
        j[f"hip{side}"].rotation_euler = (r(hip), 0, 0)
        j[f"kn{side}"].rotation_euler = (r(kn), 0, 0)
    j["spine"].rotation_euler = (r(P["spine"] + (3 * sw if pose == "dance" else 0)), 0, r(4 * sw) if pose == "dance" else 0)
    if pose in ("sit", "drive"):
        j["hips"].location.z = 0.5 * s
    elif pose == "hide":
        j["hips"].location.z = 0.45 * s
    elif cyc:
        j["hips"].location.z = 0.95 * s + 0.02 * s * abs(sw)


ANIMAL_DIMS = {  # body length, shoulder height, body radius, head radius, snout, colour
    "dog": (0.75, 0.55, 0.15, 0.1, 0.11, (0.35, 0.22, 0.1)), "cat": (0.45, 0.27, 0.08, 0.07, 0.03, (0.4, 0.35, 0.3)),
    "horse": (1.9, 1.55, 0.33, 0.14, 0.32, (0.3, 0.17, 0.08)), "bear": (1.7, 1.05, 0.45, 0.2, 0.1, (0.15, 0.09, 0.05)),
    "wolf": (1.1, 0.8, 0.2, 0.12, 0.14, (0.35, 0.35, 0.33)), "lion": (1.8, 1.0, 0.3, 0.18, 0.1, (0.65, 0.45, 0.2)),
    "deer": (1.4, 1.2, 0.24, 0.1, 0.16, (0.45, 0.28, 0.14)), "cow": (2.1, 1.35, 0.42, 0.16, 0.18, (0.85, 0.83, 0.8)),
}


def animal_head(parent, kind, s, name):
    L, H, br, hr, sn, c = ANIMAL_DIMS.get(kind, ANIMAL_DIMS["cat"])
    fur = mat(f"{name}_ahead", c, 0.85, noise_var=0.3, noise_scale=40, bump=0.05, bump_scale=300)
    r = 0.13 * s
    p_sphere(parent, r, fur, loc=(0, 0, 0.12 * s), scale=(1, 0.95, 0.95))
    p_sphere(parent, r * 0.45, fur, loc=(0, -r * 0.9, 0.09 * s), scale=(1, max(0.6, sn / 0.06), 0.8))
    p_sphere(parent, r * 0.12, mat(f"{name}_nose", (0.03, 0.02, 0.02), 0.3), loc=(0, -r * (1.3 if sn < 0.06 else 1.8), 0.1 * s))
    for sx in (-1, 1):
        p_cyl(parent, r * 0.35, r * 0.6, fur, loc=(sx * r * 0.55, 0, 0.12 * s + r * 0.95), r2=0.0, verts=8)
        p_sphere(parent, r * 0.14, emissive(f"{name}_eye", (0.7, 0.6, 0.1), 0.6), loc=(sx * r * 0.38, -r * 0.82, 0.16 * s))


def animal(loc, kind, facing=0.0, scale=1.0, colour=None, action=None, name="animal", seed=0):
    rr = random.Random(seed)
    root = empty(name, loc=loc, rot=(0, 0, facing))
    if kind == "fish":
        m = mat(f"{name}_m", col(colour, (0.75, 0.45, 0.15)), 0.3, metal=0.3, noise_var=0.3)
        sz = 0.35 * scale
        child(sphere((0, 0, 0), sz, m, scale=(0.35, 1, 0.55)), root)
        child(cyl((0, 0, 0), sz * 0.45, sz * 0.5, m, rot=(math.pi / 2, 0, 0), r2=0, verts=4), root, (0, sz * 1.1, 0), (-math.pi / 2, 0, 0))
        p_sphere(root, sz * 0.08, mat(f"{name}_eye", (0.01, 0.01, 0.01), 0.1), loc=(sz * 0.17, -sz * 0.7, sz * 0.12))
        ph = rr.uniform(0, 6)
        ANIMATORS.append(lambda t, i, o=root, ph=ph, z=loc[2]: (setattr(o.rotation_euler, "z", facing + 0.25 * math.sin(i * 0.4 + ph)),
                                                                setattr(o.location, "z", z + 0.05 * math.sin(i * 0.3 + ph))))
        return root
    if kind == "bird":
        m = mat(f"{name}_m", col(colour, (0.04, 0.04, 0.045)), 0.7)
        sz = 0.25 * scale
        child(sphere((0, 0, 0), sz * 0.4, m, scale=(0.6, 1.3, 0.6)), root)
        wings = []
        for sx in (-1, 1):
            w = empty(f"{name}_w{sx}", root, (sx * sz * 0.15, 0, 0))
            child(box((0, 0, 0), (sz * 1.6, sz * 0.5, sz * 0.03), m), w, (sx * sz * 0.8, 0, 0))
            wings.append((w, sx))
        ph = rr.uniform(0, 6)
        ANIMATORS.append(lambda t, i, ws=wings, ph=ph: [setattr(w.rotation_euler, "y", sx * 0.6 * math.sin(i * 1.7 + ph)) for w, sx in ws])
        return root
    if kind == "snake":
        m = mat(f"{name}_m", col(colour, (0.2, 0.3, 0.08)), 0.4, noise_var=0.5, noise_scale=60)
        for k in range(14):
            child(sphere((0, 0, 0), 0.05 * scale, m), root, (0.18 * scale * math.sin(k * 0.7), k * 0.08 * scale, 0.05 * scale))
        return root
    if kind == "spider":
        m = mat(f"{name}_m", col(colour, (0.03, 0.03, 0.03)), 0.5)
        sz = 0.12 * scale
        child(sphere((0, 0, 0), sz, m, scale=(1, 1.2, 0.7)), root, (0, sz * 0.8, sz))
        child(sphere((0, 0, 0), sz * 0.6, m), root, (0, -sz * 0.4, sz))
        for k in range(4):
            for sx in (-1, 1):
                child(cyl((0, 0, 0), sz * 0.07, sz * 2.2, m), root, (sx * sz * 1.1, -sz * 0.3 + k * sz * 0.3, sz * 0.6), (0, sx * 1.1, 0.3 * (k - 1.5)))
        return root
    L, H, br, hr, sn, c = ANIMAL_DIMS.get(kind, ANIMAL_DIMS["dog"])
    L, H, br, hr, sn = L * scale, H * scale, br * scale, hr * scale, sn * scale
    fur = mat(f"{name}_fur", col(colour, c), 0.85, noise_var=0.35, noise_scale=25, bump=0.08, bump_scale=200)
    leg_h = H - br
    child(sphere((0, 0, 0), 1, fur, scale=(br, L * 0.5, br * 1.05)), root, (0, 0, leg_h + br * 0.6))
    nk = empty(f"{name}_neck", root, (0, -L * 0.45, leg_h + br * 1.1))
    child(sphere((0, 0, 0), hr, fur, scale=(1, 1.1, 1)), nk, (0, -hr * 0.6, hr * 0.8 + (0.25 * H if kind in ("horse", "deer") else 0)))
    child(sphere((0, 0, 0), max(hr * 0.5, sn * 0.5), fur, scale=(0.8, 1.6 if sn > 0.05 * scale else 0.8, 0.7)),
          nk, (0, -hr * 1.4 - sn * 0.4, hr * 0.6 + (0.25 * H if kind in ("horse", "deer") else 0)))
    child(sphere((0, 0, 0), hr * 0.16, mat(f"{name}_nose", (0.02, 0.02, 0.02), 0.3)), nk,
          (0, -hr * 1.5 - sn * 1.2, hr * 0.7 + (0.25 * H if kind in ("horse", "deer") else 0)))
    if kind in ("cat", "wolf", "dog", "lion", "deer", "horse", "cow"):
        for sx in (-1, 1):
            child(cyl((0, 0, 0), hr * 0.3, hr * (0.8 if kind in ("cat", "wolf") else 0.5), fur, r2=0.0, verts=8),
                  nk, (sx * hr * 0.55, -hr * 0.4, hr * 1.6 + (0.25 * H if kind in ("horse", "deer") else 0)))
    if kind == "lion":
        child(sphere((0, 0, 0), hr * 1.6, mat(f"{name}_mane", (0.35, 0.18, 0.05), 0.95, bump=0.3, bump_scale=80)), nk, (0, -hr * 0.2, hr * 0.8))
    if kind == "deer":
        for sx in (-1, 1):
            child(cyl((0, 0, 0), 0.02 * scale, 0.5 * scale, mat(f"{name}_ant", (0.4, 0.33, 0.25), 0.7)), nk,
                  (sx * hr * 0.6, -hr * 0.5, hr * 2.2 + 0.25 * H), (0, sx * 0.5, 0))
    legs = []
    for (lx, ly) in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        lg = empty(f"{name}_leg", root, (lx * br * 0.55, ly * L * 0.34, leg_h))
        child(cyl((0, 0, 0), br * 0.22, leg_h, fur, r2=br * 0.15), lg, (0, 0, -leg_h / 2))
        legs.append((lg, lx * ly))
    tail = cyl((0, 0, 0), br * 0.12, L * (0.5 if kind in ("cat", "lion", "wolf", "dog", "horse") else 0.15), fur, r2=br * 0.04)
    child(tail, root, (0, L * 0.6, leg_h + br * 0.9), (math.radians(-55 if kind == "cat" else 60), 0, 0))
    if action in ("walk", "run", "chase"):
        sp = 1.8 if action in ("run", "chase") else 1.0
        ph = rr.uniform(0, 6)
        ANIMATORS.append(lambda t, i, ls=legs, sp=sp, ph=ph: [setattr(l.rotation_euler, "x", 0.45 * sgn * math.sin(i * 0.9 * sp + ph)) for l, sgn in ls])
    return root


# ------------------------------------------------------------------ props
def _fire(loc, size, name):
    flame = emissive(f"{name}_flame", (1.0, 0.45, 0.08), 22)
    core = emissive(f"{name}_core", (1.0, 0.8, 0.35), 40)
    objs = []
    for k in range(7):
        a = k / 7 * 6.28
        r = size * 0.25
        o = cyl((loc[0] + r * math.cos(a), loc[1] + r * math.sin(a), loc[2] + size * 0.35), size * 0.18, size * R.uniform(0.6, 1.0), flame, r2=0.0, verts=10)
        displace(o, size * 0.05, 0.2)
        objs.append(o)
    objs.append(cyl((loc[0], loc[1], loc[2] + size * 0.3), size * 0.14, size * 0.55, core, r2=0.0, verts=10))
    point_light((loc[0], loc[1], loc[2] + size * 0.8), 300 * size, (1, 0.5, 0.15), size * 0.3)
    base = [(o, o.scale.copy()) for o in objs]
    ANIMATORS.append(lambda t, i, b=base: [setattr(o, "scale", (sc[0], sc[1], sc[2] * (0.8 + 0.35 * abs(math.sin(i * 1.9 + k))))) for k, (o, sc) in enumerate(b)])
    return objs


def prop(pid, loc, facing=0.0, scale=1.0, colour=None, name="prop", count=1, support=None):
    """Build one prop on the floor at loc. Returns (root empty, top height above loc)."""
    x, y, z = loc
    root = empty(name, loc=loc, rot=(0, 0, facing))
    s = scale
    wood = mat(f"{name}_wood", col(colour, (0.3, 0.17, 0.08)), 0.5, noise_var=0.4, noise_scale=6)
    metal = mat(f"{name}_metal", col(colour, (0.6, 0.6, 0.62)), 0.3, metal=1)
    paint = mat(f"{name}_paint", col(colour, (0.55, 0.55, 0.52)), 0.5)
    top = 0.0

    def B(size, m, l=(0, 0, 0), rot=None, bevel=0.0):
        return p_box(root, tuple(v * s for v in size), m, tuple(v * s for v in l), rot, bevel * s)

    def C(r, h, m, l=(0, 0, 0), r2=None, rot=None, verts=16):
        return p_cyl(root, r * s, h * s, m, tuple(v * s for v in l), None if r2 is None else r2 * s, rot, verts)

    def Sp(r, m, l=(0, 0, 0), sc=(1, 1, 1)):
        return p_sphere(root, r * s, m, tuple(v * s for v in l), sc)

    if pid == "table":
        B((1.6, 0.9, 0.05), wood, (0, 0, 0.74), bevel=0.01)
        for lx in (-0.72, 0.72):
            for ly in (-0.38, 0.38):
                B((0.06, 0.06, 0.72), wood, (lx, ly, 0.36))
        top = 0.765
    elif pid == "chair":
        B((0.45, 0.45, 0.04), wood, (0, 0, 0.45)); B((0.45, 0.04, 0.5), wood, (0, 0.21, 0.72))
        for lx in (-0.2, 0.2):
            for ly in (-0.2, 0.2):
                B((0.04, 0.04, 0.45), wood, (lx, ly, 0.225))
        top = 0.47
    elif pid == "desk":
        B((1.1, 0.6, 0.04), wood, (0, 0, 0.72)); B((1.1, 0.02, 0.35), wood, (0, 0.29, 0.53))
        for lx in (-0.52, 0.52):
            B((0.04, 0.58, 0.72), metal, (lx, 0, 0.36))
        top = 0.74
    elif pid == "bed":
        B((1.5, 2.0, 0.3), wood, (0, 0, 0.2)); B((1.45, 1.95, 0.2), mat(f"{name}_sheet", col(colour, (0.8, 0.78, 0.72)), 0.9, noise_var=0.2), (0, 0, 0.45))
        B((1.5, 0.08, 0.9), wood, (0, 1.0, 0.45)); B((0.55, 0.35, 0.12), mat(f"{name}_pillow", (0.9, 0.9, 0.88), 0.9), (-0.35, 0.75, 0.6), bevel=0.04)
        B((0.55, 0.35, 0.12), mat(f"{name}_pillow2", (0.9, 0.9, 0.88), 0.9), (0.35, 0.75, 0.6), bevel=0.04)
        top = 0.55
    elif pid == "sofa":
        fab = mat(f"{name}_fab", col(colour, (0.3, 0.25, 0.35)), 0.95, noise_var=0.3, noise_scale=60)
        B((2.0, 0.85, 0.42), fab, (0, 0, 0.21), bevel=0.05); B((2.0, 0.22, 0.5), fab, (0, 0.34, 0.65), bevel=0.06)
        for sx in (-1, 1):
            B((0.2, 0.85, 0.3), fab, (sx * 0.95, 0, 0.55), bevel=0.06)
        top = 0.44
    elif pid == "shelf":
        n = 5
        for k in range(n):
            B((1.8, 0.45, 0.03), paint, (0, 0, 0.12 + k * 0.42))
        B((1.8, 0.03, 1.95), paint, (0, 0.22, 0.97)); B((0.03, 0.45, 1.95), paint, (-0.9, 0, 0.97)); B((0.03, 0.45, 1.95), paint, (0.9, 0, 0.97))
        root["shelf_levels"] = [0.135 + k * 0.42 for k in range(n)]
        top = 1.95
    elif pid == "counter":
        B((2.4, 0.62, 0.88), mat(f"{name}_cab", col(colour, (0.75, 0.73, 0.68)), 0.5), (0, 0, 0.44))
        B((2.44, 0.66, 0.04), mat(f"{name}_top", (0.2, 0.2, 0.22), 0.25, noise_var=0.5, noise_scale=30), (0, 0, 0.9))
        top = 0.92
    elif pid == "fridge":
        B((0.75, 0.7, 1.8), mat(f"{name}_w", col(colour, (0.85, 0.85, 0.83)), 0.3), (0, 0, 0.9), bevel=0.03)
        B((0.03, 0.03, 0.5), metal, (0.3, -0.36, 1.2)); top = 1.8
    elif pid == "door":
        B((0.95, 0.06, 2.1), mat(f"{name}_d", col(colour, (0.2, 0.11, 0.06)), 0.45, noise_var=0.3, noise_scale=4), (0, 0, 1.05), bevel=0.01)
        B((1.1, 0.1, 0.1), paint, (0, 0, 2.15)); Sp(0.035, mat(f"{name}_brass", (0.8, 0.6, 0.3), 0.3, metal=1), (0.36, -0.05, 1.0))
        top = 2.2
    elif pid == "window":
        B((1.2, 0.08, 1.3), paint, (0, 0, 1.5)); B((1.05, 0.02, 1.15), mat(f"{name}_glass", (0.8, 0.9, 1.0), 0.0, transmission=1.0), (0, 0, 1.5))
        top = 2.2
    elif pid == "clock":
        face = mat(f"{name}_face", (0.92, 0.9, 0.84), 0.5)
        rim = mat(f"{name}_rim", col(colour, (0.15, 0.1, 0.05)), 0.4, metal=0.5)
        r = 0.16
        C(r, 0.05, rim, (0, 0, r), rot=(math.pi / 2, 0, 0), verts=32); C(r * 0.88, 0.052, face, (0, -0.002, r), rot=(math.pi / 2, 0, 0), verts=32)
        hand = mat(f"{name}_hand", (0.02, 0.02, 0.02), 0.5)
        hr = R.uniform(0, 6.28); mr = R.uniform(0, 6.28)
        B((0.012, 0.01, r * 0.5), hand, (0, -0.03, r), rot=(0, hr, 0)); B((0.008, 0.01, r * 0.78), hand, (0, -0.032, r), rot=(0, mr, 0))
        top = 2 * r
    elif pid == "lamp":
        C(0.12, 0.03, metal, (0, 0, 0.015)); C(0.015, 1.5, metal, (0, 0, 0.75))
        C(0.22, 0.3, mat(f"{name}_shade", col(colour, (0.85, 0.75, 0.55)), 0.9, emit=(1, 0.8, 0.5), strength=3), (0, 0, 1.55), r2=0.14)
        point_light((x, y, z + 1.5 * s), 60 * s, (1, 0.75, 0.45), 0.1)
        top = 1.7
    elif pid == "mirror":
        B((0.7, 0.04, 1.1), paint, (0, 0, 1.4)); B((0.62, 0.01, 1.02), mat(f"{name}_mir", (0.95, 0.95, 0.95), 0.02, metal=1), (0, -0.025, 1.4))
        top = 1.95
    elif pid == "tv":
        B((1.0, 0.05, 0.6), mat(f"{name}_tv", (0.02, 0.02, 0.02), 0.3), (0, 0, 0.35)); B((0.92, 0.01, 0.52), emissive(f"{name}_scr", col(colour, (0.35, 0.5, 0.8)), 2.5), (0, -0.03, 0.35))
        top = 0.65
    elif pid == "phone":
        B((0.075, 0.15, 0.009), mat(f"{name}_ph", (0.03, 0.03, 0.03), 0.2), (0, 0, 0.005)); B((0.068, 0.14, 0.002), emissive(f"{name}_ps", (0.5, 0.7, 1.0), 2), (0, 0, 0.01))
        top = 0.01
    elif pid == "book":
        B((0.21, 0.297, 0.01), mat(f"{name}_pg", col(colour, (0.92, 0.9, 0.86)), 0.9), (0, 0, 0.005)); top = 0.01
        for k in range(6):
            B((0.16, 0.004, 0.001), mat(f"{name}_ln", (0.15, 0.15, 0.2), 0.9), (0, -0.1 + k * 0.035, 0.0105))
    elif pid == "cup":
        C(0.04, 0.1, mat(f"{name}_c", col(colour, (0.9, 0.9, 0.88)), 0.2), (0, 0, 0.05)); top = 0.1
    elif pid == "plate":
        C(0.13, 0.015, mat(f"{name}_pl", (0.92, 0.92, 0.9), 0.15), (0, 0, 0.008), verts=32)
        pan = mat(f"{name}_pan", (0.75, 0.48, 0.18), 0.6, noise_var=0.4, noise_scale=40)
        for k in range(4):
            C(0.09, 0.015, pan, (0, 0, 0.022 + k * 0.016), verts=24)
        top = 0.09
    elif pid == "cake":
        icing = mat(f"{name}_ice", col(colour, (0.92, 0.88, 0.82)), 0.5)
        for k, (r, h) in enumerate(((0.32, 0.22), (0.24, 0.2), (0.16, 0.18))):
            C(r, h, icing, (0, 0, sum(hh for _, hh in ((0.32, 0.22), (0.24, 0.2), (0.16, 0.18))[:k]) + h / 2), verts=32)
        top = 0.6
    elif pid == "candle":
        C(0.02, 0.2, mat(f"{name}_wax", (0.92, 0.9, 0.82), 0.6), (0, 0, 0.1))
        Sp(0.015, emissive(f"{name}_fl", (1, 0.7, 0.3), 30), (0, 0, 0.22), (0.7, 0.7, 1.6))
        point_light((x, y, z + 0.25 * s), 4 * s, (1, 0.65, 0.3), 0.02); top = 0.24
    elif pid in ("car", "bus"):
        L_ = 4.3 if pid == "car" else 11.0; W_ = 1.8 if pid == "car" else 2.5; H_ = 1.45 if pid == "car" else 3.0
        body = mat(f"{name}_body", col(colour, (0.55, 0.55, 0.58) if pid == "car" else (0.85, 0.65, 0.1)), 0.25, metal=0.6)
        glass = mat(f"{name}_glass", (0.05, 0.06, 0.07), 0.05, metal=0.5)
        if pid == "car":
            B((W_, L_, 0.7), body, (0, 0, 0.6), bevel=0.12); B((W_ * 0.92, L_ * 0.52, 0.55), glass, (0, 0.15, 1.15), bevel=0.15)
            B((W_ * 0.94, L_ * 0.5, 0.06), body, (0, 0.15, 1.44), bevel=0.03)
            root["seat_offsets"] = [(-0.4, 0.3, 0.45), (0.4, 0.3, 0.45)]
        else:
            B((W_, L_, H_ - 0.4), body, (0, 0, 0.4 + (H_ - 0.4) / 2), bevel=0.1)
            for k in range(8):
                for sx in (-1, 1):
                    B((0.02, 1.0, 0.8), glass, (sx * W_ / 2, -L_ / 2 + 1 + k * 1.25, 2.1))
        tyre = mat(f"{name}_tyre", (0.02, 0.02, 0.02), 0.8)
        for lx in (-1, 1):
            for ly in (-1, 1):
                C(0.33, 0.22, tyre, (lx * W_ * 0.47, ly * L_ * 0.33, 0.33), rot=(0, math.pi / 2, 0))
        for lx in (-0.6, 0.6):
            Sp(0.09, emissive(f"{name}_hl", (1, 0.95, 0.8), 15), (lx, -L_ / 2, 0.7), (1, 0.3, 0.7))
            Sp(0.07, emissive(f"{name}_tl", (1, 0.05, 0.02), 8), (lx, L_ / 2, 0.75), (1, 0.3, 0.6))
        top = H_
    elif pid == "boat":
        hull = mat(f"{name}_hull", col(colour, (0.55, 0.32, 0.15)), 0.5, noise_var=0.3)
        o = Sp(1.0, hull, (0, 0, 0.25), (0.75, 1.9, 0.35))
        cut = box((x, y, z + 0.62 * s), (2 * s, 5 * s, 0.6 * s))
        bm = o.modifiers.new("cut", "BOOLEAN"); bm.object = cut; bm.operation = "DIFFERENCE"; cut.hide_render = True; cut.hide_viewport = True
        B((1.3, 0.25, 0.05), wood, (0, 0.5, 0.35)); B((1.3, 0.25, 0.05), wood, (0, -0.5, 0.35))
        root["seat_offsets"] = [(0, 0.5, 0.2), (0, -0.5, 0.2)]
        top = 0.6
    elif pid == "plane":
        body = mat(f"{name}_body", col(colour, (0.85, 0.86, 0.88)), 0.3, metal=0.3)
        C(1.6, 30, body, (0, 0, 3), rot=(math.pi / 2, 0, 0)); B((34, 3.5, 0.3), body, (0, 0, 2.6)); B((0.3, 3, 5), body, (0, 13.5, 6))
        top = 6
    elif pid == "train":
        body = mat(f"{name}_body", col(colour, (0.6, 0.12, 0.08)), 0.3, metal=0.4)
        for k in range(3):
            B((3, 18, 3.6), body, (0, k * 18.5, 2.1), bevel=0.2)
        top = 3.9
    elif pid == "bicycle":
        for ly in (-0.5, 0.5):
            C(0.34, 0.03, metal, (0, ly, 0.34), rot=(0, math.pi / 2, 0), verts=32)
        B((0.04, 1.0, 0.04), metal, (0, 0, 0.6)); B((0.04, 0.04, 0.5), metal, (0, 0.15, 0.6)); top = 0.9
    elif pid == "tree":
        bark = mat(f"{name}_bark", (0.15, 0.1, 0.07), 0.9, bump=0.3, bump_scale=40)
        leaf = mat(f"{name}_leaf", col(colour, (0.08, 0.2, 0.05)), 0.8, noise_var=0.5, noise_scale=8)
        C(0.25, 4.5, bark, (0, 0, 2.25), r2=0.15)
        for k in range(5):
            o = Sp(R.uniform(1.4, 2.0), leaf, (R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(4.2, 6.2)))
            displace(o, 0.5, 0.6)
        top = 7
    elif pid == "house_ext":
        B((7, 6, 3.2), mat(f"{name}_wall", col(colour, (0.75, 0.68, 0.55)), 0.8, noise_var=0.3), (0, 0, 1.6))
        roof = mat(f"{name}_roof", (0.3, 0.12, 0.08), 0.7)
        B((7.6, 4.4, 0.15), roof, (0, -1.5, 4.2), rot=(math.radians(40), 0, 0)); B((7.6, 4.4, 0.15), roof, (0, 1.5, 4.2), rot=(math.radians(-40), 0, 0))
        B((1, 0.05, 2.0), mat(f"{name}_door", (0.25, 0.1, 0.05), 0.5), (0, -3.01, 1.0))
        for wx in (-2.2, 2.2):
            B((1.1, 0.05, 1.0), emissive(f"{name}_win", (1, 0.75, 0.4), 2.5), (wx, -3.01, 1.8))
        top = 5.5
    elif pid == "pyramid":
        stone = mat(f"{name}_stone", col(colour, (0.72, 0.58, 0.38)), 0.9, noise_var=0.4, noise_scale=3, bump=0.3, bump_scale=8)
        C(1, 1, stone, (0, 0, 0.5), r2=0.0, verts=4).scale = (1, 1, 1)
        root.scale = (70 * s, 70 * s, 48 * s); root.rotation_euler.z = facing + math.pi / 4
        top = 48
    elif pid == "rock":
        o = Sp(0.6, mat(f"{name}_rk", (0.35, 0.33, 0.3), 0.9, bump=0.4), (0, 0, 0.3), (1.2, 1, 0.7)); displace(o, 0.2, 0.4); top = 0.6
    elif pid == "ball":
        Sp(0.11, mat(f"{name}_b", col(colour, (0.8, 0.15, 0.1)), 0.4), (0, 0, 0.11)); top = 0.22
    elif pid == "balloon":
        for k in range(max(1, min(count, 6))):
            Sp(0.15, mat(f"{name}_bl{k}", col(colour, tuple(R.uniform(0.2, 0.9) for _ in range(3))), 0.15), (R.uniform(-0.2, 0.2), R.uniform(-0.2, 0.2), 1.8 + R.uniform(0, 0.3)), (1, 1, 1.2))
        C(0.003, 1.8, paint, (0, 0, 0.9)); top = 2.1
    elif pid == "flower":
        stem = mat(f"{name}_stem", (0.1, 0.35, 0.08), 0.7); pet = mat(f"{name}_pet", col(colour, (0.85, 0.1, 0.2)), 0.6)
        for k in range(5):
            dx, dy = R.uniform(-0.1, 0.1), R.uniform(-0.1, 0.1)
            C(0.006, 0.4, stem, (dx, dy, 0.2)); Sp(0.04, pet, (dx, dy, 0.42), (1, 1, 0.6))
        top = 0.45
    elif pid == "piano":
        blk = mat(f"{name}_p", col(colour, (0.01, 0.01, 0.01)), 0.1)
        B((1.5, 0.6, 1.25), blk, (0, 0.1, 0.62)); B((1.4, 0.22, 0.04), mat(f"{name}_keys", (0.92, 0.92, 0.9), 0.3), (0, -0.28, 0.75)); top = 1.25
    elif pid == "ladder":
        for sx in (-0.22, 0.22):
            B((0.05, 0.05, 3.0), wood, (sx, 0, 1.5), rot=(0.25, 0, 0))
        for k in range(9):
            B((0.44, 0.04, 0.04), wood, (0, -0.37 + k * 0.09 * 0.25 * 4 * 0.25, 0.25 + k * 0.32), rot=(0.25, 0, 0))
        top = 3
    elif pid == "umbrella":
        C(0.012, 0.9, metal, (0, 0, 0.45)); C(0.55, 0.3, mat(f"{name}_u", col(colour, (0.05, 0.05, 0.06)), 0.4), (0, 0, 1.0), r2=0.02); top = 1.15
    elif pid == "suitcase":
        B((0.45, 0.25, 0.65), mat(f"{name}_s", col(colour, (0.15, 0.2, 0.35)), 0.4), (0, 0, 0.33), bevel=0.03); top = 0.66
    elif pid == "key":
        gold = mat(f"{name}_k", col(colour, (0.85, 0.65, 0.25)), 0.25, metal=1)
        C(0.025, 0.006, gold, (0, 0, 0.003), verts=20); B((0.08, 0.008, 0.006), gold, (0.05, 0, 0.003)); top = 0.006
    elif pid == "bath":
        B((0.8, 1.7, 0.55), mat(f"{name}_b", (0.92, 0.92, 0.9), 0.15), (0, 0, 0.28), bevel=0.08); top = 0.55
    elif pid == "blackboard":
        B((3.6, 0.05, 1.3), mat(f"{name}_bb", (0.05, 0.12, 0.08), 0.9, noise_var=0.3, noise_scale=10), (0, 0, 1.6)); B((3.7, 0.08, 0.06), wood, (0, -0.03, 0.92))
        chalk = emissive(f"{name}_ch", (0.9, 0.9, 0.85), 0.8)
        for k in range(5):            # scribbles nobody can read (dreams can't hold text)
            B((R.uniform(0.6, 2.2), 0.005, 0.015), chalk, (R.uniform(-0.6, 0.6), -0.03, 1.2 + k * 0.17))
        top = 2.3
    elif pid == "stairs":
        st = mat(f"{name}_st", col(colour, (0.6, 0.58, 0.55)), 0.7)
        for k in range(12):
            B((1.4, 0.3, 0.18), st, (0, k * 0.3, 0.09 + k * 0.18))
        top = 2.2
    elif pid == "bridge":
        conc = mat(f"{name}_c", (0.5, 0.48, 0.45), 0.85, noise_var=0.3)
        B((9, 200, 0.6), conc, (0, 0, -0.3)); top = 0
    elif pid == "moon":
        m = emissive(f"{name}_moon", col(colour, (0.95, 0.92, 0.82)) if colour else (0.95, 0.92, 0.82), 4.0)
        Sp(1, m); top = 0
    elif pid == "sun":
        Sp(1, emissive(f"{name}_sun", (1, 0.85, 0.6), 30)); top = 0
    elif pid == "earth":
        Sp(1, _earth_mat(f"{name}_e"))
        top = 0
    elif pid == "water":
        top = 0
    elif pid == "teeth":
        tooth = mat(f"{name}_t", (0.92, 0.9, 0.82), 0.3, subsurface=0.1)
        for k in range(max(count, 5)):
            Sp(0.009, tooth, (R.uniform(-0.04, 0.04), R.uniform(-0.03, 0.03), 0.008), (0.8, 0.7, 1.2))
        top = 0.02
    elif pid == "fire":
        _fire(loc, 1.0 * s, name); top = 1.2
    elif pid == "stars":
        top = 0
    else:
        Sp(0.25, paint, (0, 0, 0.25)); top = 0.5
    return root, top * s


# ------------------------------------------------------------------ places: kit rooms
ROOMS = {
    #             w     d     h    wall colour            floor        furniture                                    windows
    "house":      (5.0, 6.5, 2.7, (0.55, 0.45, 0.33), "wood",   [("sofa", "back_left"), ("lamp", "back_right"), ("table", "mid_right")], "back"),
    "kitchen":    (4.6, 5.2, 2.6, (0.78, 0.76, 0.66), "tile",   [("counter", "right_wall"), ("counter", "back_wall"), ("fridge", "back_left")], "back"),
    "bedroom":    (4.2, 4.8, 2.6, (0.5, 0.52, 0.6), "carpet",   [("bed", "back_center"), ("lamp", "back_right")], "left"),
    "bathroom":   (3.0, 3.5, 2.5, (0.75, 0.8, 0.82), "tile",    [("bath", "back_left"), ("mirror", "right_wall")], "none"),
    "classroom":  (8.0, 9.5, 3.1, (0.72, 0.7, 0.58), "lino",    [("desk_rows", None), ("blackboard", "back_wall"), ("desk", "front_of_board")], "left"),
    "office":     (9.0, 10.0, 2.8, (0.7, 0.72, 0.72), "carpet", [("desk_rows_screens", None)], "left"),
    "shop":       (4.2, 24.0, 3.6, (0.85, 0.85, 0.82), "lino",  [("aisle", None)], "none"),
    "great_hall": (14.0, 22.0, 7.0, (0.62, 0.52, 0.4), "wood",  [("round_tables", None), ("chandeliers", None)], "both"),
    "hospital":   (5.0, 6.0, 2.8, (0.82, 0.86, 0.85), "lino",   [("bed", "back_center"), ("lamp", "back_right")], "left"),
    "restaurant": (9.0, 12.0, 3.2, (0.45, 0.25, 0.18), "wood",  [("round_tables", None)], "left"),
    "lift":       (1.8, 1.7, 2.4, (0.55, 0.55, 0.57), "metal",  [("lift_doors", None)], "none"),
    "plane_cabin": (3.6, 16.0, 2.2, (0.82, 0.8, 0.76), "carpet", [("seat_rows", None)], "ovals"),
    "train_car":  (2.9, 18.0, 2.4, (0.6, 0.62, 0.6), "lino",    [("seat_rows", None)], "strip"),
}
FLOORS = {"wood": ((0.22, 0.12, 0.06), 0.35, 0.6, 2.5), "tile": ((0.7, 0.7, 0.68), 0.2, 0.25, 6), "carpet": ((0.25, 0.2, 0.2), 0.95, 0.4, 60),
          "lino": ((0.5, 0.5, 0.46), 0.4, 0.3, 4), "metal": ((0.3, 0.3, 0.32), 0.35, 0.2, 20)}


def build_room(kind, shot):
    w, d, h, wallc, floor_k, furniture, windows = ROOMS[kind]
    tod = shot["time_of_day"]
    fc, fr, fv, fs = FLOORS[floor_k]
    floor = _ground(plane((0, d / 2, 0), (w, d), mat("floor", fc, fr, noise_var=fv, noise_scale=fs, bump=0.03, bump_scale=80)))
    floor.name = "floor"; GROUND.add(floor.name)
    wall = mat("wall", wallc, 0.85, noise_var=0.15, noise_scale=30)
    plane((0, d / 2, h), (w, d), mat("ceiling", (0.82, 0.8, 0.76), 0.9), rot=(math.pi, 0, 0))
    win_mat = emissive("window_sky", (0.75, 0.85, 1.0) if tod == "day" else (1.0, 0.6, 0.35) if tod in ("dusk", "dawn") else (0.03, 0.05, 0.12),
                       1.6 if tod == "day" else 1.2 if tod in ("dusk", "dawn") else 0.6)
    if shot.get("sky_colour"):
        win_mat = emissive("window_sky", col(shot["sky_colour"], (0.5, 0.5, 0.5)), 2.0)
    frame = mat("winframe", (0.85, 0.85, 0.82), 0.5)
    for side in (-1, 1):
        box((side * (w / 2 + 0.05), d / 2, h / 2), (0.1, d + 0.2, h), wall)
        if (windows == "left" and side == -1) or windows == "both":
            for wy in [d * f for f in (0.3, 0.55, 0.8)]:
                box((side * (w / 2 - 0.01), wy, h * 0.55), (0.02, min(1.6, d / 5), h * 0.45), win_mat)
                box((side * (w / 2 - 0.03), wy, h * 0.55), (0.03, 0.06, h * 0.45), frame)
        if windows == "ovals":
            for wy in [1.5 + k * 0.95 for k in range(int(d / 0.95) - 2)]:
                sphere((side * (w / 2 - 0.0), wy, 1.35), 0.17, win_mat, scale=(0.15, 0.8, 1.2))
        if windows == "strip":
            box((side * (w / 2 - 0.01), d / 2, 1.5), (0.02, d - 1, 0.75), win_mat)
    box((0, d + 0.05, h / 2), (w + 0.2, 0.1, h), wall)
    box((0, -0.05, h / 2), (w + 0.2, 0.1, h), wall)
    if windows == "back":
        box((0.6, d - 0.01, 1.55), (1.3, 0.02, 1.1), win_mat); box((0.6, d - 0.03, 1.55), (0.05, 0.03, 1.1), frame)
    # light: ceiling lamps, warmer at night
    warm = (1, 0.78, 0.55) if kind not in ("hospital", "office", "shop", "classroom", "lift") else (0.92, 0.96, 1.0)
    n = max(1, int(d / 4))
    for k in range(n):
        ly = d * (k + 0.5) / n
        if kind in ("shop", "office", "classroom", "hospital", "plane_cabin", "train_car"):
            box((0, ly, h - 0.02), (0.25 if kind != "shop" else 0.4, min(2.5, d / n * 0.6), 0.03), emissive(f"tube{k}", warm, 8))
            area_light((0, ly, h - 0.08), 120 if tod != "day" else 70, 1.0, warm, rot=(0, 0, 0))
        else:
            sphere((0, ly, h - 0.15), 0.12, emissive(f"bulb{k}", warm, 12), scale=(1, 1, 0.6))
            point_light((0, ly, h - 0.35), 90 if tod != "day" else 40, warm, 0.2)
    if tod == "day" and windows not in ("none",):
        area_light((-w / 2 + 0.3 if windows in ("left", "both") else 0.6, d * 0.5 if windows in ("left", "both") else d - 0.3, h * 0.6),
                   300, 2.5, (0.85, 0.92, 1.0), rot=(0, math.radians(-90), 0) if windows in ("left", "both") else (math.radians(90), 0, 0))
    world_flat((0.02, 0.02, 0.025), 1.0)
    # furniture
    held = {}
    for item, slot in furniture:
        if item == "desk_rows" or item == "desk_rows_screens":
            for row in range(3):
                for c_ in (-1, 0, 1):
                    dx, dy = c_ * 2.2, 2.6 + row * 1.8
                    prop("desk", (dx, dy, 0), math.pi, name=f"desk{row}{c_}")
                    prop("chair", (dx, dy - 0.55, 0), math.pi, name=f"chair{row}{c_}")
                    if item == "desk_rows_screens":
                        prop("tv", (dx, dy + 0.1, 0.74), 0, scale=0.55, name=f"scr{row}{c_}")
        elif item == "aisle":
            held["shelves"] = []
            for side in (-1, 1):
                for k in range(11):
                    r_, top = prop("shelf", (side * (w / 2 - 0.3), 1.5 + k * 1.9, 0), side * math.pi / 2, name=f"shelf{side}_{k}")
                    held["shelves"].append(r_)
        elif item == "round_tables":
            cloth = mat("cloth", (0.92, 0.9, 0.86), 0.9)
            for side in (-1, 1):
                for k in range(4):
                    tx, ty = side * (w / 2 - 2.0), 4 + k * (d - 6) / 3
                    cyl((tx, ty, 0.38), 0.85, 0.76, cloth, verts=32)
                    for a in range(6):
                        prop("chair", (tx + 1.15 * math.cos(a), ty + 1.15 * math.sin(a), 0), a + math.pi / 2, name=f"rch{side}{k}{a}")
                    prop("candle", (tx, ty, 0.76), 0, name=f"rcan{side}{k}")
        elif item == "chandeliers":
            gold = mat("gold", (0.85, 0.65, 0.3), 0.25, metal=1)
            for k in range(3):
                cy = d * (k + 0.5) / 3
                cyl((0, cy, h - 0.6), 0.6, 0.15, gold, verts=24)
                for a in range(8):
                    sphere((0.6 * math.cos(a * 0.785), cy + 0.6 * math.sin(a * 0.785), h - 0.5), 0.05, emissive(f"chl{k}{a}", (1, 0.8, 0.5), 30))
                point_light((0, cy, h - 0.8), 400, (1, 0.78, 0.5), 0.5)
        elif item == "lift_doors":
            st = mat("steel", (0.6, 0.6, 0.62), 0.25, metal=1)
            for sx in (-1, 1):
                box((sx * 0.42, d - 0.02, 1.05), (0.8, 0.04, 2.1), st)
            for k in range(8):
                sphere((-0.6 + k * 0.17, d - 0.03, 2.25), 0.025, emissive(f"flr{k}", (1, 0.6, 0.2) if k == 7 else (0.2, 0.15, 0.1), 6))
            box((0, d / 2, 0.95), (w - 0.1, d - 0.1, 0.02), None).hide_render = True
        elif item == "seat_rows":
            fab = mat("seatfab", (0.12, 0.15, 0.3), 0.9, noise_var=0.3, noise_scale=80)
            for k in range(int(d / 0.95) - 2):
                for sx in ((-1.25, -0.75, 0.75, 1.25) if kind == "plane_cabin" else (-0.9, -0.45, 0.45, 0.9)):
                    sy = 1.3 + k * 0.95
                    box((sx, sy, 0.42), (0.46, 0.5, 0.12), fab, bevel=0.03)
                    box((sx, sy + 0.25, 0.85), (0.46, 0.1, 0.75), fab, bevel=0.04)
            if kind == "plane_cabin":
                for sx in (-1, 1):
                    box((sx * 1.3, d / 2, 1.95), (0.8, d - 1, 0.35), mat("bins", (0.88, 0.87, 0.84), 0.5))
        else:
            _place_furniture(item, slot, w, d, h, held)
    return held, dict(w=w, d=d, h=h)


def _place_furniture(item, slot, w, d, h, held):
    pos = {"back_left": (-w / 2 + 1.1, d - 0.8, math.pi), "back_right": (w / 2 - 0.5, d - 0.5, math.pi), "back_center": (0, d - 1.1, math.pi),
           "mid_right": (w / 2 - 1.2, d * 0.5, 0), "right_wall": (w / 2 - 0.33, d * 0.45, math.pi / 2), "back_wall": (0, d - 0.33, math.pi),
           "front_of_board": (-1.6, d - 1.6, 0), "left_wall": (-w / 2 + 0.33, d * 0.5, -math.pi / 2)}.get(slot, (0, d * 0.6, math.pi))
    if item == "mirror" or item == "blackboard":
        r_, top = prop(item, (pos[0], pos[1] if slot != "back_wall" else d - 0.03, 0), pos[2] + (math.pi if item == "blackboard" else 0), name=item)
    else:
        r_, top = prop(item, (pos[0], pos[1], 0), pos[2], name=item)
    held[item] = r_


# ------------------------------------------------------------------ places: kit land
def build_land(kind, shot):
    tod = shot["time_of_day"]
    held = {}
    if kind == "space":
        world_flat((0.002, 0.002, 0.004), 1.0)
        _stars()
        sun_light(25, 20, 4.0, (1, 0.97, 0.92))
        held["no_ground"] = True
        return held, dict(d=200)
    if kind == "underwater":
        world_flat((0.01, 0.06, 0.1), 1.0, top=(0.08, 0.3, 0.4))
        sand = _ground(grid((0, 40, 0), 160, 120, mat("seabed", (0.45, 0.4, 0.3), 0.9, noise_var=0.4, bump=0.2)))
        displace(sand, 0.8, 4)
        sun_light(70, 0, 2.0, (0.6, 0.9, 1.0))
        return held, dict(d=60)
    sky = shot.get("sky_colour")
    if sky:
        c = col(sky, (0.5, 0.5, 0.5))
        world_flat(tuple(v * 0.7 for v in c), 1.0, top=tuple(v * 0.35 for v in c))
        sun_light(30, 200, 3.0 if tod == "day" else 0.6, (1, 0.95, 0.9))
    else:
        sky_for_time(tod, 200)
    if kind == "desert":
        sand = _ground(grid((0, 150, 0), 500, 200, mat("sand", (0.78, 0.6, 0.38), 0.85, noise_var=0.25, noise_scale=40, bump=0.15, bump_scale=200)))
        displace(sand, 4.0, 40)
        sand.name = "ground"; GROUND.add(sand.name)
        return held, dict(d=150)
    if kind == "snow":
        g = _ground(grid((0, 100, 0), 400, 160, mat("snow", (0.9, 0.92, 0.96), 0.6, noise_var=0.1, bump=0.1, subsurface=0.2)))
        displace(g, 2.0, 25); g.name = "ground"; GROUND.add(g.name)
        for k in range(30):
            _pine((R.uniform(-60, 60), R.uniform(20, 160), 0), R.uniform(5, 11))
        return held, dict(d=120)
    if kind in ("park", "river", "bridge"):
        grass = mat("grass", (0.1, 0.25, 0.05), 0.9, noise_var=0.5, noise_scale=10, bump=0.2, bump_scale=200)
        water = mat("riverwater", (0.02, 0.05, 0.06), 0.03, transmission=0.0, spec=0.8)
        if kind == "park":
            g = _ground(grid((0, 80, 0), 300, 100, grass)); displace(g, 0.6, 30); g.name = "ground"; GROUND.add(g.name)
            plane((0, 30, 0.02), (2.5, 60), mat("path", (0.45, 0.4, 0.33), 0.9, noise_var=0.4))
            for k in range(16):
                side = R.choice((-1, 1))
                prop("tree", (side * R.uniform(5, 30), R.uniform(8, 90), 0), R.uniform(0, 6), scale=R.uniform(0.8, 1.3), name=f"ptree{k}")
            return held, dict(d=60)
        river_w = 40 if kind == "bridge" else 24
        if kind == "river":
            wp = plane((0, 150, 0), (river_w, 400), water); wp.name = "water_surface"; GROUND.add(wp.name)
            for side in (-1, 1):
                b = _ground(grid((side * (river_w / 2 + 60), 150, 0.8), 120, 60, grass)); displace(b, 1.0, 20)
                for k in range(12):
                    prop("tree", (side * R.uniform(river_w / 2 + 3, 50), R.uniform(10, 200), 0), 0, R.uniform(0.9, 1.4), name=f"rtree{side}{k}")
            return held, dict(d=100)
        # bridge: a long deck over wide water, camera on the deck
        plane((0, 150, -12), (900, 900), water)
        conc = mat("bridgeconc", (0.55, 0.53, 0.5), 0.85, noise_var=0.3)
        deck = _ground(box((0, 150, -0.3), (12, 420, 0.6), conc)); deck.name = "ground"; GROUND.add(deck.name)
        plane((0, 150, 0.005), (0.15, 420), emissive("laneline", (0.9, 0.85, 0.6), 0.5))
        steel = mat("cable", (0.7, 0.2, 0.1) if R.random() < 0.5 else (0.6, 0.62, 0.65), 0.4, metal=0.8)
        for side in (-1, 1):
            box((side * 6, 150, 0.6), (0.1, 420, 0.08), steel)
            for k in range(70):
                box((side * 6, k * 6, 0.3), (0.06, 0.06, 0.6), steel)
            for ty in (60, 220):
                box((side * 6.5, ty, 25), (1.2, 1.2, 50), steel)
                for k in range(-10, 11):
                    if k:
                        _rod((side * 6.4, ty, 46), (side * 6.0, ty + k * 7.0, 0.5), 0.04, steel)
        for k in range(10):
            box((0, k * 45, -6.5), (3, 3, 12), conc)
        return held, dict(d=200)
    if kind == "rooftop":
        roof = _ground(plane((0, 10, 0), (24, 24), mat("roof", (0.3, 0.3, 0.3), 0.9, noise_var=0.5))); roof.name = "ground"; GROUND.add(roof.name)
        for side in (-1, 1):
            box((side * 12, 10, 0.5), (0.3, 24, 1.0), mat("parapet", (0.4, 0.4, 0.38), 0.9))
        box((0, 22, 0.5), (24, 0.3, 1.0), mat("parapet", (0.4, 0.4, 0.38), 0.9))
        _skyline(-80, 60, 300, base_z=-60)
        return held, dict(d=80)
    if kind == "sky":
        town = _ground(plane((0, 0, -120), (2000, 2000), mat("fields", (0.15, 0.2, 0.08), 0.9, noise_var=0.6, noise_scale=0.02)))
        town.name = "ground"; GROUND.add(town.name)
        for k in range(160):
            box((R.uniform(-300, 300), R.uniform(0, 600), -120 + 4), (R.uniform(8, 16), R.uniform(8, 16), 8),
                S.window_facade_mat(f"tw{k % 6}", (0.5, 0.45, 0.4), 0.4 if tod == "night" else 0.0))
        held["no_ground"] = True
        return held, dict(d=300)
    return held, dict(d=60)


def _rod(a, b, r, m):
    a, b = Vector(a), Vector(b)
    d = b - a
    o = cyl(tuple((a + b) / 2), r, d.length, m, verts=6)
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o


def _earth_mat(name):
    m, nt, N, L, b = S.nodes_mat(name)
    tc = N.new("ShaderNodeTexCoord"); nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 10
    ramp = N.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.52; els[0].color = (0.01, 0.05, 0.22, 1)
    els[1].position = 0.56; els[1].color = (0.12, 0.25, 0.06, 1)
    e3 = els.new(0.68); e3.color = (0.45, 0.38, 0.22, 1)
    e4 = els.new(0.78); e4.color = (0.95, 0.95, 0.95, 1)
    L.new(tc.outputs["Object"], nz.inputs["Vector"]); L.new(nz.outputs["Fac"], ramp.inputs[0]); L.new(ramp.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    return m


def _stars():
    w = bpy.context.scene.world
    nt = w.node_tree; N, L = nt.nodes, nt.links
    bg = N.get("Background")
    tc = N.new("ShaderNodeTexCoord"); vor = N.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 320
    ramp = N.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (1, 1, 1, 1)
    ramp.color_ramp.elements[1].position = 0.06; ramp.color_ramp.elements[1].color = (0, 0, 0, 1)
    L.new(tc.outputs["Generated"], vor.inputs["Vector"]); L.new(vor.outputs["Distance"], ramp.inputs[0])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "ADD"; mix.inputs[0].default_value = 1.0
    mix.inputs[6].default_value = (0.0005, 0.0005, 0.001, 1)
    L.new(ramp.outputs[0], mix.inputs[7]); L.new(mix.outputs[2], bg.inputs[0])
    bg.inputs[1].default_value = 8.0


def _pine(loc, h):
    m = mat("pine", (0.04, 0.12, 0.06), 0.85, noise_var=0.4)
    cyl((loc[0], loc[1], loc[2] + h * 0.5), h * 0.22, h * 0.9, m, r2=0.0, verts=10)
    cyl((loc[0], loc[1], loc[2] + h * 0.1), h * 0.04, h * 0.2, mat("pinebark", (0.15, 0.1, 0.06), 0.9))


def _skyline(x0, y0, span, base_z=0):
    for k in range(60):
        hgt = R.uniform(30, 140)
        box((R.uniform(-span / 2, span / 2), y0 + R.uniform(0, span), base_z + hgt / 2), (R.uniform(12, 30), R.uniform(12, 30), hgt),
            S.window_facade_mat(f"sk{k % 5}", (0.35, 0.36, 0.4), 0.35))


# ------------------------------------------------------------------ places: templates
TEMPLATE = {"clouds": "stairs"}


def build_template(name, shot):
    spec = dict(text=shot["text"], setting=TEMPLATE.get(name, name), time_of_day=shot["time_of_day"], figures=0, objects=[],
                object_colours={}, motion={"fall": "falling"}.get(shot["dreamer"]["action"], "drift"), seed=0)
    path = S.BUILDERS[spec["setting"]](spec)
    if shot.get("sky_colour"):
        c = col(shot["sky_colour"], (0.5, 0.5, 0.5))
        world_flat(tuple(v * 0.7 for v in c), 1.0, top=tuple(v * 0.35 for v in c))
    # "the moon was red": tint the template's own moon
    moon = next((e for e in shot["entities"] if e["what"] == "moon" and e.get("colour")), None)
    if moon and "moonsurf" in bpy.data.materials:
        c = col(moon["colour"], (0.9, 0.88, 0.82))
        nodes = bpy.data.materials["moonsurf"].node_tree.nodes
        b = nodes.get("Principled BSDF")
        for ln in list(b.inputs["Emission Color"].links):
            bpy.data.materials["moonsurf"].node_tree.links.remove(ln)
        b.inputs["Emission Color"].default_value = (*c, 1.0)
        if b.inputs["Base Color"].links:
            bpy.data.materials["moonsurf"].node_tree.links.remove(b.inputs["Base Color"].links[0])
        b.inputs["Base Color"].default_value = (*c, 1.0)
    return path


# ------------------------------------------------------------------ layout
def raycast(origin, direction, dist=500.0, ground_only=False):
    dg = bpy.context.evaluated_depsgraph_get()
    o = Vector(origin); dvec = Vector(direction).normalized()
    for _ in range(6):
        hit, loc, nrm, idx, obj, mx = bpy.context.scene.ray_cast(dg, o, dvec, distance=dist)
        if not hit:
            return None, None
        if not ground_only or obj.name in GROUND or not GROUND:
            return loc, obj
        o = loc + dvec * 0.01
    return None, None


def floor_z(x, y, from_z, ground_only=True):
    loc, obj = raycast((x, y, from_z), (0, 0, -1), 1000, ground_only)
    return loc.z if loc is not None else 0.0


def entity_size(e):
    base = {"person": 1.75, "dog": 0.6, "cat": 0.3, "horse": 1.6, "bear": 1.1, "wolf": 0.8, "lion": 1.0, "deer": 1.2, "cow": 1.4,
            "car": 1.5, "bus": 3.0, "boat": 0.8, "plane": 6, "train": 3.9, "tree": 7, "house_ext": 5.5, "pyramid": 48, "table": 0.8,
            "cake": 0.6, "clock": 0.32, "door": 2.2, "fish": 0.3, "bird": 0.3, "bed": 0.6, "sofa": 0.9, "piano": 1.25}
    k = "person" if e["kind"] == "person" else e["what"]
    return base.get(k, 0.6) * e.get("scale", 1.0)


def build_entities(shot, frame_cam, room, held):
    """Place every entity relative to the camera. Returns {entity id: [objects]}, primary world point."""
    loc, tgt = Vector(frame_cam[0]), Vector(frame_cam[1])
    F = (tgt - loc); F.z = 0
    F = F.normalized() if F.length > 1e-6 else Vector((0, 1, 0))
    Rt = F.cross(Vector((0, 0, 1))).normalized()
    indoor = shot["indoor"]
    probe_z = loc.z + (0.3 if indoor else 0)
    hit, _ = raycast(loc, F, 400)
    max_d = (hit - loc).length if hit is not None else 80.0
    if not indoor:
        max_d = min(max_d, 80.0)
    facing_cam = math.atan2(-F.x, F.y) + math.pi    # local -Y toward the camera
    facing_cam = math.atan2(F.x, -F.y) * -1
    yaw_to_cam = lambda p: math.atan2((loc - p).x, -(loc - p).y)
    out, primary_pt = {}, None
    ents = sorted(shot["entities"], key=lambda e: (e.get("on") is not None, e["what"] in SMALL_PROPS, not e.get("primary")))
    placed = {}
    lateral_slots = [0.0, -0.55, 0.55, -0.9, 0.9, -0.3, 0.3]
    slot_i = 0
    view = shot["camera"].get("view", "pov")
    for e in ents:
        eid, what = e["id"], e["what"]
        size = entity_size(e)
        n = max(1, int(e.get("count", 1)))
        objs_before = set(bpy.data.objects.keys())
        anchor = None
        if what == "door" and shot["place"] == "hallway" and e.get("relation") == "far":
            continue          # the hallway's own end door, with light under it, is this door
        if what in CELESTIAL:
            if what == "moon" and shot["place"] == "beach" or what == "stars" and shot["place"] in ("beach",):
                continue     # the template already has its moon and stars (and reads "huge" from the text)
            if what == "stars":
                if not shot["indoor"]:
                    _stars_overlay()
                continue
            r = {"moon": 18, "sun": 30, "earth": 380}[what] * e.get("scale", 1.0)
            dist = {"moon": 900, "sun": 2000, "earth": 900}[what]
            el = {"moon": 0.16, "sun": 0.08, "earth": -0.75}[what]
            p = loc + F * dist * math.cos(el) + Rt * dist * 0.12 + Vector((0, 0, dist * math.sin(el)))
            rt, _ = prop(what, tuple(p), 0, r, e.get("colour"), name=eid)
            anchor = p
        elif e.get("relation") == "in_hands" or what == "hands":
            anchor = _hands(loc, F, Rt, eid) if what == "hands" else placed.get("__hands")
            if what == "hands":
                placed["__hands"] = anchor
            else:
                if anchor is None:
                    anchor = _hands(loc, F, Rt, eid + "_h"); placed["__hands"] = anchor
                rt, _ = prop(what, tuple(anchor), 0, e.get("scale", 1.0), e.get("colour"), name=eid, count=n)
                if any(ev["kind"] == "fall_out" for ev in shot["events"]):
                    _falling_into(rt, anchor)
        elif what == "shelf" and held.get("shelves"):
            anchor = None        # the aisle already has shelves; the dream's shelves are those
        elif e.get("on") and e["on"] in placed and placed[e["on"]].get("tops"):
            sup = placed[e["on"]]
            tops = sup["tops"]
            for k in range(n):
                tx, ty, tz, sx_, sy_, yaw = tops[k % len(tops)]
                jx, jy = R.uniform(-sx_, sx_), R.uniform(-sy_, sy_)
                p = Vector((tx, ty, tz)) + Vector((math.cos(yaw), math.sin(yaw), 0)) * jx + Vector((-math.sin(yaw), math.cos(yaw), 0)) * jy
                _make(e, p, yaw + (math.pi if what == "clock" else 0) + (0 if what != "clock" else 0), f"{eid}_{k}", k)
            anchor = Vector(tops[0][:3])
        elif e.get("on") and e["on"] in placed:
            sup = placed[e["on"]]
            rel = e.get("relation") or "on"
            c = sup["center"]
            for k in range(n):
                if rel == "around":
                    a = k / n * 6.28 + 0.4
                    p = c + Vector((math.cos(a), math.sin(a), 0)) * (sup["radius"] + 0.6)
                    p.z = floor_z(p.x, p.y, probe_z)
                    if e["kind"] == "animal" and what == "fish":
                        p.z += 0.7 + 0.3 * math.sin(k)
                elif rel == "under":
                    p = c + Vector((R.uniform(-0.3, 0.3), R.uniform(-0.2, 0.2), 0)); p.z = floor_z(p.x, p.y, 0.3)
                elif rel == "beside":
                    p = c + Rt * (sup["radius"] + 0.5 + k * 0.6); p.z = floor_z(p.x, p.y, probe_z)
                else:
                    p = c + Vector((R.uniform(-0.3, 0.3), R.uniform(-0.2, 0.2), sup["top"]))
                _make(e, p, yaw_to_cam(p), f"{eid}_{k}", k)
            anchor = c
        elif what in SMALL_PROPS and _surface(placed, held):
            sup = _surface(placed, held)
            for k in range(n):
                tx, ty, tz, sx_, sy_, yaw = sup[k % len(sup)]
                p = Vector((tx + R.uniform(-sx_, sx_) * 0.6, ty + R.uniform(-sy_, sy_) * 0.6, tz))
                _make(e, p, yaw_to_cam(p), f"{eid}_{k}" if n > 1 else eid, k)
            anchor = Vector(sup[0][:3])
        else:
            # free placement in front of the camera
            if e.get("relation") == "far":
                dist = max_d * 0.8 if indoor else min(max_d * 0.85, 35)
            elif e.get("primary"):
                dist = min(max(2.6, size * 2.2 + 1.2), max_d * 0.6)
            else:
                dist = min(max(3.0, size * 2.5 + 2.0 + slot_i * 0.8), max_d * 0.75)
            if what == "bird":
                dist = 25 if not indoor else max_d * 0.6
            if view == "look_back" and e.get("relation") == "behind_dreamer":
                dist = min(9.0, max_d * 0.7)
            lat = 0.0 if e.get("primary") else lateral_slots[min(slot_i + 1, len(lateral_slots) - 1)]
            if not e.get("primary"):
                slot_i += 1
            half_w = dist * 0.55
            off = lat * half_w
            mid = loc + F * dist
            if indoor or shot["place"] in ("hallway", "station", "street", "flooded_city"):
                hit_s, _ = raycast(mid, Rt * (1 if off >= 0 else -1), 60)
                room = (hit_s - mid).length - 0.45 if hit_s is not None else abs(off)
                off = math.copysign(min(abs(off), max(0.0, room)), off)
            base = mid + Rt * off
            for k in range(n):
                if n > 1:
                    if e["kind"] == "person":
                        p = base + Rt * (k - (n - 1) / 2) * 0.95 + F * ((k % 2) * 0.9 + R.uniform(-0.3, 0.3))
                    elif what == "pyramid":
                        p = loc + F * (260 + k * 90) + Rt * (k - (n - 1) / 2) * 150
                    elif what == "bird":
                        p = base + Rt * R.uniform(-8, 8) + F * R.uniform(-5, 5)
                    else:
                        p = base + Rt * (k - (n - 1) / 2) * max(0.6, size * 1.1) + F * (k % 2) * size * 0.6
                else:
                    p = base.copy()
                    if what == "pyramid":
                        p = loc + F * 260
                if what == "bird":
                    p.z = loc.z + R.uniform(2.5, 6) if not indoor else 2.0
                elif what == "fish" and not indoor:
                    p.z = loc.z + R.uniform(-0.5, 0.8)
                elif what == "fish":
                    p.z = floor_z(p.x, p.y, probe_z) + R.uniform(0.6, 1.4)
                elif held.get("no_ground"):
                    p.z = loc.z - 1.75
                else:
                    p.z = floor_z(p.x, p.y, probe_z + (60 if not indoor else 0))
                if "floating" in e.get("state", []):
                    p.z += 0.8
                yaw = yaw_to_cam(p)
                if e.get("action") in ("walk", "run", "chase") and e.get("target") != "dreamer" and view != "look_back":
                    yaw += math.pi / 2 * (1 if lat <= 0 else -1)
                if what in ("car", "bus", "boat", "bicycle") and view == "follow":
                    yaw = math.atan2(F.x, -F.y) * -1 + math.pi
                    yaw = math.atan2(-F.x, F.y)
                _make(e, p, yaw, f"{eid}_{k}" if n > 1 else eid, k)
            anchor = base
        new = [bpy.data.objects[nm] for nm in set(bpy.data.objects.keys()) - objs_before]
        meshes = [o for o in new if o.type == "MESH" and not o.hide_render]
        out[eid] = meshes
        info = _bounds(meshes)
        if info:
            placed[eid] = dict(info, what=what)
            if "on_fire" in e.get("state", []):
                _fire((info["center"].x, info["center"].y, info["top"]), max(0.35, min(2.5, info["radius"] * 1.2)), eid + "_fire")
            if e.get("what") in ("shelf",) and info:
                pass
        if what == "shelf" and eid in placed:
            placed[eid]["tops"] = _shelf_tops(new)
        elif what in ("table", "desk", "counter", "bed") and info and eid in placed:
            placed[eid]["tops"] = [(info["center"].x, info["center"].y, info["top"], info["sx"] * 0.35, info["sy"] * 0.3, 0.0)]
        if e.get("primary") and anchor is not None:
            primary_pt = Vector(info["center"]) + Vector((0, 0, 0)) if info else anchor
    # props already in the room that the dream names ("all the shelves were full of clocks")
    for e in shot["entities"]:
        if e.get("on") and e["on"] not in placed:
            sup_e = next((x for x in shot["entities"] if x["id"] == e["on"]), None)
            if sup_e and sup_e["what"] == "shelf" and held.get("shelves"):
                _fill_shelves(e, held["shelves"], out)
    return out, primary_pt


SMALL_PROPS = {"plate", "cup", "book", "phone", "cake", "candle", "key", "clock", "flower", "tv", "ball"}


def _surface(placed, held):
    for v in placed.values():
        if v.get("tops") and v.get("what") in ("table", "desk", "counter"):
            return v["tops"]
    for k in ("table", "counter", "desk"):
        if k in held:
            info = _bounds(objects_under(held[k]))
            if info:
                return [(info["center"].x, info["center"].y, info["top"], info["sx"] * 0.35, info["sy"] * 0.3, 0.0)]
    return None


def _shelf_tops(objs):
    roots = [o for o in objs if o.type == "EMPTY" and "shelf_levels" in o.keys()]
    tops = []
    for r_ in roots:
        for lv in r_["shelf_levels"]:
            p = r_.matrix_world @ Vector((0, 0, lv))
            tops.append((p.x, p.y, p.z, 0.8, 0.1, r_.rotation_euler.z))
    return tops


def _fill_shelves(e, shelves, out):
    objs_before = set(bpy.data.objects.keys())
    k = 0
    for r_ in shelves[:5] + shelves[11:16]:          # the near shelves on both sides; fog hides the rest
        for lv in r_["shelf_levels"][1:]:
            for j in range(4):
                p = r_.matrix_world @ Vector((-0.65 + j * 0.43, 0.05, lv))
                _make(e, p, r_.rotation_euler.z + math.pi, f"{e['id']}_{k}", k); k += 1
    new = [bpy.data.objects[nm] for nm in set(bpy.data.objects.keys()) - objs_before]
    out[e["id"]] = out.get(e["id"], []) + [o for o in new if o.type == "MESH"]


ROOM_H = [None]


def _make(e, p, yaw, name, k):
    seed = sum(map(ord, name)) * 7 % 10000
    if e["kind"] == "person" and ROOM_H[0] and 1.75 * e.get("scale", 1.0) > ROOM_H[0] - 0.25:
        e = dict(e, scale=(ROOM_H[0] - 0.25) / 1.75)        # a giant indoors stoops under the ceiling
    if e["kind"] == "person":
        act = e.get("action") or "stand"
        root, j = person(tuple(p), yaw, 1.75 * min(e.get("scale", 1.0), 1.6), body=_body(e), age=_age(e), garment=e.get("garment"),
                         colour=e.get("colour"), action=act, head=e.get("head"), minor=e.get("minor", False), name=name, seed=seed)
        if e.get("scale", 1.0) > 1.6:
            root.scale = (e["scale"] / 1.6,) * 3
        return root
    if e["kind"] == "animal":
        return animal(tuple(p), e["what"], yaw, e.get("scale", 1.0), e.get("colour"), e.get("action"), name=name, seed=seed)
    root, top = prop(e["what"], tuple(p), yaw, e.get("scale", 1.0), e.get("colour"), name=name, count=e.get("count", 1))
    if "floating" in e.get("state", []):
        ph = R.uniform(0, 6)
        ANIMATORS.append(lambda t, i, o=root, z=p.z, ph=ph: (setattr(o.location, "z", z + 0.08 * math.sin(i * 0.35 + ph)),
                                                            setattr(o.rotation_euler, "x", 0.15 * math.sin(i * 0.2 + ph))))
    if "upside_down" in e.get("state", []):
        root.rotation_euler.x = math.pi; root.location.z += top
    if "glowing" in e.get("state", []):
        point_light((p.x, p.y, p.z + max(top, 0.3)), 80, col(e.get("colour"), (1, 0.85, 0.6)), 0.3)
    return root


def _body(e):
    from .literal import PEOPLE
    b = PEOPLE.get(e["what"], {}).get("body", "any")
    if e.get("garment") == "dress":
        return "woman"
    return b


def _age(e):
    from .literal import PEOPLE
    return PEOPLE.get(e["what"], {}).get("age", "adult")


def _bounds(meshes):
    if not meshes:
        return None
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    c = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)))
    return dict(center=c, top=max(zs), radius=max(max(xs) - min(xs), max(ys) - min(ys)) / 2, sx=(max(xs) - min(xs)) / 2,
                sy=(max(ys) - min(ys)) / 2, mid=Vector((c.x, c.y, (min(zs) + max(zs)) / 2)))


def _hands(loc, F, Rt, name):
    """The dreamer's own cupped hands at the bottom of the frame."""
    skin = mat(f"{name}_skin", (0.62, 0.42, 0.32), 0.55, subsurface=0.08)
    c = loc + F * 0.55 - Vector((0, 0, 0.17))
    yaw = math.atan2(-F.x, F.y)
    before = set(bpy.data.objects.keys())
    for sx in (-1, 1):
        p = c + Rt * sx * 0.06
        sphere(tuple(p), 0.05, skin, scale=(0.85, 1.1, 0.3))                       # palm, cupped upward
        for k in range(4):                                                          # fingers curling up at the far edge
            fp = p + F * 0.075 + Rt * sx * (k - 1.5) * 0.017 + Vector((0, 0, 0.012))
            cyl(tuple(fp), 0.009, 0.06, skin, rot=(math.radians(-60), 0, yaw))
        cyl(tuple(p + Rt * sx * 0.05 + Vector((0, 0, 0.01))), 0.011, 0.05, skin, rot=(0, math.radians(sx * 50), yaw))  # thumb
        cyl(tuple(p - F * 0.2 - Vector((0, 0, 0.07))), 0.033, 0.36, mat(f"{name}_sleeve{sx}", (0.25, 0.27, 0.32), 0.8),
            rot=(math.radians(72), 0, yaw))
    HANDS.extend(bpy.data.objects[n] for n in set(bpy.data.objects.keys()) - before)
    return c + Vector((0, 0, 0.02))


HANDS = []          # objects that move with the camera (the dreamer's hands and what falls into them)
FALLING = []        # (root, start, anchor) in world space at the frame the layout was solved for


def _falling_into(root, anchor):
    FALLING.append((root, anchor + Vector((0, 0.05, 0.35)), anchor.copy()))


def _stars_overlay():
    try:
        _stars()
    except Exception:
        pass


# ------------------------------------------------------------------ camera
def camera_path(shot, dims, template_path=None):
    """Start/end camera (loc, target), lens and shake from the dreamer's action and the place."""
    view = shot["camera"].get("view", "pov")
    act = shot["dreamer"].get("action")
    if template_path:
        p = dict(template_path)
        if view in ("pov_seated",):
            p["start"] = ((p["start"][0][0], p["start"][0][1], p["start"][0][2] - 0.45), p["start"][1])
            p["end"] = ((p["end"][0][0], p["end"][0][1], p["end"][0][2] - 0.45), p["end"][1])
        if act == "run":
            p["shake"] = 2.0
        if act in ("stand", "watch", "reach") and view not in ("look_back",):
            s0, e0 = Vector(p["start"][0]), Vector(p["end"][0])
            p["end"] = (tuple(s0.lerp(e0, 0.35)), p["end"][1])
        if view == "look_back":
            s0, e0 = p["start"], p["end"]
            back = lambda c: (c[0], tuple(Vector(c[0]) * 2 - Vector(c[1])))
            p = dict(p, start=back(e0), end=back(s0))
        return p
    d = dims.get("d", 30)
    eye = 1.62
    if view == "pov_seated":
        eye = 1.15
    if view == "pov_low":
        eye = 0.8
    if shot["place"] == "lift":
        return dict(start=((0.25, 0.12, 1.6), (0, d, 1.75)), end=((0.25, 0.14, 1.62), (0, d, 1.8)), lens=16, shake=0.3)
    if shot["place"] == "classroom":
        return dict(start=((0.9, 0.9, eye), (-0.5, d, 1.5)), end=((0.9, 1.05, eye), (-0.6, d, 1.5)), lens=24, shake=0.3)
    if shot["place"] in ("plane_cabin", "train_car"):
        return dict(start=((0.3, 0.6, eye), (0.0, d, 1.25)), end=((0.3, 0.9, eye), (0.0, d, 1.25)), lens=22, shake=0.5)
    if shot["indoor"]:
        start_y = 0.35
        move = {"walk": 1.6, "run": 3.0, "stand": 0.35, "reach": 1.2}.get(act, 0.5)
        lens = 22 if dims.get("w", 5) < 6 else 26
        return dict(start=((0.0, start_y, eye), (0, d, 1.2)), end=((0.0, min(start_y + move, d * 0.4), eye), (0.05, d, 1.2)), lens=lens, shake=0.6 if act != "run" else 2.0)
    if shot["place"] == "space":
        return dict(start=((0, 0, 0), (0, 100, -30)), end=((0.5, 3, 0), (0, 100, -32)), lens=26, shake=0.3)
    if shot["place"] == "sky" or view == "fly":
        return dict(start=((0, -40, 30), (0, 200, -100)), end=((0, 10, 28), (0, 260, -100)), lens=28, shake=0.6)
    if view == "follow":
        return dict(start=((0, -9, 3.2), (0, 20, 0.8)), end=((0, -9, 3.2), (0, 20, 0.8)), lens=30, shake=0.4, follow=True)
    move = {"walk": 4, "run": 9, "stand": 1.0, "swim": 3}.get(act, 1.5)
    return dict(start=((0, 0, eye), (0, 60, 1.4)), end=((0, move, eye), (0.3, 60 + move, 1.4)), lens=30, shake=0.6 if act != "run" else 2.0)


# ------------------------------------------------------------------ main
def build(shot, seed=0):
    global R
    R = random.Random(seed)
    S.R = random.Random(seed)
    S.reset()
    GROUND.clear(); ANIMATORS.clear(); ROOM_H[0] = None; HANDS.clear(); FALLING.clear()
    place = shot["place"]
    from .literal import PLACES
    base = PLACES.get(place, {}).get("base", "land")
    template_path, held, dims = None, {}, {}
    if base == "template":
        template_path = build_template(place, shot)
        dims = dict(d=60)
    elif base == "room":
        held, dims = build_room(place, shot)
        ROOM_H[0] = dims["h"]
    else:
        held, dims = build_land(place, shot)
    place_objs = [o for o in bpy.data.objects if o.parent is None]
    path = camera_path(shot, dims, template_path)
    frame_cam = (path["end"][0], path["end"][1]) if not template_path else (
        tuple(Vector(path["start"][0]).lerp(Vector(path["end"][0]), 0.6)), path["end"][1])
    # the dreamer's company and vehicle
    ents, primary = build_entities(shot, frame_cam, dims, held)
    _vehicle_ride(shot, ents, path)
    _events(shot, path, dims)
    if path.get("stretch"):
        c0, t0 = Vector(path["start"][0]), Vector(path["start"][1])
        f = t0 - c0; f.z = 0; f.normalize()
        pr = empty("place_root", loc=(c0.x, c0.y, 0), rot=(0, 0, math.atan2(-f.x, f.y)))
        bpy.context.view_layer.update()
        inv = pr.matrix_world.inverted()
        for o in place_objs:
            mw = o.matrix_world.copy()
            o.parent = pr; o.matrix_parent_inverse = inv
            o.matrix_world = mw
        ANIMATORS.append(lambda t, i, o=pr, k=path["stretch"]: setattr(o, "scale", (1, 1 + 1.4 * k * (0.5 - 0.5 * math.cos(math.pi * t)), 1)))
    _weather(shot, frame_cam)
    path["frame_cam"] = frame_cam
    if primary is not None:
        path["subject"] = tuple(primary) if not hasattr(primary, "to_tuple") else primary.to_tuple()
        if path.get("follow"):
            pass
        elif not template_path:
            # aim slightly toward what the dream is about
            for k in ("start", "end"):
                c, t = path[k]
                t2 = Vector(t).lerp(Vector(primary) + Vector((0, 0, 0.9)), 0.55)
                path[k] = (c, tuple(t2))
        _coverage(shot, path, Vector(primary), dims, template_path)
    return path, ents


def _coverage(shot, path, subject, dims, template_path):
    """Film coverage: when several shots happen in the same place, later ones cut in closer or to a side angle
    on what the shot is about, instead of repeating the same frame."""
    cut = int(shot.get("camera", {}).get("cut", 0) or 0)
    view = shot["camera"].get("view", "pov")
    if not cut or path.get("follow") or view in ("fall", "fly", "look_back") or shot["place"] in ("lift", "space"):
        return
    aim = subject + Vector((0, 0, 0.9))
    half_w = (dims.get("w", 0) / 2 - 0.5) if dims.get("w") else None
    for k in ("start", "end"):
        c, t = Vector(path[k][0]), Vector(path[k][1])
        to = aim - c; to.z = 0
        dist = to.length
        if dist < 1.0:
            continue
        if cut % 2 == 1 or template_path:                  # closer
            c2 = c + to.normalized() * min(dist * (0.3 if template_path else 0.45), dist - 1.2)
        else:                                                # side angle
            side = to.normalized().cross(Vector((0, 0, 1))) * min(1.6, dist * 0.3) * (1 if cut % 4 == 2 else -1)
            c2 = c + side + to.normalized() * min(dist * 0.2, 1.5)
        c2.z = c.z
        if half_w is not None:
            c2.x = max(-half_w, min(half_w, c2.x))
        path[k] = (tuple(c2), tuple(t.lerp(aim, 0.85)))
    if cut % 2 == 1 and not template_path:
        path["lens"] = round(path.get("lens", 30) * 1.25, 1)


def _vehicle_ride(shot, ents, path):
    vid = shot["dreamer"].get("vehicle")
    if not vid or vid not in ents or not ents[vid]:
        return
    roots = {o.parent for o in ents[vid] if o.parent is not None}
    root = next((r_ for r_ in roots if r_ is not None and r_.parent is None), None)
    if root is None:
        return
    # the dreamer sits in the vehicle (seen from behind), with whoever came along
    seats = list(root.get("seat_offsets", [(0, 0, 0.4)]))
    riders = [("dreamer", None)] + [(pid, next((e for e in shot["entities"] if e["id"] == pid), None)) for pid in shot["dreamer"].get("with_", [])]
    for k, (pid, e) in enumerate(riders[:len(seats)]):
        sx, sy, sz = seats[k]
        p = root.matrix_world @ Vector((sx, sy, sz))
        if e and pid in ents:
            for o in ents[pid]:
                o.hide_render = True
        rt, j = person(tuple(p), root.rotation_euler.z, 1.7, body=_body(e) if e else "any", garment=e.get("garment") if e else None,
                       colour=e.get("colour") if e else None, action="drive" if k == 0 else "sit", name=f"rider{k}", seed=11 + k)
        rt.parent = root; rt.matrix_parent_inverse = root.matrix_world.inverted()
        if e is not None:
            ents.setdefault(pid, [])
            ents[pid] = [o for o in rt.children_recursive if o.type == "MESH"]
    # vehicle and camera travel together
    if path.get("follow"):
        p0 = root.location.copy()
        fwd = Vector((0, -1, 0)); fwd.rotate(Euler((0, 0, root.rotation_euler.z)))
        cam_off = Vector((0, 9.0, 3.0)); cam_off.rotate(Euler((0, 0, root.rotation_euler.z)))
        travel = 14.0
        path["start"] = (tuple(p0 + cam_off), tuple(p0 + fwd * 12 + Vector((0, 0, 0.8))))
        path["end"] = (tuple(p0 + cam_off + fwd * travel), tuple(p0 + fwd * (12 + travel) + Vector((0, 0, 0.8))))
        ANIMATORS.append(lambda t, i, o=root, p0=p0: setattr(o, "location", tuple(p0 + fwd * travel * (0.5 - 0.5 * math.cos(math.pi * t)))))
        path["subject"] = tuple(p0)


def _events(shot, path, dims):
    for ev in shot["events"]:
        if ev["kind"] == "stretch":
            # the place itself stretches away from the camera along the view; people and things stay where they were
            path["stretch"] = 1.0
        elif ev["kind"] == "open_into":
            # we are still standing in the lift (or doorway) we came from; its doors have slid open onto this place
            (c0, t0) = path["start"]
            c = Vector(c0); f = (Vector(t0) - c); f.z = 0; f.normalize()
            rt = f.cross(Vector((0, 0, 1))).normalized()
            st = mat("liftsteel", (0.55, 0.55, 0.57), 0.25, metal=1)
            fr = c + f * 1.3
            yaw = math.atan2(-f.x, f.y)
            for sx in (-1, 1):
                box(tuple(fr + rt * sx * 1.25 - Vector((0, 0, c.z - 1.1))), (0.85, 0.06, 2.3), st, rot=(0, 0, yaw))
                box(tuple(c + rt * sx * 0.95 + f * 0.4 - Vector((0, 0, c.z - 1.2))), (0.05, 1.9, 2.5), st, rot=(0, 0, yaw))
            box(tuple(fr - Vector((0, 0, c.z - 2.35))), (3.4, 0.1, 0.3), st, rot=(0, 0, yaw))
            box(tuple(c + f * 0.4 - Vector((0, 0, c.z + 0.02))), (1.9, 2.0, 0.04), st, rot=(0, 0, yaw))
            box(tuple(c + f * 0.4 + Vector((0, 0, 2.45 - c.z))), (1.9, 2.0, 0.04), mat("liftceil", (0.8, 0.8, 0.8), 0.5), rot=(0, 0, yaw))
            point_light(tuple(c + f * 0.3 + Vector((0, 0, 2.3 - c.z))), 25, (1, 0.9, 0.8), 0.2)
            path["lens"] = 20
        elif ev["kind"] == "fill":
            liquid = (ev.get("args") or ["water"])[0]
            w, d = dims.get("w", 30), dims.get("d", 30)
            m = mat("fill", (0.08, 0.25, 0.3) if liquid == "water" else (0.2, 0.2, 0.2), 0.02, transmission=0.85 if liquid == "water" else 0.0, ior=1.33)
            o = plane((0, d / 2, 0.02), (w, d), m)
            o.name = "fill_surface"
            ANIMATORS.append(lambda t, i, o=o: setattr(o.location, "z", 0.02 + 1.15 * t))
        elif ev["kind"] == "flooded":
            w, d = dims.get("w", 30), dims.get("d", 30)
            m = mat("fill", (0.08, 0.25, 0.3), 0.02, transmission=0.85, ior=1.33)
            o = plane((0, d / 2, 0.95 if dims.get("h") else 0.4), (w, d), m)
            o.name = "flood_surface"


def _weather(shot, frame_cam):
    if "rain" in shot.get("weather", []) and shot["place"] != "street":
        loc, tgt = Vector(frame_cam[0]), Vector(frame_cam[1])
        F = (tgt - loc).normalized()
        m = mat("rainstreak", (0.8, 0.85, 0.9), 0.1, emit=(0.7, 0.75, 0.8), strength=0.4)
        root = empty("rain")
        for k in range(400):
            p = loc + F * R.uniform(1, 25) + Vector((R.uniform(-10, 10), R.uniform(-3, 3), R.uniform(-1, 8)))
            child(cyl((0, 0, 0), 0.004, 0.45, m, verts=4), root, tuple(p))
        ANIMATORS.append(lambda t, i, o=root: setattr(o.location, "z", -((i * 1.3) % 3.0)))


def project_box(cam, meshes):
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    xs, ys = [], []
    for o in meshes:
        if o.hide_render:
            continue
        for c in o.bound_box:
            v = world_to_camera_view(sc, cam, o.matrix_world @ Vector(c))
            if v.z > 0:
                xs.append(v.x); ys.append(1 - v.y)
    if not xs:
        return None
    x0, x1, y0, y1 = max(0, min(xs)), min(1, max(xs)), max(0, min(ys)), min(1, max(ys))
    if x1 <= x0 or y1 <= y0:
        return None
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def render(shot, outdir, frames=12, res=(960, 540), samples=32, seed=0, still=False):
    path, ents = build(shot, seed)
    cam = camera(path.get("lens", 30))
    if HANDS or FALLING:      # the hands ride with the camera: pin them in camera space at the layout pose
        look_at(cam, path["frame_cam"][0], path["frame_cam"][1], 0)
        bpy.context.view_layer.update()
        inv = cam.matrix_world.inverted()
        for o in HANDS:
            mw = o.matrix_world.copy(); o.parent = cam; o.matrix_parent_inverse = inv; o.matrix_world = mw
        for root, a, b in FALLING:
            la, lb = inv @ a, inv @ b
            root.parent = cam; root.matrix_parent_inverse.identity(); root.location = la
            ANIMATORS.append(lambda t, i, o=root, la=la, lb=lb: setattr(o, "location", tuple(la.lerp(lb, min(1.0, (t * 1.6) ** 2)))))
    S.setup_render(res, samples)
    S.DEPTH_MAT = S.depth_override()
    sc = bpy.context.scene
    tod = shot["time_of_day"]
    from .literal import PLACES
    base = PLACES.get(shot["place"], {}).get("base")
    exp = {"night": 0.6, "dusk": -0.3, "dawn": -0.3, "day": -1.3}.get(tod, 0)
    if base == "template":
        exp += {"hallway": 0.6, "flooded_city": 0.3, "beach": 0.8, "clouds": -0.6, "field": -0.5, "street": 0.3}.get(shot["place"], 0.0)
    elif base == "room":
        exp = {"night": 0.0, "day": -0.9, "dusk": -0.4, "dawn": -0.4}.get(tod, 0.0) + (0.6 if shot["place"] in ("great_hall", "restaurant") else 0) \
            - (0.5 if shot["place"] in ("shop", "lift", "hospital", "office", "plane_cabin") else 0)
    elif shot.get("sky_colour"):
        exp = -0.2
    elif tod == "day":
        exp = -3.2
    elif shot["place"] == "space":
        exp = 0.0
    sc.view_settings.exposure = exp
    os.makedirs(outdir, exist_ok=True)
    meta = dict(camera={k: v for k, v in path.items() if k != "subject"}, subject=path.get("subject"), frames=[],
                entities={eid: dict(what=next((e["what"] for e in shot["entities"] if e["id"] == eid), "?"),
                                    primary=next((e.get("primary", False) for e in shot["entities"] if e["id"] == eid), False),
                                    minor=next((e.get("minor", False) for e in shot["entities"] if e["id"] == eid), False),
                                    kind=next((e["kind"] for e in shot["entities"] if e["id"] == eid), "?"))
                          for eid in ents})
    rng = [frames // 2] if still else range(frames)
    for i in rng:
        t = i / max(frames - 1, 1)
        for f in ANIMATORS:
            try:
                f(t, i)
            except Exception as ex:      # an animation hiccup must never stop a render
                print("animator:", ex, file=sys.stderr)
        loc, tgt, roll = S.path_at(path, t, i)
        roll += math.radians(shot.get("camera", {}).get("tilt", 0.0)) * (0.5 - 0.5 * math.cos(math.pi * t))   # stage 2: the horizon leans
        look_at(cam, loc, tgt, roll)
        if path.get("dolly_zoom"):
            a, b = path["dolly_zoom"]
            e_ = 0.5 - 0.5 * math.cos(math.pi * t)
            cam.data.lens = a + (b - a) * e_
        bpy.context.view_layer.update()
        boxes = {eid: project_box(cam, objs) for eid, objs in ents.items()}
        focus = S.subject_on_screen(cam, path["subject"]) if path.get("subject") else None
        prim = next((eid for eid, m in meta["entities"].items() if m["primary"]), None)
        if prim and boxes.get(prim):
            b = boxes[prim]; focus = [round((b[0] + b[2]) / 2, 4), round((b[1] + b[3]) / 2, 4)]
        base_p = os.path.join(outdir, f"f{(i if not still else 0):03d}")
        t0 = time.time()
        bpy.ops.render.render(write_still=False)
        img = bpy.data.images["Render Result"]
        sc.render.image_settings.media_type = "IMAGE"
        sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_depth = "16"
        img.save_render(base_p + ".png", scene=sc)
        S.render_depth(sc, base_p + "_depth.exr", samples)
        S._exr(sc)
        meta["frames"].append(dict(i=i, seconds=round(time.time() - t0, 1), focus=focus, boxes={k: v for k, v in boxes.items() if v}))
        print(f"[{shot['place']}] frame {i + 1}/{frames} {time.time() - t0:.1f}s", flush=True)
    with open(os.path.join(outdir, "render_meta.json"), "w") as f:
        json.dump(meta, f, indent=1, default=list)
    return meta


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("shot"); ap.add_argument("outdir")
    ap.add_argument("--frames", type=int, default=12); ap.add_argument("--res", default="960x540")
    ap.add_argument("--samples", type=int, default=32); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--still", action="store_true", help="render only the middle frame (as f000)")
    a = ap.parse_args()
    shot = json.load(open(a.shot))
    render(shot, a.outdir, a.frames, tuple(int(v) for v in a.res.split("x")), a.samples, a.seed, a.still)
