/* Shared conversion flow for listing pages, search sheets and pricing. No contacts or identity values in telemetry. */
(function () {
  'use strict';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const PLANS = {one:['Single',499,'This place for 30 days'],month:['All Access',699,'Every place for 3 months, new ones included'],concierge:['Assisted',2499,'We check availability, send up to 5 matches within 48 hours of your brief, and help book visits. All Access included.'],one_x:['Single',249,'This place for 30 days · your 24-hour offer'],month_x:['All Access',449,'Every place for 3 months · your 24-hour offer'],up_all:['All Access upgrade',200,'Every place for 3 months'],up_concierge:['Assisted upgrade',1799,'We check availability and help arrange visits']};
  const OUTCOMES = {spoke:'Spoke to them',waiting:'Waiting for a reply',already_taken:'Already taken',post_unavailable:'Post unavailable',contact_failed:'Contact did not work',not_suitable:'Not suitable for me'};
  const track = (n,p) => { if(window.hfTrack) hfTrack(n,Object.assign({journey_version:'2'},p||{})); };
  const storage = {get(k){try{return JSON.parse(localStorage.getItem(k)||'null');}catch(e){return null;}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}},del(k){try{localStorage.removeItem(k);}catch(e){}}};
  const session = {get(k){try{return JSON.parse(sessionStorage.getItem(k)||'null');}catch(e){return null;}},set(k,v){try{sessionStorage.setItem(k,JSON.stringify(v));}catch(e){}}};
  async function request(path,body){const r=await fetch(path,body===undefined?{credentials:'same-origin'}:{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json'},body:JSON.stringify(body)});let j={};try{j=await r.json();}catch(e){}if(!r.ok){const err=new Error(j.detail||'Please try again.');err.status=r.status;throw err;}return j;}
  let mePromise,layer=null,busy=false,feedbackBusy=false;
  const cache=new Map(),contactTargets=new Map(),seenNodes=new WeakSet();
  function me(refresh){if(refresh||!mePromise)mePromise=request('/api/me');return mePromise;}
  const where=()=>location.pathname+location.search+location.hash;
  function nextUrl(ctx,flag){const u=new URL(location.href);if(ctx&&ctx.id&&u.pathname.startsWith('/app/'))u.searchParams.set('open',ctx.id);if(flag)u.searchParams.set(flag,'1');return u.pathname+u.search+u.hash;}
  function login(ctx,flag,verify){session.set('hfj:selection',ctx);location.href='/login/?next='+encodeURIComponent(nextUrl(ctx,flag))+(verify?'&verify=1':'');}
  function modal(title,body,onClose){
    if(layer)return null;
    const previous=document.activeElement,oldOverflow=document.body.style.overflow,el=document.createElement('div');el.className='hfj-layer';el.innerHTML=`<section class="hfj-dialog" role="dialog" aria-modal="true" aria-labelledby="hfj-title"><button class="hfj-x" aria-label="Close" type="button">×</button><h2 id="hfj-title">${esc(title)}</h2>${body}</section>`;
    const close=()=>{if(layer!==el)return;el.remove();layer=null;document.body.style.overflow=oldOverflow;document.removeEventListener('keydown',keys,true);if(previous&&previous.isConnected)previous.focus();if(onClose)onClose();};
    function keys(e){if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();close();}if(e.key==='Tab'){const a=[...el.querySelectorAll('button:not(:disabled),a[href],input,select,textarea')].filter(x=>!x.hidden);if(!a.length)return;const i=a.indexOf(document.activeElement);if(e.shiftKey&&(i<=0)){e.preventDefault();a[a.length-1].focus();}else if(!e.shiftKey&&(i<0||i===a.length-1)){e.preventDefault();a[0].focus();}}}
    el.querySelector('.hfj-x').onclick=close;el.addEventListener('click',e=>{if(e.target===el)close();});document.addEventListener('keydown',keys,true);document.body.style.overflow='hidden';document.body.appendChild(el);layer=el;el.querySelector('.hfj-x').focus();return {el,close};
  }
  const msg=(el,text,error)=>{const n=el.querySelector('.hfj-status');if(n){n.textContent=text;n.className='hfj-status hfj-note'+(error?' hfj-error':'');}};
  function context(el){return {id:el.dataset.journeyId||'',title:el.dataset.journeyTitle||'this place',label:el.dataset.journeyLabel||'Contact the flatmate'};}
  async function listing(ctx,refresh){if(!cache.has(ctx.id)||refresh)cache.set(ctx.id,fetch('/api/listing/'+encodeURIComponent(ctx.id)).then(async r=>r.ok?await r.json():{locked:true}));return cache.get(ctx.id);}
  function contactHTML(d,ctx){
    const people=(d.people&&d.people.length?d.people:(d.phones||[]).map(phone=>({phone}))).filter(p=>/^\d{10}$/.test(p.phone||''));
    const first=people[0],wa=first?'https://wa.me/91'+first.phone:(d.whatsapp||[])[0];
    const safe=url=>/^(https?:|tel:|mailto:)/i.test(url||'');
    let actionIndex=0;
    const action=(url,text,method,primary)=>{
      if(!safe(url))return '';
      const key=ctx.id+':'+(++actionIndex);contactTargets.set(key,url);
      const contact=!['location','details'].includes(method);
      return `<button type="button" class="${primary?'hfj-btn primary':'hfj-contact-action'} ph-no-capture" data-clarity-mask="true" data-hfj-target="${esc(key)}" ${contact?`data-contact="${esc(ctx.id)}"`:''} data-hfj-method="${method}">${esc(text)}</button>`;
    };
    let h='<div class="hfj-contact ph-no-capture" data-clarity-mask="true">';
    if(wa)h+=action(wa,'WhatsApp the '+((first&&first.role==='owner')||ctx.label.toLowerCase().includes('owner')?'owner':'flatmate'),'whatsapp',true);
    else if(first)h+=action('tel:+91'+first.phone,'Call the poster','phone',true);
    else if(d.link)h+=action(d.link,ctx.label,'post',true);
    else if((d.emails||[])[0])h+=action('mailto:'+d.emails[0],'Email the poster','email',true);
    h+='<div class="hfj-secondary">';
    people.forEach((p,i)=>{h+=action('tel:+91'+p.phone,'Call'+(p.name?' '+p.name:(people.length>1?' contact '+(i+1):'')),'phone',false);if(i>0)h+=action('https://wa.me/91'+p.phone,'WhatsApp contact '+(i+1),'whatsapp',false);});
    if(d.link&&(first||wa))h+=action(d.link,'View the post','post',false);
    (d.emails||[]).forEach(x=>h+=action('mailto:'+x,'Email the poster','email',false));(d.forms||[]).forEach(x=>h+=action(x,'Contact form','form',false));
    h+='</div>';
    (d.links||[]).filter(safe).forEach(x=>h+=action(x,'More details','details',false));
    (d.maps||[]).filter(safe).forEach(x=>h+=action(x,'Exact location','location',false));
    if(d.society)h+=`<p><b>Society:</b> ${esc(d.society)}</p>`;
    if(d.text)h+=`<details><summary>Full details</summary><p style="white-space:pre-wrap">${esc(d.text)}</p></details>`;
    h+=`<div class="hfj-feedback"><b>How did it go?</b> <button type="button" data-hfj-feedback="${esc(ctx.id)}">Tell us about this place</button></div></div>`;return h;
  }
  async function mount(el){
    const ctx=context(el);el.innerHTML='<p class="hfj-note" role="status">Checking your access…</p>';
    try{const [m,d]=await Promise.all([me(),listing(ctx)]);if(!el.isConnected)return;
      const closed=(m.closed||[]).includes(ctx.id);
      if(d.link){if(window.clarity)window.clarity('pause');el.innerHTML=(closed?'<p class="hfj-note">This place has been reported taken. Your unlocked details remain available.</p>':'<p class="hfj-active">✓ Contact unlocked</p>')+contactHTML(d,ctx);trackOnce('contact:'+ctx.id,'contact_viewed',{item_id:ctx.id});
        const viewed=new Set(storage.get('hfj:viewed')||[]);viewed.add(ctx.id);storage.set('hfj:viewed',[...viewed].slice(-100));
        if(viewed.size>=3){request('/api/offers?listing_id='+encodeURIComponent(ctx.id)).then(e=>{if((e.concierge||e.up_concierge)&&el.isConnected){const b=document.createElement('button');b.type='button';b.className='hfj-btn';b.textContent='Need help checking places? See Assisted';b.onclick=()=>hfOffers.concierge(p=>begin(p,ctx,true).catch(showError),'third_contact_help');el.appendChild(b);}}).catch(()=>{});}}
      else if(closed)el.innerHTML='<p class="hfj-note">This place has been reported taken.</p><a class="hfj-btn primary" href="/app/">Find another place</a>';
      else{el.innerHTML=`<button type="button" class="hfj-btn primary" data-hfj-options>${esc(ctx.label)}</button><p class="hfj-note">See your contact options for this place.</p><div class="hfj-exit"></div>`;el.querySelector('[data-hfj-options]').onclick=()=>options(ctx,el).catch(showError);}
      if(d.link){const sticky=document.querySelector('[data-hfj-sticky="'+ctx.id+'"]'),primary=el.querySelector('.primary');if(sticky&&primary)sticky.innerHTML=primary.outerHTML;const preview=el.parentElement.querySelector('.preview');if(preview)preview.hidden=true;}
    }catch(e){el.innerHTML='<p class="hfj-note">We could not check your access.</p><button class="hfj-btn" type="button">Try again</button>';el.querySelector('button').onclick=()=>{me(true);cache.delete(ctx.id);mount(el);};}
  }
  function trackOnce(key,n,p){if(session.get('hfj:'+key))return;session.set('hfj:'+key,true);track(n,p);}
  function scan(){document.querySelectorAll('[data-journey-id]').forEach(el=>{if(!seenNodes.has(el)){seenNodes.add(el);mount(el);}});}
  function refresh(){cache.clear();me(true);document.querySelectorAll('[data-journey-id]').forEach(mount);document.dispatchEvent(new CustomEvent('hf:access'));}
  async function options(ctx,entry){
    if(layer)return;track('unlock_intent',{item_id:ctx.id,page:location.pathname});
    const [m,e,f]=await Promise.all([me(),request('/api/offers?listing_id='+encodeURIComponent(ctx.id)),request('/api/free/status')]);
    let chosen=false;
    const planCard=p=>`<button class="hfj-btn hfj-plan${p==='month'?' primary':''}" type="button" data-hfj-plan="${p}"><strong>₹${PLANS[p][1].toLocaleString('en-IN')}</strong><b>${PLANS[p][0]}</b>${p==='month'?'<em>Best value</em>':''}<small>${PLANS[p][2]}</small></button>`;
    const free=f.enabled&&ctx.id&&!f.used_listing&&(f.eligible||!m.user)?'<button class="hfj-btn" type="button" data-hfj-free><b>Try one free unlock</b><small>One place for 30 days. Verify Google email and phone to start.</small></button>':'';
    const md=modal('Your contact options',`<p>${esc(ctx.title)}</p>${free}${planCard('month')}${ctx.id?planCard('one'):''}${e.concierge?planCard('concierge'):e.up_concierge?planCard('up_concierge'):''}<p class="hfj-note">One-time payment. Taxes included. No auto-renewal. Contact details or a way to message the poster, plus full details. Location is included when provided.</p><p class="hfj-note">Contact does not work or the post is fake? <a href="/refund/" target="_blank">See the 7-day refund policy</a>.</p><p class="hfj-status" role="status"></p>`,()=>{if(!chosen){track('pricing_dismissed',{item_id:ctx.id});exitFeedback(entry,ctx);}});
    if(!md)return;track('pricing_viewed',{item_id:ctx.id,free_available:!!free});
    md.el.querySelectorAll('[data-hfj-plan]').forEach(b=>b.onclick=()=>{chosen=true;const p=b.dataset.hfjPlan;track('plan_selected',{item_id:ctx.id,plan:p,value:PLANS[p][1]});md.close();begin(p,ctx).catch(showError);});
    const fb=md.el.querySelector('[data-hfj-free]');if(fb)fb.onclick=()=>{chosen=true;track('free_unlock_selected',{item_id:ctx.id});md.close();freeFlow(ctx).catch(showError);};
  }
  function exitFeedback(entry,ctx){if(!entry||!entry.isConnected||session.get('hfj:exit'))return;session.set('hfj:exit',true);const root=entry.querySelector('.hfj-exit');if(!root)return;root.innerHTML='<div class="hfj-feedback"><p>What stopped you? <small>Optional</small></p><div class="hfj-reasons">'+['Price','Not sure about availability','Need more trust','Still comparing','Other'].map((x,i)=>`<button type="button" data-reason="${i}">${x}</button>`).join('')+'</div></div>';root.querySelectorAll('button').forEach(b=>b.onclick=()=>{track('pricing_exit_reason',{item_id:ctx.id,reason:b.textContent});root.innerHTML='<p class="hfj-note">Thank you. This helps us improve.</p>';});}
  function showError(e){const md=modal('We could not finish that',`<p>${esc(e.message||'Please try again.')}</p><a class="hfj-btn" href="/app/">Back to places</a><a href="https://wa.me/000000000000" target="_blank" rel="noopener">Ask support for help</a>`);return md;}
  async function freeFlow(ctx){
    const m=await me(true);if(!m.user){login(ctx,'free');return;}
    const selected=document.querySelector('[data-journey-id="'+ctx.id+'"]'),saved=session.get('hfj:selection');
    if(selected)ctx=context(selected);else if(saved&&saved.id===ctx.id)ctx=saved;
    const f=await request('/api/free/status');
    if(!f.enabled||!f.eligible){throw new Error(f.used_listing?'Your free unlock has already been used. You can return to that place or choose a paid plan for another.':'This browser is not eligible for another free unlock. Please choose a paid plan or ask support for help.');}
    if(f.needs_phone||f.needs_google){track('free_verification_required',{item_id:ctx.id,needs_phone:f.needs_phone,needs_google:f.needs_google});login(ctx,'free',true);return;}
    const md=modal('Choose your free unlock',`<p><b>${esc(ctx.title)}</b></p><p>This uses your one free unlock. You can return to this place’s contact for 30 days.</p><button class="hfj-btn primary" type="button" data-claim>Unlock this place free</button><p class="hfj-status" role="status"></p>`);
    if(!md)return;md.el.querySelector('[data-claim]').onclick=async e=>{e.target.disabled=true;msg(md.el,'Unlocking…');try{const j=await request('/api/free/claim',{listing_id:ctx.id});track('free_unlock_completed',{item_id:ctx.id,plan:'free'});md.close();await finish(j,ctx);}catch(err){track('free_unlock_error',{item_id:ctx.id,reason:err.status||'network'});msg(md.el,err.message,true);e.target.disabled=false;}};
  }
  async function razorpay(){if(window.Razorpay)return;await new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='https://checkout.razorpay.com/v1/checkout.js';s.onload=resolve;s.onerror=()=>reject(new Error('Payment window could not load. Please try again.'));document.head.appendChild(s);});}
  async function begin(plan,ctx,direct){
    if(busy||recovering)return;busy=true;let order;
    try{const m=await me(true);track('unlock_click',{item_id:ctx.id,plan,value:PLANS[plan][1],logged_in:!!m.user});
    if(!m.user){busy=false;session.set('hfj:resume',{plan,id:ctx.id,title:ctx.title,label:ctx.label,at:Date.now()});login(ctx,'resume');return;}
    if(!direct&&window.hfOffers&&(plan==='one'||plan==='one_x')&&!session.get('hfj:bump:'+plan)){session.set('hfj:bump:'+plan,true);plan=await hfOffers.bump(plan,0);}
    if(storage.get('hfj:pending')){busy=false;await recover();return;}
    await razorpay();order=await request('/api/pay/order',{plan,listing_id:ctx.id||null});const pending={order_id:order.order_id,ctx,plan,at:Date.now()};storage.set('hfj:pending',pending);
      const t=(n,p)=>track(n,Object.assign({item_id:ctx.id,plan,transaction_id:order.order_id,value:order.amount/100,currency:'INR'},p||{}));
      let verifying=false;
      const checkout=new Razorpay({key:order.key_id,amount:order.amount,currency:'INR',name:'HiFlatmate',description:order.description,order_id:order.order_id,prefill:order.prefill,theme:{color:'#d7899c'},
        modal:{ondismiss:()=>{busy=false;if(!verifying){t('payment_dismissed');recover(true).catch(showError);}}},
        handler:async response=>{verifying=true;try{await request('/api/pay/verify',response);await recover();}catch(e){t('payment_error',{step:'verification'});await recover().catch(showError);}finally{busy=false;}}});
      checkout.on('payment.failed',r=>t('payment_failed',{code:r&&r.error&&r.error.code}));t('begin_checkout');checkout.open();
    }catch(e){busy=false;track('payment_error',{item_id:ctx.id,plan,step:order?'checkout':'order',reason:e.status||'network'});throw e;}
  }
  let recovering=false;
  async function recover(cancelled){
    const pending=storage.get('hfj:pending');if(!pending||recovering||layer)return;recovering=true;
    try{let j=await request('/api/pay/status/'+encodeURIComponent(pending.order_id));
      if(j.ok){storage.del('hfj:pending');track('purchase',{transaction_id:j.order_id,plan:j.plan,item_id:j.listing_id,value:j.amount/100,currency:'INR'});await finish(j,pending.ctx);return;}
      if(j.status==='unpaid'&&cancelled){storage.del('hfj:pending');if(window.hfOffers&&!session.get('hfj:discount:'+pending.ctx.id)){session.set('hfj:discount:'+pending.ctx.id,true);hfOffers.dismissed(pending.plan,pending.ctx.id,p=>begin(p,pending.ctx,true).catch(showError));}return;}
      if(j.status==='unpaid'){
        const md=modal('Payment was not completed',`<p>No completed payment was found for this order. You can try again when you are ready.</p><button class="hfj-btn primary" type="button" data-retry>Try payment again</button><p class="hfj-note">Order: ${esc(pending.order_id)}</p>`);
        if(md)md.el.querySelector('[data-retry]').onclick=()=>{storage.del('hfj:pending');md.close();begin(pending.plan,pending.ctx,true).catch(showError);};return;
      }
      const md=modal('Checking your payment',`<p>Your access will appear once payment is confirmed. If money has left your account, please avoid paying again.</p><p class="hfj-note">Order: ${esc(pending.order_id)}</p><button class="hfj-btn primary" type="button" data-recheck>Check payment status</button><a href="https://wa.me/000000000000" target="_blank" rel="noopener">Ask support</a><p class="hfj-status" role="status"></p>`);
      if(md)md.el.querySelector('[data-recheck]').onclick=()=>{md.close();recover(cancelled).catch(showError);};
    }catch(e){if(e.status===404){storage.del('hfj:pending');return;}if(e.status!==401)showError(e);}finally{recovering=false;}
  }
  async function finish(j,ctx){
    refresh();track('access_confirmed',{item_id:ctx.id,plan:j.plan,transaction_id:j.order_id||undefined});
    const expiry=j.expires_at?new Date(j.expires_at*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'}):'';
    const md=modal(j.plan==='free'?'Your free unlock is ready':'You’re in!',`<div class="hfj-success" aria-hidden="true">✓</div><p><b>${esc(j.label||PLANS[j.plan][0])} is active.</b></p><p>${j.plan==='free'||j.plan==='one'||j.plan==='one_x'?'This place’s contact is ready.':'Every place is unlocked for you, including new places added during your access.'}</p>${expiry?`<p class="hfj-note">Access until ${esc(expiry)}.</p>`:''}${j.order_id?`<p class="hfj-note">Order: ${esc(j.order_id)}</p>`:''}${j.brief?'<button class="hfj-btn primary" type="button" data-next>Tell us what you need</button>':ctx.id?'<button class="hfj-btn primary" type="button" data-next>Contact this flatmate</button>':'<a class="hfj-btn primary" href="/app/">Explore your unlocked places</a>'}${j.plan==='free'?'<p class="hfj-note">Your free unlock is saved to your account.</p>':'<p class="hfj-note">You can find paid orders in your account.</p>'}`);
    if(md){track(j.plan==='free'?'free_success_viewed':'payment_success_viewed',{item_id:ctx.id,plan:j.plan});const next=md.el.querySelector('[data-next]');if(next)next.onclick=async()=>{md.close();if(j.brief){if(window.hfOffers)hfOffers.brief();}else{const el=document.querySelector('[data-journey-id="'+ctx.id+'"]');if(el){await mount(el);el.scrollIntoView({behavior:'smooth',block:'center'});const a=el.querySelector('.primary');if(a)a.focus();}}};
      if((j.plan==='one'||j.plan==='one_x')&&window.hfOffers){const up=document.createElement('button');up.type='button';up.className='hfj-btn';up.textContent='See All Access upgrade · ₹200';up.onclick=()=>{md.close();hfOffers.paid(j.plan,0,p=>begin(p,ctx,true).catch(showError));};md.el.querySelector('.hfj-dialog').appendChild(up);}
    }
  }
  async function submitFeedback(ctx,outcome,attempt){
    const body={listing_id:ctx.id,outcome,attempt_id:attempt||null};
    try{return await request('/api/contact/feedback',body);}catch(e){
      if(attempt&&e.status===400&&e.message.startsWith('This contact attempt')){body.attempt_id=null;return request('/api/contact/feedback',body);}throw e;
    }
  }
  function askOutcome(ctx,attempt){
    if(layer||feedbackBusy)return;storage.set('hfj:asked:'+ctx.id,Date.now());const md=modal('Were you able to contact them?',`<p>${esc(ctx.title||'Tell us about this place.')}</p>${Object.entries(OUTCOMES).map(([k,v])=>`<button class="hfj-btn" data-outcome="${k}" type="button">${v}</button>`).join('')}<p class="hfj-status" role="status"></p>`);
    if(!md)return;track('contact_feedback_viewed',{item_id:ctx.id});
    md.el.querySelectorAll('[data-outcome]').forEach(b=>b.onclick=async()=>{feedbackBusy=true;md.el.querySelectorAll('[data-outcome]').forEach(x=>x.disabled=true);try{await submitFeedback(ctx,b.dataset.outcome,attempt);storage.del('hfj:contact');md.close();track('contact_feedback_submitted',{item_id:ctx.id,outcome:b.dataset.outcome});recoveryHelp(ctx,b.dataset.outcome);refresh();}catch(e){msg(md.el,e.message,true);md.el.querySelectorAll('[data-outcome]').forEach(x=>x.disabled=false);}finally{feedbackBusy=false;}});
  }
  async function recoveryHelp(ctx,outcome){
    if(outcome==='spoke'||outcome==='waiting'){return;}
    const text=outcome==='not_suitable'?'Let’s find a closer match.':'Thank you for telling us. We’ve saved your report so we can review this place.';
    const md=modal(outcome==='not_suitable'?'Find a better fit':'Let’s help you find another place',`<p>${text}</p><a class="hfj-btn primary" href="/app/">See other places</a><a class="hfj-btn" href="/app/?alert=1">Get new matches by email</a><a href="https://wa.me/000000000000?text=${encodeURIComponent('Hi HiFlatmate, I need help with place '+ctx.id+'. '+OUTCOMES[outcome]+'.')}" target="_blank" rel="noopener">Ask support for help</a><p class="hfj-note"><a href="/refund/" target="_blank">Refund policy</a></p>`);
    // A service offer is user-initiated and follows help; never a surprise response to a complaint.
  }
  function maybeFeedback(){const p=storage.get('hfj:contact');if(!p||layer||document.hidden||Date.now()-p.at<15000||Date.now()-p.at>7*864e5)return;if(Date.now()-(storage.get('hfj:asked:'+p.id)||0)<7*864e5)return;askOutcome(p,p.attempt_id);}
  document.addEventListener('click',e=>{const a=e.target.closest('[data-hfj-target]');if(a){
    const target=contactTargets.get(a.dataset.hfjTarget);if(!target)return;
    const id=a.dataset.contact,method=a.dataset.hfjMethod,root=a.closest('[data-journey-id]');
    if(id){const ctx=root?context(root):{id,title:'this place',label:'Contact the flatmate'};const attempt_id=crypto.randomUUID();storage.set('hfj:contact',Object.assign({},ctx,{at:Date.now(),attempt_id}));fetch('/api/contact/attempt',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({listing_id:id,method,attempt_id}),keepalive:true}).catch(()=>{});}
    if(method==='phone'||method==='email')location.href=target;else window.open(target,'_blank','noopener,noreferrer');return;
  }
    const b=e.target.closest('[data-hfj-feedback]');if(b){const root=b.closest('[data-journey-id]');askOutcome(root?context(root):{id:b.dataset.hfjFeedback,title:'this place'},null);}});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden){recover().catch(()=>{});maybeFeedback();}});window.addEventListener('focus',maybeFeedback);
  async function receipts(el){try{const j=await request('/api/orders');el.innerHTML='<h3>Your paid orders</h3>'+(!j.orders.length?'<p class="hfj-note">No paid orders yet.</p>':j.orders.map(r=>`<div class="hfj-feedback"><b>${esc(r.label)}</b> · ₹${(r.amount/100).toLocaleString('en-IN')}<br><small>Order ${esc(r.order_id)}<br>Access until ${esc(new Date(r.expires_at*1000).toLocaleDateString('en-IN'))}</small>${(r.plan==='concierge'||r.plan==='up_concierge')?'<p><button type="button" data-brief>Complete or update your brief</button></p>':''}</div>`).join(''));el.querySelectorAll('[data-brief]').forEach(b=>b.onclick=()=>window.hfOffers&&hfOffers.brief());}catch(e){el.innerHTML='<p class="hfj-note">Sign in to see your paid orders.</p>';}}
  function boot(){scan();new MutationObserver(()=>{scan();document.querySelectorAll('[data-hfj-orders]').forEach(el=>{if(!seenNodes.has(el)){seenNodes.add(el);receipts(el);}});}).observe(document.body,{childList:true,subtree:true});const u=new URL(location.href),ctx={id:u.searchParams.get('open')||document.querySelector('[data-place]')?.dataset.place||'',title:document.title.split('|')[0].trim(),label:'Contact the flatmate'};
    if(u.searchParams.has('free')){u.searchParams.delete('free');history.replaceState(history.state,'',u.pathname+u.search+u.hash);freeFlow(ctx).catch(showError);}
    else if(u.searchParams.has('resume')){u.searchParams.delete('resume');history.replaceState(history.state,'',u.pathname+u.search+u.hash);const p=session.get('hfj:resume');if(p&&Date.now()-p.at<3600000){session.set('hfj:resume',null);begin(p.plan,p).catch(showError);}}
    else recover().catch(()=>{});
    if(u.searchParams.has('brief')){u.searchParams.delete('brief');history.replaceState(history.state,'',u.pathname+u.search+u.hash);me().then(m=>{if(m.user&&window.hfOffers)hfOffers.brief();});}
    setTimeout(maybeFeedback,16000);
  }
  window.hfJourney={options,begin:(p,c)=>begin(p,c).catch(showError),refresh,contactHTML,receipts,scan};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
