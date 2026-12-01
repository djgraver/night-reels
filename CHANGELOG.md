# Changelog

Night Reels versions are plain numbers: v1, v2, v3… Each version is pushed to `main`.

## v7 — 2026-12-01

- **The whole dream is rendered, like a film.** The renderer used to make at most four shots and squash everything that
  happened in one place into a single shot, so most of a long dream never made it into the reel. Now every beat of the
  description is its own shot, in order: each sentence, each "then" or "suddenly", each change of place, each "turned
  into". A 12-part test dream (school, gym full of water, a whale, a friend turning into a fish, a red moon over a
  beach, dad waving, the beach turning into a city, a dog chase, flying, grandmother's kitchen) now renders as 12 shots.
- **Continuity between shots.** People and things stay in the room from one shot to the next ("mum" is still at the
  counter when the kitchen floods), "he" and "she" point back to the right person ("he looked up and waved at me" is
  dad waving), "we" brings your company along, and you keep doing what you were doing (still running, still seated)
  until the dream says otherwise. A cut to a new place leaves the old room behind. A room that floods stays flooded,
  and someone who "turned into a fish" is the fish from then on.
- "The moon was red" (a colour said after the thing) now colours it.
- **Camera coverage.** Later shots in the same place cut in closer, or to a side angle, on what the shot is about,
  instead of repeating the same frame.
- Up to 12 shots per dream; past that, the shortest neighbouring beats share a shot, so nothing is dropped. The app's
  own scene split now allows 12 scenes too (it used to fold everything after the fourth into the last one).
- Content mitigations (censor bars, cut-aways) follow each shot back to the app scene it came from.
- 5 new tests (72 in all). Service worker cache is now `night-reels-v7`.

## v6 — 2026-12-01

- **You can see what it's doing.** After "Visualise this dream" a status card sits above the player with every step, a progress bar and the time left: reading what you wrote, checking who was there, then the three render stages (what you described, made strange, as remembered). The preview plays each stage as it happens, so you watch the plain scene bend and then fog over.
- **It asks when it needs you.** If someone's age isn't clear ("my son"), it asks whether they were under 18 so the dream stays PG; anyone you leave unanswered is treated as under 18. For people you know and for yourself (when you see yourself), it offers to add a photo or use a stand-in face, and asks for their OK before a photo is used. Photos are still never saved.
- **Honest about the full video.** The last step says whether a finished video is ready, a render is running (with its time left), or the render computer isn't connected yet, in which case what you see is the preview drawn on your device, and roughly how long a full render would take.
- **No more code on screen.** The "Dream spec sent to the render pipeline" panel and Copy spec button are gone.
- The Strangeness dial now visibly bends the preview.
- Service worker cache is now `night-reels-v6`.

## v5 — 2026-11-30

- **Offline first.** The service worker precaches the whole app on install (page, fonts, icons, manifest, the example reels, posters and stage strips) in one versioned cache, `night-reels-v5`. Opening the app is always answered from that cache, never the network, and everything else is cache first. Example reels play offline, including the byte-range requests video players make.
- **No other sites.** The Google Fonts are now self-hosted in `fonts/` (Latin and Latin Extended), so the app makes no requests outside its own folder.
- **3-second ceiling on the network.** The renders list and the render-job calls give up after 3 s and the app carries on with what it has.
- **Journal saved on this device** (localStorage), with a Clear journal button. Photos are still never stored.
- **Updates:** a new version waits until you tap "A new version is ready. Tap to update."
- **Screens and the back button.** The app is now one page with hash routes: `#/` (Log), `#/dream/<id>`, `#/journal`, `#/people`, `#/examples`. Each screen change and each dialog adds one history entry, Back steps through them (it closes a dialog before leaving a screen), tapping the screen you are already on adds nothing, and a deep link opened cold still has Log behind it. A Back button in the top bar covers home-screen apps with no browser back.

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
