/* Night Reels v9 content rules (runs on the device, before anything is sent to Google).
   The rule rater from v8 (a port of render/dreamrender/rating.py): M target (AU), PG when anyone is or may be
   under 18, and no video at all when children meet sexual or violent content. The rules are the floor: the
   shot writer can make things milder, never stronger. Nothing here judges the dreamer. */
function mvNorm(t){ return String(t||"").toLowerCase().replace(/[’‘]/g,"'").replace(/[“”]/g,'"') }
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


/* Rate a whole dream: each sentence of the description is a unit, so mitigations can be named per sentence. */
function rateText(text, title){
  const sents = String(text||"").replace(/([.!?;])\s+/g,"$1\n").split(/\n+/).map(s=>s.trim()).filter(Boolean);
  const shots = sents.map(t=>({text:t, ents:[]}));
  const r = mvRate({title:title||"", people:[], dreamer:{}}, shots);
  r.sentences = sents;
  return r;
}
if (typeof module !== "undefined") module.exports = { mvRate, rateText, mvSoften, MV_MSG };
