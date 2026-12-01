/* Night Reels v9 studio: dream description in, video out.
   1. rateText() (rating.js) checks the dream against the content rules on the device. A dream that puts children
      together with sexual or violent content stops here; nothing is sent anywhere.
   2. A Gemini text model writes a shot list: one 4-8 s shot per moment of the dream, each with a full
      text-to-video prompt, a shared description of the people and places so they stay the same, and the rules
      applied (reaction cuts, covered framing, PG when children appear). If that fails, a simple local splitter
      writes the shots instead.
   3. Veo films each shot (Gemini API predictLongRunning). Clips come back as MP4 with sound and are kept on the
      device (IndexedDB). A shot Google's safety filter refuses is rewritten more gently and tried once more.
   The phone talks to Google directly with the dreamer's own API key, which is stored only on the device. */

const GAPI = "https://generativelanguage.googleapis.com/v1beta";

/* USD per second of video at 720p / 1080p (Gemini API price list, late 2026). Used only for the estimate. */
const VEO_TIERS = {
  lite: { label: "Veo 3.1 Lite", price: { "720p": 0.05, "1080p": 0.08 }, guess: "veo-3.1-lite-generate-preview" },
  fast: { label: "Veo 3.1 Fast", price: { "720p": 0.10, "1080p": 0.12 }, guess: "veo-3.1-fast-generate-preview" },
  full: { label: "Veo 3.1",      price: { "720p": 0.40, "1080p": 0.40 }, guess: "veo-3.1-generate-preview" },
};

const Studio = {
  /* ------------------------------------------------------------------ settings, kept on this device only */
  settings() {
    const d = { key: "", tier: "fast", res: "720p", aspect: "16:9", shots: 5, secs: 8, me: "", captions: true };
    try { return Object.assign(d, JSON.parse(localStorage.getItem("nightreels.settings.v9") || "{}")); } catch (_) { return d; }
  },
  save(s) { try { localStorage.setItem("nightreels.settings.v9", JSON.stringify(s)); } catch (_) {} },
  estimate(s, nShots) {
    const t = VEO_TIERS[s.tier] || VEO_TIERS.fast;
    return (nShots || s.shots) * s.secs * (t.price[s.res] || t.price["720p"]);
  },

  /* ------------------------------------------------------------------ Google API plumbing */
  async api(path, key, opt = {}) {
    const res = await fetch(GAPI + path, Object.assign({}, opt, {
      headers: Object.assign({ "x-goog-api-key": key, "Content-Type": "application/json" }, opt.headers || {}),
    }));
    let body = null; try { body = await res.json(); } catch (_) {}
    if (!res.ok) {
      const msg = (body && body.error && body.error.message) || ("Google answered " + res.status);
      const e = new Error(msg); e.status = res.status; throw e;
    }
    return body;
  },

  /* Ask Google which models this key can use, and pick the newest Veo for the chosen tier and the newest Flash
     text model. Cached per key for a day so a model rename at Google doesn't break the app. */
  async models(key, force) {
    const ck = "nightreels.models.v9";
    try {
      const c = JSON.parse(localStorage.getItem(ck) || "null");
      if (!force && c && c.k === key.slice(-6) && Date.now() - c.t < 864e5) return c.m;
    } catch (_) {}
    const all = []; let tok = "";
    for (let i = 0; i < 5; i++) {
      const r = await this.api("/models?pageSize=200" + (tok ? "&pageToken=" + encodeURIComponent(tok) : ""), key);
      all.push(...(r.models || [])); tok = r.nextPageToken; if (!tok) break;
    }
    const ver = n => { const m = /(\d+(?:\.\d+)?)/.exec(n); return m ? parseFloat(m[1]) : 0; };
    const name = m => m.name.replace(/^models\//, "");
    const veo = all.filter(m => /veo/i.test(m.name) && (m.supportedGenerationMethods || []).includes("predictLongRunning")).map(name);
    const pick = (list, want) => list.filter(want).sort((a, b) => ver(b) - ver(a) || (/preview/.test(a) ? 1 : -1))[0];
    const m = {
      lite: pick(veo, n => /lite/.test(n)),
      fast: pick(veo, n => /fast/.test(n) && !/lite/.test(n)),
      full: pick(veo, n => !/fast|lite/.test(n)),
      text: pick(all.filter(x => (x.supportedGenerationMethods || []).includes("generateContent")).map(name),
        n => /^gemini-[\d.]+-flash(?:-preview)?(?:-\d\d-\d\d\d?\d?)?$/.test(n) || /^gemini-[\d.]+-flash-latest$/.test(n) || /^gemini-flash-latest$/.test(n)),
      veoAll: veo,
    };
    try { localStorage.setItem(ck, JSON.stringify({ k: key.slice(-6), t: Date.now(), m })); } catch (_) {}
    return m;
  },

  /* ------------------------------------------------------------------ step 2: the shot list */
  dreamLook(rating, text) {
    const low = String(text).toLowerCase();
    const scary = /\b(chas\w+|monster|scar\w+|terrif\w+|dark|nightmare|trapped|drown\w*|ghost|demon|scream\w*|fall(?:ing)?)\b/.test(low);
    const fog = scary ? "dark, smoky fog closing in at the edges, deep shadows" : "soft pale haze and drifting mist at the edges";
    return `Dreamlike film look: ${fog}, slightly soft focus, gentle bloom on lights, muted colours, fine film grain, slow floating camera, things a little uncanny but clearly readable.`
      + (rating.target === "PG" ? " Family-friendly, PG." : "");
  },

  directorBrief(s, rating) {
    const rules = [
      "You turn a dream someone has just told you into a short film for a text-to-video model (Veo).",
      `Write at most ${s.shots} shots, each ${s.secs} seconds, in the order things happened. Cover the whole dream: merge small moments rather than dropping any.`,
      "Each shot prompt must stand alone (the video model sees one prompt at a time): repeat who is there and what they look like, the place, the light, the action and the camera, in 60-110 words, present tense, concrete and visual. Keep people, clothes and places identical across shots unless the dream changes them; when the dream changes something (a person turns into an animal, the room floods), show it happening.",
      "The dreamer is 'the dreamer' (first person in the dream). Show them in third person unless the moment is clearly point of view.",
      "Keep the dream's strangeness: odd scale, impossible transitions, dream logic. Do not explain or tidy it.",
      "Never judge or comment on the dream.",
      `Content rating: ${rating.target === "PG" ? "PG (children are or may be present): nothing sexual at all, violence only as harmless peril." : "Australian M: sex and nudity no further than swimwear, implied only; violence no stronger than an action movie, no blood or gore."}`,
      "Anything beyond that rating is not shown: for violence, blood, injury or death, cut to a close-up of the dreamer's shocked face as it happens off-screen; for nudity or sex, frame from the shoulders up or keep them covered by objects; for horror beyond the rating, let the scene vanish into dark fog.",
      "No real celebrities, brands or logos. No on-screen text or subtitles. Dialogue only if the dreamer quotes it.",
      "Return JSON only: {\"title\": short evocative title (max 6 words), \"shots\": [{\"words\": the part of the dream this shot shows, quoted or lightly trimmed from the dreamer's own words, \"prompt\": the full video prompt}]}",
    ];
    return rules.join("\n");
  },

  async writeShots(text, s, rating, models, onNote) {
    const flagged = [];
    (rating.per || []).forEach((list, i) => list.forEach(m => {
      const how = { reaction_cut: "cut to the dreamer's reaction, keep it off-screen", censor_bar: "keep it covered / framed out",
        fade_to_fog: "let it fade into fog", dark_fog: "let it vanish into dark fog", generic_face: "" }[m.kind];
      if (how) flagged.push(`"${rating.sentences[i]}" -> ${how}`);
    }));
    const user = [
      "The dream, in the dreamer's words:", text, "",
      s.me ? "What the dreamer looks like: " + s.me : "The dreamer's appearance is not given; pick one plausible adult look and keep it in every shot.",
      flagged.length ? "\nThese moments must be handled this way:\n" + flagged.join("\n") : "",
    ].join("\n");
    if (models && models.text) {
      try {
        const r = await this.api(`/models/${models.text}:generateContent`, s.key, { method: "POST", body: JSON.stringify({
          systemInstruction: { parts: [{ text: this.directorBrief(s, rating) }] },
          contents: [{ role: "user", parts: [{ text: user }] }],
          generationConfig: { responseMimeType: "application/json", temperature: 0.7 },
        }) });
        const raw = (r.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("");
        const j = JSON.parse(raw.replace(/^```(?:json)?|```$/g, "").trim());
        const shots = (j.shots || []).filter(x => x && x.prompt).slice(0, s.shots)
          .map(x => ({ words: String(x.words || "").trim(), prompt: String(x.prompt).trim() }));
        if (shots.length) return { title: String(j.title || "").trim(), shots, by: "gemini" };
      } catch (e) { onNote && onNote("The shot writer didn't answer (" + e.message + "), so the shots follow your sentences."); }
    }
    return { title: "", shots: this.localShots(text, s, rating), by: "local" };
  },

  /* Fallback shot list: the dreamer's own sentences, merged evenly into at most s.shots shots. */
  localShots(text, s, rating) {
    const sents = rating.sentences.length ? rating.sentences : [String(text)];
    const n = Math.min(s.shots, sents.length), out = [];
    for (let i = 0; i < n; i++) {
      const part = sents.slice(Math.floor(i * sents.length / n), Math.floor((i + 1) * sents.length / n));
      let words = part.join(" ");
      const mits = part.flatMap((_, k) => rating.per[sents.indexOf(part[k])] || []).map(m => m.kind);
      let prompt = "A scene from a dream, cinematic: " + words.replace(/\bI\b/g, "the dreamer").replace(/\b(my|me)\b/gi, m => m.toLowerCase() === "my" ? "the dreamer's" : "the dreamer")
        + (s.me ? " The dreamer: " + s.me + "." : "");
      if (mits.includes("reaction_cut")) prompt += " The violent moment happens off-screen; show a close-up of the dreamer's shocked face.";
      if (mits.includes("censor_bar")) prompt += " Framed from the shoulders up, everyone covered.";
      if (mits.some(k => /fog/.test(k))) prompt += " The scene dissolves into dark fog.";
      out.push({ words, prompt });
    }
    return out;
  },

  /* The rules are the floor: re-check every prompt the writer produced. */
  checkShots(plan, rating) {
    const r = rateText(plan.shots.map(x => x.prompt).join("\n"));
    if (r.abort) return { abort: true };
    plan.shots.forEach(sh => {
      const one = rateText(sh.prompt);
      sh.mits = [...new Set([].concat(...one.per).map(m => m.kind))];
      // a censor bar is drawn over the clip as it plays (the comic bar from the rules)
      sh.bar = sh.mits.includes("censor_bar") || rateText(sh.words).per.some(l => l.some(m => m.kind === "censor_bar"));
      if (sh.mits.includes("reaction_cut") && !/reaction|shocked face|off-screen/i.test(sh.prompt))
        sh.prompt += " The violent moment happens off-screen; we see only the dreamer's shocked face.";
      if (rating.target === "PG" || r.target === "PG") sh.prompt += " Family-friendly, PG.";
    });
    return { abort: false };
  },

  /* ------------------------------------------------------------------ step 3: filming */
  async startClip(prompt, s, model) {
    const base = { aspectRatio: s.aspect };
    const full = Object.assign({}, base, { durationSeconds: s.secs, resolution: s.res,
      negativePrompt: "subtitles, captions, on-screen text, watermark, logo, gore, blood" });
    const body = p => JSON.stringify({ instances: [{ prompt }], parameters: p });
    try {
      return await this.api(`/models/${model}:predictLongRunning`, s.key, { method: "POST", body: body(full) });
    } catch (e) {
      if (e.status === 400 && /param|field|duration|resolution|negative|not supported|invalid/i.test(e.message))
        return await this.api(`/models/${model}:predictLongRunning`, s.key, { method: "POST", body: body(base) });
      throw e;
    }
  },

  async poll(opName, key) { return this.api("/" + opName, key); },

  sampleOf(op) {
    const r = op.response || {};
    const g = r.generateVideoResponse || r;
    const smp = (g.generatedSamples || g.generated_samples || g.videos || [])[0];
    const uri = smp && ((smp.video && (smp.video.uri || smp.video.url)) || smp.uri);
    const filtered = g.raiMediaFilteredCount || (g.raiMediaFilteredReasons || []).length;
    return { uri, filtered, reasons: g.raiMediaFilteredReasons || [] };
  },

  async download(uri, key) {
    const tries = [
      () => fetch(uri, { headers: { "x-goog-api-key": key } }),
      () => fetch(uri + (uri.includes("?") ? "&" : "?") + "key=" + encodeURIComponent(key)),
    ];
    for (const t of tries) {
      try { const r = await t(); if (r.ok) { const b = await r.blob(); if (b.size > 1000) return b; } } catch (_) {}
    }
    return null;
  },

  async soften(prompt, s, models) {
    const local = prompt.replace(/\b(blood\w*|gun\w*|knife|knives|kill\w*|shot|stab\w*|naked|nude|dead|corpse\w*)\b/gi, "")
      + " Gentle and non-violent; nothing graphic; any danger is only implied, off-screen.";
    if (!models || !models.text) return local;
    try {
      const r = await this.api(`/models/${models.text}:generateContent`, s.key, { method: "POST", body: JSON.stringify({
        contents: [{ role: "user", parts: [{ text: "A video model's safety filter refused this dream shot. Rewrite it so it passes a strict filter (no violence on screen, no weapons in use, no injury, nothing sexual, no real people), keeping the same place, people, mood and dream strangeness. Return only the new prompt.\n\n" + prompt }] }],
        generationConfig: { temperature: 0.5 },
      }) });
      const t = (r.candidates?.[0]?.content?.parts || []).map(p => p.text || "").join("").trim();
      return t || local;
    } catch (_) { return local; }
  },

  /* ------------------------------------------------------------------ clip storage (IndexedDB, on the device) */
  _db: null,
  db() {
    if (this._db) return this._db;
    this._db = new Promise((ok, no) => {
      const r = indexedDB.open("nightreels-clips", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("clips");
      r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
    });
    return this._db;
  },
  async putClip(id, blob) { const d = await this.db(); return new Promise((ok, no) => { const t = d.transaction("clips", "readwrite"); t.objectStore("clips").put(blob, id); t.oncomplete = ok; t.onerror = () => no(t.error); }); },
  async getClip(id) { try { const d = await this.db(); return await new Promise(ok => { const q = d.transaction("clips").objectStore("clips").get(id); q.onsuccess = () => ok(q.result || null); q.onerror = () => ok(null); }); } catch (_) { return null; } },
  async dropClips(prefix) { try { const d = await this.db(); const t = d.transaction("clips", "readwrite"); const st = t.objectStore("clips");
    st.openCursor().onsuccess = e => { const c = e.target.result; if (!c) return; if (String(c.key).startsWith(prefix)) c.delete(); c.continue(); }; } catch (_) {} },
};
if (typeof module !== "undefined") module.exports = { Studio, VEO_TIERS };
