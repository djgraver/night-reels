# Changelog

Night Reels versions are plain numbers: v1, v2, v3… Each version is pushed to `main`.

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
