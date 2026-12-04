// Truecaller one-tap login on /login/ (owner, 4 Dec 2026): Android only, phone OTP stays, no phone in events.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('jsdom');
const html=fs.readFileSync(__dirname+'/../hfsite/login/index.html','utf8'),script=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('const params=new URLSearchParams'));
const flush=async()=>{for(let i=0;i<10;i++)await new Promise(r=>setImmediate(r));};
const ANDROID='Mozilla/5.0 (Linux; Android 14; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Mobile Safari/537.36';
const IPHONE='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';
function harness({ua=ANDROID,user=null,free=true,verify=false,poll=[{status:'verified',uid:7,new_user:true}],start={nonce:'n'.repeat(32),url:'truecallersdk://truesdk/web_verify?requestNonce='+'n'.repeat(32)}}={}){
  const next='/app/?area=Whitefield&open=fixture'+(free?'&free=1':'')+'&restore=1';
  const dom=new JSDOM(html.replace(/<script[\s\S]*?<\/script>/g,''),{url:'https://fixture.invalid/login/?next='+encodeURIComponent(next)+(verify?'&verify=1':''),runScripts:'outside-only'});
  const w=dom.window,calls=[],events=[],timers=[];
  Object.defineProperty(w.navigator,'userAgent',{value:ua});
  w.fetch=async(p,o)=>{const body=o?.body?JSON.parse(o.body):null;calls.push({path:p,body});
    if(p==='/api/me')return {ok:true,json:async()=>({user})};
    if(p==='/api/auth/truecaller/start')return start?{ok:true,json:async()=>start}:{ok:false,json:async()=>({detail:'not ready'})};
    if(p==='/api/auth/truecaller/poll')return {ok:true,json:async()=>poll.shift()||{status:'waiting'}};
    return {ok:true,json:async()=>({uid:999,new_user:false})};};
  w.hfTrack=(n,p)=>events.push({n,p});w.setTimeout=(f,ms)=>{timers.push({f,ms});return timers.length;};w.clearTimeout=()=>{};
  w.document.hasFocus=()=>false;
  w.eval(script);
  return {w,calls,events,timers,$:id=>w.document.getElementById(id),close:()=>dom.window.close()};
}
test('Android free unlock shows Truecaller, keeps the phone form and logs in on a verified result',async()=>{
  const h=harness();try{await flush();
    assert.equal(h.$('tc').hidden,false);assert.equal(h.$('google').hidden,true);assert.equal(h.w.document.querySelector('.or').hidden,false);assert.equal(h.$('pf').hidden,false);
    assert.deepEqual(h.calls.find(c=>c.path==='/api/auth/truecaller/start').body,{verify:true});
    assert(h.events.some(e=>e.n==='truecaller_shown'));
    h.$('tc').click();await flush();
    const p=h.calls.find(c=>c.path==='/api/auth/truecaller/poll');assert.equal(p.body.nonce,'n'.repeat(32));assert.equal(p.body.link,false);
    const login=h.events.find(e=>e.n==='login');assert.equal(login.p.method,'truecaller');
    assert(h.events.some(e=>e.n==='sign_up'&&e.p.method==='truecaller'));assert(h.events.some(e=>e.n==='free_phone_verified'));
    assert.equal(h.$('msg').textContent,'Done. Opening HiFlatmate…');
    assert(!JSON.stringify(h.events).match(/\d{10}/));
  }finally{h.close();}});
test('iPhone and desktop never see Truecaller and never call it',async()=>{
  for(const ua of [IPHONE,'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/145.0.0.0 Safari/537.36']){const h=harness({ua,free:false});try{await flush();
    assert.equal(h.$('tc').hidden,true);assert.equal(h.$('google').hidden,false);assert(!h.calls.some(c=>c.path.includes('truecaller')));}finally{h.close();}}});
test('server not ready hides the button and the divider follows Google',async()=>{
  const h=harness({start:null});try{await flush();assert.equal(h.$('tc').hidden,true);assert.equal(h.w.document.querySelector('.or').hidden,true);}finally{h.close();}});
test('a cancelled Truecaller sheet falls back to the phone form',async()=>{
  const h=harness({poll:[{status:'rejected'}]});try{await flush();h.$('tc').click();await flush();
    assert.equal(h.$('tc').hidden,true);assert.equal(h.$('pf').hidden,false);assert(h.events.some(e=>e.n==='truecaller_rejected'));
    assert.match(h.$('msg').textContent,/mobile number/);}finally{h.close();}});
test('the app did not open: page keeps focus, the phone form takes over quietly',async()=>{
  const h=harness({poll:[{status:'waiting'}]});try{await flush();h.w.document.hasFocus=()=>true;h.$('tc').click();await flush();
    h.timers.find(t=>t.ms===600).f();
    assert(h.events.some(e=>e.n==='truecaller_unavailable'));assert.equal(h.$('tc').hidden,true);assert.match(h.$('msg').textContent,/did not open/);}finally{h.close();}});
test('signed-in social account links the Truecaller number',async()=>{
  const h=harness({user:{id:999,phone_verified:false},verify:true,free:false});try{await flush();
    assert.equal(h.calls.filter(c=>c.path==='/api/auth/truecaller/start').length,2);
    h.$('tc').click();await flush();
    assert.equal(h.calls.find(c=>c.path==='/api/auth/truecaller/poll').body.link,true);
    assert(h.events.some(e=>e.n==='identity_linked'&&e.p.method==='truecaller'));}finally{h.close();}});
