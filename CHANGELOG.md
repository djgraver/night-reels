# Changelog

Night Reels versions are plain numbers: v1, v2, v3… Each version is pushed to `main`.

## v10 — 2026-12-02

- **Free films, as close to the words as possible, then the dream fog.** v9 used a paid video service; v10 removes
  it. Films are now made with open models only: Qwen3-4B writes one shot per moment of the dream (a cast described
  once and repeated in every shot, two pictures when something changes, like a friend turning into a fish), and
  Z-Image-Turbo paints each moment. A 3D camera move with depth turns each picture into a shot. The first version is
  the dream **as described**; the dream fog (pale when calm, dark when frightening), warp, grain and low frame rate
  go on top to make the **dream** version. The app plays both.
- **The free film computer.** Pictures take about 8 minutes each without a GPU, so films are made by a GitHub Actions
  job in the repository (free for public repos), not on the phone. In the app, "Save and film it" then "Send to the
  film computer" opens a GitHub page with the dream filled in; tap Create. Progress is posted on that page, and the
  film appears in the app by itself, usually in 1 to 2 hours. It can also run on any computer (`film/README.md`).
- Content rules unchanged and checked twice (in the app before sending, and on every shot the writer produces): M
  rating, PG with children, a reaction cut instead of blood or death, a comic CENSORED bar for nudity, and dreams that
  put children with sexual or violent content are never sent.
- Privacy: the repository is public, so the words of a dream you film and its film are public. Dreams you don't film
  stay on the device. The app says this before you send.
- Removed: the Google key, Veo and Gemini (`studio.js`). New: `film/` (shot writer, film maker, job, model download and
  renderer build scripts), `.github/workflows/film.yml`, `renders/films.json`, `tests/v10_test.js` (16 checks).
  Service worker cache `night-reels-v10`; films are fetched network first.

## v9 — 2026-12-01

- **Back to basics: a real video of your dream.** Every earlier version drew the dream itself (Blender scenes, then
  2D shapes on the phone), and it never looked like the dream. v9 starts again: you write or speak the dream, and it
  is filmed by Google's Veo text-to-video model, shot by shot, with sound. The app was rewritten from scratch around
  that one job.
- **How a dream becomes a film.** The content rules run on the device first. Then Gemini writes a shot list (up to 5
  shots of 8 seconds by default, covering the whole dream in order, with the same people and places in every shot and
  a dreamlike look: haze or dark fog depending on the mood, soft focus, film grain, slow floating camera). Veo films
  two shots at a time; the status card shows each shot as it's filmed (usually 1-3 minutes each). If the app is closed
  mid-way, it picks up the shots that were still filming when you open the dream again.
- **Your own Google key, kept on the device.** Settings takes a Gemini API key (from aistudio.google.com, billing on),
  checks it without spending anything, and lets you pick Veo 3.1 Lite, Fast (default) or full, 720p or 1080p, wide
  or tall, how many shots and how long each is. The write screen shows what a dream will cost before you start.
  "What you look like" keeps you the same in every shot.
- **Content rules unchanged.** M rating, PG with children, nothing sent at all when a dream puts children with sexual
  or violent content (it stays in the journal as words, with no judgement). Blood, injury or death becomes a cut to
  your reaction; nudity is framed out with a comic CENSORED bar over the shot. The rules check the writer's shots
  too, so it can only make things milder. If Google's filter refuses a shot, it's toned down and filmed once more;
  if it's still refused, that moment plays as your words on a dark card.
- **Watch and keep it.** The shots play back to back with your words as captions. Clips are stored on the device with
  the journal. "Save movie" records the whole film with sound, captions and censor bars (MP4 on iPhone, share sheet
  to Photos); "Share clips" shares the original Veo clips at full quality.
- Journal entries from earlier versions are brought over as words (film them with "Film it again"). Removed:
  `movie.js` and its 2D drawing, the People photo panel (photos of real people would have to be sent to Google; left
  out for now), the example dreams. New: `studio.js`, `rating.js`, `tests/v9_test.js` (21 checks with Google mocked).
  Service worker cache `night-reels-v9`.

## v8 — 2026-12-01

- **The whole dream as a movie, made on your phone.** The app used to show one simple looping preview for any dream.
  It now builds the same shot list as the v7 renderer, on the device: one shot per beat of the description, in order
  (each sentence, each "then" or "suddenly", each change of place, each "turned into"), up to 12 shots, with nothing
  dropped. Each shot is drawn as a stylised 2D scene of what you described: the place (33 kinds, from a gym or a
  kitchen to a beach, a rooftop or flying over the city), the people (clothes, colour, what they're doing: waving,
  running, swimming, cooking, a teacher with a cat's head), animals (a whale, a black dog chasing you, a ghost) and
  things (a red moon, a sandcastle, a cup of tea on the counter). It works offline, with no computer attached.
- **Continuity, like a film.** People and things stay put from shot to shot while you stay in the same place, "he"
  and "she" point back to the right person, a room that floods stays flooded, someone who "turned into a fish" is the
  fish from then on (with a dissolve), and later shots in the same place cut in closer or to a reverse angle.
- **The three stages, shot by shot.** The status card now walks every shot through stage 1 (what you described),
  stage 2 (made strange: things too big, repeated, floating, melting, left over from the last shot, a leaning frame,
  rows drifting, with the subject kept readable) and stage 3 (the dream fog), showing "Shot 3 of 12 · Gym · whale"
  as it goes, then plays the finished movie from the start. The fog can change per shot and darkens with a frightening
  dream; what the dream was about stays a little clearer than the fog around it.
- **Save as video.** A button under the player records the movie (title card, every shot with its words as
  captions, end card) to an MP4 on iPhone Safari and Chrome, or WebM where MP4 isn't available. On a phone it opens
  the share sheet (Save Video puts it in Photos); on a computer it downloads. It's recorded on the device as it
  plays, never uploaded, and nothing is kept unless you save it. Photos are still never stored.
- **Content rules on the device.** The renderer's rule rater (`rating.py`) is ported to the app and applied per
  shot: M rating, PG when anyone is or may be under 18, a comical CENSORED bar for nudity or sex beyond bikini level,
  a cut to your reaction face for blood, gore or a death, dark fog for horror past the rating, and no movie at all
  (the dream stays in your journal as words) when children meet sexual or violent content.
- The look (fog blur, black and white, sepia, colour) is now baked into the pixels instead of a CSS filter, so the
  saved video looks exactly like the player. The shot pills under the player list every shot and jump to it.
- New file `movie.js` (precached) and `tests/movie_test.js` (9 checks: `node tests/movie_test.js`). Service worker cache is now `night-reels-v8`.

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
