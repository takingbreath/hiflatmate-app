/* Fast start of /app/ (26 Nov 2026): server-built first screen, detail fields in a second file. Fixtures only, no network. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const template=fs.readFileSync(__dirname+'/../hfsite/app.tpl.html','utf8');
const source=[...template.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('const DATA ='));
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,15));};
const DET={deposit:'Two months',availText:'From 1 Dec',amen:['Gym'],inHome:[],extras:[],rules:[],costs:[]};
const row=id=>({id,kind:'Room in shared flat',city:'Bangalore',posted:'2026-11-23T00:00',poster:id,loc:'Whitefield',photos:[id+'.jpg'],rent:9000,tags:[],summary:'A public fixture',for:'Female'});
function dom(path,{app='',pre=null,detail=null,detailOk=true}={}){
 const d=new JSDOM(template.replace(/<script[\s\S]*?<\/script>/g,'').replace('<div id="app"></div>','<div id="app">'+app+'</div>'),{url:'https://fixture.invalid'+path,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:new VirtualConsole()}),w=d.window,calls=[];
 w.ResizeObserver=class{observe(){}};w.IntersectionObserver=class{observe(){}disconnect(){}};w.scrollTo=()=>{};w.hfJourney={scan(){}};
 if(pre)w.__hfPre=pre;if(detail)w.HF_DETAIL=detail;
 w.fetch=async p=>{calls.push(p);if(p===detail)return {ok:detailOk,json:async()=>({a:DET,b:DET})};return {ok:true,json:async()=>p==='/api/me'?{user:null,closed:[],saved:[]}:{}};};
 return {w,calls};
}
const run=(w,rows=[row('a'),row('b')])=>w.eval(source.replace('__DATA__',JSON.stringify(rows)).replace('__ICONS__','{}').replace('__GIFS__','{}').replace('__PLACES__','{}').replace('__AREA_POINTS__','{}').replace('__BANGALORE_PLACES__','[]'));
async function serverBuilt(path){const {w}=dom(path);run(w);await tick();const html=w.document.getElementById('app').innerHTML;w.close();return html;}

test('the first card photo loads first: high priority and not lazy; other photos stay lazy',async()=>{
 const {w}=dom('/app/');run(w);await tick();const imgs=[...w.document.querySelectorAll('.card .track img')];
 assert.equal(imgs[0].getAttribute('fetchpriority'),'high');assert.equal(imgs[0].getAttribute('loading'),null);
 assert.equal(imgs[1].getAttribute('loading'),'lazy');assert.equal(imgs[1].getAttribute('fetchpriority'),null);w.close();
});
test('the server-built screen and the started app show the same cards in the same order',async()=>{
 const html=await serverBuilt('/app/?area=Whitefield');const {w}=dom('/app/?area=Whitefield',{app:html,pre:'area=whitefield'});
 const before=[...w.document.querySelectorAll('[data-listing-card]')].map(e=>e.dataset.listingCard);run(w);await tick();
 const after=[...w.document.querySelectorAll('[data-listing-card]')].map(e=>e.dataset.listingCard);assert.deepEqual(after.slice(0,before.length),before);w.close();
});
test('a tap on the server-built screen before the app starts opens that place after it starts',async()=>{
 const html=await serverBuilt('/app/');const {w}=dom('/app/',{app:html,pre:'all'});
 w.__hfPending={act:'open',v:'b'};run(w);await tick();
 assert.equal(new URLSearchParams(w.location.search).get('open'),'b');assert.equal(w.document.querySelector('#sheet').hidden,false);w.close();
});
test('words typed into the server-built search box survive the app start',async()=>{
 const html=await serverBuilt('/app/');const {w}=dom('/app/',{app:html,pre:'all'});w.document.getElementById('q').value='2BHK Whitefield';run(w);await tick();
 assert.equal(w.document.getElementById('q').value,'2BHK Whitefield');w.close();
});
test('detail fields come from the detail file; the sheet waits for them and never shows a wrong "Not given"',async()=>{
 const {w,calls}=dom('/app/?open=a',{detail:'/b/detail.x.json'});w.requestIdleCallback=()=>0;run(w);await tick();
 assert(calls.includes('/b/detail.x.json'));const body=w.document.querySelector('#sheet .sh-body').textContent;
 assert.match(body,/Two months/);assert.match(body,/From 1 Dec/);w.close();
});
test('a failed detail file shows a clear message, and a later open tries again',async()=>{
 const {w,calls}=dom('/app/?open=a',{detail:'/b/detail.x.json',detailOk:false});w.requestIdleCallback=()=>0;run(w);await tick();
 assert.match(w.document.querySelector('#sheet .sh-body').textContent,/Could not load this place/);
 const n=calls.filter(p=>p==='/b/detail.x.json').length;w.document.querySelector('#sheet [data-act="close"]').click();await tick();
 w.document.querySelector('[data-act="open"][data-v="b"]').click();await tick();assert(calls.filter(p=>p==='/b/detail.x.json').length>n);w.close();
});
test('a place opened before the details arrive never shows the content of an earlier sheet',async()=>{
 let release;const gate=new Promise(r=>release=r);const {w}=dom('/app/',{detail:'/b/detail.x.json'});w.requestIdleCallback=()=>0;
 const f=w.fetch;w.fetch=async p=>{if(p==='/b/detail.x.json'){await gate;}return f(p);};run(w);await tick();
 w.document.querySelector('[data-act="filters"]').click();await tick();assert.match(w.document.querySelector('#sheet').textContent,/More filters/);
 w.document.querySelector('#sheet [data-act="close"]').click();await tick();
 w.document.querySelector('[data-act="open"][data-v="a"]').click();await tick();
 const s=w.document.querySelector('#sheet').textContent;assert.doesNotMatch(s,/More filters/);assert.match(s,/Loading/);
 release();await tick();assert.match(w.document.querySelector('#sheet .sh-body').textContent,/Two months/);w.close();
});
