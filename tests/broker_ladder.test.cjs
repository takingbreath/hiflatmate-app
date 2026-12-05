// Broker landing price ladder (owner, 5 Dec 2026: "Add more steps to that stepper. Show it till 1 lakh").
// The next steps go up to Rs 1,00,000; at least 2 next steps; 2 past steps at most; no text claims a top price.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('jsdom');
const src=fs.readFileSync(__dirname+'/../hfsite/assets/brokers.js','utf8');
const flush=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};
const PAGE='<!doctype html><body data-bpage="landing"><b data-price-amt></b><b data-price-sticky></b><b data-left-sticky></b><p data-quote-only hidden></p><p data-total></p><p data-final-left></p>'+
  '<div class="ladder" data-ladder hidden><div class="steps"></div><p class="tier-note" data-ladder-cap></p></div></body>';
async function ladder(price,left=2){
  const dom=new JSDOM(PAGE,{url:'https://fixture.invalid/brokers/',runScripts:'outside-only'});
  const w=dom.window;
  w.fetch=async p=>({ok:true,status:200,text:async()=>JSON.stringify(p==='/api/broker/price'?{price_paise:price,next_price_paise:price+500000,slots_per_step:3,left_at_price:left,total_paise:Math.round(price*1.18)}:{})});
  w.hfTrack=()=>{};w.eval(src);await flush();
  const d=w.document,sts=[...d.querySelectorAll('[data-ladder] .st')];
  const out={hidden:d.querySelector('[data-ladder]').hidden,long:d.querySelector('[data-ladder] .steps').classList.contains('long'),
    kinds:sts.map(s=>s.className.replace(/^st /,'')),prices:sts.map(s=>s.querySelector('.pr').textContent),
    cap:d.querySelector('[data-ladder-cap]').textContent,aria:d.querySelector('[data-ladder] .steps').getAttribute('aria-label')};
  dom.window.close();return out;
}
test('at Rs 64,999 the ladder runs from 2 sold steps to Rs 99,999',async()=>{
  const l=await ladder(6499900);
  assert.equal(l.hidden,false);assert.equal(l.long,true);
  assert.deepEqual(l.prices,['₹54,999','₹59,999','₹64,999','₹69,999','₹74,999','₹79,999','₹84,999','₹89,999','₹94,999','₹99,999']);
  assert.deepEqual(l.kinds,['past','past','now','next mid','next mid','next mid','next mid','next mid','next mid','next top']);
  assert.equal(l.cap,'2 of 3 left at ₹64,999. Price rises ₹5,000 after every 3 sales.');   // no top price is claimed
  assert.match(l.aria,/then ₹69,999, and so on to ₹99,999\./);
});
test('at the start price there are no sold steps and 10 steps to Rs 99,999',async()=>{
  const l=await ladder(4999900,3);
  assert.equal(l.prices[0],'₹49,999');assert.equal(l.prices.at(-1),'₹99,999');assert.equal(l.prices.length,11);assert.equal(l.kinds[0],'now');
});
test('near or past Rs 1 lakh the ladder keeps 2 next steps and the short layout',async()=>{
  const near=await ladder(9499900);
  assert.deepEqual(near.prices,['₹84,999','₹89,999','₹94,999','₹99,999','₹1,04,999']);assert.equal(near.long,false);
  const past=await ladder(10999900);
  assert.deepEqual(past.prices,['₹99,999','₹1,04,999','₹1,09,999','₹1,14,999','₹1,19,999']);assert.equal(past.kinds[2],'now');
});
