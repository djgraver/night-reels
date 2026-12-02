/* Night Reels v10 app test (Chromium, no network needed). Run: node tests/v10_test.js
   Checks: a dream is saved and gets a "Send to the film computer" link that opens a GitHub issue with the id, your
   look, the shot limit and the words; a dream that puts children with violence is never offered for sending; when
   renders/films.json lists the film, the app plays it, switches Dream / As described, and keeps it after reload. */
const http = require("http"), fs = require("fs"), path = require("path");
const { chromium } = require("playwright");
const ROOT = path.join(__dirname, ".."), SHOTS = process.env.SHOTS_DIR || null;
const CLIP = fs.readFileSync(path.join(__dirname, "fixtures", "clip.mp4"));
const types = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png", ".woff2": "font/woff2", ".mp4": "video/mp4" };
let fails = 0; const ok = (c, m) => { console.log((c ? "ok   " : "FAIL ") + m); if (!c) fails++; };
let films = { films: {} };
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split("?")[0]);
  if (u.endsWith("/renders/films.json")) { r.writeHead(200, { "Content-Type": "application/json" }); return r.end(JSON.stringify(films)); }
  const m = /\/renders\/(d_\w+)\/(dream|literal)\.mp4$/.exec(u);
  if (m) { r.writeHead(200, { "Content-Type": "video/mp4" }); return r.end(CLIP); }
  if (/\/renders\/d_\w+\/shots\.json$/.test(u)) { r.writeHead(200, { "Content-Type": "application/json" }); return r.end(JSON.stringify({ shots: [{ words: "I was on a jetty." }, { words: "The sea turned into stars." }] })); }
  const p = path.join(ROOT, u.replace(/\/$/, "/index.html"));
  if (!p.startsWith(ROOT) || !fs.existsSync(p)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { "Content-Type": types[path.extname(p)] || "application/octet-stream" }); fs.createReadStream(p).pipe(r);
});
(async () => {
  await new Promise(ok => srv.listen(0, ok));
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 420, height: 900 }, serviceWorkers: "block" });
  const page = await ctx.newPage(); const errs = []; page.on("pageerror", e => errs.push(e.message));
  const outside = []; await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, r => { outside.push(r.request().url()); r.abort(); });

  await page.goto(base + "#/settings");
  await page.fill("#sMe", "a man in his 40s, short brown hair"); await page.dispatchEvent("#sMe", "change");
  await page.selectOption("#sShots", "6");
  await page.goto(base + "#/");
  ok(!/\$|key|Google/i.test(await page.textContent("#vWrite")), "no paid service or key on the write screen");
  await page.fill("#dreamText", "I was on a long wooden jetty at night. Then the sea turned into stars and I floated up.");
  await page.click("#makeBtn");
  await page.waitForSelector("#sendBtn");
  const href = await page.getAttribute("#sendBtn", "href"), u = new URL(href), body = u.searchParams.get("body");
  const id = await page.evaluate(() => location.hash.split("/").pop());
  ok(u.host === "github.com" && u.pathname === "/djgraver/night-reels/issues/new", "send opens a new issue in the repo: " + u.pathname);
  ok(u.searchParams.get("title").startsWith("Film: "), "issue title starts with Film:");
  ok(body.includes("id: " + id) && body.includes("me: a man in his 40s") && body.includes("shots: 6") && body.includes("\n---\nI was on a long wooden jetty"), "issue body carries id, look, shots and the words");
  ok(/public GitHub repository/.test(await page.textContent("#msg")), "privacy note shown before sending");
  await page.evaluate(() => document.getElementById("sendBtn").removeAttribute("target"));
  await page.$eval("#sendBtn", a => a.addEventListener("click", e => e.preventDefault()));
  await page.click("#sendBtn"); await page.waitForTimeout(500);
  ok(/Being filmed/.test(await page.textContent("#stTitle")), "after sending: being filmed");
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "v10-sent.png"), fullPage: true });

  films.films[id] = { state: "ready", title: "The Jetty of Stars", shots: 2 };
  await page.click("#checkBtn");
  await page.waitForFunction(() => /ready/.test(document.getElementById("stTitle").textContent) || !document.getElementById("vid").hidden);
  ok(!(await page.isHidden("#vid")), "film appears when the film computer lists it");
  ok((await page.getAttribute("#vid", "src")).endsWith(`renders/${id}/dream.mp4`), "plays the dream version first");
  await page.click("#vLitBtn");
  ok((await page.getAttribute("#vid", "src")).endsWith(`renders/${id}/literal.mp4`), "switches to the as-described version");
  ok(/The Jetty of Stars/.test(await page.textContent("#dTitle")), "title from the film computer");
  await page.waitForSelector("#shotDetails:not([hidden])"); ok(true, "shot list shown");
  if (SHOTS) await page.screenshot({ path: path.join(SHOTS, "v10-ready.png"), fullPage: true });
  await page.reload(); await page.goto(base + "#/journal");
  ok(/filmed/.test(await page.textContent("#jlist")), "journal keeps it as filmed after reload");

  await page.goto(base + "#/");
  await page.fill("#dreamText", "My kids were at school and a man with a gun attacked them.");
  await page.click("#makeBtn"); await page.waitForTimeout(300);
  ok(!(await page.$("#sendBtn")), "child + violence dream: no send button");
  ok(/says nothing about you/.test(await page.textContent("#msg")), "gentle message, no judgement");
  if (SHOTS) { await page.goto(base + "#/"); await page.screenshot({ path: path.join(SHOTS, "v10-write.png") }); await page.goto(base + "#/settings"); await page.screenshot({ path: path.join(SHOTS, "v10-settings.png"), fullPage: true }); }
  ok(outside.length === 0, "nothing contacted outside the app: " + outside.join(" "));
  ok(errs.length === 0, "no page errors " + errs.join(" | "));
  await browser.close(); srv.close();
  console.log(fails ? fails + " failed" : "all passed"); process.exit(fails ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
