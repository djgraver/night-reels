# Changelog

Night Reels versions are plain numbers: v1, v2, v3… Each version is pushed to `main`.

## v4 — 2026-11-30

- **Renders now show what you described.** The pipeline used to pick the nearest of nine hand-built places and,
  at most, add a black silhouette, so a kitchen dream came out as a forest. It now works in three explicit stages:
  1. **Literal** (`render/dreamrender/literal.py`, `compose.py`): the dream is read into shots with a place, what you
     were doing, the people (who, clothes, colour, what they were doing), animals and things (colour, size, how many,
     on fire, floating), where they are (on the table, in your hands, following you) and what happened (the hallway
     stretching, the kitchen filling with water, the bridge turning into a river). Blender builds it at real scale:
     13 kinds of room, 9 kinds of open place plus the 9 hand-built ones, posable clothed figures, 12 animals and 50+
     props, with a camera that follows what you were doing. Anything it can't draw yet is listed, not guessed.
  2. **Weird** (`weird.py`): one strangeness dial from your words bends that literal scene (things too big, repeated,
     floating, left over from the last scene, a leaning horizon, a stretching room; bending, melting, mirrored,
     smeared or doubled images), masked so the person or thing the dream is about stays readable.
  3. **Dreamlike**: the existing fog, tone, soft focus, memory colour and low frame rate, now applied to stage 2.
- **Audit.** `render/audit/` has 10 test dreams with what each one should show, before/after renders and a script
  that runs them all. Hand-scored against those lists, v3 drew 15 of 68 described elements (all of them in the three hand-fitted
  examples, none in the other seven); v4 draws 57 of 68. See `render/audit/README.md`.
- **App.** New "Strangeness" dial (`look.weird` in the dream spec). When a rendered example has a stage strip, it
  shows under the video: what you described, made strange, as remembered.
- **Example reels re-rendered** through the three stages.
- 20 new tests (67 in all).

## v3 — 2026-11-28

- **Example dreams moved out of the way.** The app now opens on an empty log and an empty journal. The three examples sit behind "Read or watch example dreams" at the bottom of the page, where you can read each one, watch its reel, or copy its words into the log.
- **Animated sky.** A windswept, eerie backdrop drifts behind the panels and wanders through seven moods (Undertow, Pale hour, Rose static, Salt wind, Moth ash, Violet hush, Blush dawn), about a minute each with a slow blend between them. Panels are frosted so text stays readable. With reduced motion turned on, the sky is a still picture that changes mood every couple of minutes.
- **Installable app (PWA).** `manifest.webmanifest`, icons in `icons/`, and a service worker (`sw.js`) that keeps the app shell, posters and fonts available offline. Everything uses relative paths, so it installs from the GitHub Pages subpath.

## v2 — 2026-11-26

- The app is now the site: `app/dream-log.html` moved to `index.html` at the repo root, so the GitHub Pages URL opens the app.
- Example clips and posters for the three example dreams ship in `renders/`, so "Rendered video" works on Pages.
- Page title and header now say Night Reels.

## v1 — 2026-11-25

First commit of everything built so far.

- **App** (`app/dream-log.html`): single-page dream journal. Type or speak a dream, get a dream spec, an in-browser fog
  preview, a People panel for your own photo and people you know, and a "does this feel like your dream?" check.
  Storage is deliberately in-memory only until tests with real people.
- **Dream spec v1** (`docs/dream-spec.md`): the hand-off from the app to the renderer (look, scenes, people, content rating).
- **Render pipeline** (`render/`): text or app spec → procedural Blender scenes → depth-aware dream fog → low-fps clip.
  Fog amount, fog tone (pale to black) and fog that shifts mid-dream.
- **Content rating** (`render/dreamrender/rating.py`, `mitigate.py`, `CONTENT_POLICY.md`): Australian M target,
  PG with children, abort on any child-related sexual or violent content; censor bars, reaction-face cuts and fog veils.
  47 tests.
- **Faces prototype** (`render/dreamrender/faces.py`): known / different-face / unclear / obscured identity states from one photo.
- **Research** (`research/dream-look/`): the reference dream-look renderer behind the clarity dial.
