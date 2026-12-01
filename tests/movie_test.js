// node tests/movie_test.js — checks the app's on-device shot list and content rules (movie.js)
const assert=require("assert"); const m=require("../movie.js");
const LONG="I was at my old school, walking down a long hallway with my best friend. We went into the gym and it was full of water. A huge whale was swimming in the middle and everyone was watching from the stands. Then my friend jumped in and turned into a fish. I tried to follow her but the water was freezing. Suddenly I was standing on a beach at night and the moon was red. My dad was there building a sandcastle. He looked up and waved at me. Then the tide came in and the whole beach turned into a city. I was running through the streets and a black dog was chasing me. I climbed onto a rooftop and started flying over the city. Finally I landed in my grandmother's kitchen and she was making tea.";
const spec=(t,people=[],dreamer={})=>({input:{transcript:t},seed:7,people,dreamer,title:"t"});
let n=0; const test=(name,fn)=>{ fn(); n++; console.log("ok -",name) };
test("a long dream becomes 12 shots, in order, nothing dropped",()=>{ const M=m.mvMovie(spec(LONG)); assert.strictEqual(M.shots.length,12);
  const joined=M.shots.map(s=>s.text).join(" "); for(const w of ["hallway","gym","whale","fish","freezing","red","sandcastle","waved","city","dog","rooftop","tea"]) assert(joined.includes(w),w) });
test("places follow the dream",()=>{ const P=m.mvMovie(spec(LONG)).shots.map(s=>s.place); assert.deepStrictEqual([P[0],P[1],P[5],P[8],P[10],P[11]],["hallway","gym","beach","street","sky","kitchen"]) });
test("continuity: the friend becomes the fish and stays the fish",()=>{ const S=m.mvMovie(spec(LONG)).shots; assert(!S[3].ents.some(e=>e.what==="friend")); assert(S[3].ents.some(e=>e.what==="fish"&&e.wasPerson)); assert(!S[4].ents.some(e=>e.what==="friend")) });
test("he waved at me is dad; the moon is red; the dog chases you",()=>{ const S=m.mvMovie(spec(LONG)).shots; const dad=S[7].ents.find(e=>e.what==="father"); assert.strictEqual(dad.action,"wave"); assert.strictEqual(dad.target,"dreamer");
  assert.strictEqual(S[5].ents.find(e=>e.what==="moon").colour,"red"); const dog=S[9].ents.find(e=>e.what==="dog"); assert.strictEqual(dog.action,"chase"); assert.strictEqual(dog.colour,"black") });
test("the gym stays flooded; later shots in the same place cut closer",()=>{ const S=m.mvMovie(spec(LONG)).shots; assert(S[1].flood>0&&S[2].flood>0&&S[4].flood>0); assert.deepStrictEqual(S.slice(1,5).map(s=>s.cut),[0,1,2,3]) });
test("M: nudity gets a censor bar, blood cuts to your reaction",()=>{ const r=m.mvMovie(spec("I was walking through a city completely naked. Then a man attacked me with a knife and there was blood everywhere.")).rating;
  assert.strictEqual(r.target,"M"); assert.strictEqual(r.per[0][0].kind,"censor_bar"); assert(r.per[1].some(x=>x.kind==="reaction_cut")) });
test("bikini and kissing render as they are",()=>{ const r=m.mvMovie(spec("I was at the beach in a bikini. My partner kissed me.")).rating; assert(!r.abort); assert.strictEqual(r.per.flat().length,0) });
test("children with violence: no movie, kept as words",()=>{ const r=m.mvMovie(spec("A little girl was in the kitchen and there was blood on the floor.")).rating; assert(r.abort); assert.strictEqual(r.target,"PG") });
test("age unknown + sexual content aborts",()=>{ const r=m.mvMovie(spec("My son was in bed with someone.",[{id:"k_son",who:"My son",relation:"son",minor:null}])).rating; assert(r.abort) });
console.log(n+" tests passed");
