# Night Reels film maker (v10)

Free, open models only. A dream description goes in; two videos come out: **as described** (each moment as close to
the words as possible) and **dream** (the same film with the dream fog on top).

| Step | File | What it does |
|---|---|---|
| Content rules | `render/dreamrender/rating.py` | M target (AU), PG with children; a dream that puts children with sexual or violent content stops here. |
| Shots | `write_shots.py` | Qwen3-4B (open, the same file Z-Image uses as its text encoder) on llama.cpp writes a cast and one shot per moment, each with a full picture description (two pictures when something changes). The rules check every shot again: reaction cut instead of blood or death, framed out plus a comic CENSORED bar for nudity, PG wording when children appear. Falls back to the dreamer's own sentences. |
| Pictures | `make_film.py` | Z-Image-Turbo (Apache-2.0) through stable-diffusion.cpp's `sd-cli` on the CPU, 640x352, 6 steps, about 7-8 minutes a picture on 4 cores. |
| Motion | `make_film.py` | MiDaS depth, then a 2.5D camera push, pull or pan; two-picture shots dissolve from before to after. Writes `literal.mp4`. |
| Dream | `make_film.py` + `render/dreamrender/stylize.py` | Depth fog (pale when calm, black smoke when frightening), warp, bloom, grain, vignette, low frame rate, fog fades between shots. Writes `dream.mp4`. |
| Job | `run_job.py` | Reads a request, runs the steps, publishes to `renders/<id>/`, lists it in `renders/films.json` (which the app watches), posts progress on the GitHub issue. |

## The free film computer (GitHub Actions)

`.github/workflows/film.yml` runs the job on GitHub's free runners (free for public repositories). The app's
**Send to the film computer** button opens a new issue titled `Film: …` with this body, and the owner taps Create:

```
id: d_abc123
me: a man in his 40s, short brown hair          (optional)
shots: 8                                        (optional)
---
the dream, in the dreamer's words
```

Only issues opened by the repository owner start a film. The first run downloads the models (8.4 GB, from Docker Hub's
official `ai/z-image-turbo` model artifact and MiDaS's GitHub release) and builds the renderer, then caches both.
A film can also be started by hand: Actions → Film a dream → Run workflow.

Privacy: the repository is public, so a filmed dream's words and its film are public too.

## On your own computer

```sh
pip install -r film/requirements.txt
NR_MODELS=$PWD/models bash film/fetch_models.sh
export NR_MODELS=$PWD/models NR_SD_CLI=$(bash film/build_sd.sh | tail -1)
python film/run_job.py --text "I was at my old school..." --me "a man in his 40s, short brown hair"
```

The film lands in `renders/<id>/`. Nothing leaves the computer unless you add `--push`. Hand-written shot lists
(like `dreams/long_dream.json`) can be rendered directly with `python film/make_film.py film/dreams/long_dream.json`.
