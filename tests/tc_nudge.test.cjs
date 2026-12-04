// Truecaller sheet at high-intent taps in /app/ (owner, 4 Dec 2026): assets/tc-nudge.js.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('jsdom');
const code=fs.readFileSync(__dirname+'/../hfsite/assets/tc-nudge.js','utf8');
const flush=async()=>{for(let i=0;i<12;i++)await new Promise(r=>setImmediate(r));};
const ANDROID='Mozilla/5.0 (Linux; Android 14; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Mobile Safari/537.36';
function harness({ua=ANDROID,me=null,tap=true,poll=[{status:'opened'},{status:'verified',uid:9,new_user:true}],declinedAt=null,started=-60000}={}){
  const dom=new JSDOM('<!doctype html><body></body>',{url:'https://fixture.invalid/app/',runScripts:'outside-only'}),w=dom.window,calls=[],events=[],timers=[],access=[];
  Object.defineProperty(w.navigator,'userAgent',{value:ua});Object.defineProperty(w.navigator,'userActivation',{value:{get isActive(){return tap;}}});Object.defineProperty(w.document,'hidden',{value:false});
  w.fetch=async(p,o)=>{calls.push({path:p,body:o?.body?JSON.parse(o.body):null});
    if(p==='/api/auth/truecaller/start')return {ok:true,json:async()=>({nonce:'q'.repeat(32),url:'truecallersdk://truesdk/web_verify?requestNonce='+'q'.repeat(32)})};
    if(p==='/api/auth/truecaller/poll')return {ok:true,json:async()=>poll.shift()||{status:'waiting'}};return {ok:false,json:async()=>({})};};
  w.hfTrack=(n,p)=>events.push({n,p});w.document.hasFocus=()=>false;
  w.setTimeout=(f,ms)=>{timers.push({f,ms});return timers.length;};w.clearTimeout=()=>{};
  w.document.addEventListener('hf:access',()=>access.push(1));w.toast=()=>{};
  if(declinedAt)w.localStorage.setItem('hf_tc_declined',String(declinedAt));
  w.eval('var ME='+JSON.stringify(me)+';');
  const realNow=w.Date.now;w.Date.now=()=>realNow()+started;w.eval(code);w.Date.now=realNow;   // started: the page opened this long ago (the page has its own clock)
  const run=async ms=>{const t=timers.filter(x=>x.ms===ms);timers.splice(0);for(const x of t)x.f();await flush();};
  return {w,calls,events,access,timers,run,close:()=>dom.window.close()};
}
const starts=h=>h.calls.filter(c=>c.path==='/api/auth/truecaller/start').length;
test('two intent taps open the sheet, Continue logs in and the app reloads the user in place',async()=>{
  const h=harness();try{
    h.w.hfTrack('view_item',{item_id:'a'});await flush();assert.equal(starts(h),1);assert(!h.events.some(e=>e.n==='login_nudge_shown'));
    h.w.hfTrack('view_item',{item_id:'b'});await h.run(400);
    const shown=h.events.find(e=>e.n==='login_nudge_shown');assert.equal(shown.p.trigger,'view_item');assert.equal(shown.p.score,2);
    assert.equal(h.w.sessionStorage.getItem('hf_tc_nudge'),'1');
    await h.run(1200);
    assert(h.events.some(e=>e.n==='truecaller_opened'&&e.p.source==='nudge'));
    const login=h.events.find(e=>e.n==='login');assert.equal(login.p.method,'truecaller');assert.equal(login.p.source,'nudge');
    assert.equal(h.access.length,1);
    assert.equal(h.events.filter(e=>e.n==='view_item').length,2,'the app events still reach analytics');
  }finally{h.close();}});
test('a search alone is enough intent; seeing the locked part counts but cannot open the sheet without a tap',async()=>{
  const h=harness();try{h.w.hfTrack('search',{search_term:'x'});await h.run(400);assert(h.events.some(e=>e.n==='login_nudge_shown'&&e.p.trigger==='search'));}finally{h.close();}
  const g=harness();try{g.w.hfTrack('free_unlock_entry_viewed');g.w.hfTrack('listing_card_seen');await flush();assert.equal(g.timers.filter(t=>t.ms===400).length,0);
    g.w.hfTrack('photo_browse');await g.run(400);assert(g.events.some(e=>e.n==='login_nudge_shown'&&e.p.trigger==='photo_browse'));}finally{g.close();}});
test('no sheet without a real tap, in the first 15 seconds, for logged-in users, iPhone or in-app browsers',async()=>{
  const cases=[{tap:false},{started:-5000},{me:{id:4}},{ua:'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)'},{ua:ANDROID+' Instagram 300.0'},{ua:ANDROID.replace('K)','K; wv)')}];
  for(const c of cases){const h=harness(c);try{h.w.hfTrack('view_item');h.w.hfTrack('view_item');h.w.hfTrack('search');await h.run(400);assert(!h.events.some(e=>e.n==='login_nudge_shown'),JSON.stringify(c));}finally{h.close();}}});
test('once per tab, and not for 24 hours after a cancel',async()=>{
  const h=harness({poll:[{status:'rejected'}]});try{h.w.hfTrack('search');await h.run(400);await h.run(1200);
    assert(h.events.some(e=>e.n==='truecaller_rejected'));assert(+h.w.localStorage.getItem('hf_tc_declined')>0);
    h.w.hfTrack('search');await h.run(400);assert.equal(h.events.filter(e=>e.n==='login_nudge_shown').length,1);}finally{h.close();}
  const d=harness({declinedAt:Date.now()-3600000});try{d.w.hfTrack('search');await d.run(400);assert(!d.events.some(e=>e.n==='login_nudge_shown'));}finally{d.close();}
  const old=harness({declinedAt:Date.now()-25*3600000});try{old.w.hfTrack('search');await old.run(400);assert(old.events.some(e=>e.n==='login_nudge_shown'));}finally{old.close();}});
test('an unlock tap leaves the sheet to the login page; the app not opening is recorded',async()=>{
  const h=harness();try{h.w.hfTrack('search');h.w.hfTrack('unlock_intent');await h.run(400);assert(!h.events.some(e=>e.n==='login_nudge_shown'));}finally{h.close();}
  const b=harness({poll:[{status:'waiting'}]});try{b.w.document.hasFocus=()=>true;b.w.hfTrack('search');await b.run(400);await b.run(600);
    assert(b.events.some(e=>e.n==='truecaller_auto_blocked'&&e.p.source==='nudge'));}finally{b.close();}});
