/* Night Reels v9 end-to-end test with Google's API mocked (no key, no cost).
   Run: node tests/v9_test.js   (needs Playwright + Chromium)
   Checks: key check finds models; a dream is rated, written into shots by "Gemini", every shot filmed by "Veo",
   a refused shot is toned down and retried, clips are stored on the device and play back to back; a dream that
   puts children with violence is kept as words with nothing sent to Google. */
const http = require("http"), fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const ROOT = path.join(__dirname, ".."), SHOTS = process.env.SHOTS_DIR || null;
const CLIP = fs.readFileSync(path.join(__dirname, "fixtures", "clip.mp4"));
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png", ".woff2": "font/woff2", ".mp4": "video/mp4" };
let fails = 0; const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };

const srv = http.createServer((q, r) => {
  const p = path.join(ROOT, decodeURIComponent(q.url.split("?")[0]).replace(/\/$/, "/index.html"));
  if (!p.startsWith(ROOT) || !fs.existsSync(p)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "Content-Type": types[path.extname(p)] || "application/octet-stream" }); fs.createReadStream(p).pipe(r);
});

(async () => {
  await new Promise(ok => srv.listen(0, ok));
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 420, height: 900 }, serviceWorkers: "block" });
  await ctx.addInitScript(() => { window.__pollMs = 40; });
  const calls = []; let opN = 0; const refusedOnce = new Set();
  const cors = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "GET,POST,OPTIONS" };
  await ctx.route("https://generativelanguage.googleapis.com/**", async route => {
    const req = route.request(), url = new URL(req.url());
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const json = (o, s = 200) => route.fulfill({ status: s, headers: Object.assign({ "content-type": "application/json" }, cors), body: JSON.stringify(o) });
    const body = req.postData() ? JSON.parse(req.postData()) : null;
    calls.push({ path: url.pathname, body, key: req.headers()["x-goog-api-key"] });
    if (url.pathname === "/v1beta/models") return json({ models: [
      { name: "models/gemini-2.5-flash", supportedGenerationMethods: ["generateContent"] },
      { name: "models/gemini-2.5-flash-image", supportedGenerationMethods: ["generateContent"] },
      { name: "models/veo-3.1-fast-generate-preview", supportedGenerationMethods: ["predictLongRunning"] },
      { name: "models/veo-3.1-generate-preview", supportedGenerationMethods: ["predictLongRunning"] },
      { name: "models/veo-3.0-fast-generate-001", supportedGenerationMethods: ["predictLongRunning"] } ] });
    if (url.pathname.endsWith(":generateContent")) {
      if (!body.systemInstruction) return json({ candidates: [{ content: { parts: [{ text: "Two figures circle each other on the jetty in slow motion, no contact, fog rolling in." }] } }] });
      return json({ candidates: [{ content: { parts: [{ text: JSON.stringify({ title: "The Jetty at Low Tide", shots: [
        { words: "I was on a long wooden jetty at night", prompt: "The dreamer, a man in his 40s, walks along a long wooden jetty at night under a huge orange moon." },
        { words: "my brother had a sword", prompt: "On the jetty the dreamer's brother swings a sword fight at a giant crab. SWORDFIGHT" },
        { words: "the sea turned into stars", prompt: "The sea under the jetty turns into a field of stars; the dreamer floats upward." } ] }) }] } }] });
    }
    if (url.pathname.endsWith(":predictLongRunning")) {
      const n = ++opN; const prompt = body.instances[0].prompt;
      if (/SWORDFIGHT/.test(prompt) && !refusedOnce.has("x")) { refusedOnce.add("x"); return json({ name: "models/veo/operations/refused" + n }); }
      return json({ name: "models/veo/operations/op" + n });
    }
    if (/\/operations\/refused/.test(url.pathname)) return json({ name: "x", done: true, response: { generateVideoResponse: { raiMediaFilteredCount: 1, raiMediaFilteredReasons: ["Video blocked for violence"] } } });
    if (/\/operations\/op/.test(url.pathname)) return json({ name: "x", done: true, response: { generateVideoResponse: { generatedSamples: [{ video: { uri: "https://generativelanguage.googleapis.com/v1beta/files/" + url.pathname.split("op").pop() + ":download?alt=media" } }] } } });
    if (/\/files\//.test(url.pathname)) return route.fulfill({ status: 200, headers: Object.assign({ "content-type": "video/mp4" }, cors), body: CLIP });
    return json({ error: { message: "unmocked " + url.pathname } }, 404);
  });
  const page = await ctx.newPage();
  const errs = []; page.on("pageerror", e => errs.push(e.message));

  // settings
  await page.goto(base + "#/settings");
  await page.fill("#sKey", "AIzaTEST-not-a-real-key"); await page.dispatchEvent("#sKey", "change");
  await page.selectOption("#sTier", "fast"); await page.selectOption("#sShots", "5");
  await page.click("#checkBtn");
  await page.waitForFunction(() => /Works/.test(document.getElementById("checkOut").textContent));
  ok(/veo-3\.1-fast-generate-preview/.test(await page.textContent("#checkOut")), "key check picks the newest Veo Fast: " + await page.textContent("#checkOut"));
  ok(/gemini-2\.5-flash\b/.test(await page.textContent("#checkOut")) && !/image/.test(await page.textContent("#checkOut")), "key check picks a Flash text model, not the image one");

  // make a film
  await page.goto(base + "#/");
  ok(/about \$4\.00/.test(await page.textContent("#estimate")), "estimate shows 5 x 8 s at Fast: " + await page.textContent("#estimate"));
  await page.fill("#dreamText", "I was on a long wooden jetty at night. My brother had a sword and was fighting a giant crab. Then the sea turned into stars and I floated up.");
  await page.click("#makeBtn");
  await page.waitForFunction(() => /ready/.test(document.querySelector("#statusPanel h2").textContent), null, { timeout: 30000 });
  ok(/The Jetty at Low Tide/.test(await page.textContent("#dTitle")), "title comes from the shot writer");
  ok((await page.$$("#pills button")).length === 3, "three shots in the player");
  const sent = calls.find(c => c.path.endsWith(":generateContent") && c.body.systemInstruction);
  ok(sent && /Australian M/.test(sent.body.systemInstruction.parts[0].text), "shot writer is given the M rating rules");
  const veoCalls = calls.filter(c => c.path.endsWith(":predictLongRunning"));
  ok(veoCalls.length === 4, "4 Veo calls (3 shots + 1 retry after a refusal): " + veoCalls.length);
  ok(veoCalls.every(c => c.path.includes("veo-3.1-fast-generate-preview") && c.key === "AIzaTEST-not-a-real-key"), "Veo Fast with the key in a header");
  ok(veoCalls.every(c => /Dreamlike film look/.test(c.body.instances[0].prompt)), "every shot carries the dream look");
  ok(veoCalls[0].body.parameters.durationSeconds === 8 && veoCalls[0].body.parameters.aspectRatio === "16:9", "8 s, 16:9");
  ok(veoCalls.some(c => /circle each other/.test(c.body.instances[0].prompt)), "refused shot was toned down and refilmed");
  const stored = await page.evaluate(async () => { const id = location.hash.split("/").pop(); let n = 0; for (let i = 0; i < 3; i++) if (await Studio.getClip(id + "/" + i)) n++; return n; });
  ok(stored === 3, "3 clips stored on the device");
  ok(!(await page.isDisabled("#saveBtn")), "Save movie is available");
  await page.click("#playBtn");
  await page.waitForFunction(() => !document.getElementById("vid").paused && document.getElementById("vid").currentTime > 0.2, null, { timeout: 10000 });
  ok(true, "film plays");
  ok(/wooden jetty/.test(await page.textContent("#cap")), "caption shows the dreamer's words");
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "v9-dream.png"), fullPage: true });
  await page.waitForFunction(() => document.querySelector("#pills button.on")?.dataset.i === "1", null, { timeout: 15000 });
  ok(true, "moves on to shot 2 when shot 1 ends");

  // journal persists across reload
  await page.goto(base + "#/journal"); await page.reload();
  ok(/The Jetty at Low Tide/.test(await page.textContent("#jlist")) && /filmed/.test(await page.textContent("#jlist")), "journal keeps the film after reload");
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "v9-journal.png") });

  // abort rule: nothing sent to Google
  const before = calls.length;
  await page.goto(base + "#/");
  await page.fill("#dreamText", "My kids were at school and a man with a gun attacked them.");
  await page.click("#makeBtn");
  await page.waitForFunction(() => /Kept as words/.test(document.querySelector("#statusPanel h2").textContent));
  ok(calls.length === before, "child + violence dream: no request reached Google");
  ok(/says nothing about you/.test(await page.textContent("#msg")), "gentle message, no judgement");

  // blood -> reaction cut instruction
  await page.goto(base + "#/");
  await page.fill("#dreamText", "I was in a car park. A man was stabbed and there was blood everywhere.");
  const n0 = calls.length; await page.click("#makeBtn");
  await page.waitForFunction(() => /ready|finished/.test(document.querySelector("#statusPanel h2").textContent), null, { timeout: 30000 });
  const w = calls.slice(n0).find(c => c.body && c.body.systemInstruction);
  ok(w && /reaction/.test(w.body.contents[0].parts[0].text), "violent moment is passed to the writer as a reaction cut");

  if (SHOTS) { await page.goto(base + "#/"); await page.screenshot({ path: path.join(SHOTS, "v9-write.png") }); await page.goto(base + "#/settings"); await page.screenshot({ path: path.join(SHOTS, "v9-settings.png"), fullPage: true }); }
  ok(errs.length === 0, "no page errors " + errs.join(" | "));
  await browser.close(); srv.close();
  console.log(fails ? fails + " failed" : "all passed"); process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
