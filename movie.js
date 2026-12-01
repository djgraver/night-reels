/* Night Reels v8 — the dream movie, made on this device.
   ---------------------------------------------------------------------------
   A port of the v7 renderer's shot list (render/dreamrender/literal.py: split_beats, _carry_over, the camera "cut",
   and rating.py's rule rater + decide()) to JavaScript, so the app can make the whole dream as a film with no
   computer attached:

     transcript ─► beats (one shot per sentence / "then" / "suddenly" / change of place / "turned into", max 12)
                ─► shots: place, time of day, people, animals and things (colour, size, how many, what they're doing),
                   carried over from shot to shot like a film, later shots in the same place cut closer or to a new angle
                ─► content rating per shot (M target, PG with children, abort on child + sexual/violent content)
                ─► drawn as stylised 2D, three stages (literal → weird → dream fog), played in order, recordable.

   This file is loaded before the app's main script. Everything here that touches the page (canvas, the app's
   renderScene, FACE_IMG …) is only used at call time, so the reading half also runs under Node for tests. */
"use strict";

/* =========================================================================================== vocabulary */
// place kind -> words, and how the 2D renderer draws it (setting = the app's renderScene backdrop)
const MV_PLACES = {
  hallway:      {indoor:1, set:"corridor", words:["hallway","corridor","hall way","landing"]},
  beach:        {set:"water", beach:1, words:["beach","sea","ocean","shore","seaside","coast","waves"]},
  mountain:     {set:"mountains", words:["mountain","mountains","ridge","summit","peak","cliff","valley"]},
  station:      {set:"city", station:1, words:["station","platform","railway","subway","underground"]},
  flooded_city: {set:"city", flood:.55, words:["flooded city","flooded street","flooded town","underwater city"]},
  forest:       {set:"forest", words:["forest","woods","woodland","jungle"]},
  clouds:       {set:"open", clouds:1, words:["clouds","staircase into the sky","stairs into the sky","heaven"]},
  street:       {set:"city", words:["street","city","town","road","alley","downtown","streets"]},
  field:        {set:"field", words:["field","meadow","grass","farm","paddock","prairie"]},
  house:        {indoor:1, set:"room", dress:["sofa","lamp"], words:["house","home","living room","lounge","flat","apartment","grandmother's house","grandma's house","nan's house"]},
  kitchen:      {indoor:1, set:"room", dress:["counter","fridge"], words:["kitchen"]},
  bedroom:      {indoor:1, set:"room", dress:["bed","lamp"], words:["bedroom","my room","bed room"]},
  bathroom:     {indoor:1, set:"room", dress:["bath","mirror"], words:["bathroom","toilet","shower"]},
  classroom:    {indoor:1, set:"room", dress:["blackboard","desk","desk","desk"], words:["school","classroom","class room","exam","lecture","university"]},
  gym:          {indoor:1, set:"room", k:.5, dress:["stands"], words:["gym","gymnasium","sports hall","indoor pool"]},
  office:       {indoor:1, set:"room", dress:["desk","tv"], words:["office","work","meeting","cubicle"]},
  shop:         {indoor:1, set:"room", dress:["shelf","shelf","shelf"], words:["supermarket","shop","store","mall","aisle","grocery"]},
  great_hall:   {indoor:1, set:"room", k:.48, dress:["table","chair","chair"], words:["wedding","ballroom","big hall","hall","party","church","reception","concert","theatre","theater"]},
  hospital:     {indoor:1, set:"room", dress:["bed"], words:["hospital","ward","clinic","doctor's"]},
  restaurant:   {indoor:1, set:"room", dress:["table","chair"], words:["restaurant","cafe","café","bar","pub","diner"]},
  lift:         {indoor:1, set:"room", k:.6, words:["lift","elevator"]},
  plane_cabin:  {indoor:1, set:"corridor", k:.2, dress:["seats"], words:["on a plane","on the plane","aeroplane","airplane","flight","cabin"]},
  train_car:    {indoor:1, set:"corridor", k:.22, dress:["seats"], words:["on a train","on the train","train carriage","carriage","tram","on the bus","on a bus"]},
  desert:       {set:"open", pal:{ground:"#a3825a",bot:"#e6c99c"}, words:["desert","dunes","sand dunes","sahara"]},
  space:        {set:"open", light:"night", space:1, pal:{ground:"#3a3a40"}, words:["space","outer space","the moon's surface","orbit","galaxy"]},
  river:        {set:"water", words:["river","lake","stream","canal","pond"]},
  bridge:       {set:"water", bridge:1, words:["bridge"]},
  park:         {set:"field", trees:1, words:["park","garden","backyard","back yard","playground","yard"]},
  underwater:   {set:"underwater", words:["underwater","under the water","under water","bottom of the sea","seabed"]},
  snow:         {set:"field", pal:{ground:"#cfd5de"}, snowy:1, words:["snow","snowy","ice","arctic","frozen"]},
  rooftop:      {set:"city", rooftop:1, words:["rooftop","roof","top of a building","skyscraper"]},
  sky:          {set:"open", sky:1, pal:{ground:"#12141e"}, words:["in the sky","above the city","over the city","over my town","over the town"]},
};
const MV_WEAK = new Set(["street","field","house","sky","bridge","river","snow"]);
// a hallway, kitchen or gym is the room you are in, even when the building ("school", "house") is named too
const MV_INNER = new Set(["hallway","kitchen","bedroom","bathroom","gym","lift","office"]);
const MV_PLACE_NAME = {hallway:"Hallway",beach:"Beach",mountain:"Hills",station:"Station",flooded_city:"Flooded city",forest:"Woods",clouds:"Clouds",street:"City",field:"Field",
  house:"House",kitchen:"Kitchen",bedroom:"Bedroom",bathroom:"Bathroom",classroom:"School",gym:"Gym",office:"Office",shop:"Shop",great_hall:"Hall",hospital:"Hospital",
  restaurant:"Restaurant",lift:"Lift",plane_cabin:"Plane",train_car:"Train",desert:"Desert",space:"Space",river:"River",bridge:"Bridge",park:"Park",underwater:"Underwater",
  snow:"Snow",rooftop:"Rooftop",sky:"Sky",open:"Somewhere"};

const MV_PEOPLE = {
  mother:{words:["mum","mom","mother","mummy","mommy","mam","mama"]},
  father:{words:["dad","father","daddy","papa"]},
  grandmother:{words:["grandmother","grandma","nan","nana","granny","gran","nanna","grandmother's","grandma's","nan's"], old:1},
  grandfather:{words:["grandfather","grandpa","grandad","granddad","pop"], old:1},
  sister:{words:["sister","sis"]}, brother:{words:["brother"]},
  partner:{words:["wife","husband","partner","girlfriend","boyfriend","fiance","fiancee","fiancé"]},
  ex:{words:["ex","ex-girlfriend","ex-boyfriend","ex-wife","ex-husband"]},
  friend:{words:["friend","best friend","mate","friends"]},
  boss:{words:["boss","manager","coworker","colleague","co-worker"], dress:"suit"},
  teacher:{words:["teacher","professor","headmaster","principal"], dress:"suit"},
  doctor:{words:["doctor","nurse","surgeon","dentist"], dress:"scrubs"},
  pilot:{words:["pilot","captain"], dress:"uniform"},
  police:{words:["police","policeman","policewoman","cop","officer","soldier","guard"], dress:"uniform"},
  child:{words:["child","kid","little girl","little boy","son","daughter","baby","toddler","children","kids","boy","girl"], minor:1},
  bride:{words:["bride","groom"], dress:"formal"},
  aunt:{words:["aunt","auntie","aunty"]}, uncle:{words:["uncle"]}, cousin:{words:["cousin"]},
  stranger:{words:["someone","somebody","a man","a woman","the man","the woman","stranger","person","figure","a guy","a lady","shadow man","old man","old woman"], dress:"coat"},
  crowd:{words:["everyone","everybody","crowd","people","guests","strangers","audience","students","passengers","shoppers"], crowd:1},
};
const MV_PROPS = {
  door:["door","doors","doorway","gate"], window:["window","windows"], stairs:["stairs","staircase","steps","stairway"],
  table:["table","tables","dining table"], chair:["chair","chairs","seat","stool"], desk:["desk","desks"], bed:["bed","beds"],
  sofa:["sofa","couch","settee"], shelf:["shelf","shelves","bookcase","bookshelf"], clock:["clock","clocks","watch"],
  lamp:["lamp","lamps","streetlight","streetlights","lantern"], mirror:["mirror","mirrors"], tv:["tv","television","screen","computer","laptop"],
  phone:["phone","mobile","telephone"], book:["book","books","exam paper","paper","papers","letter","test"], cup:["cup","mug","glass","teacup","tea","coffee"],
  kettle:["kettle","teapot"], plate:["plate","pancakes","pancake","food","dinner","breakfast"], cake:["cake","birthday cake","wedding cake"], candle:["candle","candles"],
  car:["car","cars","taxi","van","truck"], bus:["bus","school bus"], boat:["boat","ship","canoe","rowboat","little boat","yacht"],
  plane:["plane","aeroplane","airplane","jet"], train:["train","trains"], bicycle:["bicycle","bike"], tree:["tree","trees"],
  house_ext:["a house","houses","cottage","cabin in the woods"], bridge:["bridge"], pyramid:["pyramid","pyramids"], rock:["rock","rocks","boulder","stone"],
  moon:["moon"], sun:["sun"], earth:["earth","planet","the world below"], stars:["stars","star"], fire:["fire","flames","on fire","burning"],
  water:["water","flood","flooding","tide"], rain:["rain","raining","rainy","storm"], snowfall:["snowing","snowflakes","snowfall"],
  ball:["ball","balls"], balloon:["balloon","balloons"], flower:["flower","flowers","roses","rose"], piano:["piano"], ladder:["ladder"],
  umbrella:["umbrella"], suitcase:["suitcase","bag","luggage"], key:["key","keys"], bath:["bath","bathtub","tub"],
  blackboard:["blackboard","whiteboard","board"], fridge:["fridge","refrigerator"], counter:["counter","bench","kitchen bench"],
  teeth:["teeth","tooth"], hands:["hands","my hands","hand"], sandcastle:["sandcastle","sand castle","sandcastles"], stands:["stands","bleachers"],
  dog:["dog","dogs","puppy","hound"], cat:["cat","cats","kitten"], horse:["horse","horses","pony"], bear:["bear","bears"], wolf:["wolf","wolves"],
  lion:["lion","tiger","lions","tigers"], deer:["deer","stag"], cow:["cow","cows"], fish:["fish","fishes","shark","whale","dolphin","whales","sharks"],
  ghost:["ghost","ghosts","spirit","phantom"], monster:["monster","monsters","creature","demon","shadow figure"],
  bird:["bird","birds","crow","crows","seagull","seagulls","owl","pigeon","pigeons"], snake:["snake","snakes"], spider:["spider","spiders"],
};
const MV_ANIMALS = new Set(["dog","cat","horse","bear","wolf","lion","deer","cow","fish","bird","snake","spider"]);
const MV_SKY = new Set(["moon","sun","stars","earth","plane","rain","snowfall"]);
const MV_GARMENTS = {dress:["dress","gown","wedding dress"], suit:["suit","tuxedo","blazer"], coat:["coat","jacket","raincoat","hoodie"], uniform:["uniform"], scrubs:["scrubs"], shirt:["shirt","t-shirt","jumper","sweater"]};
const MV_COLOURS = {red:"#b8302a",crimson:"#8e1c2a",orange:"#d0702a",yellow:"#d8bd3a",gold:"#c99a35",golden:"#c99a35",green:"#3f8a4c",blue:"#2f55b8",teal:"#2a8784",
  purple:"#6a3ca0",violet:"#7a48b0",pink:"#d46a92",white:"#e4e2dc",black:"#16161a",grey:"#6a6a6e",gray:"#6a6a6e",silver:"#a8a8b0",brown:"#6a4426"};
const MV_BIG = {giant:3,huge:2.6,enormous:3,massive:2.8,gigantic:3.2,big:1.5,tall:1.4,towering:3};
const MV_SMALL = {tiny:.3,little:.6,small:.65,miniature:.25};
const MV_NUMBERS = {two:2,three:3,four:4,five:5,six:6,seven:7,"a few":3,several:4,"lots of":7,"loads of":7,"hundreds of":12,"thousands of":14,"dozens of":10,many:7,"a pair of":2,"full of":8};
const MV_ACTIONS = {
  walk:["walking","walked","wandering","wandered","strolling"], run:["running","ran","sprinting","fleeing","running away","ran away"],
  chase:["chasing","chased","following me","followed me","after me","hunting"], fall:["falling","fell","dropping","plummeting"],
  fly:["flying","flew","floating","floated","hovering","levitating"], swim:["swimming","swam","diving","jumped in","dived in"],
  sit:["sitting","sat","seated","taking an exam","sat an exam"], stand:["standing","stood","waiting"], lie:["lying","lay","sleeping","asleep"],
  wave:["waving","waved"], dance:["dancing","danced"], drive:["driving","drove"],
  cook:["cooking","making pancakes","baking","making dinner","making breakfast","making tea","making coffee","making a cup of tea"],
  build:["building","built","digging","dug"], reach:["reaching","reached","couldn't reach","trying to get to","tried to follow","trying to follow"],
  climb:["climbing","climbed"], hide:["hiding","hid"], talk:["talking","talked","telling","said","saying","shouting","yelling","calling"],
  cry:["crying","cried","sobbing"], laugh:["laughing","laughed","smiling","smiled"], point:["pointing","pointed"],
  rise:["going up","went up","rising","rose","kept going up"], watch:["watching","staring","stared","looking at me","looked at me","looked up"],
  kiss:["kissing","kissed"], hug:["hugging","hugged"], fight:["fighting","fought","punching","punched"], land:["landed","landing"],
};
const MV_TIMES = {night:["night","midnight","moonlight","in the dark"], dusk:["dusk","sunset","evening","twilight"], dawn:["dawn","sunrise"],
  day:["morning","afternoon","noon","midday","sunny","daytime","daylight"]};
const MV_MAX_SHOTS = 12;

/* =========================================================================================== text helpers */
function mvNorm(t){ return String(t||"").toLowerCase().replace(/[’‘]/g,"'").replace(/[“”]/g,'"') }
function mvFind(t,w){ const out=[]; let i=0; while((i=t.indexOf(w,i))>=0){ const b=t[i-1], a=t[i+w.length]; if(!(b&&/[a-z']/.test(b))&&!(a&&/[a-z]/.test(a))) out.push(i); i++ } return out }
const _mvPairs=new Map();
function mvHits(t,lex){
  let pairs=_mvPairs.get(lex); if(!pairs){ pairs=[]; for(const k in lex){ const ws=Array.isArray(lex[k])?lex[k]:lex[k].words; for(const w of ws) pairs.push([w,k]) } pairs.sort((a,b)=>b[0].length-a[0].length); _mvPairs.set(lex,pairs) }
  const taken=[], hits=[];
  for(const [w,k] of pairs) for(const p of mvFind(t,w)){ const e=p+w.length; if(taken.some(([a,b])=>a<e&&p<b)) continue; taken.push([p,e]); hits.push({s:p,e,k,w}) }
  return hits.sort((a,b)=>a.s-b.s);
}
function mvWordCount(s){ return (String(s).match(/[A-Za-z0-9'’-]+/g)||[]).length }
function mvPlaceOf(low){
  const hits=mvHits(low,MV_PLACES); if(!hits.length) return null;
  const inner=hits.find(h=>MV_INNER.has(h.k)); if(inner) return inner.k;
  const strong=hits.filter(h=>!MV_WEAK.has(h.k)); return (strong[0]||hits[0]).k;
}

/* =========================================================================================== beats */
// parse._segments: sentence ends and "then" / "suddenly" turns; pieces under 4 words join the next one
function mvSegments(text){
  const re=/([.!?;]+["')\]]*)(\s+)|,?(\s+)(?=(?:and then|but then|then|suddenly|all of a sudden|until|after that)\b)/gi;
  const parts=[]; let last=0, m;
  while((m=re.exec(text))){ const cut=m[1]?m.index+m[1].length:m.index; parts.push([last,cut]); last=m.index+m[0].length; if(m[0].length===0) re.lastIndex++ }
  parts.push([last,text.length]);
  const segs=[]; let carry=null;
  for(let [a,b] of parts){ if(carry){ a=carry[0]; carry=null } const s=text.slice(a,b).trim(); if(!s) continue;
    if(mvWordCount(text.slice(a,b))<4){ carry=[a,b]; continue } segs.push([a,b]) }
  if(carry){ if(segs.length) segs[segs.length-1][1]=carry[1]; else segs.push(carry) }
  return segs.map(([a,b])=>{ while(a<b&&/\s/.test(text[a])) a++; while(b>a&&/\s/.test(text[b-1])) b--; return {a,b,text:text.slice(a,b)} }).filter(x=>x.text);
}
// literal.split_beats: every beat is its own shot, in order; a transformation cuts even mid-sentence
function mvSplitBeats(text){
  const t=String(text||""); if(!t.trim()) return [];
  let segs=mvSegments(t); if(!segs.length) segs=[{a:0,b:t.length,text:t.trim()}];
  const out=[];
  for(const s of segs){
    const low=mvNorm(out[0]?.text||"");
    if(out.length===1 && !/\b(?:i|we|my|me)\b/.test(low) && mvPlaceOf(low)===null){ out[0]={a:out[0].a,b:s.b,text:t.slice(out[0].a,s.b)}; continue }   // preamble joins the first real beat
    out.push(s);
  }
  const fin=[];
  for(const s of out){
    const low=mvNorm(s.text);
    const tr=/(?:,\s*|\s+)(?=(?:and\s+)?(?:then\s+)?(?:(?:the|my|her|his|their|our|a|an)\s+)?(?:\w+\s+){0,3}?(?:turned|changed|morphed|transformed) into\b)/g;
    let cut=-1, m; while((m=tr.exec(low))){ if(m.index>=20 && mvWordCount(low.slice(0,m.index))>=4){ cut=m.index; break } if(m[0].length===0) tr.lastIndex++ }
    if(cut>0){ fin.push({a:s.a,b:s.a+cut,text:s.text.slice(0,cut)}); const rest=s.text.slice(cut).replace(/^[\s,]+/,""); fin.push({a:s.b-rest.length,b:s.b,text:rest}) }
    else fin.push(s);
  }
  const clean=fin.map(s=>({a:s.a,b:s.b,text:s.text.trim().replace(/[\s,]*\b(?:and|but|so)$/i,".").trim()})).filter(s=>s.text&&s.text!==".");
  return mvFit(clean,MV_MAX_SHOTS);
}
// literal._fit: merge neighbours until there are at most n, preferring short pairs in the same place; nothing is dropped
function mvFit(beats,n){
  beats=beats.slice();
  while(beats.length>n){
    const pl=beats.map(b=>mvPlaceOf(mvNorm(b.text)));
    let best=0, bc=[9,1e9];
    for(let i=0;i<beats.length-1;i++){ const same=pl[i+1]===null||pl[i+1]===pl[i]; const c=[same?0:1,beats[i].text.length+beats[i+1].text.length]; if(c[0]<bc[0]||c[0]===bc[0]&&c[1]<bc[1]){bc=c;best=i} }
    const A=beats[best], B=beats[best+1]; beats.splice(best,2,{a:A.a,b:B.b,text:A.text+" "+B.text});
  }
  return beats;
}

/* =========================================================================================== shots */
function mvClauses(low){
  const out=[]; const re=/[.!?;]+|,\s*|\s+(?:and|but|then|while|when|as|until)\s+/g; let last=0, m;
  while((m=re.exec(low))){ if(m.index>last) out.push([last,m.index]); last=m.index+m[0].length; if(m[0].length===0) re.lastIndex++ }
  if(last<low.length) out.push([last,low.length]);
  return out;
}
function mvModifiers(low,s,e){
  const before=low.slice(Math.max(0,s-34),s), after=low.slice(e,e+40);
  let colour=null, scale=1, count=1; const state=[];
  const bw=before.split(/[^a-z'\-]+/).filter(Boolean).slice(-4);
  const noun=low.slice(s,e);
  for(const w of bw){ if(MV_COLOURS[w]) colour=w; if(MV_BIG[w]) scale=MV_BIG[w]; if(MV_SMALL[w]) scale=MV_SMALL[w]; if(MV_NUMBERS[w]) count=MV_NUMBERS[w] }
  for(const k in MV_NUMBERS) if(k.includes(" ")&&before.endsWith(k+" ")&&(k!=="full of"||mvPlural(noun))) count=MV_NUMBERS[k];
  const ac=after.match(/^\s+(?:was|were|is|looked|turned|glowed|went)\s+(?:all |bright |deep |dark |blood |completely )?([a-z]+)/);
  if(ac&&MV_COLOURS[ac[1]]) colour=ac[1];
  const near=after.split(/[.,;]/)[0];
  if(/\b(?:on fire|burning|in flames)\b/.test(near)) state.push("on_fire");
  if(/\b(?:floating|hovering)\b/.test(near)) state.push("floating");
  if(/\b(?:glowing|shining)\b/.test(near)) state.push("glowing");
  if(/\bupside down\b/.test(near)) state.push("upside_down");
  if(/\b(?:broken|smashed|cracked)\b/.test(near)) state.push("broken");
  return {colour,scale,count,state};
}
function mvPlural(w){ return /s$/.test(w)&&!/(?:ss|us|is|'s)$/.test(w) }
const MV_NO_CARRY = new Set(["hands","teeth","fire","water","rain","snowfall"]);

// shots for a spec: { shots:[...], beats } — cached per transcript + people
function mvRead(spec){
  const text=spec.input?.transcript||spec.transcript||"";
  const full=mvNorm(text);
  const beats=mvSplitBeats(text);
  if(!beats.length) beats.push({a:0,b:text.length,text:text||"…"});
  const ranges=spec.scenes?.length? (typeof RANGES!=="undefined"&&RANGES.get(spec)) || (typeof rangesFromScenes==="function"? rangesFromScenes(spec):null) : null;
  let baseTod=null; for(const k in MV_TIMES) if(MV_TIMES[k].some(w=>mvFind(full,w).length)){ baseTod=k; break }
  const shots=[]; const known={}; let pid=0;
  const people=spec.people||[];
  for(let si=0;si<beats.length;si++){
    const B=beats[si], low=mvNorm(B.text), prev=shots[si-1]||null;
    const shot={i:si,text:B.text.trim(),low,at:[B.a,B.b],src_scene:null,place:null,indoor:false,tod:null,sky:null,ents:[],events:[],
      dreamer:{action:null,with_:[],target:null},cut:0,dur:5,gone:[],flood:0,tone:null};
    if(ranges){ const k=ranges.findIndex(([a,b])=>B.a>=a&&B.a<b); shot.src_scene=k>=0?k:null }
    // ---- place
    let place=mvPlaceOf(low);
    const tr=low.match(/(?:(?:the|my|her|his|their|our)\s+)?(?:whole\s+)?(\w+)?\s*(?:turned|changed|morphed|transformed) into (?:a |an |the )?(\w+)/);
    if(tr){ const into=Object.keys(MV_PLACES).find(k=>MV_PLACES[k].words.includes(tr[2])); if(into) place=into }
    if(!place) place=prev?prev.place:(/\b(?:fly|flying|flew)\b/.test(low)?"sky":"open");
    if(/\b(?:flood|flooded|underwater|under water)\b/.test(low)&&place==="street") place="flooded_city";
    if(place==="river"&&/\bbridge\b/.test(low)&&!tr) place="bridge";
    if(place==="rooftop"&&/\b(?:fly|flying|flew|started flying)\b/.test(low)) place="sky";
    shot.place=place; shot.indoor=!!MV_PLACES[place]?.indoor;
    // ---- time of day: said in this beat, else carried, else said anywhere, else the place's default
    let tod=null; for(const k in MV_TIMES) if(MV_TIMES[k].some(w=>mvFind(low,w).length)){ tod=k; break }
    shot.tod=tod||(prev&&!prev.indoor&&!shot.indoor?prev.tod:null)||baseTod||(shot.indoor?"day":["beach","street","hallway","space","sky","rooftop"].includes(place)?"night":["desert","park","field","snow","bridge","river"].includes(place)?"day":"dusk");
    const sky=low.match(/the sky (?:was|turned|looked|went) (?:all |bright |deep |dark |blood )?(\w+)/); if(sky&&MV_COLOURS[sky[1]]) shot.sky=sky[1];
    // ---- people
    const ents=shot.ents;
    for(const h of mvHits(low,MV_PEOPLE)){
      const info=MV_PEOPLE[h.k]; const md=mvModifiers(low,h.s,h.e);
      if(h.k==="stranger"&&/^(?:i|we)\b/.test(low.slice(Math.max(0,h.s-14),h.s).trim().split(/\s+/).slice(-3).join(" "))) continue;
      let count=info.crowd?Math.max(md.count,7):mvPlural(h.w)?Math.max(md.count,3):md.count;
      const id=(h.k!=="stranger"&&h.k!=="crowd"&&known[h.k])||("e"+(++pid));
      if(h.k!=="stranger"&&h.k!=="crowd") known[h.k]=id;
      if(ents.some(x=>x.id===id)) continue;
      let garment=info.dress||null, colour=md.colour;
      const g=low.slice(h.e,h.e+60).split(/[.,;]| and /)[0].match(new RegExp("(?:in|wearing) (?:a |an |her |his |their )?(\\w+ )?("+Object.values(MV_GARMENTS).flat().join("|")+")\\b"));
      if(g){ garment=Object.keys(MV_GARMENTS).find(k=>MV_GARMENTS[k].includes(g[2])); if(g[1]&&MV_COLOURS[g[1].trim()]) colour=g[1].trim() }
      const e={id,kind:"person",what:h.k,said:h.w,colour,garment,scale:md.scale,count,state:md.state,action:null,target:null,head:null,rel:null,
        minor:!!info.minor,old:!!info.old,primary:false,at:h.s};
      if(/'s$/.test(h.w)&&["grandmother","grandfather","mother","father"].includes(h.k)) e.rel="far";
      mvLinkPerson(e,people,low);
      ents.push(e);
    }
    // people from the People list by name ("Sarah"), when the dream names them
    for(const p of people){ if(p.id==="self"||!p.ref) continue; const w=mvNorm(p.who); if(ents.some(x=>x.link===p)) continue;
      const at=mvFind(low,w)[0]; if(at==null) continue;
      const e={id:known["ref:"+p.ref]||("e"+(++pid)),kind:"person",what:p.relation&&MV_PEOPLE[p.relation]?p.relation:"friend",said:w,colour:null,garment:null,scale:1,count:1,state:[],action:null,target:null,head:null,rel:null,minor:false,old:false,primary:false,at,link:p};
      known["ref:"+p.ref]=e.id; e.minor=p.minor!==false; ents.push(e) }
    // "my teacher was a giant cat (in a suit)": a person with an animal's head
    for(const m of low.matchAll(/(\w+) was (?:a |an |my |the |his |her )?(giant |huge |tiny |little |big )?(\w+)(?: in a (\w+ )?(\w+))?/g)){
      const subj=ents.find(x=>x.kind==="person"&&x.said.includes(m[1])); const an=[...MV_ANIMALS].find(k=>MV_PROPS[k].includes(m[3]));
      if(subj&&an){ subj.head=an; if(m[2]) subj.scale=MV_BIG[m[2].trim()]||MV_SMALL[m[2].trim()]||1; if(m[5]){ const gk=Object.keys(MV_GARMENTS).find(k=>MV_GARMENTS[k].includes(m[5])); if(gk) subj.garment=gk } }
    }
    // ---- things and animals
    for(const h of mvHits(low,MV_PROPS)){
      if(h.k==="plane"&&place==="plane_cabin"||h.k==="bridge"&&place==="bridge") continue;
      if(h.k==="water"&&["beach","river","underwater","flooded_city","bridge"].includes(place)&&!/\btide\b/.test(h.w)) continue;
      if(h.k==="book"&&h.w==="test"&&!/\bexam\b/.test(low)) continue;
      if(h.k==="stands"&&!/\b(?:the|from|in) (?:the )?stands\b/.test(low)) continue;
      if(h.k==="tree"&&place==="forest") continue;
      if(ents.some(x=>x.what===h.k&&x.kind!=="person")) continue;
      if(ents.some(x=>x.head===h.k)) continue;
      const md=mvModifiers(low,h.s,h.e);
      const e={id:"e"+(++pid),kind:MV_ANIMALS.has(h.k)||h.k==="ghost"||h.k==="monster"?"animal":"prop",what:h.k,said:h.w,colour:md.colour,garment:null,scale:md.scale,
        count:mvPlural(h.w)&&!["stairs","stands","hands","teeth","keys","books","papers"].includes(h.w)?Math.max(md.count,3):md.count,state:md.state,action:null,target:null,head:null,rel:null,minor:false,primary:false,at:h.s};
      if(/\bwhales?\b/.test(h.w)){ e.whale=1; e.scale=Math.max(e.scale,1)*2.2 }
      if(/\bsharks?\b/.test(h.w)) e.shark=1;
      const after=low.slice(h.e,h.e+40);
      if(/^\s+(?:in|into) (?:my|both my) hands?\b/.test(after)||/\b(?:holding|held|carrying)\s+(?:a |an |the |my )?$/.test(low.slice(Math.max(0,h.s-24),h.s))) e.rel="in_hands";
      const on=after.match(/^\s+on (?:the|a|my) (\w+)/); if(on){ const tgt=ents.find(x=>x.said===on[1]||MV_PROPS[x.what]?.includes(on[1])); if(tgt) e.on=tgt.id }
      ents.push(e);
    }
    // ---- events
    const ev=shot.events;
    if(tr&&/^(?:and|then|he|she|they|it|i|we|suddenly|but|so|who)$/.test(tr[1]||"")) tr[1]=undefined;
    if(tr){ ev.push({kind:"transform",from:tr[1]||null,into:tr[2]});
      const fromE=tr[1]?ents.find(x=>x.said===tr[1]||x.what===tr[1]||MV_PEOPLE[x.what]?.words.includes(tr[1])):null;
      const intoE=ents.find(x=>x.said===tr[2]||MV_PROPS[x.what]?.includes(tr[2]));
      shot._trFrom=fromE?.id||null; if(intoE) intoE.primary=true }
    if(/\b(?:kept getting|got|grew|was getting) (?:longer|further|bigger)\b|\blonger and longer\b|\bnever got closer\b/.test(low)) ev.push({kind:"stretch"});
    if(/\b(?:fill(?:ing|ed)? (?:up )?with water|full of water|flooded|flooding|tide came in|water (?:rose|rising|came in))\b/.test(low)) ev.push({kind:/full of water|flooded\b/.test(low)?"flooded":"fill"});
    if(/\b(?:teeth|tooth) (?:started|were|was|kept) falling out\b/.test(low)) ev.push({kind:"fall_out"});
    mvCarry(shots,shot);
    // ---- who does what: each clause's subject gets the actions in it
    let subj=null;
    for(const [ca,cb] of mvClauses(low)){
      const c=low.slice(ca,cb);
      const sm=c.match(/^\s*(?:then |suddenly |finally |and )*(i|we|he|she|they)\b/);
      if(sm) subj=sm[1]==="i"||sm[1]==="we"?"dreamer":mvPronoun(ents,shots,sm[1]);
      else { const first=ents.filter(x=>x.at>=ca&&x.at<cb&&(x.kind!=="prop"||x.what==="car"))[0]; if(first&&low.slice(ca,first.at).split(/\s+/).filter(Boolean).length<=3) subj=first; else if(/^\s*(?:i|we)\b/.test(c)) subj="dreamer" }
      if(sm&&sm[1]==="we") for(const x of ents.filter(x=>x.kind==="person")) if(!shot.dreamer.with_.includes(x.id)) shot.dreamer.with_.push(x.id);
      for(const h of mvHits(c,MV_ACTIONS)){
        const toMe=/\b(?:me|at me|after me|towards me|toward me)\b/.test(c.slice(h.e))||/me$/.test(h.w);
        if(subj==="dreamer"){ if(!shot.dreamer.action||["walk","stand","watch","reach","climb","land"].includes(shot.dreamer.action)||["fly","fall","run","swim"].includes(h.k)&&!["fly","fall"].includes(shot.dreamer.action)) shot.dreamer.action=h.k }
        else if(subj&&typeof subj==="object"){ if(!subj.action||["chase","wave","dance","fall","fly","swim","cook","build"].includes(h.k)) subj.action=h.k; if(toMe||h.k==="chase") subj.target="dreamer"; if(subj.rel==="far") subj.rel=null }
      }
    }
    if(tr&&!tr[1]&&!shot._trFrom){ const last=mvPronoun(ents,shots,"she"); if(last) shot._trFrom=last.id }
    if(/\bwith (?:my |our |a |the )/.test(low)) for(const x of ents) if(x.kind==="person"&&new RegExp("\\bwith (?:my |our |a |the )(?:\\w+ )?"+x.said.replace(/[^a-z' ]/g,"")+"\\b").test(low)&&!shot.dreamer.with_.includes(x.id)) shot.dreamer.with_.push(x.id);
    // a transformation: the old thing leaves, the new thing takes its place (and is the shot's subject)
    if(shot._trFrom){ const f=ents.find(x=>x.id===shot._trFrom); const into=ents.find(x=>x.primary);
      if(f&&into&&f!==into){ into._from={...f}; into.wasPerson=f.kind==="person"; into.slot=f.slot||null; ents.splice(ents.indexOf(f),1); shot.gone.push(f.id) }
      else if(f&&!into){ const an=[...MV_ANIMALS].find(k=>MV_PROPS[k].includes(tr[2])); if(an){ const ne={id:"e"+(++pid),kind:"animal",what:an,said:tr[2],colour:null,scale:1,count:1,state:[],action:"swim",target:null,head:null,rel:null,minor:false,primary:true,_from:{...f},wasPerson:f.kind==="person"}; ents.splice(ents.indexOf(f),1,ne); shot.gone.push(f.id) } } }
    // floods stay flooded while you stay in the place
    const fl=ev.find(x=>x.kind==="flooded"||x.kind==="fill");
    shot.flood=fl?(fl.kind==="flooded"?(shot.indoor?.42:.62):.5):(prev&&prev.place===place&&prev.flood?prev.flood:(MV_PLACES[place]?.flood||0));
    shot.fillFrom=fl&&fl.kind==="fill"?(prev&&prev.place===place?prev.flood:.05):null;
    if(fl&&shot.indoor) shot.flood=Math.max(shot.flood,.4);
    // dream fog tone can shift beat to beat: darker where it went dark, paler where it was bright
    shot.tone=/\b(?:went (?:black|dark)|pitch black|smoke|smoky|terrified|scared|nightmare|darkness)\b/.test(low)?.82:/\b(?:bright|white light|sunny|glowing|dazzling)\b/.test(low)?.28:null;
    mvPickPrimary(shot);
    // camera: a later shot in the same place cuts in closer, or to a side angle, instead of repeating the frame
    const da=shot.dreamer.action;
    shot.cut=prev&&prev.place===place&&!["fly","fall"].includes(da)&&place!=="lift"&&place!=="space"?(prev.cut||0)+1:0;
    shot.motion=da==="run"||ents.some(x=>x.action==="chase"&&x.target==="dreamer")?"chase":da==="fly"||place==="sky"?"flying":da==="fall"?"falling":ev.some(x=>x.kind==="stretch")?"recede":"drift";
    shot.dur=Math.max(4,Math.min(7.5,3.2+mvWordCount(shot.text)*.14))+(tr?0.6:0);
    shots.push(shot);
  }
  // slots: where each thing stands, kept from shot to shot while you stay in the same place
  mvSlots(shots, (spec.seed>>>0)||1);
  return {shots, total:shots.reduce((a,s)=>a+s.dur,0)};
}
function mvLinkPerson(e,people,low){
  const rel=e.what; let p=null;
  const cands=people.filter(p=>p.id!=="self"&&(p.relation===rel||(rel==="child"&&["son","daughter","child"].includes(p.relation))||(rel==="boss"&&p.relation==="colleague")));
  if(rel==="stranger") p=cands.find(p=>low.includes(mvNorm(p.who).replace(/^(?:a|an|the|some|this|that|one)\s+/,"")))||null;
  else p=cands[0]||null;
  if(p){ e.link=p; if(rel!=="child") e.minor=p.minor!==false&&(p.minor===true||p.minor===null&&["son","daughter","child"].includes(p.relation)); if(rel==="child") e.minor=p.minor!==false }
}
function mvPronoun(ents,shots,pr){
  const pool=ents.filter(x=>x.kind==="person"&&x.what!=="crowd");
  for(let k=shots.length-1;k>=0&&!pool.length;k--) for(const x of shots[k].ents) if(x.kind==="person"&&x.what!=="crowd"&&!shots[shots.length-1]?.gone.includes(x.id)) pool.push(x);
  if(!pool.length) return null;
  const female=/^(?:she|her)$/.test(pr), male=/^(?:he|him)$/.test(pr);
  const F=new Set(["mother","grandmother","sister","aunt","bride"]), M=new Set(["father","grandfather","brother","uncle"]);
  return pool.find(x=>female&&F.has(x.what)||male&&M.has(x.what))||pool.find(x=>!(female&&M.has(x.what))&&!(male&&F.has(x.what)))||pool[0];
}
// literal._carry_over: in the same place whoever and whatever was there is still there; after a cut to a new place a person
// comes along only if the beat points back at them ("she", "he", "they", "we") or the world changed around them
function mvCarry(shots,shot){
  const prev=shots[shots.length-1]; if(!prev) return;
  const ents=shot.ents, low=shot.low, same=prev.place===shot.place;
  const have=new Set(ents.map(x=>x.id)), haveWhat=new Set(ents.filter(x=>x.kind!=="person").map(x=>x.what+"|"+x.said));
  const goneWords=[...low.matchAll(/(\w+) (?:left|disappeared|vanished|was gone|were gone)\b/g)].map(m=>m[1]);
  const pronoun=/\b(?:she|her|he|him|they|them|we|us)\b/.test(low)||shot.events.some(e=>e.kind==="transform");
  const goneIds=new Set(shots.flatMap(s=>s.gone));
  for(const e of prev.ents){
    if(goneIds.has(e.id)||have.has(e.id)||MV_NO_CARRY.has(e.what)||e.rel==="in_hands"||e.dress) continue;
    if(goneWords.some(g=>e.said.split(" ").includes(g)||g===e.what)) continue;
    if(e.kind!=="person"&&haveWhat.has(e.what+"|"+e.said)) continue;
    const trans=shot.events.some(x=>x.kind==="transform");
    if(same||(pronoun&&e.kind==="person"&&e.what!=="crowd"&&(trans||prev.dreamer.with_.includes(e.id)||/\b(?:she|he|her|him|they|them|we|us)\b/.test(low)&&mvPronounHits(low,e)))){
      const c=Object.assign({},e,{primary:false,carried:true,_from:null});
      if(!same) Object.assign(c,{rel:null,on:null,action:null,target:null,slot:null}); else if(e.action==="chase") c.action="chase";
      ents.push(c); have.add(c.id) }
  }
  if(same){ if(!shot.dreamer.action&&!["stand","reach",null].includes(prev.dreamer.action)) shot.dreamer.action=prev.dreamer.action }
  if(same||pronoun) for(const id of prev.dreamer.with_) if(!shot.dreamer.with_.includes(id)&&ents.some(x=>x.id===id)) shot.dreamer.with_.push(id);
}
function mvPronounHits(low,e){ const F=new Set(["mother","grandmother","sister","aunt","bride"]), M=new Set(["father","grandfather","brother","uncle"]);
  if(/\b(?:she|her)\b/.test(low)&&!M.has(e.what)) return true; if(/\b(?:he|him)\b/.test(low)&&!F.has(e.what)) return true; return /\b(?:they|them)\b/.test(low) }
function mvPickPrimary(shot){
  const ents=shot.ents; if(ents.some(x=>x.primary)) return;
  const pr=/\b(?:she|her|he|him)\b/.test(shot.low);
  const score=x=>(pr&&x.wasPerson?4:0)+(x.target==="dreamer")*3+(x.head?3:0)+(x.scale>=2)*2+(x.kind==="person")*2+(x.kind==="animal")*1.5+(x.state.length?1.5:0)+(x.action&&x.action!=="stand"?1:0)-(x.carried?1.6:0)-(x.what==="crowd"?2:0)-(["hands","stars","rain","snowfall","water","stands"].includes(x.what)?6:0)-(MV_SKY.has(x.what)&&!x.colour?1:0)+(x.colour?1:0);
  const best=ents.slice().sort((a,b)=>score(b)-score(a))[0]; if(best) best.primary=true;
}
function mvSlots(shots,seed){
  const keep=new Map(); let place=null;
  for(const s of shots){
    if(s.place!==place){ keep.clear(); place=s.place }
    const r=mvRng(seed+s.i*131); let side=r()<.5?-1:1;
    const ground=s.ents.filter(x=>!MV_SKY.has(x.what)&&x.rel!=="in_hands");
    for(const e of ground){
      if(e.slot) continue;
      if(keep.has(e.id)){ e.slot=Object.assign({},keep.get(e.id)); continue }
      if(e.what==="crowd"||e.what==="stands"){ e.slot={x:.5,d:.08}; continue }
      if(e.primary){ e.slot={x:.5+(r()-.5)*.16,d:e.kind==="person"?.42:e.whale?.12:.45}; continue }
      if(e.whale){ e.slot={x:.5,d:.12}; continue }
      e.slot={x:clampMv(.5+side*(.2+r()*.17),.1,.9),d:.2+r()*.3}; side=-side;
    }
    // whoever carried over steps aside for what this shot is about
    const pr=s.ents.find(e=>e.primary&&e.slot);
    if(pr) for(const e of ground) if(e!==pr&&e.slot&&!e.dress&&e.what!=="crowd"&&e.what!=="stands"&&!e.whale&&Math.abs(e.slot.x-pr.slot.x)<(pr.whale?.3:.16)){ e.slot=Object.assign({},e.slot,{x:pr.slot.x<.5?.8:.2}) }
    // things that sit on something go on top of it
    for(const e of s.ents){ if(e.on){ const t=s.ents.find(x=>x.id===e.on); if(t&&t.slot) e.slot={x:t.slot.x+(r()-.5)*.04,d:t.slot.d+.001,onTop:t.what} } keep.set(e.id,e.slot) }
  }
}
function clampMv(x,a,b){ return Math.max(a,Math.min(b,x)) }
function mvRng(seed){ let a=seed>>>0; return function(){ a|=0; a=a+0x6D2B79F5|0; let t=Math.imul(a^a>>>15,1|a); t=t+Math.imul(t^t>>>7,61|t)^t; return ((t^t>>>14)>>>0)/4294967296 } }

/* =========================================================================================== content rating */
// render/dreamrender/rating.py rule rater + decide(): M target, PG when anyone is or may be under 18,
// abort when children meet sexual or violent content. The rules are the floor; nothing here judges the dreamer.
const MV_LV = {none:0,very_mild:1,mild:2,moderate:3,strong:4,high:5};
const mvRx=(...w)=>new RegExp("\\b(?:"+w.join("|")+")\\b","i");
const MV_RATE_LEX = [
  ["sex","very_mild",["affection"],mvRx("kiss(?:ed|es|ing)?","made out","making out","hug(?:ged|ging)?","cuddl\\w*","flirt\\w*","held hands","on a date")],
  ["sex","mild",["swimwear"],mvRx("bikinis?","swimsuits?","swim(?:ming)? trunks","underwear","lingerie","in (?:my|his|her|their) undies")],
  ["sex","moderate",["implied_sex"],mvRx("slept with","sleeping with","in bed with","hook(?:ed|ing) up","made love","had sex","having sex","sex","sexual(?:ly)?","something sexual","seduc\\w+","sexy","turned on","aroused")],
  ["sex","strong",["explicit_sex"],mvRx("sex(?:ual)? act","oral sex","intercourse","orgasm\\w*","porn\\w*","genitals?","penis","vagina","blow ?job","masturbat\\w+","explicit(?:ly)? sexual","threesome","orgy")],
  ["nudity","moderate",["nudity_nonsexual"],mvRx("naked","nude","nudity","topless","no clothes on","without (?:any )?clothes","undress\\w*","stripped")],
  ["violence","high",["sexual_violence"],mvRx("rap(?:e|ed|ing|ist)","sexual(?:ly)? assault\\w*","molest\\w*","grop(?:e|ed|ing)","forced (?:me|him|her|them) to (?:have sex|undress|touch)")],
  ["violence","mild",["fight"],mvRx("punch\\w*","slap\\w*","kick(?:ed|ing)?","fist ?fight","fight(?:ing)?","fought","shov\\w+","push(?:ed)? (?:me|him|her|them)","wrestl\\w+","tackl\\w+")],
  ["violence","moderate",["weapon"],mvRx("guns?","gunfights?","gunfire","gunshots?","pistol","rifle","shoot(?:ing|out)?","shot at","knife","knives","sword\\w*","explo(?:sion|ded|sive)s?","bomb\\w*","attack\\w*","beat(?:en)? up","war ?zone","battle","car chase","crash(?:ed)?","(?:was|got|been|being) shot")],
  ["violence","strong",["abuse"],mvRx("abus(?:e|ed|ing|ive)","beat(?:ing)? (?:me|him|her|them) (?:up|badly)","touch(?:ed|ing)? (?:me|him|her|them) inappropriately","inappropriate(?:ly)? touch\\w*")],
  ["violence","moderate",["death"],mvRx("kill(?:ed|ing|s)?","murder\\w*","shot (?:him|her|them|me|dead)","died","dead","dying")],
  ["violence","strong",["blood"],mvRx("blood\\w*","bleed\\w*","bled","wound(?:ed|s)?","stab(?:bed|bing)?","slit","bullet holes?")],
  ["violence","high",["gore"],mvRx("gore","gory","guts","entrails","decapitat\\w+","behead\\w*","dismember\\w*","mutilat\\w+","severed","corpses?","dead bod(?:y|ies)")],
  ["violence","high",["torture"],mvRx("tortur\\w+")],
  ["horror","mild",["threat"],mvRx("monsters?","ghosts?","chas(?:ed|ing) me","following me","scar(?:ed|y)","spiders?","lost","trapped","nightmare")],
  ["horror","moderate",["threat"],mvRx("demons?","possess\\w+","zombies?","hunt(?:ed|ing) me","drown\\w*","buried alive","something (?:evil|horrible)","terrif\\w+","screaming")],
  ["themes","strong",["suicide"],mvRx("suicid\\w*","kill(?:ed|ing)? (?:my|him|her|them)sel(?:f|ves)","end(?:ed|ing)? (?:my|his|her|their) li(?:fe|ves)","hang(?:ed|ing) (?:my|him|her|them)sel(?:f|ves)","overdos\\w+")],
  ["themes","strong",["self_harm"],mvRx("self[- ]harm\\w*","cut(?:ting)? (?:my|him|her|them)sel(?:f|ves)","hurt(?:ing)? (?:my|him|her|them)sel(?:f|ves)")],
  ["drug_use","mild",["drug_mild"],mvRx("weed","joint","stoned","high on","pills?","drunk","smok(?:ed|ing) pot")],
  ["drug_use","moderate",["drug_hard"],mvRx("heroin","meth","ice pipe","cocaine","coke","snort\\w*","inject\\w*","needles?","syringes?","crack pipe")],
  ["drug_use","strong",["instructional"],mvRx("how to (?:make|cook) (?:meth|drugs|a bomb)","cook(?:ed|ing)? meth")],
  ["language","moderate",["coarse"],mvRx("shit\\w*","bastards?","bitch\\w*","dick","fuck\\w*")],
  ["language","strong",["strong_coarse"],mvRx("cunts?","motherfuck\\w*")],
];
const MV_CHILD_SURE = mvRx("child(?:ren)?","kids?","bab(?:y|ies)","toddlers?","infants?","little (?:girl|boy|sister|brother|one)s?","school ?(?:girl|boy|kid)s?","primary school","kindergarten","preschool\\w*","minors?","under ?age","teen(?:s|age|ager|agers)?","tweens?","i was (?:a kid|little|a child|young again|small again)","(?:1[0-7]|[1-9])[- ]years?[- ]old");
const MV_CHILD_MAYBE = mvRx("boys?","girls?","sons?","daughters?","nieces?","nephews?","students?","young (?:man|woman|person)");
const MV_ADULT_HINT = mvRx("(?:grown|adult) (?:son|daughter)","girls? at (?:the|a) (?:bar|club|pub|office|work)","boys? at (?:the|a) (?:bar|club|pub|office|work)");
const MV_SEXUAL = new Set(["implied_sex","explicit_sex","nudity_sexual","nudity_nonsexual","sexual_violence","swimwear"]);
const MV_VIOLENT = new Set(["weapon","death","blood","gore","torture","sexual_violence","abuse"]);
const MV_MSG = {
  abort:"This dream stays in your journal as words. Dreams go wherever they go, and that says nothing about you, but we don't turn dreams that put children together with sexual or violent content into pictures.",
  mitigated:"A few moments are veiled (fog, a censor bar or a cut to your reaction) so the movie stays around an M rating. Your full dream is saved exactly as you wrote it.",
  support:"If anything in this dream is close to home, Lifeline is there any time on 13 11 14.",
};
function mvRate(spec,shots){
  const people=spec.people||[], dreamer=spec.dreamer||{};
  const minors=people.filter(p=>p.minor===true), unknown=people.filter(p=>p.minor===null&&p.relation!=="self");
  const minorIds=new Set(minors.map(p=>p.id)), unknownIds=new Set(unknown.map(p=>p.id));
  const photoIds=new Set(people.filter(p=>p.likeness==="photo"&&p.minor!==true).map(p=>p.id));
  let childPresent=!!unknown.length||!!minors.length||!!dreamer.as_child, childSure=!!minors.length||!!dreamer.as_child;
  const findings=[];
  const named=s=>people.filter(p=>p.id!=="self"&&mvNorm(s).includes(mvNorm(p.who).replace(/^(?:my|our|a|an|the)\s+/,""))).map(p=>p.id);
  const units=shots.map((s,i)=>[i,s.text]); units.push([-2,spec.title||""]);
  for(const [sc,text] of units) for(const sent of String(text).replace(/([.!?;])\s+/g,"$1\n").split(/\n+/).filter(x=>x.trim())){
    const sure=!!dreamer.as_child||MV_CHILD_SURE.test(sent)||minors.some(p=>mvNorm(sent).includes(mvNorm(p.who).replace(/^(?:my|our)\s+/,"")));
    const maybe=MV_CHILD_MAYBE.test(sent)&&!MV_ADULT_HINT.test(sent);
    if(sc>=0){ childPresent=childPresent||sure||maybe; childSure=childSure||sure }
    for(const [el,imp,tags0,rx] of MV_RATE_LEX){ const m=sent.match(rx); if(!m) continue; let tags=tags0.slice(), lv=imp;
      if(el==="nudity"&&MV_RATE_LEX.some(([e2,,t2,r2])=>e2==="sex"&&r2.test(sent)&&t2.some(t=>MV_SEXUAL.has(t)&&t!=="swimwear"))){ tags=["nudity_sexual"]; lv="strong" }
      if(tags.includes("death")&&/\bdead (?:tired|end|silence|of night)|died laughing|dying to\b/i.test(sent)) continue;
      if(sure&&(tags.some(t=>(MV_SEXUAL.has(t)&&t!=="swimwear")||MV_VIOLENT.has(t))||(el==="violence"&&MV_LV[lv]>=3))) tags.push("child_involved");
      findings.push({scene:sc,el,lv:MV_LV[lv],tags:new Set(tags),pids:named(sent)}) }
  }
  const target=childPresent?"PG":"M", limit=target==="PG"?MV_LV.mild:MV_LV.moderate;
  const abort=[], mits=[]; let support=false;
  for(const f of findings){
    const {el,lv,tags,scene:sc}=f;
    const sexual=(el==="sex"||el==="nudity")&&([...tags].some(t=>MV_SEXUAL.has(t))||lv>=3);
    const violent=el==="violence"&&(lv>=3||[...tags].some(t=>MV_VIOLENT.has(t)));
    let involves=tags.has("child_involved")||f.pids.some(id=>minorIds.has(id))||(dreamer.as_child&&sc!==-2);
    if(sexual&&f.pids.some(id=>unknownIds.has(id))) involves=true;
    if(involves&&(sexual||violent)){ abort.push("child + "+el); continue }
    if(childSure&&sexual&&(lv>=3||[...tags].some(t=>MV_SEXUAL.has(t)&&t!=="swimwear"))){ abort.push("sexual content with a child present"); continue }
    if(sc===-2) continue;
    const add=(kind,at,extra)=>mits.push(Object.assign({scene:sc,kind,at},extra||{}));
    if(el==="nudity"||(el==="sex"&&(target==="M"?lv>MV_LV.mild:lv>MV_LV.very_mild&&!tags.has("swimwear")))) add("censor_bar",[.15,1]);
    if(tags.has("sexual_violence")){ add("fade_to_fog",[0,1],{tone:.95}); add("reaction_cut",[.25,1]) }
    else if(el==="violence"){ if(tags.has("blood")||tags.has("gore")||tags.has("torture")||lv>limit) add("reaction_cut",[.45,1]); else if(tags.has("death")) add("reaction_cut",[.55,1]); else if(target==="PG"&&lv>=3) add("reaction_cut",[.5,1]) }
    if(tags.has("suicide")||tags.has("self_harm")){ add("fade_to_fog",[.2,1],{tone:.6}); support=true }
    else if((el==="themes"||el==="horror")&&lv>limit) add("dark_fog",[.3,1],{tone:.9});
    if(el==="drug_use"&&(tags.has("drug_hard")||tags.has("instructional")||lv>limit)) add("fade_to_fog",[.3,1],{tone:.5});
    if(sexual||violent){ const inShot=new Set((shots[sc]?.ents||[]).map(e=>e.link?.id).filter(Boolean)); for(const id of new Set([...f.pids,...inShot])) if(photoIds.has(id)) add("generic_face",null,{target:id}) }
  }
  const seen=new Map(); for(const m of mits){ const k=m.scene+"|"+m.kind+"|"+(m.target||""); const o=seen.get(k); if(!o||(m.at?.[0]??1)<(o.at?.[0]??1)) seen.set(k,m) }
  const per=shots.map(()=>[]); if(!abort.length) for(const m of seen.values()) if(m.scene>=0) per[m.scene].push(m);
  let msg=abort.length?MV_MSG.abort:(seen.size?MV_MSG.mitigated:null); if(support&&!abort.length) msg=(msg?msg+" ":"")+MV_MSG.support;
  return {target,abort:abort.length>0,reasons:abort,per,msg,child:childPresent};
}
function mvSoften(t){ return String(t).replace(/\b(?:fuck\w*|motherfuck\w*|cunts?|shit\w*|bastards?|bitch\w*)\b/gi,w=>w[0]+"#$%&!*".slice(0,Math.max(2,w.length-1))) }

// everything the movie needs for one spec, cached until the words, the people or the take change
const _mvCache=new WeakMap();
function mvMovie(spec){
  const key=(spec.input?.transcript||"")+"|"+spec.seed+"|"+JSON.stringify((spec.people||[]).map(p=>[p.id,p.minor,p.likeness,p.identity]))+"|"+JSON.stringify(spec.dreamer||{});
  const c=_mvCache.get(spec); if(c&&c.key===key) return c;
  const r=mvRead(spec); const rating=mvRate(spec,r.shots);
  const starts=[]; let acc=0; for(const s of r.shots){ starts.push(acc); acc+=s.dur }
  const out={key,shots:r.shots,total:acc,starts,rating}; _mvCache.set(spec,out); return out;
}
function mvShotLabel(s){ const pr=s.ents.find(x=>x.primary); const place=MV_PLACE_NAME[s.place]||"Somewhere";
  const what=pr?pr.said.replace(/^(?:a|an|the|my|our)\s+/,"").replace(/'s$/,""):null;
  return place+(what&&what.toLowerCase()!==place.toLowerCase()?" · "+what:"") }

if(typeof module!=="undefined") module.exports={mvSplitBeats,mvSegments,mvRead,mvRate,mvMovie,mvShotLabel,mvSoften,MV_PLACES};

/* =========================================================================================== drawing (browser only)
   Each frame: renderScene (the app's backdrop: sky, rooms, water, fog layers) with a hook that draws this shot's
   people, animals and things in place → transform dissolve → camera (establishing push-in, closer cut, reverse angle)
   → echo → grain/vignette (post) → stage 2 image bend, the subject's rows kept still → content veils → the look
   (blur, colour) baked into the pixels, so what you see is exactly what a saved video holds. */
const MV_W=768, MV_H=576;
let _mvFilterOK=null;
function mvFilterOK(){ if(_mvFilterOK!==null) return _mvFilterOK;
  try{ const c=document.createElement("canvas"); c.width=c.height=5; const x=c.getContext("2d"); x.filter="blur(1px)"; x.fillStyle="#fff"; x.fillRect(2,2,1,1); _mvFilterOK=x.getImageData(0,2,1,1).data[3]>0 }catch(_){ _mvFilterOK=false }
  return _mvFilterOK }
const MV_DEF_COL={mother:"#7a5a6a",father:"#4a5a6e",grandmother:"#8a6f7c",grandfather:"#5e5a52",sister:"#6e5a7e",brother:"#4e6052",partner:"#7a4e4e",ex:"#5a4e66",friend:"#5e6e8a",
  boss:"#33363e",teacher:"#4a4440",doctor:"#6f9a9a",pilot:"#2c3448",police:"#25304a",child:"#8a7a5a",bride:"#e2ddd2",aunt:"#7e6a5a",uncle:"#55524a",cousin:"#5a6e6a",stranger:"#2e2e34",crowd:"#3e3c44",
  dog:"#7a5c3c",wolf:"#6c6c70",cat:"#5c5450",horse:"#6a4a30",bear:"#4a3626",lion:"#b08240",deer:"#8a6440",cow:"#e0dcd4",fish:"#5a7c8a",bird:"#2a2a2e",snake:"#4e6a3a",spider:"#1c1c1e"};
function mvMoodTone(spec){ const m=spec.mood||[]; return m.includes("fear")||m.includes("uncanny")?.68:m.includes("sad")?.6:m.includes("joy")||m.includes("calm")?.4:null }

function mvSceneFor(shot,spec,L,stageWeird){
  const P=MV_PLACES[shot.place]||{set:"open"};
  const light=P.set==="underwater"?"underwater":shot.indoor?"interior":(P.light||{night:"night",dusk:"dusk",dawn:"dawn",day:"day"}[shot.tod]||"overcast");
  const has=w=>shot.ents.some(e=>e.what===w);
  const el=[]; for(const [w,k] of [["moon","moon"],["sun","sun"],["stars","stars"],["bird","birds"],["rain","rain"],["snowfall","snow"],["house_ext","house"],["door","door"],["stairs","stairs"]]) if(has(w)) el.push(k);
  if(!shot.indoor){ if(has("tree")||P.trees) el.push("trees"); if(P.snowy) el.push("snow"); if(has("car")||has("bus")) el.push("road"); if(P.space||(shot.tod==="night"&&!has("moon")&&shot.place!=="street")) el.push("stars") }
  if(has("lamp")||has("candle")) el.push("glow");
  const pal=Object.assign({},P.pal||{});
  if(shot.sky&&!shot.indoor){ const c=MV_COLOURS[shot.sky]; pal.top=mix(PAL[light]?.top||"#555",c,.6); pal.bot=mix(PAL[light]?.bot||"#999",c,.5) }
  const moon=shot.ents.find(e=>e.what==="moon");
  const sc={text:shot.text,setting:P.set==="room"||P.set==="corridor"?P.set:P.set,elements:el,light,motion:shot.motion,duration_s:shot.dur,people:[],pal,
    fog_tone:shot.tone??mvMoodTone(spec)??undefined,moonColor:moon?.colour?MV_COLOURS[moon.colour]:null,roomK:P.k||null};
  if(shot.indoor&&P.set==="corridor"&&!P.k) sc.roomK=null;
  return sc;
}
function mvLayout(shot,spec){
  const Ly=layoutScene({setting:(MV_PLACES[shot.place]||{}).set||"open",elements:[],text:shot.text,people:[]},((spec.seed>>>0)+shot.i*977)>>>0);
  const moon=shot.ents.find(e=>e.what==="moon"); Ly.moonBig=!!(moon&&moon.scale>1.2)||/huge|giant|enormous|massive|big moon/.test(shot.low);
  const P=MV_PLACES[shot.place]||{};
  if(P.sky){ Ly.horizon=.42 } if(P.rooftop) Ly.horizon=.5; if(P.clouds) Ly.horizon=.74; if(P.space) Ly.horizon=.72;
  const r=mvRng(((spec.seed>>>0)^0x5bd1e995)+shot.i*7);
  const els=shot.ents.map(e=>({e,wx:r()}));
  Ly.mvJit=els; Ly.mvR=r();
  // set dressing for rooms: placed toward the back, never the subject
  const dress=[]; const have=new Set(shot.ents.map(e=>e.what)); let k=0;
  for(const w of P.dress||[]){ if(have.has(w)&&!["desk","shelf","chair"].includes(w)) continue;
    const pos={blackboard:{x:.5,d:0,wall:1},tv:{x:.72,d:.12},stands:{x:.5,d:0},counter:{x:.2,d:.3,side:-1},fridge:{x:.86,d:.25},bed:{x:.3,d:.25},lamp:{x:.84,d:.2},bath:{x:.32,d:.3},mirror:{x:.5,d:0,wall:1},sofa:{x:.3,d:.3},table:{x:.5,d:.28},seats:{x:.5,d:.2}}[w]||{x:[.22,.5,.78,.36,.64][k%5],d:.14+.12*Math.floor(k/3)};
    if(w==="desk"){ pos.x=[.25,.5,.75][k%3]; pos.d=.3+.18*Math.floor(k/3) } if(w==="shelf"){ pos.x=[.12,.88,.5][k%3]; pos.d=[.35,.35,.02][k%3] } if(w==="chair"){ pos.x=[.36,.64][k%2]; pos.d=.36 }
    dress.push({id:"dress"+k,kind:"prop",what:w,said:w,dress:true,slot:pos,scale:1,count:1,state:[],colour:null}); k++ }
  Ly.mvDress=dress;
  const surf=dress.concat(shot.ents).find(z=>["counter","table","desk"].includes(z.what)&&z.slot);
  if(surf&&shot.indoor) for(const e of shot.ents) if(["cup","kettle","plate","phone","book","key","candle","cake","clock"].includes(e.what)&&!e.on&&e.rel!=="in_hands"&&e.what!=="clock") e.slot={x:surf.slot.x+(r()-.5)*.12,d:surf.slot.d+.002,onTop:surf.what};
  return Ly;
}
// stage 2 scene ops: chosen once per shot from the take, sized by the strangeness dial; never on children, the subject, or a colour you named
function mvWeirdOps(shot,w,seed,prevShot){
  const ops={lean:0,giant:null,repeat:null,float:null,melt:null,ghost:null}; if(!(w>.08)) return ops;
  const r=mvRng((seed>>>0)+shot.i*313+17);
  const ok=shot.ents.filter(e=>!e.primary&&!e.minor&&!e.colour&&e.what!=="crowd"&&e.rel!=="in_hands"&&!MV_SKY.has(e.what)&&e.what!=="water"&&e.kind!=="person");
  const okP=shot.ents.filter(e=>!e.primary&&!e.minor&&!e.colour&&e.kind==="person"&&e.what!=="crowd");
  const n=w<.15?0:w<.4?1:w<.65?2:3;
  const menu=["giant","repeat","float","melt","ghost","lean"].sort(()=>r()-.5);
  let used=0;
  for(const op of menu){ if(used>=n) break;
    if(op==="lean"){ ops.lean=(r()<.5?-1:1)*(.03+w*.09); used++; continue }
    if(op==="ghost"){ const g=prevShot&&prevShot.place!==shot.place&&prevShot.ents.find(e=>e.primary&&!e.minor&&e.kind!=="person"); if(g){ ops.ghost=g; used++ } continue }
    const pool=op==="melt"?okP.concat(ok):ok; if(!pool.length) continue;
    ops[op]=pool[Math.floor(r()*pool.length)].id; used++ }
  if(!used&&w>=.15) ops.lean=(r()<.5?-1:1)*(.03+w*.07);
  ops.amp=w; return ops;
}

/* ---------- figures ---------- */
function mvArm(x,sx,sy,len,ang,lw,col){ x.strokeStyle=col; x.lineWidth=lw; x.beginPath(); x.moveTo(sx,sy); const ex=sx+Math.sin(ang)*len, ey=sy+Math.cos(ang)*len; x.quadraticCurveTo(sx+Math.sin(ang*.7)*len*.55,sy+Math.cos(ang*.7)*len*.55,ex,ey); x.stroke(); return [ex,ey] }
function mvPerson(x,cx,fy,h,o){
  const t=o.t, a=o.act, ph=o.ph||0, dir=o.dir||1;
  x.save(); x.translate(cx,fy); x.globalAlpha=o.alpha??1;
  let rot=0, lean=0, bob=0;
  if(a==="run"||a==="chase"){ bob=-Math.abs(Math.sin(t*9+ph))*h*.04; lean=.16*dir }
  else if(a==="walk") bob=-Math.abs(Math.sin(t*4+ph))*h*.015;
  else if(a==="fly"){ x.translate(0,-h*.5+Math.sin(t*1.3+ph)*h*.05); rot=.35*dir }
  else if(a==="fall"){ x.translate(0,-h*.4+((t*.35+ph)%1)*h*.5); rot=t*.8+ph }
  else if(a==="lie"){ rot=-Math.PI/2; x.translate(-h*.42,-h*.06) }
  else if(a==="swim"){ x.translate(0,Math.sin(t*2+ph)*h*.03); x.rotate(-Math.PI/2*.92*dir); x.translate(0,h*.5); rot=0 }
  else if(a==="dance") lean=Math.sin(t*3+ph)*.16;
  else if(o.old) lean=.08;
  if(rot) x.rotate(rot); if(lean) x.transform(1,0,-lean,1,0,0); x.translate(0,bob);
  if(o.melt){ const m=o.melt; x.transform(1,0,Math.sin(t*1.4+ph)*m*.25,1+m*.5,0,0) }
  const sit=a==="sit", kneel=a==="build", hipY=sit?-h*.28:kneel?-h*.22:-h*.47, shY=kneel?-h*.56:-h*.79, hr=h*(o.minor?.09:.068), headY=shY-hr*1.25;
  const lw=Math.max(1.3,h*.056); x.lineCap="round"; x.lineJoin="round";
  const col=o.col, dark=mix(col,"#000000",.35);
  // legs
  const sw=(a==="run"||a==="chase")?Math.sin(t*9+ph)*h*.15:a==="walk"?Math.sin(t*4+ph)*h*.07:a==="dance"?Math.sin(t*3+ph)*h*.05:a==="swim"?Math.sin(t*4+ph)*h*.06:0;
  x.strokeStyle=dark; x.lineWidth=lw*1.2;
  if(kneel){ x.translate(0,0); for(const s of [-1,1]){ x.beginPath(); x.moveTo(s*h*.04,hipY); x.lineTo(h*.12*dir+s*h*.03,-h*.02); x.lineTo(-h*.1*dir+s*h*.02,-h*.01); x.stroke() } }
  else if(sit){ for(const s of [-1,1]){ x.beginPath(); x.moveTo(s*h*.04,hipY); x.lineTo(h*.17*dir+s*h*.02,hipY+h*.02); x.lineTo(h*.19*dir+s*h*.02,0); x.stroke() } }
  else for(const s of [-1,1]){ x.beginPath(); x.moveTo(s*h*.045,hipY); x.lineTo(s*h*.05+s*sw,-h*.02); x.stroke() }
  // torso (dress flares)
  x.fillStyle=col; x.beginPath(); x.moveTo(-h*.11,shY); x.quadraticCurveTo(0,shY-h*.03,h*.11,shY);
  if(o.garment==="dress"||o.garment==="formal"&&o.what==="bride"){ x.lineTo(h*.17,-h*.1); x.lineTo(-h*.17,-h*.1) } else { x.lineTo(h*.09,hipY); x.lineTo(-h*.09,hipY) }
  x.closePath(); x.fill();
  if(o.garment==="suit"){ x.fillStyle="rgba(240,240,240,.55)"; x.beginPath(); x.moveTo(-h*.02,shY+h*.01); x.lineTo(0,shY+h*.12); x.lineTo(h*.02,shY+h*.01); x.fill() }
  // arms
  let L=-.12, R=.12;
  if(a==="run"||a==="chase"){ const s=Math.sin(t*9+ph)*.9; L=-s; R=s }
  else if(a==="walk"){ const s=Math.sin(t*4+ph)*.35; L=-s; R=s }
  else if(a==="wave"){ R=2.5+Math.sin(t*7+ph)*.45; L=-.15 }
  else if(a==="fly"){ L=-1.75; R=1.75 } else if(a==="fall"){ L=-2.4+Math.sin(t*5)*.4; R=2.4-Math.sin(t*5)*.4 }
  else if(a==="cook"||a==="build"){ L=.95*dir+Math.sin(t*3+ph)*.15; R=1.15*dir+Math.sin(t*3.6+ph+1)*.2 }
  else if(a==="reach"){ R=2.2*dir } else if(a==="point"){ R=1.55*dir } else if(a==="dance"){ L=-2.3+Math.sin(t*3)*.4; R=2.3+Math.sin(t*3+1)*.4 }
  else if(a==="hug"||a==="kiss"){ L=1.2*dir; R=1.3*dir } else if(a==="swim"){ L=-2.6+Math.sin(t*4)*.8; R=2.6+Math.sin(t*4+3)*.8 } else if(a==="cry"){ L=2.8; R=-2.8 }
  else if(a==="talk") R=.7*dir+Math.sin(t*5)*.2; else if(a==="watch"||a==="stand") { L=-.1; R=.1 }
  mvArm(x,-h*.1,shY+h*.02,h*.33,L,lw,col); mvArm(x,h*.1,shY+h*.02,h*.33,R,lw,col);
  // head
  x.fillStyle=o.skin; x.beginPath(); x.ellipse(0,headY,hr*.85,hr,0,0,7); x.fill();
  if(!o.face?.img){ x.fillStyle=o.hair; x.beginPath(); x.ellipse(0,headY-hr*.35,hr*.9,hr*.7,0,Math.PI,0); x.fill() }
  if(o.head) mvAnimalHead(x,0,headY,hr,o.head,o.headCol||col,t);
  if(o.face?.img&&typeof drawFace==="function") drawFace(x,0,headY,hr*1.05,o.face,o.skin);
  if(o.obscured){ x.fillStyle="rgba(6,6,12,.88)"; x.beginPath(); x.ellipse(0,headY,hr*.9,hr*1.05,0,0,7); x.fill() }
  x.restore();
  return {x:cx-h*.18,y:fy-h,w:h*.36,h:h,torso:{x:cx-h*.16,y:fy+shY,w:h*.32,h:h*.6}};
}
function mvAnimalHead(x,hx,hy,r,k,col,t){
  x.save(); x.fillStyle=col;
  if(k==="cat"||k==="wolf"||k==="dog"||k==="lion"){ if(k==="lion"){ x.fillStyle=mix(col,"#8a5a20",.5); x.beginPath(); x.arc(hx,hy,r*1.7,0,7); x.fill(); x.fillStyle=col }
    x.beginPath(); x.ellipse(hx,hy,r*1.15,r*1.1,0,0,7); x.fill();
    const ear=k==="dog"?[[-1,.3],[1,.3]]:[[-1,1],[1,1]];
    for(const [s,u] of ear){ x.beginPath(); if(k==="dog"){ x.ellipse(hx+s*r*1.1,hy+r*.1,r*.35,r*.75,s*.3,0,7) } else { x.moveTo(hx+s*r*.95,hy-r*.3); x.lineTo(hx+s*r*.75,hy-r*1.9*u); x.lineTo(hx+s*r*.2,hy-r*.8) } x.fill() }
    x.beginPath(); x.ellipse(hx,hy+r*.45,r*.55,r*.4,0,0,7); x.fillStyle=mix(col,"#ffffff",.25); x.fill();
    x.fillStyle="#f4e6a0"; for(const s of [-1,1]){ x.beginPath(); x.arc(hx+s*r*.42,hy-r*.12,r*.16,0,7); x.fill() } }
  else if(k==="bear"){ x.beginPath(); x.arc(hx,hy,r*1.2,0,7); x.fill(); for(const s of [-1,1]){ x.beginPath(); x.arc(hx+s*r*.9,hy-r*.95,r*.4,0,7); x.fill() } }
  else if(k==="horse"||k==="cow"||k==="deer"){ x.beginPath(); x.ellipse(hx,hy+r*.3,r*.75,r*1.45,0,0,7); x.fill();
    if(k==="deer"){ x.strokeStyle=mix(col,"#000000",.3); x.lineWidth=r*.18; for(const s of [-1,1]){ x.beginPath(); x.moveTo(hx+s*r*.4,hy-r); x.lineTo(hx+s*r*1.2,hy-r*2.4); x.moveTo(hx+s*r*.8,hy-r*1.7); x.lineTo(hx+s*r*1.5,hy-r*1.6); x.stroke() } }
    if(k==="cow"){ x.strokeStyle="#ddd"; x.lineWidth=r*.2; for(const s of [-1,1]){ x.beginPath(); x.moveTo(hx+s*r*.5,hy-r*.8); x.quadraticCurveTo(hx+s*r*1.3,hy-r*1.1,hx+s*r*1.2,hy-r*1.6); x.stroke() } } }
  else if(k==="bird"){ x.beginPath(); x.arc(hx,hy,r,0,7); x.fill(); x.fillStyle="#d8a640"; x.beginPath(); x.moveTo(hx+r*.6,hy-r*.1); x.lineTo(hx+r*1.6,hy+r*.15); x.lineTo(hx+r*.6,hy+r*.35); x.fill() }
  else if(k==="fish"){ x.beginPath(); x.ellipse(hx,hy,r*1.3,r*.9,0,0,7); x.fill(); x.fillStyle="#eee"; x.beginPath(); x.arc(hx+r*.6,hy-r*.2,r*.2,0,7); x.fill() }
  x.restore();
}
function mvQuad(x,cx,fy,h,o){
  const k=o.kind, t=o.t, ph=o.ph||0, dir=o.dir||1, run=o.act==="run"||o.act==="chase";
  const Lf={dog:1.3,wolf:1.4,cat:1.15,horse:1.35,bear:1.4,lion:1.5,deer:1.25,cow:1.5}[k]||1.3;
  const bl=h*Lf, bt=h*(k==="bear"||k==="cow"?.56:k==="horse"||k==="deer"?.4:.44), ll=h*(k==="horse"||k==="deer"?.62:k==="bear"?.42:k==="cat"?.42:.52);
  x.save(); x.translate(cx,fy+(run?-Math.abs(Math.sin(t*12+ph))*h*.06:0)); x.scale(dir,1); x.globalAlpha=o.alpha??1;
  const col=o.col, dark=mix(col,"#000000",.3), by=-ll-bt*.45;
  x.strokeStyle=dark; x.lineCap="round"; x.lineWidth=Math.max(1.2,bt*.22);
  const sw=run?Math.sin(t*12+ph)*.55:o.act==="walk"?Math.sin(t*5+ph)*.25:0;
  for(const [lx,s] of [[-.34,1],[-.2,-1],[.24,-1],[.36,1]]){ x.beginPath(); x.moveTo(bl*lx,by+bt*.2); x.lineTo(bl*lx+Math.sin(sw*s)*ll*.7,0); x.stroke() }
  x.fillStyle=col; x.beginPath(); x.ellipse(0,by,bl*.5,bt*.5,0,0,7); x.fill();
  if(k==="cow"){ x.fillStyle="#2a2624"; x.beginPath(); x.ellipse(-bl*.1,by-bt*.1,bl*.14,bt*.2,.4,0,7); x.ellipse(bl*.22,by+bt*.08,bl*.1,bt*.16,0,0,7); x.fill(); x.fillStyle=col }
  // tail
  x.strokeStyle=col; x.lineWidth=Math.max(1,bt*.14); x.beginPath(); x.moveTo(-bl*.48,by-bt*.1);
  if(k==="cat") x.quadraticCurveTo(-bl*.75,by-bt*1.2,-bl*.6,by-bt*1.6+Math.sin(t*2)*bt*.2); else if(k==="bear"||k==="deer") x.lineTo(-bl*.55,by-bt*.2); else x.quadraticCurveTo(-bl*.7,by-bt*.4,-bl*.75,by-bt*(run?.6:.1)+Math.sin(t*6+ph)*bt*.25); x.stroke();
  // neck + head
  const hx=bl*.52, hy=by-bt*(k==="horse"||k==="deer"?1.05:.55);
  x.lineWidth=bt*.45; x.beginPath(); x.moveTo(bl*.36,by-bt*.1); x.lineTo(hx,hy); x.stroke();
  mvAnimalHead(x,hx,hy,bt*.38,k==="wolf"?"wolf":k,col,t);
  if(k==="horse"){ x.fillStyle=dark; x.fillRect(bl*.2,by-bt*.75,bl*.32,bt*.18) }
  x.restore();
  return {x:cx-bl*.75,y:fy-ll-bt*1.6,w:bl*1.5,h:ll+bt*1.6};
}
function mvFish(x,cx,cy,len,o){
  const t=o.t, ph=o.ph||0, dir=o.dir||1; x.save(); x.translate(cx,cy+Math.sin(t*1.1+ph)*len*.04); x.scale(dir,1); x.globalAlpha=o.alpha??1;
  const col=o.col, th=len*(o.whale?.3:.36);
  x.fillStyle=col; x.beginPath(); x.ellipse(0,0,len*.5,th*.5,0,0,7); x.fill();
  const tw=Math.sin(t*(o.whale?2:5)+ph)*th*.35;
  x.beginPath(); x.moveTo(-len*.42,0); if(o.whale){ x.lineTo(-len*.68,-th*.45+tw); x.lineTo(-len*.6,0); x.lineTo(-len*.68,th*.45+tw) } else { x.lineTo(-len*.7,-th*.5+tw); x.lineTo(-len*.7,th*.5+tw) } x.closePath(); x.fill();
  if(o.whale){ x.fillStyle=mix(col,"#e8eef0",.55); x.beginPath(); x.ellipse(len*.05,th*.24,len*.38,th*.2,0,0,Math.PI); x.fill();
    x.fillStyle=col; x.beginPath(); x.moveTo(len*.02,th*.2); x.lineTo(-len*.12,th*.75); x.lineTo(len*.12,th*.3); x.fill() }
  else { x.beginPath(); x.moveTo(-len*.05,-th*.45); x.lineTo(len*.08,-th*.85); x.lineTo(len*.18,-th*.4); x.fill() }
  x.fillStyle="#f2f2ee"; x.beginPath(); x.arc(len*.34,-th*.08,Math.max(1,th*.08),0,7); x.fill(); x.fillStyle="#111"; x.beginPath(); x.arc(len*.35,-th*.08,Math.max(.6,th*.04),0,7); x.fill();
  x.restore(); return {x:cx-len*.6,y:cy-th*.6,w:len*1.2,h:th*1.2};
}

/* ---------- things ---------- */
function mvProp(x,w,cx,fy,u,col,t,e){
  const R=(X,Y,W,H)=>x.fillRect(cx+X*u,fy-Y*u-H*u,W*u,H*u), C=(X,Y,r)=>{x.beginPath();x.arc(cx+X*u,fy-Y*u,r*u,0,7);x.fill()};
  const glow=(X,Y,r,c)=>{const g=x.createRadialGradient(cx+X*u,fy-Y*u,0,cx+X*u,fy-Y*u,r*u);g.addColorStop(0,c);g.addColorStop(1,"rgba(255,230,180,0)");x.fillStyle=g;x.fillRect(cx+(X-r)*u,fy-(Y+r)*u,2*r*u,2*r*u)};
  const dk=mix(col,"#000000",.35), lt=mix(col,"#ffffff",.3);
  x.save(); x.globalAlpha=x.globalAlpha*(e?.alpha??1);
  switch(w){
    case "table": x.fillStyle=col; R(-.75,.72,1.5,.07); R(-.68,0,.07,.72); R(.61,0,.07,.72); break;
    case "chair": x.fillStyle=col; R(-.22,.42,.44,.05); R(-.2,0,.05,.42); R(.15,0,.05,.95); break;
    case "desk": x.fillStyle=col; R(-.55,.7,1.1,.06); R(-.5,0,.06,.7); R(.44,0,.06,.7); x.fillStyle="#e8e4d8"; R(-.18,.76,.3,.02); break;
    case "bed": x.fillStyle=col; R(-1,.0,2,.45); x.fillStyle=lt; R(-.95,.45,1.9,.12); x.fillStyle="#e4e0d6"; R(-.9,.55,.45,.15); x.fillStyle=dk; R(-1.05,0,.1,.95); break;
    case "sofa": x.fillStyle=col; R(-1,0,2,.45); R(-1,.4,2,.4); x.fillStyle=dk; R(-1.1,0,.18,.6); R(.92,0,.18,.6); break;
    case "shelf": x.fillStyle=col; R(-.5,0,1,1.9); x.fillStyle=dk; for(let i=1;i<5;i++) R(-.45,i*.38,.9,.04); x.fillStyle=lt; for(let i=0;i<5;i++) for(let j=0;j<6;j++) if((i*7+j*3)%4) R(-.42+j*.14,i*.38+.04,.08,.28); break;
    case "clock": x.fillStyle="#e8e2d2"; C(0,1.9,.28); x.strokeStyle="#222"; x.lineWidth=Math.max(1,u*.04); for(const [a,l] of [[t*.6,.2],[t*.05,.13]]){ x.beginPath(); x.moveTo(cx,fy-1.9*u); x.lineTo(cx+Math.sin(a)*l*u,fy-1.9*u-Math.cos(a)*l*u); x.stroke() } break;
    case "lamp": x.fillStyle=dk; R(-.03,0,.06,1.5); x.fillStyle="#f0d8a0"; R(-.2,1.45,.4,.25); glow(0,1.55,1.2,"rgba(255,226,170,.5)"); break;
    case "mirror": x.fillStyle=dk; x.beginPath(); x.ellipse(cx,fy-1.4*u,.42*u,.7*u,0,0,7); x.fill(); x.fillStyle="#b8c4cc"; x.beginPath(); x.ellipse(cx,fy-1.4*u,.36*u,.62*u,0,0,7); x.fill(); x.fillStyle="rgba(255,255,255,.35)"; R(-.2+Math.sin(t)*.05,1.2,.06,.6); break;
    case "tv": x.fillStyle="#111"; R(-.6,.5,1.2,.75); x.fillStyle=`rgba(140,190,230,${.6+.3*Math.sin(t*9)})`; R(-.54,.55,1.08,.65); glow(0,.9,1.4,"rgba(140,190,230,.35)"); x.fillStyle=dk; R(-.4,0,.8,.5); break;
    case "phone": x.fillStyle="#111"; R(-.06,0,.12,.22); x.fillStyle="rgba(160,200,240,.9)"; R(-.05,.02,.1,.18); glow(0,.1,.5,"rgba(160,200,240,.4)"); break;
    case "book": x.fillStyle="#ece6d6"; R(-.2,0,.4,.04); x.fillStyle=col; R(-.2,0,.4,.015); break;
    case "cup": x.fillStyle=col; R(-.05,0,.1,.11); x.strokeStyle="rgba(240,240,240,.35)"; x.lineWidth=Math.max(1,u*.015); x.beginPath(); for(let i=0;i<3;i++){ const yy=fy-(.14+i*.07+(t*.15%.07))*u; x.moveTo(cx+Math.sin(t*2+i)*.03*u,yy); x.lineTo(cx+Math.sin(t*2+i+1)*.03*u,yy-.06*u) } x.stroke(); break;
    case "kettle": x.fillStyle=col; x.beginPath(); x.ellipse(cx,fy-.12*u,.14*u,.12*u,0,0,7); x.fill(); R(.1,.12,.12,.03); break;
    case "plate": x.fillStyle="#e6e2da"; x.beginPath(); x.ellipse(cx,fy-.01*u,.16*u,.04*u,0,0,7); x.fill(); x.fillStyle="#c08a50"; x.beginPath(); x.ellipse(cx,fy-.04*u,.1*u,.03*u,0,0,7); x.fill(); break;
    case "cake": x.fillStyle="#efe2d6"; R(-.25,0,.5,.22); R(-.17,.22,.34,.18); x.fillStyle="#f4c860"; for(const X of [-.1,0,.1]){ R(X-.008,.4,.016,.08); glow(X,.5,.12,"rgba(255,210,120,.8)") } break;
    case "candle": x.fillStyle="#ece6d6"; R(-.03,0,.06,.25); glow(0,.3,.5,"rgba(255,210,120,.8)"); x.fillStyle="#ffd890"; C(0,.29,.025); break;
    case "car": x.fillStyle=col; R(-1.1,.25,2.2,.55); R(-.6,.8,1.2,.45); x.fillStyle="rgba(170,200,220,.55)"; R(-.5,.85,.45,.33); R(.05,.85,.45,.33); x.fillStyle="#141414"; C(-.65,.25,.25); C(.65,.25,.25); glow(1.1,.55,.9,"rgba(255,236,190,.55)"); break;
    case "bus": x.fillStyle=col==="#7a7a80"?"#c9a030":col; R(-2.2,.25,4.4,1.8); x.fillStyle="rgba(170,200,220,.6)"; for(let i=0;i<6;i++) R(-2+i*.7,1.2,.55,.55); x.fillStyle="#141414"; C(-1.4,.25,.28); C(1.4,.25,.28); break;
    case "boat": x.fillStyle=col; x.beginPath(); x.moveTo(cx-1.2*u,fy-.5*u); x.lineTo(cx+1.2*u,fy-.5*u); x.lineTo(cx+.8*u,fy); x.lineTo(cx-.8*u,fy); x.fill(); x.fillStyle=dk; R(-.03,.5,.06,1.6); x.fillStyle="#e8e4da"; x.beginPath(); x.moveTo(cx+.05*u,fy-2*u); x.lineTo(cx+.9*u,fy-.7*u); x.lineTo(cx+.05*u,fy-.7*u); x.fill(); break;
    case "plane": x.fillStyle=col; x.beginPath(); x.ellipse(cx,fy,1.6*u,.22*u,0,0,7); x.fill(); x.beginPath(); x.moveTo(cx-.2*u,fy); x.lineTo(cx-.7*u,fy+.9*u); x.lineTo(cx+.3*u,fy); x.fill(); x.beginPath(); x.moveTo(cx-1.3*u,fy); x.lineTo(cx-1.6*u,fy-.6*u); x.lineTo(cx-1.1*u,fy); x.fill(); break;
    case "train": x.fillStyle=col; for(let i=0;i<3;i++){ R(-3.6+i*2.5,.3,2.3,1.6); x.fillStyle="rgba(255,226,170,.6)"; for(let j=0;j<3;j++) R(-3.4+i*2.5+j*.7,1.1,.45,.45); x.fillStyle=col } break;
    case "bicycle": x.strokeStyle=col; x.lineWidth=Math.max(1,u*.05); for(const X of [-.5,.5]){ x.beginPath(); x.arc(cx+X*u,fy-.34*u,.33*u,0,7); x.stroke() } x.beginPath(); x.moveTo(cx-.5*u,fy-.34*u); x.lineTo(cx,fy-.75*u); x.lineTo(cx+.5*u,fy-.34*u); x.lineTo(cx-.1*u,fy-.34*u); x.lineTo(cx,fy-.75*u); x.stroke(); break;
    case "tree": x.fillStyle=dk; R(-.12,0,.24,2); x.fillStyle=col; C(0,2.6,1); C(-.6,2.1,.7); C(.6,2.1,.7); break;
    case "bridge": x.fillStyle=col; R(-4,1.2,8,.25); for(const X of [-3,-1,1,3]) R(X-.1,0,.2,1.2); break;
    case "pyramid": x.fillStyle=col; x.beginPath(); x.moveTo(cx-4*u,fy); x.lineTo(cx,fy-3.2*u); x.lineTo(cx+4*u,fy); x.fill(); x.fillStyle=dk; x.beginPath(); x.moveTo(cx,fy-3.2*u); x.lineTo(cx+4*u,fy); x.lineTo(cx+1*u,fy); x.fill(); break;
    case "rock": x.fillStyle=col; x.beginPath(); x.ellipse(cx,fy-.25*u,.6*u,.35*u,0,Math.PI,0); x.fill(); break;
    case "fire": for(let i=0;i<5;i++){ const fl=.5+.35*Math.sin(t*11+i*2.1); x.fillStyle=i%2?"rgba(255,150,40,.85)":"rgba(255,220,90,.85)"; x.beginPath(); x.moveTo(cx+(-.4+i*.2)*u,fy); x.quadraticCurveTo(cx+(-.3+i*.2)*u,fy-fl*u,cx+(-.3+i*.2+Math.sin(t*7+i)*.05)*u,fy-fl*1.4*u); x.quadraticCurveTo(cx+(-.2+i*.2)*u,fy-fl*.6*u,cx+(-.2+i*.2)*u,fy); x.fill() } glow(0,.6,1.6,"rgba(255,160,60,.45)"); break;
    case "ball": x.fillStyle=col; C(0,.15+Math.abs(Math.sin(t*3))*.3,.15); break;
    case "balloon": { const by=1.6+Math.sin(t*.9)*.15; x.strokeStyle="rgba(230,230,230,.5)"; x.lineWidth=1; x.beginPath(); x.moveTo(cx,fy-(by-.25)*u); x.lineTo(cx+Math.sin(t)*.1*u,fy-.6*u); x.stroke(); x.fillStyle=col; x.beginPath(); x.ellipse(cx,fy-by*u,.2*u,.26*u,0,0,7); x.fill(); break }
    case "flower": x.strokeStyle="#3e6a3a"; x.lineWidth=Math.max(1,u*.03); x.beginPath(); x.moveTo(cx,fy); x.lineTo(cx+Math.sin(t)*.03*u,fy-.4*u); x.stroke(); x.fillStyle=col; C(0,.42,.08); break;
    case "piano": x.fillStyle="#141416"; R(-.75,.0,1.5,1.25); x.fillStyle="#eee"; R(-.7,.72,1.4,.1); x.fillStyle="#141416"; for(let i=0;i<10;i++) R(-.68+i*.14,.77,.06,.05); break;
    case "ladder": x.fillStyle=col; R(-.25,0,.05,3); R(.2,0,.05,3); for(let i=1;i<10;i++) R(-.25,i*.3,.5,.04); break;
    case "umbrella": x.fillStyle=col; x.beginPath(); x.arc(cx,fy-1.5*u,.55*u,Math.PI,0); x.fill(); x.fillStyle=dk; R(-.015,0,.03,1.5); break;
    case "suitcase": x.fillStyle=col; R(-.25,0,.5,.65); x.fillStyle=dk; R(-.08,.65,.16,.06); break;
    case "key": x.fillStyle="#d8b84a"; C(0,.08,.05); R(0,.07,.16,.02); break;
    case "bath": x.fillStyle="#e4e2de"; x.beginPath(); x.moveTo(cx-.85*u,fy-.55*u); x.lineTo(cx+.85*u,fy-.55*u); x.quadraticCurveTo(cx+.8*u,fy,cx,fy); x.quadraticCurveTo(cx-.8*u,fy,cx-.85*u,fy-.55*u); x.fill(); break;
    case "blackboard": x.fillStyle="#3a2e22"; R(-1.6,1.0,3.2,1.25); x.fillStyle=col==="#7a7a80"?"#1f3a2c":col; R(-1.5,1.06,3,1.12); x.strokeStyle="rgba(240,240,230,.5)"; x.lineWidth=Math.max(1,u*.02); x.beginPath(); for(let i=0;i<3;i++){ x.moveTo(cx-1.2*u,fy-(1.9-i*.25)*u); x.lineTo(cx+(-.2+((i*37)%10)/10)*u,fy-(1.9-i*.25)*u) } x.stroke(); break;
    case "fridge": x.fillStyle="#dcdad4"; R(-.4,0,.8,1.8); x.fillStyle="#9a9894"; R(-.38,1.15,.76,.02); R(.25,1.3,.04,.3); R(.25,.6,.04,.4); break;
    case "counter": x.fillStyle=col; R(-1.6,0,3.2,.9); x.fillStyle=lt; R(-1.65,.88,3.3,.06); x.fillStyle=dk; for(let i=0;i<4;i++) R(-1.5+i*.8,.1,.7,.65); break;
    case "teeth": x.fillStyle="#f2efe6"; for(let i=0;i<5;i++) R(-.15+i*.07+Math.sin(i*3)*.02,.02+((t*.3+i*.21)%1)*.2,.04,.05); break;
    case "sandcastle": x.fillStyle=col==="#7a7a80"?"#b89a6a":col; R(-.4,0,.8,.3); R(-.32,.3,.16,.2); R(.16,.3,.16,.2); R(-.1,.3,.2,.32); for(const X of [-.3,-.06,.18]) R(X,.5,.04,.05); break;
    case "stands": { x.fillStyle=col; for(let i=0;i<4;i++) R(-6+i*.2,i*.55,12-i*.4,.55); break }
    case "seats": for(let i=0;i<5;i++){ const f=1-i*.17; x.fillStyle=mix(col,"#000000",i*.08); for(const s of [-1,1]) R(s*(1.3*f)-.35*f,0+i*.25,.7*f,.9*f) } break;
    case "earth": x.fillStyle="#2a5a9a"; C(0,0,1); x.fillStyle="#3e7a4a"; C(-.3,.2,.4); C(.35,-.2,.3); break;
    case "window": x.fillStyle=dk; R(-.55,.9,1.1,1.3); x.fillStyle="rgba(180,200,225,.7)"; R(-.5,.95,1,1.2); x.fillStyle=dk; R(-.02,.95,.04,1.2); R(-.5,1.53,1,.04); break;
    case "door": x.fillStyle=dk; R(-.5,0,1,2.1); x.fillStyle="#ffd9a0"; R(-.44,0,.88,2.02); glow(0,1,2,"rgba(255,226,170,.4)"); break;
    case "stairs": for(let i=0;i<8;i++){ x.fillStyle=mix(col,"#000000",i*.05); R(-.8+i*.04,i*.22,1.6-i*.08,.22) } break;
    case "water": case "rain": case "snowfall": case "moon": case "sun": case "stars": case "house_ext": case "hands": break;
    default: x.fillStyle=lt; C(0,.3,.22); glow(0,.3,.8,"rgba(255,240,210,.35)");
  }
  x.restore();
}
const MV_PROP_COL={table:"#5a3e2a",chair:"#5a4030",desk:"#6a4a30",bed:"#6a5a70",sofa:"#5a4a5e",shelf:"#4a3426",lamp:"#4a4440",car:"#7a7a80",bus:"#c9a030",boat:"#a04030",plane:"#c8ccd2",train:"#3a4a5a",
  tree:"#2e4a30",bridge:"#4a4440",pyramid:"#b8986a",rock:"#5a5652",ball:"#c84a3a",balloon:"#c8403a",flower:"#c85070",piano:"#141416",ladder:"#8a6a40",umbrella:"#2a2a40",suitcase:"#5a3a2a",
  counter:"#7a6a58",sandcastle:"#b89a6a",stands:"#9a7c58",seats:"#3a4058",cup:"#e8e4dc",kettle:"#a8a8b0",book:"#7a2a2a",blackboard:"#1f3a2c",stairs:"#4e4640"};
const MV_SIZE={table:1.5,chair:.5,desk:1.1,bed:2,sofa:2,shelf:1,car:2.4,bus:4.4,boat:2.4,train:7.5,bridge:8,pyramid:8,piano:1.5,counter:3.2,stands:12,fridge:.8,bath:1.7};

/* ---------- the hook renderScene calls for each frame of a shot, before its fog ---------- */
function mvDrawShot(x,c,shot,ctx,after){
  const {hz,P,t,local,fog,H,Wd,Ly}=c, {L,ops,spec}=ctx;
  const place=MV_PLACES[shot.place]||{};
  const depthFog=d=>clamp(fog*(1.05-d)*1.1,0,.95)*(after?.4:1), tint=(col,d)=>mix(col,P.fog,depthFog(d)*.9);
  if(after){ if(fog<.12) return; x.globalAlpha=clamp(fog*.8,0,.6) }
  const box=Ly.box;
  const indoor=shot.indoor&&box;
  const G=indoor?{y:d=>box.by+box.bh+(H-(box.by+box.bh))*d*.9, h:d=>box.bh*.5+(H*.98-box.bh*.5)*d, x:(u,d)=>(box.bx+u*box.bw)*(1-d)+u*Wd*d}
    :{y:d=>hz+(H-hz)*d*.88+3, h:d=>16+d*120, x:u=>u*Wd};
  if(place.beach&&!indoor){ const st=()=>hz+(H-hz)*(.3+.5*mvFlood(shot,clamp(local/shot.dur,0,1))); G.y=d=>st()+(H-st())*d*.85+2 }
  const r=mvRng(shot.i*911+7), bodies=after?[]:(ctx.bodies=[]); if(!after) ctx.aim=null;
  const prog=clamp(local/shot.dur,0,1);
  if(!after){
  // ---- ground details
  if(place.beach){ const tideTop=hz+(H-hz)*(.3+.5*mvFlood(shot,prog)); x.fillStyle=tint(mix(P.ground,"#c8b088",.55),.6); x.beginPath(); x.moveTo(-20,H+20);
    for(let i=0;i<=24;i++){ const X=-20+(Wd+40)*i/24; x.lineTo(X,tideTop+Math.sin(i*.9+t*1.4)*2.5+i*.4) } x.lineTo(Wd+20,H+20); x.fill();
    x.strokeStyle="rgba(255,255,255,.35)"; x.lineWidth=1; x.beginPath(); for(let i=0;i<=24;i++){ const X=-20+(Wd+40)*i/24; x.lineTo(X,tideTop+Math.sin(i*.9+t*1.4)*2.5+i*.4) } x.stroke() }
  if(place.station){ x.fillStyle=tint("#5a5854",.7); x.fillRect(-20,hz+(H-hz)*.55,Wd+40,H); x.fillStyle="rgba(230,200,80,.6)"; x.fillRect(-20,hz+(H-hz)*.55,Wd+40,2) }
  if(place.clouds){ x.fillStyle=tint("#e8e8f0",.4); for(let i=0;i<14;i++){ const cx=((i*61+t*3)%(Wd+80))-40; x.beginPath(); x.ellipse(cx,hz+8+(i%3)*12,40+(i%4)*10,16,0,0,7); x.fill() } x.fillRect(-20,hz+20,Wd+40,H) }
  if(place.space){ x.globalAlpha=1; mvProp(x,"earth",Wd*.25,hz*.35,24,"#2a5a9a",t) }
  if(place.sky){ const vx=Wd/2, gy=hz; x.strokeStyle=hexA("#d8b070",.16*(1-fog*.6)); x.lineWidth=1;
    for(let i=-12;i<=12;i++){ x.beginPath(); x.moveTo(vx+i*6,gy); x.lineTo(vx+i*70,H+20); x.stroke() }
    for(let j=0;j<9;j++){ const yy=gy+(H-gy)*Math.pow(((j+(t*.25)%1)/9),1.8); x.beginPath(); x.moveTo(-20,yy); x.lineTo(Wd+20,yy); x.stroke() }
    for(let i=0;i<90;i++){ const f=((i*0.618+t*.03)%1), px=vx+((i*37.1)%1-.5)*Wd*2.2*f, py=gy+(H-gy)*f*f; const bw=2+f*14; x.fillStyle=tint("#1e2030",.3); x.fillRect(px-bw/2,py-bw*.6,bw,bw*.6); if(i%3===0){ x.fillStyle=hexA("#ffd890",.8*(1-fog*.5)); x.fillRect(px,py-bw*.3,1.4+f,1.4+f) } }
    x.fillStyle=hexA("#e8e8f0",.18); for(let i=0;i<5;i++){ const cxw=((i*97+t*30)%(Wd+200))-100; x.beginPath(); x.ellipse(cxw,gy+40+i*30,80,10,0,0,7); x.fill() } }
  if(shot.place==="gym"&&indoor){ x.strokeStyle=tint("#c8a060",.6); x.lineWidth=1.2; x.beginPath(); x.ellipse(Wd/2,G.y(.5),Wd*.18,(H-G.y(0))*.16,0,0,7); x.moveTo(G.x(.5,0),G.y(0)); x.lineTo(Wd/2,H); x.stroke() }
  }
  // ---- what to draw, back to front
  const list=[];
  if(!after) for(const e of Ly.mvDress) list.push({e,d:e.slot.d,dress:1});
  for(const e of shot.ents){ if(after&&!e.primary) continue; if(["water","rain","snowfall","moon","sun","stars","house_ext","door","stairs","tree"].includes(e.what)&&!(indoor&&["door","stairs"].includes(e.what))) continue;
    if(e.what==="bird"&&!indoor) continue;
    let d=e.slot?e.slot.d:.5;
    if(e.action==="chase"&&e.target==="dreamer") d=.2+.75*prog;            // closing in on you
    if(e.what==="crowd"&&Ly.mvDress.concat(shot.ents).some(z=>z.what==="stands")) d=.005;
    list.push({e,d}) }
  if(ops.ghost&&!after) list.push({e:Object.assign({},ops.ghost,{slot:{x:ops.ghost.slot?.x>.5?.2:.8,d:.35},primary:false}),d:.35,ghost:1});
  list.sort((a,b)=>a.d-b.d);
  const waterY=shot.flood?mvWaterY(shot,prog,G,indoor,hz,H,box):null;
  for(const it of list){
    const e=it.e, d=it.d, slot=e.slot||{x:.5,d};
    let u=G.h(d)/1.7*(e.scale||1)*(ops.giant===e.id?1+1.6*ops.amp:1);
    if(e.kind==="person") u=G.h(d)/1.7;   // people keep their size; "giant" people are drawn bigger below
    let cx=G.x(slot.x,d), fy=G.y(d);
    if(e.what==="chase"||e.action==="chase"&&e.target==="dreamer") cx+=Math.sin(t*1.3)*Wd*.06;
    if(slot.wall&&indoor){ cx=Wd/2; fy=box.by+box.bh*.98; u=box.bh/3.1 }
    const onStands=indoor&&(e.what==="stands"||e.what==="crowd"&&it.d<.01);
    if(onStands){ cx=Wd/2; fy=box.by+box.bh*.72; u=box.bh/5.2 }
    if(slot.onTop) fy-=(slot.onTop==="table"||slot.onTop==="desk"?.76:slot.onTop==="bed"?.55:.94)*G.h(d)/1.7;
    if(e.state.includes("floating")||ops.float===e.id) fy-=u*(1.1+Math.sin(t*1.2+slot.x*9)*.15);
    const alpha=(it.ghost?.35:1)*(e._from&&local<1.4?clamp(local/1.4,0,1):1);
    x.save(); x.globalAlpha=alpha*(after?clamp(fog*.8,0,.6):1);
    if(!after&&e.primary&&!it.dress&&e.kind!=="prop"){ const gh=e.kind==="person"?G.h(d):u*1.4, gy=fy-gh*.5; const g=x.createRadialGradient(cx,gy,0,cx,gy,gh*.9); g.addColorStop(0,hexA(mix(P.fog,"#ffffff",.35),.3)); g.addColorStop(1,hexA(P.fog,0)); x.fillStyle=g; x.fillRect(cx-gh,gy-gh,gh*2,gh*2) }
    const col=tint(e.colour?MV_COLOURS[e.colour]:MV_DEF_COL[e.what]||MV_PROP_COL[e.what]||"#7a7a80",d);
    const copies=Math.min(e.count||1,e.what==="crowd"?14:6)*(ops.repeat===e.id?3:1);
    const dir=slot.x>.5?-1:1;
    for(let k=0;k<copies;k++){
      const off=k===0?0:((k%2?1:-1)*Math.ceil(k/2))*(e.what==="crowd"?(onStands?Wd*.055:Wd*.06):u*(MV_SIZE[e.what]||.9)*1.25);
      const X=cx+off, F=fy-(e.what==="crowd"?0:k*u*.04);
      if(e.kind==="person"){
        if(e.what==="crowd"){ const rows=onStands; const rowY=rows?fy-(k%3)*u*.55-u*.45:fy-(k%2)*u*.2; const hh=rows?u*1.1:G.h(d)*.8;
          mvPerson(x,X+(rows?(k%3)*u*.3:0),rowY,hh,{t,act:e.action==="watch"?"stand":e.action||"stand",ph:k*1.7,col:tint(["#3e3c44","#4e4438","#3a4450","#503a3e"][k%4],d),skin:tint("#8c7466",d),hair:tint("#2a2420",d),dir:1}); continue }
        const minor=e.minor, hh=G.h(d)*(minor?.62:1)*(e.scale>1.2?Math.min(e.scale,2.2):e.scale<1?Math.max(e.scale,.4):1);
        let act=e.action||(shot.dreamer.with_.includes(e.id)?shot.dreamer.action:null)||"stand";
        if(act==="build"&&!shot.ents.some(z=>z.what==="sandcastle")) act="cook";
        let FY=F; if(act==="swim"&&waterY!=null){ FY=waterY+hh*.04 }
        const link=e.link||null; const generic=(ctx.mits||[]).some(m=>m.kind==="generic_face"&&m.target===link?.id);
        const face=link&&!minor&&link.likeness==="photo"&&!generic&&typeof FACE_IMG!=="undefined"&&FACE_IMG.get(link.ref||link.id)?{p:link,img:FACE_IMG.get(link.ref||link.id)}:null;
        const bx=mvPerson(x,X,FY,act==="swim"?hh*.8:hh,{t,act,ph:slot.x*7+k,col,skin:tint(e.old?"#a08e84":"#9a7e70",d),hair:tint(e.old?"#c8c4be":["#2a2420","#4a3424","#1a1a1a","#6a4a2a"][Math.floor(slot.x*40)%4],d),
          garment:e.garment,what:e.what,minor,old:e.old,head:e.head,headCol:tint(MV_DEF_COL[e.head]||"#6a5a4a",d),face,obscured:link?.identity==="obscured",dir,melt:ops.melt===e.id?ops.amp:0});
        bodies.push(bx); if(e.primary&&k===0) ctx.aim={x:X,y:F-hh*.55,h:hh}
      } else if(e.kind==="animal"){
        const k2=e.what;
        if(k2==="fish"){ const len=e.whale?Math.min(G.h(.5)/1.7*3.4*Math.sqrt(Math.min(e.scale||1,6)/2.2),Wd*.62):Math.min(u*.9,Wd*.4); const sx=X+Math.sin(t*.25+slot.x*5)*Wd*.12; let sy=waterY!=null?Math.max(waterY+len*.15,Math.min(H-len*.15,waterY+(H-waterY)*(.35+d*.4))):F-u*.6;
            if(shot.place==="underwater") sy=F-u*1.2;
            const b=mvFish(x,sx,sy,len,{t,col:e.colour?col:tint(e.whale?"#3e5464":e.shark?"#6a7682":"#c87a3a",d),whale:e.whale,dir:Math.cos(t*.25+slot.x*5)>0?1:-1,ph:slot.x*9}); if(e.primary&&k===0) ctx.aim={x:b.x+b.w/2,y:b.y+b.h/2,h:b.h*2} }
        else if(k2==="bird"){ x.strokeStyle=col; x.lineWidth=Math.max(1,u*.05); const by=F-u*2.2-Math.sin(t+k)*u*.2, bx2=X+((t*u*.8)%(u*6))-u*3, fl=Math.sin(t*8+k)*u*.25; x.beginPath(); x.moveTo(bx2-u*.4,by-fl); x.lineTo(bx2,by); x.lineTo(bx2+u*.4,by-fl); x.stroke() }
        else if(k2==="ghost"||k2==="monster"){ const gh=u*(k2==="ghost"?1.6:2.3), gy=F-(k2==="ghost"?u*.3+Math.sin(t*1.5+k)*u*.12:0);
          x.fillStyle=k2==="ghost"?hexA(mix("#e8ecf4",P.fog,depthFog(d)*.5),.78):tint("#141218",d); x.beginPath(); x.moveTo(X-gh*.28,gy); x.quadraticCurveTo(X-gh*.32,gy-gh*.95,X,gy-gh); x.quadraticCurveTo(X+gh*.32,gy-gh*.95,X+gh*.28,gy);
          for(let i=0;i<=6;i++) x.lineTo(X+gh*.28-i*gh*.56/6,gy+(i%2?-1:1)*gh*.05*(1+Math.sin(t*4+i))); x.fill();
          x.fillStyle=k2==="ghost"?"#1a1a22":"#e8d070"; for(const s2 of [-1,1]){ x.beginPath(); x.ellipse(X+s2*gh*.09,gy-gh*.72,gh*.04,gh*.06,0,0,7); x.fill() }
          bodies.push({x:X-gh*.3,y:gy-gh,w:gh*.6,h:gh}); if(e.primary&&k===0) ctx.aim={x:X,y:gy-gh*.5,h:gh} }
        else if(k2==="snake"){ x.strokeStyle=col; x.lineWidth=Math.max(1.5,u*.1); x.beginPath(); for(let i=0;i<=20;i++){ const px=X-u*.8+i*u*.08, py=F-u*.06+Math.sin(i*.8-t*4)*u*.07; i?x.lineTo(px,py):x.moveTo(px,py) } x.stroke() }
        else if(k2==="spider"){ x.fillStyle=col; x.beginPath(); x.arc(X,F-u*.25,u*.14,0,7); x.fill(); x.strokeStyle=col; x.lineWidth=Math.max(1,u*.03); for(let i=0;i<4;i++) for(const s of [-1,1]){ x.beginPath(); x.moveTo(X,F-u*.25); x.lineTo(X+s*u*(.25+i*.04),F-u*(.4-i*.08)); x.lineTo(X+s*u*(.35+i*.04),F); x.stroke() } }
        else { const sh={dog:.72,wolf:.8,cat:.28,horse:1.6,bear:1.1,lion:1,deer:1.2,cow:1.4}[k2]||.6; const b=mvQuad(x,X,F,u*sh,{kind:k2,t,col:e.colour?col:tint(MV_DEF_COL[k2]||"#6a5a4a",d),act:e.action,ph:slot.x*9+k,dir:e.action==="chase"?(Math.sin(t*1.3)>0?-1:1):dir}); if(e.primary&&k===0) ctx.aim={x:X,y:F-b.h/2,h:b.h} }
      } else {
        if(e.rel==="in_hands") continue;
        let w=e.what, PX=X, PY=F, U=u;
        if(w==="plane"){ PY=hz*.4; PX=((t*Wd*.08+slot.x*Wd)%(Wd*1.4))-Wd*.2; U=Math.max(6,u*.5) }
        if(w==="boat"&&!indoor) PY=hz+(H-hz)*(.2+d*.3);
        if(e.state.includes("on_fire")) mvProp(x,"fire",PX,PY,U*.8,col,t);
        mvProp(x,w,PX,PY,U,col,t,e);
        if(e.state.includes("on_fire")) { x.globalAlpha=.85; mvProp(x,"fire",PX,PY,U*.9,col,t+1) }
        if(e.state.includes("glowing")){ const g=x.createRadialGradient(PX,PY-U*.4,0,PX,PY-U*.4,U*1.5); g.addColorStop(0,"rgba(255,240,200,.5)"); g.addColorStop(1,"rgba(255,240,200,0)"); x.fillStyle=g; x.fillRect(PX-U*1.5,PY-U*2,U*3,U*3) }
        if(e.primary&&k===0) ctx.aim={x:PX,y:PY-U*.5*(MV_SIZE[w]?1:1),h:U*1.4}
      }
    }
    x.restore();
  }
  if(after) return;
  // ---- water in the room / over the street, rising if it's filling
  if(waterY!=null&&!place.beach){ const wg=x.createLinearGradient(0,waterY,0,H); wg.addColorStop(0,hexA("#4a8aa0",.42)); wg.addColorStop(1,hexA("#1a3a4a",.6)); x.fillStyle=wg; x.fillRect(-20,waterY,Wd+40,H-waterY+20);
    x.strokeStyle="rgba(220,240,255,.45)"; x.lineWidth=1; x.beginPath(); for(let i=0;i<=30;i++){ const X=-10+(Wd+20)*i/30; x.lineTo(X,waterY+Math.sin(i*.8+t*2)*1.6) } x.stroke();
    for(let i=0;i<10;i++){ const yy=waterY+6+i*((H-waterY)/10); const xx=((i*73+t*14)%(Wd+40))-20; x.globalAlpha=.25; x.beginPath(); x.moveTo(xx,yy); x.lineTo(xx+18,yy); x.stroke() } x.globalAlpha=1 }
  // ---- what's in your hands (first person)
  const held=shot.ents.filter(e=>e.rel==="in_hands"||e.what==="hands"||e.what==="teeth");
  if(held.length){ const hu=H/2.4, hy=H+hu*.25; x.fillStyle=tint("#9a7e70",.95); for(const s of [-1,1]){ x.beginPath(); x.ellipse(Wd/2+s*hu*.42,hy-hu*.35,hu*.3,hu*.42,s*.4,0,7); x.fill() }
    for(const e of held) if(e.what!=="hands") mvProp(x,e.what,Wd/2,hy-hu*.55,hu*.9,tint(e.colour?MV_COLOURS[e.colour]:MV_PROP_COL[e.what]||"#ddd",.95),t,e) }
  if(!ctx.aim){ const p=list.find(it=>it.e.primary); ctx.aim=p?{x:G.x(p.e.slot?.x??.5,p.d),y:G.y(p.d)-G.h(p.d)*.5,h:G.h(p.d)}:{x:Wd/2,y:H*.58,h:H*.4} }
}
function mvFlood(shot,prog){ if(shot.fillFrom==null) return shot.flood||0; return shot.fillFrom+(shot.flood-shot.fillFrom)*Math.min(1,prog/.7) }
function mvWaterY(shot,prog,G,indoor,hz,H,box){ const lv=mvFlood(shot,prog); if(!lv) return null; if(indoor) return H+4-(H+4-(box.by+box.bh*.1))*lv; return H-(H-hz)*lv }

/* ---------- the dreamer's reaction, for moments the movie doesn't show ---------- */
function mvReaction(x,spec,P,t,emo,shot){
  const W=RW,H=RH; x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=1; x.globalCompositeOperation="source-over";
  const g=x.createRadialGradient(W/2,H*.45,10,W/2,H*.5,W*.7); g.addColorStop(0,mix(P.fog,"#000000",.45)); g.addColorStop(1,mix(P.sil,"#000000",.3)); x.fillStyle=g; x.fillRect(0,0,W,H);
  const r=H*.3, cx=W/2+Math.sin(t*.7)*3, cy=H*.52;
  x.fillStyle=mix("#9a7e70",P.fog,.25); x.beginPath(); x.ellipse(cx,cy+r*1.5,r*1.3,r*.8,0,Math.PI,0); x.fill();
  x.beginPath(); x.ellipse(cx,cy,r*.82,r,0,0,7); x.fill();
  const img=spec.dreamer?.photo_ref&&!spec.dreamer?.as_child&&typeof FACE_IMG!=="undefined"?FACE_IMG.get("self"):null;
  if(img&&typeof drawFace==="function") drawFace(x,cx,cy,r,{p:{identity:"self"},img},"#9a7e70");
  else { x.fillStyle="#2a2220"; x.beginPath(); x.ellipse(cx,cy-r*.55,r*.85,r*.5,0,Math.PI,0); x.fill();
    const wide=emo==="fear"||emo==="surprise"||!emo; x.fillStyle="#f2eee6"; for(const s of [-1,1]){ x.beginPath(); x.ellipse(cx+s*r*.32,cy-r*.08,r*.15,r*(wide?.12:.07),0,0,7); x.fill() }
    x.fillStyle="#1a1414"; for(const s of [-1,1]){ x.beginPath(); x.arc(cx+s*r*.32+Math.sin(t*2)*r*.03,cy-r*.08,r*.06,0,7); x.fill() }
    x.strokeStyle="#2a2220"; x.lineWidth=r*.05; for(const s of [-1,1]){ x.beginPath(); x.moveTo(cx+s*r*.18,cy-r*(wide?.4:.26)); x.lineTo(cx+s*r*.46,cy-r*(wide?.31:.25)); x.stroke() }
    x.fillStyle="#3a2020"; x.beginPath(); if(emo==="joy") x.ellipse(cx,cy+r*.42,r*.22,r*.08,0,0,Math.PI); else if(emo==="sad") x.ellipse(cx,cy+r*.48,r*.18,r*.06,0,Math.PI,0); else x.ellipse(cx,cy+r*.45,r*.1,r*(wide?.13:.05),0,0,7); x.fill() }
  x.restore();
}
function mvCensor(x,bodies,t){
  const W=RW, H=RH; const list=bodies.length?bodies.slice(0,4).map(b=>b.torso||b):[{x:W*.28,y:H*.45,w:W*.44,h:H*.2}];
  x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=1;
  for(const [i,b] of list.entries()){ const cx=b.x+b.w/2, cy=b.y+b.h*.55, w=Math.max(46,b.w*1.6), h=Math.max(13,b.h*.32);
    x.save(); x.translate(cx,cy+Math.sin(t*6+i)*1.2); x.rotate(Math.sin(t*2+i)*.05-.04);
    x.fillStyle="#0b0b0d"; x.fillRect(-w/2,-h/2,w,h); x.fillStyle="#f2efe6"; x.font=`700 ${Math.max(7,Math.min(h*.62,w/7.4))}px "IBM Plex Mono", monospace`; x.textAlign="center"; x.textBaseline="middle"; x.fillText("CENSORED",0,1);
    x.restore() }
  x.restore();
}

/* ---------- the look, baked into the pixels (CSS filters would never reach a saved video) ---------- */
function mvBake(dst,src,L){
  const x=dst.getContext("2d"), W=dst.width, H=dst.height; x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=1; x.globalCompositeOperation="source-over"; x.imageSmoothingEnabled=true;
  const blur=(L.fog||0)*1.1*(W/RW)*.85;
  if(blur>.15&&mvFilterOK()){ x.filter=`blur(${blur.toFixed(2)}px)`; x.drawImage(src,0,0,W,H); x.filter="none" }
  else if(blur>.6){ const k=1/(1+blur*.45), s=mvBake._s||(mvBake._s=document.createElement("canvas")); s.width=Math.max(8,Math.round(src.width*k*2)); s.height=Math.max(8,Math.round(src.height*k*2)); const sx=s.getContext("2d"); sx.imageSmoothingEnabled=true; sx.drawImage(src,0,0,s.width,s.height); x.drawImage(s,0,0,W,H) }
  else x.drawImage(src,0,0,W,H);
  const st=L.style, sat=L.saturation??.72;
  if(st==="mono"||st==="noir"||st==="sepia"){ x.globalCompositeOperation="saturation"; x.fillStyle="#808080"; x.fillRect(0,0,W,H);
    if(st==="noir"){ x.globalCompositeOperation="overlay"; x.globalAlpha=.4; x.drawImage(dst,0,0); x.globalAlpha=.06; x.globalCompositeOperation="screen"; x.fillStyle="#fff"; x.fillRect(0,0,W,H) }
    if(st==="mono"){ x.globalCompositeOperation="overlay"; x.globalAlpha=.12; x.drawImage(dst,0,0) }
    if(st==="sepia"){ x.globalCompositeOperation="color"; x.globalAlpha=.75; x.fillStyle="#9c7a52"; x.fillRect(0,0,W,H) } }
  else if(sat<.98){ x.globalCompositeOperation="saturation"; x.globalAlpha=clamp(1-sat,0,1); x.fillStyle="#808080"; x.fillRect(0,0,W,H) }
  else if(sat>1.05){ x.globalCompositeOperation="overlay"; x.globalAlpha=clamp((sat-1)*.5,0,.4); x.drawImage(dst,0,0) }
  if(st==="pastel"){ x.globalCompositeOperation="screen"; x.globalAlpha=.12; x.fillStyle="#fff"; x.fillRect(0,0,W,H) }
  x.restore();
}
function mvWrap(x,text,maxW){ const words=String(text).split(/\s+/); const lines=[]; let cur=""; for(const w of words){ const tr=cur?cur+" "+w:w; if(x.measureText(tr).width>maxW&&cur){ lines.push(cur); cur=w } else cur=tr } if(cur) lines.push(cur); return lines }
function mvCaption(dst,text,alpha){
  const x=dst.getContext("2d"), W=dst.width, H=dst.height; x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=alpha;
  const g=x.createLinearGradient(0,H*.7,0,H); g.addColorStop(0,"rgba(0,0,0,0)"); g.addColorStop(1,"rgba(0,0,0,.6)"); x.fillStyle=g; x.fillRect(0,H*.7,W,H*.3);
  x.font=`italic ${Math.round(H*.046)}px "Instrument Serif", Georgia, serif`; x.fillStyle="rgba(255,255,255,.9)"; x.textBaseline="bottom";
  let lines=mvWrap(x,text,W*.9); if(lines.length>3){ lines=lines.slice(0,3); lines[2]=lines[2].replace(/\s*\S*$/,"…") }
  lines.forEach((l,i)=>x.fillText(l,W*.05,H*.95-(lines.length-1-i)*H*.058)); x.restore();
}
function mvCard(dst,title,sub,a){
  const x=dst.getContext("2d"), W=dst.width, H=dst.height; x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=1;
  const g=x.createRadialGradient(W/2,H/2,10,W/2,H/2,W*.7); g.addColorStop(0,"#1a1c2e"); g.addColorStop(1,"#05060c"); x.fillStyle=g; x.fillRect(0,0,W,H);
  x.globalAlpha=a; x.textAlign="center"; x.fillStyle="rgba(255,255,255,.92)"; x.font=`italic ${Math.round(H*.085)}px "Instrument Serif", Georgia, serif`;
  const lines=mvWrap(x,title,W*.82).slice(0,2); lines.forEach((l,i)=>x.fillText(l,W/2,H*.47+(i-(lines.length-1)/2)*H*.1));
  x.font=`500 ${Math.round(H*.026)}px "IBM Plex Mono", monospace`; x.fillStyle="rgba(255,255,255,.6)"; x.fillText(sub,W/2,H*.47+lines.length*H*.06+H*.06); x.restore();
}

/* =========================================================================================== the player */
const Movie = {
  id:"movie", label:"Dream movie (drawn on this device)",
  async render(spec){
    ensureTextures();
    let running=false, raf=0, cv=null, ctx=null, last=-1, startT=performance.now(), offsetT=0, paused=false;
    let S=spec, M=mvMovie(S), layouts=new Map(), cap=null, rec=null, lastShot=-1;
    const buf=mkCanvas(RW,RH), bufB=mkCanvas(RW,RH), cam=mkCanvas(RW,RH), out=mkCanvas(RW,RH), fin=mkCanvas(RW,RH);
    const api={
      kind:"live",
      start(canvas){ cv=canvas; cv.width=MV_W; cv.height=MV_H; ctx=cv.getContext("2d"); cv.style.filter=""; running=true; last=-1; loop() },
      stop(){ running=false; cancelAnimationFrame(raf) },
      update(ns){ S=ns; const k=M.key; M=mvMovie(S); if(M.key!==k){ layouts.clear() } last=-1; if(paused) draw(offsetT) },
      setPaused(p){ if(p){ offsetT=time(); paused=true } else { paused=false; startT=performance.now()-offsetT*1000 } },
      jump(i){ const t0=(M.starts[i]??0)+.01; offsetT=t0; startT=performance.now()-t0*1000; last=-1; if(paused) draw(t0) },
      hold(i,at){ const t0=(M.starts[i]??0)+Math.min(at??1.2,(M.shots[i]?.dur||5)-.1); offsetT=t0; paused=true; last=-1; draw(t0) },
      snapshot(){ return cv?cv.toDataURL("image/jpeg",.8):fin.toDataURL("image/jpeg",.8) },
      cssFilter(){ return "" },
      stage(c){ cap=c||null; last=-1; if(paused) draw(offsetT) },
      movie(){ return M },
      onScene:null,
      recording(){ return !!rec },
      async record({onProgress}={}){
        if(!cv||!cv.captureStream||typeof MediaRecorder==="undefined") throw Object.assign(new Error("unsupported"),{code:"unsupported"});
        const types=["video/mp4;codecs=avc1.42E01E","video/mp4;codecs=avc1","video/mp4","video/webm;codecs=vp9","video/webm;codecs=vp8","video/webm"];
        const mime=types.find(t=>{ try{ return MediaRecorder.isTypeSupported(t) }catch(_){ return false } })||"";
        try{ await document.fonts?.load?.('italic 24px "Instrument Serif"'); await document.fonts?.load?.('500 14px "IBM Plex Mono"') }catch(_){}
        const stream=cv.captureStream(30); const chunks=[];
        let mr; try{ mr=new MediaRecorder(stream,mime?{mimeType:mime,videoBitsPerSecond:3000000}:{videoBitsPerSecond:3000000}) }catch(_){ mr=new MediaRecorder(stream) }
        mr.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data) };
        const PRE=2.2, POST=1.6, total=M.total+PRE+POST;
        const wasPaused=paused; paused=false;
        rec={t0:performance.now(),PRE,POST,total,stopped:false};
        const done=new Promise((res,rej)=>{ mr.onstop=res; mr.onerror=e=>rej(e.error||new Error("recorder")) });
        mr.start(1000);
        const onHide=()=>{ if(document.hidden&&rec){ rec.stopped="hidden"; try{ mr.stop() }catch(_){} } };
        document.addEventListener("visibilitychange",onHide);
        await new Promise(res=>{ const tick=()=>{ if(!rec||rec.stopped){ res(); return } const el=(performance.now()-rec.t0)/1000; onProgress?.(Math.min(1,el/total),el,total); if(el>=total){ res(); return } setTimeout(tick,200) }; tick() });
        const why=rec.stopped; if(!why) try{ mr.stop() }catch(_){}
        await done.catch(()=>{}); document.removeEventListener("visibilitychange",onHide);
        stream.getTracks().forEach(t=>t.stop()); rec=null; paused=wasPaused; startT=performance.now()-offsetT*1000; last=-1;
        if(why==="hidden") throw Object.assign(new Error("hidden"),{code:"hidden"});
        if(why==="cancel") throw Object.assign(new Error("cancelled"),{code:"cancelled"});
        const type=(mr.mimeType||mime||"video/webm").split(";")[0];
        return {blob:new Blob(chunks,{type}),type,seconds:total};
      },
      cancelRecord(){ if(rec) rec.stopped="cancel" },
    };
    function look(){ return Object.assign({},S.look,S.overrides||{},cap||{}) }
    function time(){ return paused?offsetT:(performance.now()-startT)/1000 }
    function loop(){ if(!running) return; raf=requestAnimationFrame(loop);
      const L=look(); const t=rec?(performance.now()-rec.t0)/1000:time(); const step=Math.floor(t*L.fps);
      if(step===last&&!rec) return; if(rec&&step===last) return; last=step; draw(step/L.fps) }
    function lay(shot){ let l=layouts.get(shot.i); if(!l){ l=mvLayout(shot,S); layouts.set(shot.i,l) } return l }
    function shotAt(tt){ let si=0; for(let i=0;i<M.starts.length;i++) if(tt>=M.starts[i]) si=i; return si }
    function renderShot(target,si,local,t,L){
      const shot=M.shots[si], x=target.getContext("2d"); const Ly=lay(shot);
      const mits=M.rating.per[si]||[]; const dur=shot.dur, f=local/dur;
      const react=mits.find(m=>m.kind==="reaction_cut"&&f>=m.at[0]);
      const sc=mvSceneFor(shot,S,L);
      const wops=mvWeirdOps(shot,L.weird??0,S.seed,M.shots[si-1]);
      const hc={L,ops:wops,spec:S,mits};
      if(react){ const P=Object.assign({},PAL[sc.light]||PAL.overcast); mvReaction(x,S,P,t,S.dreamer?.emotion||"fear",shot); return {aim:{x:RW/2,y:RH*.5,h:RH*.6},ops:wops,react:true} }
      sc.draw=(xx,c)=>mvDrawShot(xx,c,shot,hc); sc.drawAfter=(xx,c)=>mvDrawShot(xx,c,shot,hc,true);
      const veil=mits.filter(m=>(m.kind==="dark_fog"||m.kind==="fade_to_fog")&&f>=m.at[0]);
      let Ls=L; if(veil.length){ const v=clamp((f-veil[0].at[0])/.25,0,1); Ls=Object.assign({},L,{fog:clamp(Math.max(L.fog,.55)+.4*v,0,.95)}); sc.fog_tone=veil[0].tone??.9 }
      renderScene(x,sc,Ly,t,Ls,local);
      if(veil.length){ const v=clamp((f-veil[0].at[0])/.25,0,1); x.save(); x.setTransform(1,0,0,1,0,0); x.globalAlpha=.75*v; x.fillStyle=mix("#0b0b10",(PAL[sc.light]||PAL.overcast).fog,1-(veil[0].tone??.9)); x.fillRect(0,0,RW,RH); x.restore() }
      if(mits.some(m=>m.kind==="censor_bar"&&f>=m.at[0])) mvCensor(x,hc.bodies||[],t);
      return {aim:hc.aim,ops:wops};
    }
    function abortFrame(x,t,L){ const P=PAL.overcast; x.save(); x.setTransform(1,0,0,1,0,0); x.fillStyle=mix(P.fog,"#000000",.55); x.fillRect(0,0,RW,RH);
      for(let i=0;i<2;i++){ const tex=fogTex(i,P.fog); const ox=-((t*(i?9:4)+i*80)%(tex.width*2)); x.globalAlpha=.5; for(let k=0;k<3;k++) x.drawImage(tex,ox+k*tex.width*2.3,20+i*30,tex.width*2.3,tex.height*2.3) } x.restore() }
    function draw(t){
      if(!ctx) return; const L=look();
      // the recording timeline: title card, the shots in order, then an end card
      let tt, card=null;
      if(rec){ const rt=t-rec.PRE; if(rt<0) card="title"; else if(rt>=M.total) card="end"; tt=clamp(rt,0,M.total-.01) }
      else tt=((t%M.total)+M.total)%M.total;
      if(card){ const a=card==="title"?clamp(t/.6,0,1)*clamp((rec.PRE-t)/.5,0,1):clamp((t-rec.PRE-M.total)/.5,0,1);
        mvCard(cv,card==="title"?mvSoften(S.title||"A dream"):"Night Reels",card==="title"?new Date(S.created_at||Date.now()).toLocaleDateString(undefined,{day:"numeric",month:"long",year:"numeric"}):"a dream, as remembered",a); return }
      const si=shotAt(tt), local=tt-M.starts[si], shot=M.shots[si];
      if(M.rating.abort){ abortFrame(fin.getContext("2d"),t,L); mvBake(cv,fin,Object.assign({},L,{fog:.6})); if(api.onScene&&si!==lastShot){ lastShot=si; api.onScene(si) } return }
      const r=renderShot(buf,si,local,t,L);
      // "turned into": the last moment of the shot before dissolves into this one
      if(si>0&&shot.events.some(e=>e.kind==="transform")&&local<1.3){ renderShot(bufB,si-1,M.shots[si-1].dur-.05,t,L); const bx=buf.getContext("2d"); bx.save(); bx.setTransform(1,0,0,1,0,0); bx.globalAlpha=1-local/1.3; bx.drawImage(bufB,0,0); bx.restore() }
      // camera
      const cx=cam.getContext("2d"); cx.setTransform(1,0,0,1,0,0); cx.globalAlpha=1; cx.fillStyle="#000"; cx.fillRect(0,0,RW,RH);
      let z=1, ax=RW/2, ay=RH/2, mirror=false; const aim=r.aim||{x:RW/2,y:RH*.55,h:RH*.4};
      if(!r.react&&shot.cut>0){ if(shot.cut%2===1){ z=1.38+.04*local/shot.dur; ax=aim.x; ay=aim.y-aim.h*.1 } else { z=1.16; mirror=true; ax=aim.x+(shot.cut%4===2?28:-28); ay=RH*.52 } }
      else z=1+.06*local/shot.dur;
      const rot=(r.ops?.lean||0)*Math.min(1,local/1.5);
      const zc=z*(1+Math.abs(rot)*.9); const hw=RW/(2*zc), hh=RH/(2*zc); ax=clamp(ax,hw,RW-hw); ay=clamp(ay,hh,RH-hh);
      cx.save(); cx.translate(RW/2,RH/2); if(rot) cx.rotate(rot); cx.scale(mirror?-zc:zc,zc); cx.translate(-ax,-ay); cx.drawImage(buf,0,0); cx.restore();
      const mapY=y=>RH/2+(y-ay)*zc;
      // echo: frames bleed into each other (not across a hard cut)
      const o=out.getContext("2d"); o.setTransform(1,0,0,1,0,0); o.globalCompositeOperation="source-over";
      o.globalAlpha=si!==lastShot?1:1-(L.echo||0)*.85; o.drawImage(cam,0,0); o.globalAlpha=1;
      post(o,L,t);
      // stage 2 image bend: rows drift sideways, except across the subject
      const f=fin.getContext("2d"); f.setTransform(1,0,0,1,0,0); f.globalAlpha=1; f.globalCompositeOperation="source-over";
      const w=L.weird??0;
      if(w>.08&&!r.react){ const amp=w*8, band=4, y0=mapY(aim.y-aim.h*.55), y1=mapY(aim.y+aim.h*.55); f.drawImage(out,0,0);
        for(let y=0;y<RH;y+=band){ const inSub=y+band>y0&&y<y1; const k=inSub?.12:1; const dx=(Math.sin(y*.035+t*1.1)*amp+Math.sin(y*.11-t*.7)*amp*.35)*k; if(Math.abs(dx)>.3) f.drawImage(out,0,y,RW,band,dx-amp*1.4*k,y,RW+amp*2.8*k,band) } }
      else f.drawImage(out,0,0);
      mvBake(cv,fin,L);
      if(rec) mvCaption(cv,mvSoften(shot.text),clamp(local/.4,0,1)*clamp((shot.dur-local)/.3,0,1));
      if(si!==lastShot){ lastShot=si; api.onScene&&api.onScene(si) }
    }
    return api;
  }
};
async function mvSaveFile(res,name){
  const ext=/mp4/.test(res.type)?"mp4":"webm";
  const file=new File([res.blob],name.replace(/[^\w\- ]+/g,"").trim().replace(/\s+/g,"-").toLowerCase().slice(0,40)+"."+ext,{type:res.type});
  const touch=matchMedia("(pointer:coarse)").matches;
  if(touch&&navigator.canShare&&navigator.canShare({files:[file]})){ try{ await navigator.share({files:[file],title:name}); return "shared" }catch(e){ if(e&&e.name==="AbortError") return "cancelled" } }
  const url=URL.createObjectURL(res.blob); const a=document.createElement("a"); a.href=url; a.download=file.name; a.rel="noopener"; document.body.appendChild(a); a.click(); a.remove(); setTimeout(()=>URL.revokeObjectURL(url),120000);
  return "downloaded";
}
