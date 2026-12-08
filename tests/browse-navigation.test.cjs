/* Real app event handlers with isolated public fixtures. No live accounts or network. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const template=fs.readFileSync(__dirname+'/../hfsite/app.tpl.html','utf8');
const catalog=require('../hfsite/assets/bangalore-places.json').places;
const fixture=id=>({id,kind:'Room in shared flat',city:'Bangalore',posted:'2026-11-23T00:00',poster:id,loc:'Whitefield',photos:['fixture.jpg','fixture2.jpg'],rent:9000,tags:[],amen:[],inHome:[],extras:[],rules:[],idealFor:[],summary:'A public fixture',for:'Female'});
const source=[...template.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]).find(s=>s.includes('const DATA ='));
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,15));};
function harness(path='/app/?hf_test=1',{rows=[fixture('a'),fixture('b')],points={},places={},catalogPlaces=[],parsed={locked:true},storage={},saved=[],parseResponse}={}){
 const script=source.replace('__DATA__',JSON.stringify(rows)).replace('__ICONS__','{}').replace('__GIFS__','{}').replace('__PLACES__',JSON.stringify(places)).replace('__AREA_POINTS__',JSON.stringify(points)).replace('__BANGALORE_PLACES__',JSON.stringify(catalogPlaces));
 const dom=new JSDOM(template.replace(/<script[\s\S]*?<\/script>/g,''),{url:'https://fixture.invalid'+path,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:new VirtualConsole()}),w=dom.window,calls=[];
 w.ResizeObserver=class{observe(){}};w.IntersectionObserver=class{observe(){}disconnect(){}};w.scrollTo=()=>{};
 Object.entries(storage).forEach(([k,v])=>w.localStorage.setItem(k,v));w.hfJourney={scan(){}};w.fetch=async (p,options)=>{calls.push(p);if(p==='/api/parse'&&parseResponse)return parseResponse(JSON.parse(options.body));return {ok:true,json:async()=>p==='/api/me'?{user:null,closed:[],saved}:p==='/api/stats'?{}:p==='/api/parse'?parsed:{locked:true}};};w.eval(script);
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

const chips=w=>[...w.document.querySelectorAll('#r-active .active-chip')].map(e=>e.textContent.trim());
const submitPrompt=async(w,q)=>{typePrompt(w,q).form.requestSubmit();await tick();};
test('Kasavanahalli produces one real area chip; removing it clears the search through reload',async()=>{
 const rows=[f('target',{loc:'Kasavanahalli'}),f('other')];
 const h=harness('/app/?hf_test=1',{rows,parsed:{filters:{areas:['Kasavanahalli']}}});let next;
 try{await tick();await submitPrompt(h.w,'Kasavanahalli');assert.deepEqual(chips(h.w),['Kasavanahalli']);assert.deepEqual(ids(h.w),['target']);
 click(h.w,'#r-active [data-v="areas"]');assert.deepEqual(chips(h.w),[]);assert.deepEqual(ids(h.w),['other','target']);assert.equal(h.w.document.querySelector('#q').value,'');assert.equal(new URLSearchParams(h.w.location.search).get('prompt'),null);next=h.w.location.pathname+h.w.location.search;
 }finally{h.close();}
 const again=harness(next,{rows});try{await tick();assert.deepEqual(chips(again.w),[]);assert.deepEqual(ids(again.w),['other','target']);assert(!again.calls.includes('/api/parse'));}finally{again.close();}
});
test('parsed keywords combine with area, rent, deposit, preference, kind, BHK, date, amenities and vibe',async()=>{
 const exact=f('exact',{loc:'Kasavanahalli',rent:15000,depositAmt:30000,bhk:'2BHK',avail:'2026-12-01',bath:'Attached',furn:'Fully furnished',tags:['Gym','Parking'],vgroup:'Calm',summary:'Lake view'});
 const failures={area:{loc:'Whitefield'},rent:{rent:21000},deposit:{depositAmt:50000},preference:{for:'Male'},kind:{kind:'PG / co-living'},bhk:{bhk:'3BHK'},date:{avail:'2027-01-01'},bath:{bath:'Shared'},furn:{furn:'Unfurnished'},gym:{tags:['Parking']},parking:{tags:['Gym']},vibe:{vgroup:'Social'},words:{summary:'Road view'}};
 const rows=[exact,...Object.entries(failures).map(([id,change])=>({...exact,...change,id,poster:id}))];
 const h=harness('/app/',{rows,parsed:{filters:{areas:['Kasavanahalli'],max_rent:20000,max_deposit:40000,for:'Female',kinds:['Room in shared flat'],bhk:['2BHK'],by:'2026-12-15',must:['Gym','Parking','Attached bath','Furnished'],vibe:['Calm'],words:['lake']}}});
 try{await tick();await submitPrompt(h.w,'quiet furnished 2BHK room for women in Kasavanahalli under 20k deposit 40k by 15 Dec gym parking lake');assert.deepEqual(ids(h.w),['exact']);assert(chips(h.w).includes('lake'));assert.equal(new URLSearchParams(h.w.location.search).get('q'),'lake');}finally{h.close();}
});
test('keyword-only results work when AI returns empty filter arrays',async()=>{
 const h=harness('/app/',{rows:[f('lake',{summary:'Lake view'}),f('road')],parsed:{filters:{areas:[],kinds:[],words:['lake']}}});try{await tick();await submitPrompt(h.w,'lake');assert.deepEqual(ids(h.w),['lake']);assert.deepEqual(chips(h.w),['lake']);}finally{h.close();}
});
test('a failed parse replaces previous filters with a visible keyword search',async()=>{
 const h=harness('/app/?area=Whitefield&max=10000&must=Gym',{rows:[f('lake',{loc:'Kasavanahalli',rent:25000,summary:'Lake view'}),f('other')],parseResponse:async()=>{throw Error('offline');}});
 try{await tick();await submitPrompt(h.w,'lake');assert.deepEqual(ids(h.w),['lake']);assert.deepEqual(chips(h.w),['lake']);for(const key of ['area','max','must'])assert.equal(new URLSearchParams(h.w.location.search).get(key),null);}finally{h.close();}
});
test('a slow earlier parse cannot overwrite a newer search',async()=>{
 const pending=[];const h=harness('/app/',{parseResponse:()=>new Promise(resolve=>pending.push(resolve))});
 try{await tick();typePrompt(h.w,'old search').form.requestSubmit();typePrompt(h.w,'new search').form.requestSubmit();pending[1]({ok:true,json:async()=>({filters:{max_rent:20000}})});await tick();pending[0]({ok:true,json:async()=>({filters:{max_rent:10000}})});await tick();assert.equal(new URLSearchParams(h.w.location.search).get('max'),'20000');assert.equal(new URLSearchParams(h.w.location.search).get('prompt'),'new search');}finally{h.close();}
});
test('clearing filters while AI is reading prevents late filters from returning',async()=>{
 let resolve;const h=harness('/app/?max=10000',{parseResponse:()=>new Promise(r=>resolve=r)});
 try{await tick();typePrompt(h.w,'room under 20k').form.requestSubmit();click(h.w,'[data-act="clear"]');resolve({ok:true,json:async()=>({filters:{max_rent:20000}})});await tick();assert.deepEqual(chips(h.w),[]);assert.equal(new URLSearchParams(h.w.location.search).get('max'),null);}finally{h.close();}
});
test('clearing the input cancels a pending parse without removing existing structured filters',async()=>{
 let resolve;const h=harness('/app/?max=10000',{parseResponse:()=>new Promise(r=>resolve=r)});
 try{await tick();typePrompt(h.w,'room under 20k').form.requestSubmit();await submitPrompt(h.w,'');resolve({ok:true,json:async()=>({filters:{max_rent:20000}})});await tick();assert.equal(new URLSearchParams(h.w.location.search).get('max'),'10000');assert.equal(new URLSearchParams(h.w.location.search).get('prompt'),null);}finally{h.close();}
});

test('AI words already covered by structured filters never create duplicate chips or extra constraints',async()=>{
 const h=harness('/app/',{rows:[f('target',{loc:'Kasavanahalli',tags:['Gym']})],parsed:{filters:{areas:['kasavanahalli'],must:['Gym'],words:['Kasavanahalli','Gym']}}});try{await tick();await submitPrompt(h.w,'Kasavanahalli gym');assert.deepEqual(chips(h.w),['Kasavanahalli','Gym']);assert.deepEqual(ids(h.w),['target']);assert.equal(new URLSearchParams(h.w.location.search).get('q'),null);}finally{h.close();}
});
test('removing a keyword keeps structured filters and removes obsolete prompt text',async()=>{
 const h=harness('/app/',{rows:[f('lake',{summary:'Lake view'}),f('road')],parsed:{filters:{areas:['Whitefield'],words:['lake']}}});try{await tick();await submitPrompt(h.w,'lake in Whitefield');click(h.w,'#r-active [data-v="q"]');assert.deepEqual(chips(h.w),['Whitefield']);assert.deepEqual(ids(h.w),['lake','road']);assert.equal(new URLSearchParams(h.w.location.search).get('prompt'),null);}finally{h.close();}
});
test('multiple areas are alternatives, while amenities must all match',async()=>{
 const h=harness('/app/',{rows:[f('white',{tags:['Gym','Pool']}),f('kasa',{loc:'Kasavanahalli',tags:['Gym','Pool']}),f('no-pool',{tags:['Gym']}),f('elsewhere',{loc:'Hoodi',tags:['Gym','Pool']})],parsed:{filters:{areas:['Whitefield','Kasavanahalli','Whitefield'],must:['Gym','Pool']}}});try{await tick();await submitPrompt(h.w,'Whitefield or Kasavanahalli with gym and pool');assert.deepEqual(ids(h.w),['kasa','white']);assert.equal(chips(h.w).filter(s=>s==='Whitefield').length,1);}finally{h.close();}
});
test('empty and substring area names cannot accidentally choose the first locality',async()=>{
 const h=harness('/app/',{parsed:{filters:{areas:['','field',null]}}});try{await tick();await submitPrompt(h.w,'field');assert.equal(new URLSearchParams(h.w.location.search).get('area'),null);}finally{h.close();}
});
test('AI bounds, enums, and list values cannot create invalid filters',async()=>{
 const h=harness('/app/',{parsed:{filters:{max_rent:-1,max_deposit:'Infinity',radius_km:-3,for:'unknown',areas:'Whitefield',kinds:'Room in shared flat',bhk:['invalid'],must:['invalid'],vibe:['invalid']},near:{name:'Fixture',lat:12.97,lng:77.75}}});try{await tick();await submitPrompt(h.w,'near Fixture');const p=new URLSearchParams(h.w.location.search);assert.equal(p.get('radius'),'5');for(const key of ['max','dep','area','kind','bhk','must','vibe'])assert.equal(p.get(key),null);}finally{h.close();}
});
test('now and move-in-date-stated filters both have removable applied chips',async()=>{
 const h=harness('/app/?noDate=0',{rows:[f('today',{avail:'2026-01-01'}),f('later',{avail:'2027-01-01'})],parsed:{filters:{by:'now'}}});try{await tick();assert(chips(h.w).includes('Move-in date stated'));assert(h.w.document.querySelector('[data-act="clear"]'));await submitPrompt(h.w,'available now');assert.deepEqual(ids(h.w),['today']);assert.deepEqual(chips(h.w),['Move in now']);}finally{h.close();}
});
test('combined AI filters, keywords and exact results survive a shared URL without reparsing',async()=>{
 const rows=[f('lake',{loc:'Kasavanahalli',summary:'Lake view',rent:9000,tags:['Gym']}),f('road',{loc:'Kasavanahalli',tags:['Gym']})];
 const h=harness('/app/?hf_test=1',{rows,parsed:{filters:{areas:['Kasavanahalli'],max_rent:10000,must:['Gym'],words:['lake']}}});let next,before;
 try{await tick();await submitPrompt(h.w,'lake view Kasavanahalli under 10k gym');before=chips(h.w);next=h.w.location.pathname+h.w.location.search;h.w.hfSearch.persist();}finally{h.close();}
 const again=harness(next,{rows});try{await tick();assert.deepEqual(chips(again.w),before);assert.deepEqual(ids(again.w),['lake']);assert(!again.calls.includes('/api/parse'));}finally{again.close();}
});

test('building type from AI is enforced and removable like the manual building filter',async()=>{
 const h=harness('/app/',{rows:[f('gated',{home:'Gated society'}),f('apartment',{home:'Apartment building'})],parsed:{filters:{homes:['Gated society'],words:[]}}});try{await tick();await submitPrompt(h.w,'gated society');assert.deepEqual(ids(h.w),['gated']);assert.deepEqual(chips(h.w),['Gated society']);click(h.w,'#r-active [data-v="homes"]');assert.deepEqual(ids(h.w),['apartment','gated']);}finally{h.close();}
});
test('an empty parse cannot silently turn a nonempty request into an unfiltered search',async()=>{
 const h=harness('/app/',{rows:[f('lake',{summary:'lake view'}),f('road')],parsed:{filters:{areas:[],kinds:[],words:[]}}});try{await tick();await submitPrompt(h.w,'lake');assert.deepEqual(ids(h.w),['lake']);assert.deepEqual(chips(h.w),['lake']);}finally{h.close();}
});
test('a manual landmark selection cancels AI in flight and clears its obsolete prompt',async()=>{
 let resolve;const h=harness('/app/',{places:{'Manyata Tech Park':[13.04,77.62]},parseResponse:()=>new Promise(r=>resolve=r)});
 try{await tick();typePrompt(h.w,'under 20k').form.requestSubmit();click(h.w,'[data-act="panel"][data-v="near"]');click(h.w,'[data-act="nearp"][data-v="Manyata Tech Park"]');resolve({ok:true,json:async()=>({filters:{max_rent:20000}})});await tick();const p=new URLSearchParams(h.w.location.search);assert.equal(p.get('near'),'Manyata Tech Park');assert.equal(p.get('max'),null);assert.equal(p.get('prompt'),null);}finally{h.close();}
});

test('each filter chip removes its real constraint while preserving unrelated URL attribution',async()=>{
 const cases=[['areas','area=Whitefield','area'],['max','max=10000','max'],['dep','dep=25000','dep'],['for','for=Female','for'],['kinds','kind=room','kind'],['bhk','bhk=2BHK','bhk'],['homes','home=Gated+society','home'],['must','must=Gym','must'],['vibes','vibe=Calm','vibe'],['near','near=Fixture&lat=12.97&lng=77.75&radius=2','near'],['by','by=2026-12-15','by'],['noDate','noDate=0','noDate'],['savedOnly','shortlist=1','shortlist'],['q','q=lake','q']];
 for(const [key,query,param]of cases){const h=harness('/app/?hf_test=1&sf=1&gclid=fixture&'+query);try{await tick();click(h.w,`#r-active [data-v="${key}"]`);const p=new URLSearchParams(h.w.location.search);assert.equal(p.get(param),key==='for'?'any':null,key);assert.equal(p.get('gclid'),'fixture',key);assert.deepEqual(chips(h.w),[],key);}finally{h.close();}}
});
test('a login return restores the same effective AI search from its saved session',async()=>{
 const rows=[f('lake',{summary:'lake view',tags:['Gym']})];const h=harness('/app/',{rows,parsed:{filters:{areas:['Whitefield'],must:['Gym'],words:['lake']}}});
 try{await tick();await submitPrompt(h.w,'lake view in Whitefield with gym');h.w.hfSearch.persist();const snapshot=h.w.sessionStorage.getItem('hf:search');h.w.sessionStorage.setItem('hf:search',snapshot);h.w.history.replaceState(null,'','/app/?restore=1');await h.w.boot();await tick();assert.deepEqual(ids(h.w),['lake']);assert.deepEqual(chips(h.w),['Whitefield','Gym','lake']);assert.equal(h.calls.filter(p=>p==='/api/parse').length,1);assert.equal(new URLSearchParams(h.w.location.search).get('restore'),null);}finally{h.close();}
});

// owner, 8 Dec 2026 (evening): every place shows; places you can call first, then a labelled group of posters who prefer
// messages, the sort inside each group; Filters "Call or WhatsApp directly" keeps only callable places and is removable
test('every place shows, callable places first and posters who prefer messages after a heading',async()=>{
 const now=new Date(),iso=d=>new Date(now-d*864e5).toISOString().slice(0,16);
 const rows=[f('call',{ph:1,posted:iso(10)}),f('nophone',{ph:0,posted:iso(0.5)}),f('old',{ph:0,posted:iso(12)}),f('nodata',{posted:iso(2)})];
 const h=harness('/app/?kind=room&phone=first',{rows});try{await tick();const w=h.w;
 const order=()=>[...w.document.querySelectorAll('[data-result-group="exact"] [data-listing-card]')].map(e=>e.dataset.listingCard);
 assert.deepEqual(order(),['nodata','call','nophone','old']);assert.equal(new URLSearchParams(w.location.search).get('phone'),null);
 const split=w.document.querySelector('[data-phone-split]');assert(split);assert.match(split.textContent,/Posters who prefer messages/);
 assert(split.compareDocumentPosition(w.document.querySelector('[data-listing-card="nophone"]'))&w.Node.DOCUMENT_POSITION_FOLLOWING);
 assert(split.compareDocumentPosition(w.document.querySelector('[data-listing-card="call"]'))&w.Node.DOCUMENT_POSITION_PRECEDING);
 assert.match(w.document.querySelector('[data-listing-card="call"] .phtag').textContent,/Call or WhatsApp directly/);
 assert.match(w.document.querySelector('[data-listing-card="nophone"] .phtag').textContent,/Prefers messages/);
 click(w,'[data-act="filters"]');await tick();assert.match(w.document.querySelector('#sheet').textContent,/How you contact them/);
 click(w,'[data-act="phonef"][data-v="only"]');await tick();
 assert.deepEqual(order(),['nodata','call']);assert.equal(w.document.querySelector('[data-phone-split]'),null);assert.equal(new URLSearchParams(w.location.search).get('phone'),'only');
 const chip=[...w.document.querySelectorAll('.active-filters button')].find(b=>/Call or WhatsApp directly/.test(b.textContent));assert(chip);chip.click();await tick();
 assert.deepEqual(order(),['nodata','call','nophone','old']);
 }finally{h.close();}
});
