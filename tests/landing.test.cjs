const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(__dirname+'/../hfsite/assets/landing.js','utf8');
const entry='https://hiflatmate.com/bangalore/?utm_source=google&utm_medium=paid&utm_campaign=p6-city-flexible-72h&utm_term=rooms&gclid=fixture&gbraid=fixture2#top';
function run(url=entry,{value=0,cookie='',now=Date.parse('2026-11-21T13:00:00+05:30'),blocked=false}={}){
 const u=new URL(url),result={redirect:null,replaced:null},data=new Map();
 const document={get cookie(){return cookie;},set cookie(v){if(blocked)throw Error('blocked');cookie=v;}};
 const ctx={window:{},document,URL,Uint32Array,Date:{now:()=>now,parse:Date.parse},Math,crypto:{getRandomValues:a=>a[0]=value},location:{href:url,replace:v=>result.redirect=v},history:{state:null,replaceState:(a,b,v)=>result.replaced=v},sessionStorage:{getItem:k=>blocked?null:data.get(k),setItem:(k,v)=>{if(blocked)throw Error('blocked');data.set(k,v);}}};
 vm.runInNewContext(source,ctx);return {...result,context:ctx.window.hfLanding,redirecting:ctx.window.hfLandingRedirecting,cookie};
}
test('P6 app assignment preserves click identifiers, query, fragment and suppresses old-page analytics',()=>{const r=run();assert.match(r.redirect,/^\/app\/\?/);const u=new URL(r.redirect,'https://hiflatmate.com');assert.equal(u.searchParams.get('gclid'),'fixture');assert.equal(u.searchParams.get('gbraid'),'fixture2');assert.equal(u.searchParams.get('utm_campaign'),'p6-city-flexible-72h');assert.equal(u.hash,'#top');assert.equal(r.context.landing_variant,'app');assert.equal(r.redirecting,true);});
test('P6 city assignment stays on the city page',()=>{const r=run(entry,{value:4294967295});assert.equal(r.redirect,null);assert.equal(r.context.landing_variant,'city');assert.match(r.replaced,/hf_lpv=city/);});
test('repeat visits keep their assigned arm even with a different random draw',()=>{const first=run();const again=run(entry,{value:4294967295,cookie:first.cookie});assert.equal(again.context.landing_variant,'app');assert.match(again.redirect,/^\/app\//);});
test('organic visits, other campaigns and later flight dates are not routed',()=>{for(const url of ['https://hiflatmate.com/bangalore/',entry.replace('p6-city-flexible-72h','p5-locality-rooms-72h')]){const r=run(url);assert.equal(r.redirect,null);assert.equal(r.context,undefined);}assert.equal(run(entry,{now:Date.parse('2026-11-24T08:00:00+05:30')}).redirect,null);});
test('blocked storage still carries the assignment to app without a redirect loop',()=>{const r=run(entry,{blocked:true});const next=run('https://hiflatmate.com'+r.redirect,{blocked:true});assert.equal(next.redirect,null);assert.equal(next.context.landing_variant,'app');});
