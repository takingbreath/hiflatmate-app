/* Real app event handlers with isolated public fixtures. No live accounts or network. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const template=fs.readFileSync(__dirname+'/../hfsite/app.tpl.html','utf8');
const fixture=id=>({id,kind:'Room in shared flat',city:'Bangalore',posted:'2026-11-23T00:00',poster:id,loc:'Whitefield',photos:['fixture.jpg','fixture2.jpg'],rent:9000,tags:[],amen:[],inHome:[],extras:[],rules:[],idealFor:[],summary:'A public fixture',for:'Female'});
const script=[...template.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('const DATA =')).replace('__DATA__',JSON.stringify([fixture('a'),fixture('b')])).replace('__ICONS__','{}').replace('__GIFS__','{}').replace('__PLACES__','{}');
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,15));};
function harness(path='/app/?hf_test=1'){
 const dom=new JSDOM(template.replace(/<script[\s\S]*?<\/script>/g,''),{url:'https://fixture.invalid'+path,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:new VirtualConsole()}),w=dom.window,calls=[];
 w.ResizeObserver=class{observe(){}};w.IntersectionObserver=class{observe(){}disconnect(){}};w.scrollTo=()=>{};
 w.hfJourney={scan(){}};w.fetch=async p=>{calls.push(p);return {ok:true,json:async()=>p==='/api/me'?{user:null,closed:[]}:p==='/api/stats'?{}:{locked:true}};};w.eval(script);
 return {w,calls,close:()=>w.close()};
}
test('a listing deep link goes Back to matching app results and Forward reopens it',async()=>{
 const h=harness('/app/?area=Whitefield&for=Female&max=10000&open=a&gclid=fixture');try{await tick();const w=h.w;assert.equal(w.document.querySelector('#sheet').hidden,false);assert.equal(w.history.length,2);
 w.history.back();await tick();assert.equal(w.location.pathname,'/app/');assert.equal(new URLSearchParams(w.location.search).get('open'),null);assert.equal(new URLSearchParams(w.location.search).get('for'),'Female');assert.equal(new URLSearchParams(w.location.search).get('max'),'10000');assert.equal(new URLSearchParams(w.location.search).get('gclid'),'fixture');assert.equal(w.document.querySelector('#sheet').hidden,true);
 w.history.forward();await tick();assert.equal(new URLSearchParams(w.location.search).get('open'),'a');assert.equal(w.document.querySelector('#sheet').hidden,false);assert.equal(w.history.length,2);assert(!h.calls.some(p=>/orders|free\/claim/.test(p)));
 }finally{h.close();}
});
test('refreshing an existing listing history entry does not add another results entry',async()=>{const h=harness('/app/?open=a');try{await tick();const before=h.w.history.length;await h.w.boot();await tick();assert.equal(h.w.history.length,before);}finally{h.close();}});
test('tapping a card photo opens its listing',async()=>{const h=harness();try{await tick();h.w.document.querySelector('.card .track img').click();await tick();assert.equal(new URLSearchParams(h.w.location.search).get('open'),'a');assert.equal(h.w.document.querySelector('#sheet').hidden,false);}finally{h.close();}});
test('swiping a photo does not open the listing; arrow controls keep their own action',async()=>{const h=harness();try{await tick();const w=h.w,t=w.document.querySelector('.card .track');t.dispatchEvent(new w.MouseEvent('pointerdown',{bubbles:true,clientX:150,clientY:80}));t.dispatchEvent(new w.MouseEvent('pointermove',{bubbles:true,clientX:50,clientY:82}));t.dispatchEvent(new w.MouseEvent('pointerup',{bubbles:true,clientX:50,clientY:82}));t.querySelector('img').click();assert.equal(new URLSearchParams(w.location.search).get('open'),null);assert.equal(w.document.querySelector('#sheet').hidden,true);
 const arrow=w.document.querySelector('.card [data-act="slide"]');assert(arrow);assert.equal(arrow.closest('[data-act]').dataset.act,'slide');
 }finally{h.close();}});
