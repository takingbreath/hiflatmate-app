// Broker landing price card (owner, 5 Dec 2026): the price ladder keeps its design with one more step (6 bars:
// "add only one more step from now ... around 80k"), and prices show without GST with one small muted line
// ("show prices without gst. Just mention with a small muted line below price are exclusive of gst and 18% will be charged").
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('jsdom');
const src=fs.readFileSync(__dirname+'/../hfsite/assets/brokers.js','utf8');
const tpl=fs.readFileSync(__dirname+'/../hfsite/brokers.tpl.html','utf8');
const flush=async()=>{for(let i=0;i<20;i++)await new Promise(r=>setImmediate(r));};
const PAGE='<!doctype html><body data-bpage="landing"><p class="amount"><b data-price-amt></b> <small hidden data-quote-only>a year</small></p><p class="total" data-total></p>'+
  '<b data-price-sticky></b><b data-left-sticky></b><p data-final-left></p>'+
  '<div class="ladder" data-ladder hidden><div class="steps"></div><p class="tier-note" data-ladder-cap></p></div></body>';
async function card(price,left=2){
  const dom=new JSDOM(PAGE,{url:'https://fixture.invalid/brokers/',runScripts:'outside-only'});
  const w=dom.window;
  w.fetch=async p=>({ok:true,status:200,text:async()=>JSON.stringify(p==='/api/broker/price'?{price_paise:price,next_price_paise:price+500000,slots_per_step:3,left_at_price:left,gst_rate:18,total_paise:Math.round(price*1.18)}:{})});
  w.hfTrack=()=>{};w.eval(src);await flush();
  const d=w.document,sts=[...d.querySelectorAll('[data-ladder] .st')];
  const out={hidden:d.querySelector('[data-ladder]').hidden,kinds:sts.map(s=>s.className.replace(/^st /,'')),prices:sts.map(s=>s.querySelector('.pr').textContent),
    cap:d.querySelector('[data-ladder-cap]').textContent,amount:d.querySelector('.amount').textContent.trim().replace(/\s+/g,' '),total:d.querySelector('[data-total]').textContent,
    sticky:d.querySelector('[data-price-sticky]').textContent};
  dom.window.close();return out;
}
test('at Rs 64,999 the ladder shows 2 sold steps, the current price and 3 next steps to Rs 79,999',async()=>{
  const c=await card(6499900);
  assert.equal(c.hidden,false);
  assert.deepEqual(c.prices,['₹54,999','₹59,999','₹64,999','₹69,999','₹74,999','₹79,999']);
  assert.deepEqual(c.kinds,['past','past','now','next','next','next']);
  assert.equal(c.cap,'2 of 3 left at ₹64,999. Price rises ₹5,000 after every 3 sales.');   // no top price is claimed
});
test('the price card shows the price without GST and one muted GST line',async()=>{
  const c=await card(6499900);
  assert.equal(c.amount,'₹64,999 a year');assert.equal(c.total,'Prices are exclusive of GST. 18% GST will be charged.');
  assert(!/including GST|76,698/.test(c.amount+c.total));
  assert.equal(c.sticky,'₹64,999 + GST');   // the compact sticky line keeps its + GST
  assert.match(tpl,/<small hidden data-quote-only>a year<\/small>/);
});
test('at the start price the 6 bars are the current price and 5 next steps',async()=>{
  const c=await card(4999900,3);
  assert.deepEqual(c.prices,['₹49,999','₹54,999','₹59,999','₹64,999','₹69,999','₹74,999']);assert.equal(c.kinds[0],'now');
});
