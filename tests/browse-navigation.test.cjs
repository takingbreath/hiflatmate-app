/* Real app event handlers with isolated public fixtures. No live accounts or network. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const template=fs.readFileSync(__dirname+'/../hfsite/app.tpl.html','utf8');
const catalog=require('../hfsite/assets/bangalore-places.json').places;
const fixture=id=>({id,kind:'Room in shared flat',city:'Bangalore',posted:'2026-11-23T00:00',poster:id,loc:'Whitefield',photos:['fixture.jpg','fixture2.jpg'],rent:9000,tags:[],amen:[],inHome:[],extras:[],rules:[],idealFor:[],summary:'A public fixture',for:'Female'});
const source=[...template.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('const DATA ='));
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,15));};
function harness(path='/app/?hf_test=1',{rows=[fixture('a'),fixture('b')],points={},places={},catalogPlaces=[],parsed={locked:true},storage={},saved=[]}={}){
 const script=source.replace('__DATA__',JSON.stringify(rows)).replace('__ICONS__','{}').replace('__GIFS__','{}').replace('__PLACES__',JSON.stringify(places)).replace('__AREA_POINTS__',JSON.stringify(points)).replace('__BANGALORE_PLACES__',JSON.stringify(catalogPlaces));
 const dom=new JSDOM(template.replace(/<script[\s\S]*?<\/script>/g,''),{url:'https://fixture.invalid'+path,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:new VirtualConsole()}),w=dom.window,calls=[];
 w.ResizeObserver=class{observe(){}};w.IntersectionObserver=class{observe(){}disconnect(){}};w.scrollTo=()=>{};
 Object.entries(storage).forEach(([k,v])=>w.localStorage.setItem(k,v));w.hfJourney={scan(){}};w.fetch=async p=>{calls.push(p);return {ok:true,json:async()=>p==='/api/me'?{user:null,closed:[],saved}:p==='/api/stats'?{}:p==='/api/parse'?parsed:{locked:true}};};w.eval(script);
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

const click=(w,selector)=>{const el=w.document.querySelector(selector);assert(el,selector);el.click();};
const ids=(w,group='exact')=>[...w.document.querySelectorAll(`[data-result-group="${group}"] [data-listing-card]`)].map(e=>e.dataset.listingCard).sort();
const f=(id,extra={})=>({...fixture(id),...extra});
test('room preferences distinguish explicit open-to-all from unstated, without inferring from poster metadata',async()=>{
 const rows=[f('woman'),f('man',{for:'Male'}),f('open',{for:'Any'}),f('unknown',{for:null,mg:'Female',by:'Woman fixture'}),f('flat',{kind:'Whole flat for rent',for:null})];
 const h=harness('/app/?kind=room&for=Female',{rows});try{await tick();const w=h.w;assert.deepEqual(ids(w),['open','woman']);assert.deepEqual(ids(w,'unspecified'),['unknown']);
 click(w,'.preference [data-v="Any"]');assert.deepEqual(ids(w),['open']);assert.equal(w.location.search.includes('for=Any'),true);
 click(w,'.preference [data-v="Male"]');assert.deepEqual(ids(w),['man','open']);
 click(w,'.preference [data-v="any"]');assert.deepEqual(ids(w),['man','open','unknown','woman']);
 }finally{h.close();}
});
test('whole-flat searches do not ask a roommate-preference question or infer tenant eligibility',async()=>{const h=harness('/app/?kind=flat&for=Female',{rows:[f('flat',{kind:'Whole flat for rent',for:null})]});try{await tick();assert.equal(h.w.document.querySelector('.preference'),null);assert.deepEqual(ids(h.w),['flat']);}finally{h.close();}});
test('alternatives relax exactly one constraint and retain must-haves, budget and stated room preferences elsewhere',async()=>{
 const rows=[f('exact',{tags:['Gym']}),f('nearby',{loc:'Brookefield',tags:['Gym']}),f('budget',{rent:11500,tags:['Gym']}),f('too-high',{rent:16000,tags:['Gym']}),f('wrong-gender',{loc:'Brookefield',for:'Male',tags:['Gym']}),f('no-gym',{loc:'Brookefield'}),f('both-wrong',{loc:'Brookefield',rent:11500,tags:['Gym']}),f('unknown',{for:null,tags:['Gym']})];
 const h=harness('/app/?kind=room&area=Whitefield&for=Female&max=10000&must=Gym',{rows,points:{Whitefield:[12.97,77.75],Brookefield:[12.97,77.73]}});try{await tick();const w=h.w;assert.deepEqual(ids(w),['exact']);assert.deepEqual(ids(w,'nearby'),['nearby']);assert.deepEqual(ids(w,'budget'),['budget']);assert.deepEqual(ids(w,'unspecified'),['unknown']);assert.match(w.document.querySelector('[data-result-group="budget"]').textContent,/₹10,001 to ₹12,000/);const all=[...w.document.querySelectorAll('[data-listing-card]')].map(e=>e.dataset.listingCard);assert.equal(new Set(all).size,all.length);assert.equal(new URLSearchParams(w.location.search).get('max'),'10000');}finally{h.close();}
});
test('zero results never silently widen distance; farther options are separate',async()=>{const h=harness('/app/?near=Fixture&lat=12.97&lng=77.75&radius=2&for=Female',{rows:[f('farther',{lat:12.97,lng:77.80})]});try{await tick();assert.deepEqual(ids(h.w),[]);assert.deepEqual(ids(h.w,'farther'),['farther']);assert.equal(new URLSearchParams(h.w.location.search).get('radius'),'2');}finally{h.close();}});
test('logo clears optional filters, preserves preference and shortlist storage, and Undo restores the exact search',async()=>{const h=harness('/app/?area=Whitefield&for=Female&max=10000&must=Gym&gclid=fixture#browse',{saved:['a']});try{await tick();const w=h.w;click(w,'.logo');assert.equal(new URLSearchParams(w.location.search).get('area'),null);assert.equal(new URLSearchParams(w.location.search).get('max'),null);assert.equal(new URLSearchParams(w.location.search).get('must'),null);assert.equal(new URLSearchParams(w.location.search).get('for'),'Female');assert.equal(new URLSearchParams(w.location.search).get('gclid'),'fixture');assert.equal(w.location.hash,'#browse');assert.equal(w.document.querySelector('.card [data-act="save"][data-v="a"]').getAttribute('aria-pressed'),'true');click(w,'[data-act="undoreset"]');assert.equal(new URLSearchParams(w.location.search).get('max'),'10000');assert.equal(new URLSearchParams(w.location.search).get('area'),'Whitefield');assert.equal(new URLSearchParams(w.location.search).get('must'),'Gym');}finally{h.close();}});
test('removable filter chips update the URL; reload cannot restore a removed budget',async()=>{const h=harness('/app/?area=Whitefield&max=10000&for=Female&utm_campaign=fixture');let next;try{await tick();click(h.w,'[data-act="removefilter"][data-v="max"]');next=h.w.location.pathname+h.w.location.search;assert.equal(new URLSearchParams(h.w.location.search).get('max'),null);assert.equal(new URLSearchParams(h.w.location.search).get('utm_campaign'),'fixture');}finally{h.close();}const again=harness(next);try{await tick();assert.equal(again.w.document.querySelector('[data-act="removefilter"][data-v="max"]'),null);assert.equal(new URLSearchParams(again.w.location.search).get('for'),'Female');}finally{again.close();}});
test('a remembered search preference is optional and an explicit URL wins',async()=>{const h=harness('/app/',{storage:{'hf:room-preference':'Female'}});try{await tick();assert.equal(h.w.document.querySelector('.preference [data-v="Female"]').getAttribute('aria-pressed'),'true');click(h.w,'.preference [data-v="any"]');assert.equal(h.w.localStorage.getItem('hf:room-preference'),'any');}finally{h.close();}const direct=harness('/app/?for=Male',{storage:{'hf:room-preference':'Female'}});try{await tick();assert.equal(direct.w.document.querySelector('.preference [data-v="Male"]').getAttribute('aria-pressed'),'true');}finally{direct.close();}});
test('a shared results URL restores parsed filters without asking AI to reinterpret them',async()=>{const h=harness('/app/?sf=1&for=Female&max=10000&must=Gym&prompt=quiet%20room&q=quiet');try{await tick();assert(!h.calls.some(p=>p==='/api/parse'));assert.equal(h.w.document.querySelector('#q').value,'quiet room');assert.equal(new URLSearchParams(h.w.location.search).get('must'),'Gym');assert.equal(new URLSearchParams(h.w.location.search).get('max'),'10000');}finally{h.close();}});
test('alternatives appear after all exact results, with no duplicate listing IDs',async()=>{const rows=Array.from({length:50},(_,i)=>f('exact-'+i)).concat(f('higher',{rent:11000}));const h=harness('/app/?kind=room&max=10000',{rows});try{await tick();assert.equal(ids(h.w).length,48);assert.equal(h.w.document.querySelector('[data-result-group="budget"]'),null);click(h.w,'[data-act="more"]');assert.equal(ids(h.w).length,50);assert.deepEqual(ids(h.w,'budget'),['higher']);}finally{h.close();}});

test('area suggestions complete the current phrase and wait for an explicit search',async()=>{
 const h=harness('/app/?hf_test=1',{points:{'Sarjapur Road':[12.9,77.7]}});
 try {
  await tick();
  const {w}=h, input=w.document.querySelector('#q');
  input.focus();
  input.value='room under 20k near Sarjapur Ro';
  input.dispatchEvent(new w.Event('input',{bubbles:true}));
  assert.equal(input.getAttribute('aria-expanded'),'true');
  const option=w.document.querySelector('#prompt-areas [role="option"]');
  assert.equal(option.textContent,'Sarjapur Road');
  option.click();
  assert.equal(input.value,'room under 20k near Sarjapur Road ');
  assert.equal(w.document.activeElement,input);
  assert.equal(input.getAttribute('aria-expanded'),'false');
  assert(!h.calls.includes('/api/parse'));
  input.form.requestSubmit();
  assert(h.calls.includes('/api/parse'));
  await tick();
 } finally {h.close();}
});

test('keyboard selection replaces only the area and keeps the remaining search text',async()=>{
 const h=harness();
 try {
  await tick();
  const {w}=h, input=w.document.querySelector('#q');
  input.focus();
  input.value='2BHK in Whitef under 30k';
  input.setSelectionRange(14,14);
  input.dispatchEvent(new w.Event('input',{bubbles:true}));
  const key=name=>input.dispatchEvent(new w.KeyboardEvent('keydown',{key:name,bubbles:true,cancelable:true}));
  assert.equal(key('ArrowDown'),false);
  assert.equal(input.getAttribute('aria-activedescendant'),'prompt-area-0');
  assert.equal(key('Enter'),false);
  assert.equal(input.value,'2BHK in Whitefield under 30k');
  assert(!h.calls.includes('/api/parse'));
  input.value='rooms in';
  input.dispatchEvent(new w.Event('input',{bubbles:true}));
  assert.equal(input.getAttribute('aria-expanded'),'false');
 } finally {h.close();}
});

const typePrompt=(w,value)=>{
 const input=w.document.querySelector('#q');
 input.focus();
 input.value=value;
 input.dispatchEvent(new w.Event('input',{bubbles:true}));
 return input;
};
const firstSuggestion=w=>w.document.querySelector('#prompt-areas [role="option"]');

test('Bangalore shortcuts are suggested first and expand inside a prompt',async()=>{
 const h=harness('/app/',{catalogPlaces:catalog});
 try {
  await tick();
  for(const [shortcut,name] of [['HSR','HSR Layout'],['e city','Electronic City'],['E-City','Electronic City']]){
   const input=typePrompt(h.w,'room near '+shortcut);
   const first=firstSuggestion(h.w);
   assert.equal(first.textContent,name);
   first.click();
   assert.equal(input.value,'room near '+name+' ');
  }
  assert(!h.calls.includes('/api/parse'));
 } finally {h.close();}
});

test('a landmark outside inventory searches by distance and keeps the parsed budget and radius',async()=>{
 const name='Lalbagh Botanical Garden';
 const [,lat,lng]=catalog.find(row=>row[0]===name);
 const rows=[f('nearby',{loc:'Basavanagudi',lat,lng}),f('outside',{loc:'Whitefield',lat:13,lng:77.75}),f('expensive',{loc:'Mavalli',lat,lng,rent:30000})];
 const h=harness('/app/',{rows,catalogPlaces:catalog,parsed:{filters:{areas:['Mavalli'],max_rent:20000,radius_km:2},near:null}});
 try {
  await tick();
  const input=typePrompt(h.w,'room near Lalbagh Bota');
  assert.equal(firstSuggestion(h.w).textContent,name);
  firstSuggestion(h.w).click();
  typePrompt(h.w,input.value+'under 20k within 2 km');
  input.form.requestSubmit();
  await tick();
  const params=new URLSearchParams(h.w.location.search);
  assert.equal(params.get('near'),name);
  assert.equal(params.get('area'),null);
  assert.equal(params.get('radius'),'2');
  assert.equal(params.get('max'),'20000');
  assert.deepEqual(ids(h.w),['nearby']);
  typePrompt(h.w,'room under 20k');
  input.form.requestSubmit();
  await tick();
  assert.equal(new URLSearchParams(h.w.location.search).get('near'),null);
 } finally {h.close();}
});

test('the full name of a map landmark works without selecting a suggestion',async()=>{
 const h=harness('/app/',{catalogPlaces:catalog});
 try {
  await tick();
  const input=typePrompt(h.w,'Agara Lake');
  input.form.requestSubmit();
  await tick();
  assert.equal(new URLSearchParams(h.w.location.search).get('near'),'Agara Lake');
 } finally {h.close();}
});
