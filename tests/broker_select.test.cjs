// Broker dashboard: Select all, capped by what the account can open (owner, 5 Dec 2026: "Add a Select All checkbox on
// the top so that the user can select all the leads. Limit the maximum selection to the number of credits they have").
// A ticked place costs what its number costs in the Excel: 1 lead (2 units) with a phone, half a lead (1 unit) without,
// plan leads first, then credit at Rs 200 / Rs 100. Opened and taken places cost nothing.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('jsdom');
const src=fs.readFileSync(__dirname+'/../hfsite/assets/brokers.js','utf8');
const flush=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};
const FUTURE=Math.floor(Date.now()/1000)+86400*200;
const place=(id,o={})=>Object.assign({place_id:id,area:'HSR Layout',kind:'Whole flat for rent',bhk:2,rent:30000,status:'live',has_phone:true,posted:'2026-12-04'},o);
// A, B phone; C no phone; D opened before; E taken; F, G phone
const PLACES=[place('pa'),place('pb'),place('pc',{has_phone:false}),place('pd',{opened:true}),place('pe',{status:'closed'}),place('pf'),place('pg')];
async function dash(account){
  const dom=new JSDOM('<!doctype html><body data-bpage="app"><div id="bapp"></div></body>',{url:'https://fixture.invalid/brokers/app/',runScripts:'outside-only',pretendToBeVisual:true});
  const w=dom.window,events=[],R=(j,status=200)=>({ok:status<400,status,text:async()=>JSON.stringify(j)});
  w.fetch=async p=>{
    if(p==='/api/broker/me')return R({user:{id:9,name:'Fixture Broker'},account});
    if(p.startsWith('/api/broker/places'))return R({places:PLACES,total:PLACES.length,next_cursor:null});
    if(p==='/api/broker/options')return R({areas:['HSR Layout']});
    if(p==='/api/broker/price')return R({});
    return R({});};
  w.hfTrack=(n,p)=>events.push({n,p});w.scrollTo=()=>{};
  w.eval(src);await flush();
  const $=s=>w.document.querySelector(s),box=id=>$(`.ba-row[data-id="${id}"] .sel`);
  const ticked=()=>[...w.document.querySelectorAll('#plist .ba-row')].filter(r=>r.querySelector('.sel').checked).map(r=>r.dataset.id);
  const click=el=>{el.click();};
  return {w,events,$,box,ticked,click,close:()=>dom.window.close()};
}
const plan=(units,credit=0)=>({plan:'annual',ends_at:FUTURE,units_left:units,leads_left:units/2,credit_paise:credit});
test('Select all sits above the list and ticks places until the plan leads run out',async()=>{
  const d=await dash(plan(6));try{
    assert.equal(d.$('#bselbar').hidden,false);assert.match(d.$('#bselnote').textContent,/Ticks stop at your 3 leads left/);
    d.click(d.$('#bselall'));
    // A 1 lead, B 1 lead, C half (units 6 -> 1), D and E free, F and G do not fit
    assert.deepEqual(d.ticked(),['pa','pb','pc','pd','pe']);
    assert.equal(d.$('#bselall').checked,false);assert.equal(d.$('#bselall').indeterminate,true);
    assert.match(d.$('#bselnote').textContent,/5 selected · uses 2\.5 leads\. 2 places are not ticked\. Your leads and credit cover no more places\./);
    assert(d.$('#bselnote a[data-nav="credits"]'));
    const ev=d.events.find(e=>e.n==='broker_select_all');assert.deepEqual([ev.p.added,ev.p.left_out,ev.p.shown],[5,2,7]);
  }finally{d.close();}});
test('a single tick past the limit is refused; untick frees the lead for another place',async()=>{
  const d=await dash(plan(6));try{
    d.click(d.$('#bselall'));d.click(d.box('pf'));
    assert.equal(d.box('pf').checked,false);assert(d.events.some(e=>e.n==='broker_select_capped'));
    assert.match(d.$('#bselnote').textContent,/cover no more places/);
    d.click(d.box('pa'));d.click(d.box('pf'));
    assert.deepEqual(d.ticked(),['pb','pc','pd','pe','pf']);
    d.click(d.$('#bselall'));   // part ticked and nothing more fits: this click clears every tick
    assert.deepEqual(d.ticked(),[]);assert.equal(d.$('#bselall').indeterminate,false);
  }finally{d.close();}});
test('unticking Select all clears every tick; with enough leads every place is ticked',async()=>{
  const d=await dash(plan(500));try{
    d.click(d.$('#bselall'));assert.equal(d.ticked().length,7);assert.equal(d.$('#bselall').checked,true);assert.equal(d.$('#bselall').indeterminate,false);
    assert.match(d.$('#bselnote').textContent,/^7 selected · uses 4\.5 leads\.$/);
    d.click(d.$('#bselall'));assert.deepEqual(d.ticked(),[]);assert.equal(d.$('#bselall').checked,false);
    assert.match(d.$('#bselnote').textContent,/Ticks stop at your 250 leads left/);
  }finally{d.close();}});
test('credit only: Rs 200 a place with a phone, Rs 100 without',async()=>{
  const d=await dash({credit_paise:30000});try{
    d.click(d.$('#bselall'));
    // A Rs 200 (left Rs 100), B does not fit, C Rs 100 (left 0), D and E free
    assert.deepEqual(d.ticked(),['pa','pc','pd','pe']);
    assert.match(d.$('#bselnote').textContent,/uses ₹300 credit/);
  }finally{d.close();}});
test('no plan and no credit: only opened and taken places can be ticked',async()=>{
  const d=await dash({});try{
    d.click(d.$('#bselall'));assert.deepEqual(d.ticked(),['pd','pe']);
    assert(d.$('#bselnote a[data-nav="annual"]'));assert.match(d.$('#bselnote').textContent,/needs the annual plan/);
  }finally{d.close();}});
test('the Excel dialog offers exactly the ticked places',async()=>{
  const d=await dash(plan(6));try{
    d.click(d.$('#bselall'));d.click(d.$('#bexport'));await flush();
    assert.match(d.w.document.querySelector('.ba-dlg').textContent,/Only the 5 places you ticked/);
  }finally{d.close();}});
