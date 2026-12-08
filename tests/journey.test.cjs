/* Run with NODE_PATH pointing to jsdom. Isolated DOM/provider fixtures: no live browser, analytics or money. */
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const source=fs.readFileSync(__dirname+'/../hfsite/assets/journey.js','utf8');
const BASE={one:49900,month:69900,concierge:249900},FLOOR={one:47900,month:49900,concierge:199900};
const flush=async()=>{for(let i=0;i<12;i++)await new Promise(r=>setImmediate(r));await new Promise(r=>setTimeout(r,5));};
function harness(initialStorage={},url='https://fixture.invalid/app/?open=a'){
 const vc=new VirtualConsole();
 const dom=new JSDOM('<!doctype html><body><button id="start">Contact</button><div data-journey-id="a" data-journey-title="A room in Bangalore"></div><footer data-hfj-sticky="a"><button disabled>Checking access…</button></footer></body>',{url,runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:vc});
 const w=dom.window,state={offers:false,offeredTiers:[],conciergeAvailable:true,status:'unpaid',user:true,has_paid:false,free:{enabled:false},events:[],calls:[],orders:[],open:0,sdkClosed:0,elapsed:0,offerStart:null,cycle:0,base:Math.floor(Date.now()/1000),holdOffer:null};
 const intervals=new Map();let timerId=0;w.setInterval=fn=>{intervals.set(++timerId,fn);return timerId;};w.clearInterval=id=>intervals.delete(id);Object.defineProperty(w.performance,'now',{value:()=>state.elapsed});
 const now=()=>state.base+Math.floor(state.elapsed/1000);
 function quotes(){if(state.founder){const qs={};for(const t of ['month','concierge'])qs[t]={plan:t,tier:t,label:t==='month'?'All Access':'Concierge',amount:t==='month'?4900:9900,total:t==='month'?4900:9900,base_total:BASE[t],credit:0,days:90,offer_id:null,founder_offer:true,acquisition_cohort:'founders-2026-11-21',pricing_version:'founders-2026-11-v1',policy_version:'assisted-2026-11-v1',guarantee:t==='concierge'?'Full existing guarantee':null};return{quotes:qs,server_time:now(),offer_state:null};}const out={};for(const tier of Object.keys(BASE))for(const discounted of state.offers&&now()<(state.offerStart??state.base)+180?[false,true]:[false]){
  if(tier==='concierge'&&!state.conciergeAvailable)continue;if(discounted&&tier==='concierge'&&!state.offeredTiers.includes(tier))continue;const plan=tier+(discounted?'_x':'');out[plan]={plan,tier,label:{one:'Single',month:'All Access',concierge:'Concierge'}[tier],amount:(discounted?FLOOR:BASE)[tier],total:(discounted?FLOOR:BASE)[tier],credit:0,days:tier==='one'?30:90,offer_id:discounted?'offer-'+tier:null,expires_at:discounted?(state.offerStart??state.base)+180:null,offer_window_seconds:discounted?180:null,pricing_version:'retention-2026-11-v4',policy_version:'assisted-2026-11-v1',guarantee:tier==='concierge'?'Within 7 calendar days of your first completed brief, we must provide both an availability-checked match that fits your agreed requirements and a viewing slot confirmed with you and the poster and scheduled within that period. If either is missing, request a full refund of this Concierge payment.':null};
 }return {quotes:out,server_time:now(),offer_state:state.offers?{cycle_key:'cycle-'+state.cycle,cycle:state.cycle,active:now()<(state.offerStart??state.base)+180,expires_at:(state.offerStart??state.base)+180,next_eligible_at:(state.offerStart??state.base)+180+(state.cycle%2?86400:3600)}:null};}
 const reply=(data,status=200)=>({ok:status<400,status,json:async()=>data});
 w.fetch=async(path,opts={})=>{
  const b=opts.body?JSON.parse(opts.body):null;state.calls.push({path,body:b});
  if(path==='/api/me')return reply({user:state.user?{id:999}:null,has_paid:state.has_paid,closed:[]});
  if(path==='/api/orders')return reply({orders:[],pending:null});
  if(path==='/api/free/status')return reply(state.free);
  if(path.startsWith('/api/listing/'))return state.freeClaimed?reply({text:'Fixture details',phones:['9999999999']}):reply(state.messageOnly?{need:'pay',phone:false}:{},402);
  if(path==='/api/free/claim'){state.freeClaimed=true;return reply({ok:true,plan:'free',label:'Free listing',listing_id:b.listing_id,expires_at:now()+2592000});}
  if(path.startsWith('/api/offers?'))return reply(quotes());
  if(path==='/api/offers/retain'){
   if(state.holdOffer)await state.holdOffer;
   state.offers=true;state.offerStart??=now();const tier=b.offer_tier||(b.reason==='checkout'&&state.orders.at(-1)?.plan.includes('concierge')?'concierge':'month');if(!state.offeredTiers.includes(tier))state.offeredTiers.push(tier);const e=quotes();e.quotes=Object.fromEntries(Object.entries(e.quotes).filter(([p,q])=>!q.offer_id||q.tier===tier));return reply({...e,offer_tier:tier,concierge_available:state.conciergeAvailable,month_available:true});
  }
  if(path==='/api/pay/order'){state.orders.push(b);return reply({order_id:'fixture-order',amount:b.expected_amount,key_id:'fixture',quote:quotes().quotes[b.plan],server_time:now(),prefill:{email:'qa@example.invalid',contact:''}});}
  if(path==='/api/pay/verify'){state.status='paid';return reply({ok:true});}
  if(path.startsWith('/api/pay/status/'))return reply({ok:state.status==='paid',status:state.status,order_id:'fixture-order',amount:69900,plan:'month',label:'All Access',listing_id:'a'});
  return reply({ok:true});
 };
 w.hfTrack=(n,p)=>state.events.push({n,p});
 w.Razorpay=function(options){state.checkout=options;state.listeners={};this.on=(name,fn)=>state.listeners[name]=fn;this.open=()=>{if(state.openThrows)throw new Error('Provider failed to open');state.open++;};this.close=()=>{state.sdkClosed++;options.modal.ondismiss();};};
 for(const [k,v] of Object.entries(initialStorage))w.localStorage.setItem(k,typeof v==='string'?v:JSON.stringify(v));
 w.eval(source);
 const ctx={id:'a',title:'A room in Bangalore',label:'Contact the flatmate',rent:30000};
 return {w,state,ctx,dom,async tick(ms){state.elapsed+=ms;[...intervals.values()].forEach(fn=>fn());await flush();},async show(){await flush();await w.hfJourney.options(ctx,w.document.querySelector('[data-journey-id]'));},close(){dom.window.close();},heading:()=>w.document.querySelector('.hfj-dialog h2')?.textContent};
}
for(const [name,dismiss] of [
 ['close button',h=>h.w.document.querySelector('.hfj-x').click()]
])test('closing plan picker by '+name+' immediately offers eligible prices',async()=>{
 const h=harness();try{await h.show();dismiss(h);await flush();assert.match(h.heading(),/Your All Access offer/);assert.equal(h.state.open,0);assert.equal(h.state.orders.length,0);assert.equal(h.state.calls.find(c=>c.path==='/api/offers/retain').body.reason,'dismiss');
 assert.equal(h.w.document.querySelector('.hfj-tier-one'),null);assert.match(h.w.document.querySelector('.hfj-tier-month .hfj-price').textContent,/499/);assert.equal(h.w.document.querySelector('.hfj-tier-concierge'),null);
 assert.equal(h.w.document.querySelectorAll('.hfj-plan-card').length,1);assert.match(h.w.document.querySelector('.hfj-ticket').textContent,/200/);assert(h.w.document.querySelector('.hfj-ticket').parentElement.contains(h.w.document.querySelector('[data-hfj-clock]')));assert.equal(h.w.document.querySelectorAll('.hfj-ticket').length,1);
 }finally{h.close();}
});
test('one plan selection directly opens one checkout with exact displayed quote',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();assert.equal(h.state.open,1);assert.equal(h.state.orders.length,1);assert.equal(h.state.orders[0].expected_amount,69900);assert.equal(h.heading(),undefined);assert.equal(h.state.calls.filter(c=>c.path==='/api/offers/retain').length,0);assert.equal(h.w.document.querySelector('[data-hfj-payment-notice]'),null);
 }finally{h.close();}
});
test('Razorpay dismissal verifies unpaid status before showing offer',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();h.state.checkout.modal.ondismiss();await flush();assert.match(h.heading(),/Your All Access offer/);const status=h.state.calls.findIndex(c=>c.path.startsWith('/api/pay/status/')),offer=h.state.calls.findIndex(c=>c.path==='/api/offers/retain');assert(status>=0&&offer>status);assert.equal(h.state.calls[offer].body.reason,'checkout');assert.equal(h.state.orders.length,1);
 }finally{h.close();}
});
test('pending checkout cannot show a discount or another payment',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();h.state.status='pending';h.state.checkout.modal.ondismiss();await flush();assert(h.state.events.some(e=>e.n==='payment_recovery_started'&&e.p.trigger==='after_checkout_exit'));assert(h.state.events.some(e=>e.n==='payment_recovery_status'&&e.p.status==='pending'&&e.p.access_ready===false));assert(!h.state.events.some(e=>e.n==='purchase'));assert.match(h.heading(),/Checking your payment/);assert.equal(h.state.calls.filter(c=>c.path==='/api/offers/retain').length,0);assert.equal(h.state.orders.length,1);
 }finally{h.close();}
});
test('dismissed offer closes freely, is capped, and stays available inline',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('.hfj-x').click();await flush();assert.equal(h.heading(),undefined);assert.equal(h.w.document.querySelectorAll('.hfj-offer-recall button').length,1);
 await h.w.hfJourney.options(h.ctx,h.w.document.querySelector('[data-journey-id]'));h.w.document.querySelector('.hfj-x').click();await flush();assert.equal(h.heading(),undefined);assert.equal(h.state.calls.filter(c=>c.path==='/api/offers/retain').length,1);
 h.w.document.querySelector('.hfj-offer-recall button').click();await flush();assert.match(h.heading(),/Your All Access offer/);
 }finally{h.close();}
});
test('a late offer response does not replace a newer user action',async()=>{
 const h=harness();try{await h.show();let release;h.state.holdOffer=new Promise(r=>release=r);h.w.document.querySelector('.hfj-x').click();await flush();await h.w.hfJourney.options(h.ctx,h.w.document.querySelector('[data-journey-id]'));release();await flush();assert.match(h.heading(),/A good place starts/);assert(h.state.events.some(e=>e.n==='retention_offer_suppressed'&&e.p.suppression==='user_moved_on'));
 }finally{h.close();}
});
test('selecting a discounted plan goes straight to its lower-priced checkout',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('[data-hfj-plan="month_x"]').click();await flush();assert.equal(h.state.open,1);assert.equal(h.state.orders[0].expected_amount,49900);assert.equal(h.state.orders[0].offer_id,'offer-month');assert.equal(h.heading(),undefined);assert.equal(h.state.events.filter(e=>e.n==='retention_offer_dismissed').length,0);
 }finally{h.close();}
});
test('an old confirmed-unpaid order does not insert another confirmation step',async()=>{
 const h=harness();try{await h.show();h.w.localStorage.setItem('hfj:pending',JSON.stringify({order_id:'old-fixture',ctx:h.ctx}));h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();assert.equal(h.state.open,1);assert.equal(h.state.orders.length,1);assert.equal(h.heading(),undefined);
 }finally{h.close();}
});

test('commercial dialogs ignore backdrop and Escape; the accessible close button remains',async()=>{
 const h=harness();try{await h.show();for(const offer of [false,true]){if(offer){h.w.document.querySelector('.hfj-x').click();await flush();}const heading=h.heading();h.w.document.querySelector('.hfj-layer').click();h.w.document.dispatchEvent(new h.w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await flush();assert.equal(h.heading(),heading);assert.equal(h.w.document.querySelector('.hfj-x').getAttribute('aria-label'),'Close');assert.equal(h.w.document.querySelectorAll('.hfj-dialog a[href]').length,0);}
 }finally{h.close();}
});
test('checkout hides optional contact collection and keeps only known prefill',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();assert.equal(h.state.checkout.hidden.contact,true);assert.equal(h.state.checkout.hidden.email,true);assert.equal(h.state.checkout.prefill.email,'qa@example.invalid');assert.equal(h.state.checkout.prefill.contact,'');assert.equal(h.state.checkout.modal.backdropclose,false);
 }finally{h.close();}
});
test('eligible listing has one free primary action and unlocks without a second confirmation',async()=>{
 const h=harness();try{h.state.free={enabled:true,eligible:true};await flush();await h.w.hfJourney.refresh();await flush();const b=h.w.document.querySelector('[data-hfj-free]');assert(b);assert.equal(b.textContent,'Unlock details for free');assert.equal(h.w.document.querySelector('[data-hfj-options]'),null);b.click();b.click();await flush();assert.equal(h.state.calls.filter(x=>x.path==='/api/free/claim').length,1);assert.equal(h.state.orders.length,0);assert.equal(h.heading(),'Your free unlock is ready');assert.equal(h.w.document.querySelector('[data-claim]'),null);
 }finally{h.close();}
});
// owner, 8 Dec 2026: the free unlock works only on places with a phone number; the paid step sits under the contact
test('a message-only place sends the free unlock to similar places with a phone number',async()=>{
 const h=harness();try{h.state.free={enabled:true,eligible:true};h.state.messageOnly=true;await flush();await h.w.hfJourney.refresh();await flush();
 assert.equal(h.w.document.querySelector('[data-hfj-free]'),null);const a=h.w.document.querySelector('[data-hfj-similar]');assert(a);assert.equal(a.textContent,'See similar places you can call');assert.doesNotMatch(a.getAttribute('href'),/phone=/);
 assert(h.w.document.querySelector('[data-hfj-options]'));assert(h.state.events.some(e=>e.n==='message_only_free_viewed'));
 }finally{h.close();}
});
test('after the free unlock the contact comes first and the paid step sits under it',async()=>{
 const h=harness();try{h.state.free={enabled:true,eligible:true};await flush();await h.w.hfJourney.refresh();await flush();h.w.document.querySelector('[data-hfj-free]').click();await flush();
 h.w.Element.prototype.scrollIntoView=()=>{};h.w.document.querySelector('[data-next]').click();await flush();const el=h.w.document.querySelector('[data-journey-id]');
 const contact=el.querySelector('.hfj-contact'),more=el.querySelector('.hfj-more');assert(contact);assert(more);assert(contact.compareDocumentPosition(more)&h.w.Node.DOCUMENT_POSITION_FOLLOWING);
 assert.equal(more.querySelector('[data-hfj-more]').textContent,'Unlock up to 25 places for ₹699');assert.match(more.querySelector('.hfj-more-alert').getAttribute('href'),/alert=1/);
 }finally{h.close();}
});
test('a paying visitor sees no paid step under the contact',async()=>{
 const h=harness();try{h.state.has_paid=true;h.state.freeClaimed=true;await flush();await h.w.hfJourney.refresh();await flush();
 assert(h.w.document.querySelector('.hfj-contact'));assert.equal(h.w.document.querySelector('.hfj-more'),null);
 }finally{h.close();}
});
test('after the free unlock is used, the contact button shows the price',async()=>{
 const h=harness();try{h.state.free={enabled:true,eligible:false,used_listing:'b'};await flush();await h.w.hfJourney.refresh();await flush();
 assert.equal(h.w.document.querySelector('.primary[data-hfj-options]').textContent,'Contact the flatmate · from ₹499');
 }finally{h.close();}
});
for(const reason of ['paid','used'])test('no trial rescue for '+reason+' visitors',async()=>{
 const h=harness();try{h.state.free={enabled:true,eligible:true,used_listing:reason==='used'?'b':null};h.state.has_paid=reason==='paid';await h.show();h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('.hfj-x').click();await flush();assert.equal(h.w.document.querySelector('[data-hfj-free]'),null);
 }finally{h.close();}
});

test('discovered prices return in the chooser and Single stays quiet',async()=>{
 const h=harness();try{h.state.offers=true;h.state.offerStart=h.state.base;await h.show();assert.equal(h.w.document.querySelector('[data-budget]'),null);assert(h.w.document.querySelector('.hfj-tier-month .hfj-deadline'));assert(h.w.document.querySelector('[data-hfj-plan="month_x"]'));assert.match(h.w.document.querySelector('.hfj-tier-month .hfj-price').textContent,/499/);assert.match(h.w.document.querySelector('.hfj-tier-one .hfj-price').textContent,/479/);assert.equal(h.w.document.querySelector('.hfj-tier-one .hfj-saving'),null);assert.equal(h.w.document.querySelector('.hfj-tier-one .hfj-deadline'),null);assert.equal(h.w.document.querySelector('.hfj-tier-one del'),null);assert.equal(h.w.document.querySelector('.hfj-tier-one .hfj-expiry'),null);
 }finally{h.close();}
});
test('one-time offer counts down and returns every card to regular prices at zero',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();assert.match(h.w.document.querySelector('.hfj-deadline').textContent,/One-time offer/);assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'03:00');await h.tick(90000);assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'01:30');await h.tick(90000);assert.match(h.w.document.querySelector('.hfj-deadline').textContent,/Offer expired/);assert.equal(h.w.document.querySelectorAll('[data-hfj-plan$="_x"]').length,0);assert.match(h.w.document.querySelector('.hfj-tier-month .hfj-price').textContent,/699/);assert.equal(h.w.document.querySelector('.hfj-tier-one'),null);assert.equal(h.w.document.querySelector('.hfj-tier-concierge'),null);assert.equal(h.state.orders.length,0);
 }finally{h.close();}
});
test('reopening an offer does not restart its countdown',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();await h.tick(120000);h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('.hfj-offer-recall button').click();await flush();assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'01:00');
 }finally{h.close();}
});
test('checkout receives remaining time; expiry closes once and restores the page',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();await h.tick(120000);h.w.document.querySelector('[data-hfj-plan="month_x"]').click();await flush();assert.equal(h.state.checkout.timeout,60);assert(h.w.document.body.classList.contains('hfj-checkout-open'));assert(h.w.document.querySelector('.hfj-payment-cover'));await h.tick(60000);assert.equal(h.state.sdkClosed,1);assert.equal(h.w.document.querySelector('.hfj-payment-cover'),null);assert(!h.w.document.body.classList.contains('hfj-checkout-open'));assert.equal(h.state.orders.length,1);assert.equal(h.heading(),undefined);assert.match(h.w.document.querySelector('.hfj-offer-recall').textContent,/ended/);
 }finally{h.close();}
});
test('expired checkout checks a pending payment and never opens another payment',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('[data-hfj-plan="month_x"]').click();await flush();h.state.status='pending';await h.tick(180000);assert.match(h.heading(),/Checking your payment/);assert.equal(h.state.orders.length,1);assert.equal(h.state.calls.filter(c=>c.path==='/api/offers/retain').length,1);await h.state.checkout.handler({razorpay_order_id:'fixture-order'});await flush();assert.equal(h.heading(),'You’re in!');
 }finally{h.close();}
});
for(const mode of ['dismiss','success','error','fault'])test('provider '+mode+' cleans up page masking and scroll lock',async()=>{
 const h=harness();try{await h.show();if(mode==='error')h.state.openThrows=true;h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();if(mode==='dismiss'){assert(h.w.document.body.classList.contains('hfj-checkout-open'));h.state.checkout.modal.ondismiss();}if(mode==='fault')h.state.listeners['fault.close']();if(mode==='success')await h.state.checkout.handler({razorpay_order_id:'fixture-order'});await flush();assert(!h.w.document.body.classList.contains('hfj-checkout-open'));assert.equal(h.w.document.querySelector('.hfj-payment-cover'),null);
 }finally{h.close();}
});

test('secondary Concierge view is explicit, single-card and shares the same clock',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();await h.tick(30000);h.w.document.querySelector('[data-offer-switch]').click();await flush();assert.equal(h.w.document.querySelectorAll('.hfj-plan-card').length,1);assert(h.w.document.querySelector('[data-hfj-plan="concierge_x"]'));assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'02:30');assert.match(h.w.document.querySelector('.hfj-card-guarantee').textContent,/7 days/);assert.equal(h.state.events.filter(x=>x.n==='retention_offer_dismissed').length,0);
 }finally{h.close();}
});
test('leaving Concierge payment goes directly to its focused offer',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('[data-hfj-plan="concierge"]').click();await flush();h.state.checkout.modal.ondismiss();await flush();assert.match(h.heading(),/Your Concierge offer/);assert(h.w.document.querySelector('[data-hfj-plan="concierge_x"]'));assert.equal(h.w.document.querySelector('[data-hfj-plan="month_x"]'),null);
 }finally{h.close();}
});
test('offer shows selected public photos and no unsafe or gated image paths',async()=>{
 const h=harness();try{h.w.hfListingPreview=()=>({title:'A selected room',photos:['/p/a_0.jpg','/api/private','/p/a_1.jpg','/p/a_2.jpg']});await h.show();h.w.document.querySelector('.hfj-x').click();await flush();const imgs=[...h.w.document.querySelectorAll('.hfj-offer-photos img')];assert.equal(imgs.length,3);assert.equal(imgs[0].getAttribute('src'),'/p/a_0.jpg');assert.equal(imgs[1].getAttribute('src'),'/p/a_1.jpg');assert.match(h.w.document.querySelector('.hfj-offer-story').textContent,/A selected room/);
 }finally{h.close();}
});
test('Concierge discovery is absent when the service is unavailable',async()=>{
 const h=harness();try{h.state.conciergeAvailable=false;await h.show();h.w.document.querySelector('.hfj-x').click();await flush();assert.equal(h.w.document.querySelector('[data-offer-switch]'),null);assert.equal(h.w.document.querySelectorAll('.hfj-plan-card').length,1);
 }finally{h.close();}
});

test('closing the offer and returning to plans uses the discounted quote directly',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();await h.tick(30000);h.w.document.querySelector('.hfj-x').click();await flush();await h.show();assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'02:30');h.w.document.querySelector('[data-hfj-plan="one_x"]').click();await flush();assert.equal(h.state.orders[0].expected_amount,47900);assert.equal(h.state.checkout.timeout,150);assert.equal(h.state.open,1);}finally{h.close();}
});
test('expiry restores both returned picker prices and removes discounted actions',async()=>{
 const h=harness();try{h.state.offers=true;h.state.offerStart=h.state.base;await h.show();await h.tick(180000);assert.match(h.w.document.querySelector('.hfj-tier-one .hfj-price').textContent,/499/);assert.match(h.w.document.querySelector('.hfj-tier-month .hfj-price').textContent,/699/);assert.equal(h.w.document.querySelector('[data-hfj-plan="one_x"]'),null);assert.equal(h.w.document.querySelector('[data-hfj-plan="month_x"]'),null);assert.match(h.w.document.querySelector('.hfj-dialog').textContent,/Offer expired/);}finally{h.close();}
});
test('a later server cycle can show its own exit coupon in the same tab',async()=>{
 const h=harness();try{await h.show();h.w.document.querySelector('.hfj-x').click();await flush();h.w.document.querySelector('.hfj-x').click();await flush();await h.tick(3780000);h.state.cycle=1;h.state.offerStart=h.state.base+3780;await h.show();h.w.document.querySelector('.hfj-x').click();await flush();assert.match(h.heading(),/Your All Access offer/);assert.equal(h.w.document.querySelector('[data-hfj-clock]').textContent,'03:00');}finally{h.close();}
});

test('a direct or earlier regular-price choice uses a newly discovered lower quote',async()=>{
 for(const direct of [false,true]){const h=harness();try{await h.show();if(direct)h.w.document.querySelector('.hfj-x').click();h.state.offers=true;h.state.offerStart=h.state.base;await flush();if(direct){h.w.document.querySelector('.hfj-x')?.click();await h.w.hfJourney.begin('month',h.ctx);}else h.w.document.querySelector('[data-hfj-plan="month"]').click();await flush();assert.equal(h.state.orders[0].expected_amount,49900);assert.equal(h.state.orders[0].plan,'month_x');}finally{h.close();}}
});

test('founding plans show exact crossed-out prices, two choices, qualified anchors and no timer',async()=>{const h=harness();try{h.state.founder=true;await h.show();assert.equal(h.w.document.querySelectorAll('.hfj-dialog .hfj-plan-card').length,2);assert.equal(h.w.document.querySelector('.hfj-dialog .hfj-tier-one'),null);assert.equal(h.w.document.querySelector('.hfj-tier-month del').textContent,'₹699');assert.equal(h.w.document.querySelector('.hfj-tier-month .hfj-price strong').textContent,'₹49');assert.equal(h.w.document.querySelector('.hfj-tier-concierge del').textContent,'₹2,499');assert.match(h.w.document.querySelector('.hfj-cost-compare').textContent,/30,000/);assert.match(h.w.document.querySelector('.hfj-cost-compare').textContent,/1,649/);assert.equal(h.w.document.querySelector('.hfj-cost-label').textContent,'💼 Broker fee');assert.match(h.w.document.querySelector('.hfj-cost-compare').textContent,/25 contacts/);assert.match(h.w.document.querySelector('.hfj-cost-compare').textContent,/90 days/);assert.equal(h.w.document.querySelector('[role=timer]'),null);h.w.document.querySelector('[data-hfj-plan=concierge]').click();await flush();assert.equal(h.state.orders[0].expected_amount,9900);assert.equal(h.state.checkout.timeout,1800);assert.equal(h.state.calls.filter(x=>x.path==='/api/offers/retain').length,0);}finally{h.close();}});
test('ordinary visits never rediscover an old unpaid account order',async()=>{const h=harness();try{await flush();assert.equal(h.heading(),undefined);assert.equal(h.state.calls.filter(x=>x.path==='/api/orders').length,0);}finally{h.close();}});
for(const kind of ['old','never_opened'])test(kind+' local payment does not produce a surprise recovery popup',async()=>{const h=harness({'hfj:pending':{order_id:'old-fixture',ctx:{id:'a'},at:Date.now()-(kind==='old'?86400000:100),checkout_opened:kind==='old'}});try{await flush();assert.equal(h.heading(),undefined);assert.equal(h.state.calls.filter(x=>x.path.startsWith('/api/pay/status/')).length,0);}finally{h.close();}});
test('dismissed genuine unpaid checkout stays dismissed on another page load',async()=>{const h=harness();let saved;try{h.state.founder=true;await h.show();h.w.document.querySelector('[data-hfj-plan=month]').click();await flush();h.state.checkout.modal.ondismiss();await flush();assert.equal(h.heading(),'Your payment did not finish');h.w.document.querySelector('.hfj-x').click();saved=Object.fromEntries(Object.keys(h.w.localStorage).map(k=>[k,h.w.localStorage.getItem(k)]));}finally{h.close();}const again=harness(saved);try{await flush();assert.equal(again.heading(),undefined);assert.equal(again.state.calls.filter(x=>x.path==='/api/orders').length,0);}finally{again.close();}});
test('paid success offers an optional founder call without automatic booking or messaging',async()=>{const h=harness();try{h.state.founder=true;await h.show();h.w.document.querySelector('[data-hfj-plan=month]').click();await flush();await h.state.checkout.handler({razorpay_order_id:'fixture-order'});await flush();assert.equal(h.heading(),'You’re in!');const form=h.w.document.querySelector('.hfj-founder-call');assert(form);assert.equal(form.method,'post');assert.equal(form.elements.order_id.value,'fixture-order');assert.equal(h.state.calls.filter(x=>x.path==='/api/founder-call').length,0);}finally{h.close();}});

test('a browser known to have used free access is never labelled free while signed out',async()=>{const h=harness();try{h.state.user=false;h.state.free={enabled:true,needs_login:true,eligible:false,device_used:true};h.w.hfJourney.refresh();await flush();assert.equal(h.w.document.querySelector('[data-hfj-free]'),null);assert(h.w.document.querySelector('[data-hfj-options]'));assert.equal(h.state.calls.filter(x=>x.path==='/api/free/claim').length,0);}finally{h.close();}});

test('an arbitrary free URL does not consume the allowance without a prior explicit click',async()=>{const h=harness({},'https://fixture.invalid/app/?open=a&free=1');try{h.state.free={enabled:true,eligible:true};await flush();assert.equal(h.state.calls.filter(x=>x.path==='/api/free/claim').length,0);}finally{h.close();}});


for(const failed of ['/api/me','/api/listing/a','/api/free/status'])test('an unavailable '+failed+' gives a working footer retry and recovers without a purchase',async()=>{
 const h=harness();const fetch=h.w.fetch;let down=true;
 h.w.fetch=async(path,opts)=>down&&path===failed?{ok:false,status:502,json:async()=>{throw Error('Bad Gateway');}}:fetch(path,opts);
 try{await flush();const body=h.w.document.querySelector('[data-journey-id]'),footer=h.w.document.querySelector('[data-hfj-sticky]');assert.match(body.textContent,/could not check/);assert.equal(footer.querySelector('button').textContent,'Try again');assert.equal(footer.querySelector('button').disabled,false);assert(h.state.events.some(e=>e.n==='listing_access_error'&&e.p.status===502));
 down=false;h.state.free={enabled:true,eligible:true};footer.querySelector('button').click();await flush();assert.equal(footer.querySelector('button').textContent,'Unlock details for free');assert.equal(footer.querySelector('button').disabled,false);assert.equal(h.state.orders.length,0);assert(!h.state.freeClaimed);
 }finally{h.close();}
});
test('a hung access response times out even if fetch ignores abort, then retries cleanly',async()=>{
 const h=harness(),fetch=h.w.fetch,setTimeout=h.w.setTimeout.bind(h.w),timeouts=[];h.w.setTimeout=(fn,ms,...args)=>{if(ms===8000){timeouts.push(fn);return setTimeout(()=>{},3600000);}return setTimeout(fn,ms,...args);};
 h.w.fetch=(path,opts)=>path==='/api/me'?new Promise(()=>{}):fetch(path,opts);
 try{await flush();assert(timeouts.length);timeouts[0]();await flush();const footer=h.w.document.querySelector('[data-hfj-sticky]');assert.equal(footer.querySelector('button').textContent,'Try again');assert(h.state.events.some(e=>e.n==='listing_access_error'&&e.p.reason==='access_timeout'));h.w.fetch=fetch;h.w.setTimeout=setTimeout;h.state.free={enabled:true,eligible:true};footer.querySelector('button').click();await flush();assert.match(footer.textContent,/Unlock details for free/);assert.equal(h.state.orders.length,0);
 }finally{h.close();}
});
test('review holds stay distinct from server failures and unavailable listings',async()=>{
 const h=harness(),fetch=h.w.fetch;let mode='review';h.w.fetch=(path,opts)=>path==='/api/listing/a'?Promise.resolve({ok:false,status:mode==='review'?503:404,json:async()=>mode==='review'?{review_hold:true}: {detail:'Unknown place'}}):fetch(path,opts);
 try{await flush();assert.match(h.w.document.querySelector('[data-hfj-sticky]').textContent,/Explore other places/);mode='gone';h.w.hfJourney.refresh();await flush();assert.match(h.w.document.querySelector('[data-hfj-sticky]').textContent,/Find another place/);assert.equal(h.state.orders.length,0);
 }finally{h.close();}
});

test('unlocking keeps private contacts masked without pausing all later browsing in Clarity',async()=>{const h=harness();try{const clarity=[];h.w.clarity=(...args)=>clarity.push(args);h.state.freeClaimed=true;await h.w.hfJourney.refresh();await flush();const contact=h.w.document.querySelector('.hfj-contact');assert(contact);assert.equal(contact.getAttribute('data-clarity-mask'),'true');assert(contact.classList.contains('ph-no-capture'));assert([...contact.querySelectorAll('[data-hfj-target]')].every(x=>x.getAttribute('data-clarity-mask')==='true'));assert(!contact.outerHTML.includes('9999999999'));assert(!clarity.some(x=>x[0]==='pause'));}finally{h.close();}});

test('paid checkout emits an ordered browser journey with a matching purchase receipt',async()=>{
 const h=harness();
 try {
  h.state.founder=true;
  await h.show();
  h.w.document.querySelector('[data-hfj-plan=month]').click();
  await flush();
  assert.equal(h.state.events.some(e=>e.n==='purchase'),false);
  await h.state.checkout.handler({razorpay_order_id:'fixture-order'});
  await flush();
  const stages=['plan_selected','unlock_click','checkout_terms_presented','begin_checkout','purchase'];
  assert.deepEqual(h.state.events.map(e=>e.n).filter(n=>stages.includes(n)),stages);
  assert.equal(h.state.events.find(e=>e.n==='purchase').p.transaction_id,h.state.checkout.order_id);
  assert.equal(h.heading(),'You’re in!');
 } finally { h.close(); }
});
