# Render audit

Ten test dreams (`dreams.json`), each with a list of what the render should show (`expect`). The point is to
check that the reel shows the dream the person described before any dream-look is put on top.

| | drawn | of | |
|---|---|---|---|
| v3 (before) | 15 | 68 | all 15 in the three hand-fitted app examples; 0 of 48 in the other seven |
| v4 (three stages) | 57 | 68 | 41 of 48 in the seven plain-text dreams |

Scores are by hand, from looking at the renders (`score.json`, one 0/1 per `expect` item, in order).
v4 is scored on the stage-1 frames: what was actually drawn, before it is made strange and foggy.

`before/` has the v3 frame for each dream. `after/` has the v4 stage strip (literal, weird, dream) for each shot.

## Still missing in v4

- Hallway: the grandmother at the end of the hallway is too small to read, and there is no light under the door
  or reaching hand.
- Noir: the dreamer running (the camera walks).
- Exam: the exam paper on the desk, and the teeth falling out.
- Kitchen: the fish are there but don't swim.
- Wedding: the crowd holds a dance pose but doesn't dance.
- Plane: the landing (the cut goes straight from cabin to desert).
- Lift: the lift rising, and stars thin enough to vanish in the fog.

The figures are plain jointed mannequins; faces and real clothing are later work.

## Running it

```
python3 audit/before_render.py /tmp/before        # v3 text path, one raw frame per dream
python3 audit/show_literal.py [id ...]            # print what stage 1 reads from each dream
python3 audit/after_stills.py /tmp/after [id ...] # one stage-1 still per shot, quick
python3 audit/run_all.py /tmp/v4 [id ...]         # the full three-stage pipeline, 10 frames a shot
```

`run_all.py` reads `FRAMES`, `RES` and `SPP` from the environment (defaults 10, 960x540, 24) and runs rules-only,
so it needs no API key. On CPU a full run of all ten takes about 80 minutes.

## Long dream (v7)

`long_dream_spec.json` is a 12-part dream built by the app (school, a gym full of water, a whale, a friend turning
into a fish, a red moon over a beach, dad waving, the beach turning into a city, a dog chase, flying, grandmother's
kitchen). Since v7 every part is its own shot: `long_dream_literal.jpg` is stage 1 of each shot, `long_dream_dream.jpg`
the finished frames. Render it with
`python3 -m dreamrender.pipeline --app-spec audit/long_dream_spec.json --out /tmp/long --frames 8 --res 640x360 --samples 16 --rules-only`
(about 14 minutes on CPU). The audit scores above are from v4 and haven't been re-run under v7's per-beat shots.
