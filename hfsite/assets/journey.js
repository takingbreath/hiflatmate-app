/* Shared conversion flow for listing pages, search sheets and pricing. No contacts or identity values in telemetry. */
(function () {
  'use strict';
  const esc = s => String(s == null ? '' : s).replaceAll(String.fromCharCode(8212),' - ').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const PLANS = {one:['Single',499],one_x:['Single',479],month:['All Access',699],month_x:['All Access',499],up_all:['All Access',0],concierge:['Concierge',2499],concierge_x:['Concierge',1999],up_concierge:['Concierge',0],up_concierge_x:['Concierge',0]};
  const OUTCOMES = {spoke:'Spoke to them',waiting:'Waiting for a reply',already_taken:'Already taken',post_unavailable:'Post unavailable',contact_failed:'Contact did not work',not_suitable:'Not suitable for me'};
  let pricingCohort=null;
  const freeInFlight=new Set();
  const track = (n,p) => { if(window.hfTrack) hfTrack(n,Object.assign({journey_version:'11',pricing_cohort:pricingCohort||undefined},p||{})); };
  const storage = {get(k){try{return JSON.parse(localStorage.getItem(k)||'null');}catch(e){return null;}},set(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}},del(k){try{localStorage.removeItem(k);}catch(e){}}};
  const session = {get(k){try{return JSON.parse(sessionStorage.getItem(k)||'null');}catch(e){return null;}},set(k,v){try{sessionStorage.setItem(k,JSON.stringify(v));}catch(e){}}};
  let serverAnchor=Date.now()-performance.now();
  const serverNow=()=>serverAnchor+performance.now();
  const left=q=>q&&q.expires_at?Math.max(0,Math.ceil((q.expires_at*1000-serverNow())/1000)):0;
  const clock=n=>(n>=3600?Math.floor(n/3600).toString().padStart(2,'0')+':':'')+Math.floor(n%3600/60).toString().padStart(2,'0')+':'+(n%60).toString().padStart(2,'0');
  const ACCESS_TIMEOUT_MS=8000;
  const accessFailure=(status,code)=>Object.assign(new Error('We could not check your access. Please try again.'),{status:status||0,code});
  async function accessResponse(path){
    const controller=new AbortController();let timer;
    try{
      return await Promise.race([
        (async()=>{const r=await fetch(path,{credentials:'same-origin',signal:controller.signal});let j;
          try{j=await r.json();}catch(e){throw accessFailure(r.status,r.ok?'invalid_response':'http_error');}
          if(!j||typeof j!=='object'||Array.isArray(j))throw accessFailure(r.status,'invalid_response');
          return {r,j};})(),
        new Promise((_,reject)=>{timer=setTimeout(()=>{reject(accessFailure(0,'access_timeout'));controller.abort();},ACCESS_TIMEOUT_MS);})
      ]);
    }finally{clearTimeout(timer);}
  }
  async function request(path,body){
    let r,j={};
    if(body===undefined&&(path==='/api/me'||path==='/api/free/status'))({r,j}=await accessResponse(path));
    else{r=await fetch(path,body===undefined?{credentials:'same-origin'}:{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json'},body:JSON.stringify(body)});try{j=await r.json();}catch(e){}}
    if(j.server_time)serverAnchor=j.server_time*1000-performance.now();if(Object.prototype.hasOwnProperty.call(j,'offer_state'))session.set('hfj:offer-state',j.offer_state);
    if(!r.ok){const err=new Error(typeof j.detail==='string'?j.detail:'Please try again.');err.status=r.status;err.code=j.code||((path==='/api/me'||path==='/api/free/status')?'http_error':undefined);err.order_id=j.order_id;throw err;}
    if(path==='/api/free/status'&&typeof j.enabled!=='boolean')throw accessFailure(r.status,'invalid_response');
    return j;
  }
  let mePromise,layer=null,busy=false,feedbackBusy=false,modalRevision=0;
  const cache=new Map(),contactTargets=new Map(),seenNodes=new WeakSet();
  function me(refresh){
    if(refresh||!mePromise){const pending=request('/api/me').then(j=>{if(!Object.prototype.hasOwnProperty.call(j,'user'))throw accessFailure(200,'invalid_response');if(window.hfIdentify)hfIdentify(j.user);return j;});mePromise=pending;pending.catch(()=>{if(mePromise===pending)mePromise=null;});}
    return mePromise;
  }
  const where=()=>location.pathname+location.search+location.hash;
  function nextUrl(ctx,flag){const u=new URL(location.href);if(ctx&&ctx.id&&u.pathname.startsWith('/app/'))u.searchParams.set('open',ctx.id);if(flag)u.searchParams.set(flag,'1');if(window.hfSearch)u.searchParams.set('restore','1');return u.pathname+u.search+u.hash;}
  function login(ctx,flag,verify){if(window.hfSearch)hfSearch.persist();session.set('hfj:selection',ctx);location.href='/login/?next='+encodeURIComponent(nextUrl(ctx,flag))+(verify?'&verify=1':'');}
  function modal(title,body,onClose,variant=''){
    if(layer)return null;
    const previous=document.activeElement,oldOverflow=document.body.style.overflow,el=document.createElement('div');
    el.className='hfj-layer'+(variant?' hfj-layer--'+variant:'');
    const privateDialog=!['plans','offers'].includes(variant);
    el.innerHTML=`<section class="hfj-dialog${privateDialog?' ph-no-capture':''}${variant?' hfj-dialog--'+variant:''}" data-clarity-mask="${privateDialog?'true':'false'}" role="dialog" aria-modal="true" aria-labelledby="hfj-title"><button class="hfj-x" aria-label="Close" type="button">×</button><h2 id="hfj-title">${esc(title)}</h2>${body}</section>`;
    if(variant){const heading=el.querySelector('h2'),kicker=el.querySelector('.hfj-eyebrow');if(kicker)heading.before(kicker);if(el.querySelectorAll('.hfj-plan-card').length===1)el.querySelector('section').classList.add('hfj-single-plan');}
    const cleanups=[];
    const close=(reason='action')=>{
      if(layer!==el)return;
      cleanups.forEach(f=>f());el.remove();layer=null;modalRevision++;document.body.style.overflow=oldOverflow;document.removeEventListener('keydown',keys,true);
      if(previous&&previous.isConnected)previous.focus();if(onClose)onClose(reason);
    };
    function keys(e){
      if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(!['plans','offers'].includes(variant))close('escape');}
      if(e.key==='Tab'){
        const a=[...el.querySelectorAll('button:not(:disabled),a[href],input,select,textarea')].filter(x=>x.getClientRects().length&&x.tabIndex>=0);
        if(!a.length)return;const i=a.indexOf(document.activeElement);
        if(e.shiftKey&&i<=0){e.preventDefault();a[a.length-1].focus();}else if(!e.shiftKey&&(i<0||i===a.length-1)){e.preventDefault();a[0].focus();}
      }
    }
    el.querySelector('.hfj-x').onclick=()=>close('close_button');el.addEventListener('click',e=>{if(e.target===el&&!['plans','offers'].includes(variant))close('backdrop');});
    document.addEventListener('keydown',keys,true);document.body.style.overflow='hidden';document.body.appendChild(el);layer=el;modalRevision++;
    el.querySelector('.hfj-x').focus();return {el,close,cleanup:fn=>cleanups.push(fn)};
  }
  const msg=(el,text,error)=>{const n=el.querySelector('.hfj-status');if(n){n.textContent=text;n.className='hfj-status hfj-note'+(error?' hfj-error':'');}};
  function context(el){return {id:el.dataset.journeyId||'',title:el.dataset.journeyTitle||'this place',label:el.dataset.journeyLabel||'Contact the flatmate',rent:Number(el.dataset.journeyRent)||0,area:el.dataset.journeyArea||'',kind:el.dataset.journeyKind||''};}
  // Owner, 8 Dec 2026: places with a phone number first; the free unlock works only on them.
  // the app list shows places you can call first; only=true opens it with "Call or WhatsApp directly" (owner, 8 Dec 2026)
  function similarHref(ctx,only){const u=new URL('/app/',location.origin);if(only)u.searchParams.set('phone','only');if(ctx.area)u.searchParams.set('area',ctx.area);if(ctx.kind)u.searchParams.set('kind',ctx.kind);u.searchParams.set('src',only?'no-phone':'after-contact');return u.pathname+u.search;}
  function moreNudge(ctx,el){
    const box=document.createElement('div');box.className='hfj-more';
    box.innerHTML='<p><b>Rooms get many messages.</b> Contact more places for a faster answer.</p><button type="button" class="hfj-btn" data-hfj-more>See plans to contact more places</button><a class="hfj-more-alert" href="/app/?alert=1">Email me new places like this</a>';
    el.appendChild(box);
    box.querySelector('[data-hfj-more]').onclick=()=>{track('more_places_clicked',{item_id:ctx.id,stage:'after_unlock'});options(ctx,el).catch(showError);};
    box.querySelector('.hfj-more-alert').onclick=()=>track('more_places_alert_clicked',{item_id:ctx.id,stage:'after_unlock'});
    catalog(ctx).then(e=>{const q=cheapest(e,'month'),b=box.querySelector('[data-hfj-more]');if(q&&b&&box.isConnected)b.textContent='Unlock up to 25 places for '+rupees(q.amount);}).catch(()=>{});
    trackOnce('more:'+ctx.id,'more_places_viewed',{item_id:ctx.id,stage:'after_unlock'});
  }
  async function listing(ctx,refresh){
    if(!cache.has(ctx.id)||refresh){const pending=accessResponse('/api/listing/'+encodeURIComponent(ctx.id)).then(({r,j})=>{
      // Owner, 1 Dec 2026: a pass bought from 1 Dec opens up to 25 places; the API answers 402 need=limit after that.
      if(r.status===402&&j&&j.need==='limit')return {locked:true,limit:true,used:j.used,limitN:j.limit,phone:j.phone};
      if(r.status===401||r.status===402)return {locked:true,phone:j?j.phone:undefined};
      if(r.status===503&&j.review_hold===true)return {locked:true,review_hold:true};
      if(r.status===404||r.status===410)return {locked:true,unavailable:true};
      if(!r.ok)throw accessFailure(r.status,'http_error');return j;
    });cache.set(ctx.id,pending);pending.catch(()=>{if(cache.get(ctx.id)===pending)cache.delete(ctx.id);});}
    return cache.get(ctx.id);
  }
  function syncSticky(el,ctx){
    const sticky=document.querySelector('[data-hfj-sticky="'+ctx.id+'"]')||document.querySelector('main[data-place="'+ctx.id+'"] .stickycta'),primary=el.querySelector('.primary');
    if(!sticky||!primary)return;
    if(sticky.matches('a.stickycta')){sticky.textContent=primary.textContent;sticky.onclick=e=>{e.preventDefault();primary.click();};}
    else{sticky.innerHTML=primary.outerHTML;const copy=sticky.querySelector('.primary');if(copy.tagName==='BUTTON'&&!copy.hasAttribute('data-hfj-target'))copy.onclick=e=>{e.preventDefault();primary.click();};}
  }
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
    h+='<p class="hfj-note">Ask whether the place is still available, confirm rent and deposit, then agree a viewing time directly. Contact access does not reserve the home.</p>';
    h+='<div class="hfj-secondary">';
    if(first)h+=action('https://wa.me/91'+first.phone+'?text='+encodeURIComponent('Hi, I am interested in your flat listing. Is it still available? Could we arrange a viewing?'),'Request a viewing on WhatsApp','whatsapp',false);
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
      const closed=(m.closed||[]).includes(ctx.id),unlocked=!d.locked;
      // Private contact markup is masked below. Pausing the entire recorder here
      // also silently stopped all later public browsing on this page.
      if(unlocked){el.innerHTML=(d.review_hold?'<p class="hfj-note">This listing is under review. Your previously unlocked details remain available.</p>':closed?'<p class="hfj-note">This place has been reported taken. Your unlocked details remain available.</p>':'<p class="hfj-active">✓ Contact unlocked</p>')+contactHTML(d,ctx);trackOnce('contact:'+ctx.id,'contact_viewed',{item_id:ctx.id});
        const viewed=new Set(storage.get('hfj:viewed')||[]);viewed.add(ctx.id);storage.set('hfj:viewed',[...viewed].slice(-100));
        if(!m.has_paid)moreNudge(ctx,el);   // owner, 8 Dec 2026: the paid step sits under the contact buttons, before the person leaves
        if(viewed.size>=3){request('/api/offers?listing_id='+encodeURIComponent(ctx.id)).then(e=>{if((e.concierge||e.up_concierge)&&el.isConnected){const b=document.createElement('button');b.type='button';b.className='hfj-btn';b.textContent='Need help checking places? See Concierge';b.onclick=()=>hfOffers.concierge(p=>begin(p,ctx,true).catch(showError),'third_contact_help');el.appendChild(b);}}).catch(()=>{});}}
      else if(d.unavailable)el.innerHTML='<p class="hfj-note">This place is no longer available.</p><a class="hfj-btn primary" href="/app/">Find another place</a>';
      else if(closed)el.innerHTML='<p class="hfj-note">This place has been reported taken.</p><a class="hfj-btn primary" href="/app/">Find another place</a>';
      else if(d.review_hold)el.innerHTML='<p class="hfj-note">This listing is under review.</p><a class="hfj-btn primary" href="/app/">Explore other places</a>';
      else{
        const f=m.has_paid?null:await request('/api/free/status');if(!el.isConnected)return;
        const freeOk=f&&f.enabled&&!f.used_listing&&!f.device_used&&(f.eligible||f.needs_login),free=freeOk&&d.phone!==false;
        if(d.limit)trackOnce('limit:'+ctx.id,'tenant_lead_limit_reached',{item_id:ctx.id});
        if(freeOk&&!free){
          // message-only place: the free unlock works on places with a phone number (owner, 8 Dec 2026)
          el.innerHTML=`<p class="hfj-note">💬 The person who posted this place prefers messages and did not share a phone number.</p><a class="hfj-btn primary" href="${esc(similarHref(ctx,true))}" data-hfj-similar>See similar places you can call</a><button type="button" class="hfj-btn" data-hfj-options>Other ways to contact</button><div class="hfj-exit"></div>`;
          el.querySelector('[data-hfj-options]').onclick=()=>options(ctx,el).catch(showError);
          el.querySelector('[data-hfj-similar]').onclick=()=>track('message_only_similar_clicked',{item_id:ctx.id});
          trackOnce('msg-only:'+ctx.id,'message_only_free_viewed',{item_id:ctx.id});
        }else{
        el.innerHTML=(d.limit?limitNote(d):'')+`<button type="button" class="hfj-btn primary" ${free?'data-hfj-free':'data-hfj-options'}>${free?'Unlock details for free':esc(ctx.label)}</button><div class="hfj-exit"></div>`;
        el.querySelector('.primary').onclick=()=>{if(free){track('free_unlock_entry_clicked',{item_id:ctx.id});track('unlock_intent',{item_id:ctx.id,page:location.pathname,access_path:'free'});}(free?freeFlow(ctx,true):options(ctx,el)).catch(showError);};
        if(free)trackOnce('free-entry:'+ctx.id,'free_unlock_entry_viewed',{item_id:ctx.id});
        // after the free unlock is used, the button shows the price at once (owner, 8 Dec 2026)
        else if(!d.limit)catalog(ctx).then(e=>{const q=['one','month'].map(t=>cheapest(e,t)).filter(Boolean).sort((x,y)=>x.amount-y.amount)[0],b=el.querySelector('.primary[data-hfj-options]');if(q&&b&&el.isConnected){b.textContent=ctx.label+' · from '+rupees(q.amount);syncSticky(el,ctx);}}).catch(()=>{});
        }
      }
      syncSticky(el,ctx);
      if(unlocked){const preview=el.parentElement.querySelector('.preview');if(preview)preview.hidden=true;}
    }catch(e){
      if(!el.isConnected)return;
      el.innerHTML='<p class="hfj-note" role="status">We could not check your access.</p><button class="hfj-btn primary" type="button" data-hfj-retry>Try again</button>';
      el.querySelector('[data-hfj-retry]').onclick=()=>{mePromise=null;cache.delete(ctx.id);mount(el);};
      syncSticky(el,ctx);track('listing_access_error',{item_id:ctx.id,reason:e.code||'network',status:Number(e.status)||0});
    }
  }

  function trackOnce(key,n,p){if(session.get('hfj:'+key))return;session.set('hfj:'+key,true);track(n,p);}
  function scan(){document.querySelectorAll('[data-journey-id]').forEach(el=>{if(!seenNodes.has(el)){seenNodes.add(el);mount(el);}});}
  function refresh(){cache.clear();me(true);document.querySelectorAll('[data-journey-id]').forEach(mount);document.dispatchEvent(new CustomEvent('hf:access'));}
  const rupees=n=>'₹'+(n/100).toLocaleString('en-IN');
  const benefits={one:'Found a place you like? Contact this poster and read the full details for 30 days.',month:'Keep your options open. Contact up to 25 posters of your choice in 90 days, new listings included.',concierge:'An expert understands your taste, checks availability and shortlists up to 5 availability-checked matches within 48 hours of your completed brief. Viewing support and All Access for 90 days included.'};
  const quoteList=e=>Object.values(e.quotes||{});
  const cheapest=(e,t)=>quoteList(e).filter(q=>q.tier===t).sort((a,b)=>a.amount-b.amount)[0];
  const catalog=async ctx=>{const e=await request('/api/offers?listing_id='+encodeURIComponent(ctx.id||''));pricingCohort=Object.values(e.quotes||{}).find(q=>q.acquisition_cohort)?.acquisition_cohort||null;return e;};
  const planDetails={
    one:{icon:'🔑',tag:'DIY · One place',title:'Found the one you like?',features:['Contact this listing’s poster','Full details and location, when shared','Return to this contact for 30 days'],cta:'Unlock this place'},
    month:{icon:'🏡',tag:'DIY · Best value',title:'Keep your options open.',features:['Unlock up to 25 places in Bangalore','New listings included for 90 days','Try another match at no extra cost'],cta:'Get All Access'},
    concierge:{icon:'⭐',tag:'Expert support',title:'An expert finds places that fit your taste.',features:['Up to 5 availability-checked matches within 48 hours of your completed brief','Help arranging your viewings','All Access for 90 days included'],cta:'Find my match'}
  };
  function art(){return '<div class="hfj-art" aria-hidden="true"><span>🏠</span><span>🔑</span><span>💬</span><i>✦</i></div>';}
  function intro(kicker,text){return `<div class="hfj-intro"><div><span class="hfj-eyebrow">${esc(kicker)}</span><p>${esc(text)}</p></div>${art()}</div>`;}
  function card(q,regular){
    if(q.founder_offer)regular={amount:Math.max(0,q.base_total-q.credit)};
    const d=planDetails[q.tier],quiet=q.tier==='one'&&q.offer_id,saving=!quiet&&regular&&regular.amount>q.amount?regular.amount-q.amount:0;
    return `<article class="hfj-plan-card hfj-tier-${q.tier}">
      <div class="hfj-plan-top"><span class="hfj-plan-icon" aria-hidden="true">${d.icon}</span><span class="hfj-badge">${d.tag}</span></div>
      <div class="hfj-plan-name"><h3>${esc(q.label)}</h3><p class="hfj-plan-promise">${d.title}</p></div>
      <div class="hfj-price">${saving?`<del aria-label="Standard price ${esc(rupees(regular.amount))}">${rupees(regular.amount)}</del>`:''}<strong>${rupees(q.amount)}</strong><span>${q.credit?'extra · ':''}one-time</span></div>
      <div class="hfj-offer-meta">${saving?`<span class="hfj-saving">Save ${rupees(saving)}</span>`:''}${q.credit?`<p class="hfj-credit">${rupees(q.credit)} earlier payment credited. Total for this tier: ${rupees(q.total)}.</p>`:''}</div>
      <ul class="hfj-features">${d.features.map(f=>`<li>${f}</li>`).join('')}</ul>
      <div class="hfj-plan-assurance">${q.guarantee?`<div class="hfj-card-guarantee"><b><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2 3 6v6c0 5 9 10 9 10s9-5 9-10V6Z"/><path d="m8 12 3 3 5-6"/></svg>Money-back guarantee</b><p>Availability-checked match + confirmed viewing in 7 days, or your Concierge payment back.</p></div>`:'<p class="hfj-scope-note">Contact access. Availability and replies depend on the poster.</p>'}</div>
      <div class="hfj-plan-actions"><button class="hfj-plan-cta" type="button" data-hfj-plan="${esc(q.plan)}"><span>${d.cta}</span><span aria-hidden="true">↗</span></button><p class="hfj-card-fine">${rupees(q.amount)}${q.credit?' extra':''} · taxes included · no auto-renewal</p></div>
      <div class="hfj-plan-extra">${q.guarantee?`<details class="hfj-guarantee-details"><summary>How the guarantee works</summary><p>${esc(q.guarantee)} The clock starts at your first completed brief. An availability-checked match is one whose availability and fit with your agreed requirements we check with the poster. These checks do not verify anyone’s identity or include a property inspection. The viewing must be confirmed with you and the poster. A poster cancellation removes that milestone. A tenancy is not guaranteed. For upgrades, the refund covers this Concierge payment only. Earlier credited purchases keep their original terms.</p></details>`:''}</div>
    </article>`;
  }
  function planGrid(qs,e){return '<div class="hfj-plan-grid'+(qs.length===2?' hfj-plan-grid--two':'')+'">'+qs.map(q=>card(q,quoteList(e).find(x=>x.tier===q.tier&&!x.offer_id))).join('')+'</div>';}
  function planFooter(){return '<div class="hfj-trust"><span>🔒 Secure payment with Razorpay</span><span>✓ One-time payment</span><span>✓ Zero hidden fees</span><span>✓ Taxes included</span></div><details class="hfj-plan-terms"><summary>Plan and refund terms</summary><p>Single and All Access provide self-serve contact access, with no contact-quality or viewing guarantee. Concierge has the guarantee shown above, starting at your first completed brief. A tenancy is not guaranteed. Cancel within 24 hours before opening any unlocked contact and, for Concierge, before submitting your brief, for a full refund. Duplicate charges and paid access that we cannot deliver qualify for a refund after review. Request support from your account; refunds are returned to the original payment method, normally within 5 to 7 working days after the refund is issued; your bank or payment provider may take longer. Earlier orders keep their original terms. Access is personal and must not be shared or used to spam posters. Rent, deposit and property bills are separate. HiFlatmate does not reserve a home or collect rent.</p></details>';}
  function costAnchor(ctx){
    const rent=Number(ctx.rent||window.hfListingPreview?.(ctx.id)?.rent||0);
    return `<div class="hfj-founding-note">✨ Early-bird offer · first 10 new paid customers · no fixed end date</div><div class="hfj-cost-compare" aria-label="Search fee comparison">${rent>0?`<div><span class="hfj-cost-label">💼 Broker fee</span><s>${rupees(rent*100)}</s><small>≈ one month’s rent*</small></div>`:''}<div><img src="/assets/nobroker-logo.svg" alt="NoBroker" width="92" height="22"><s>₹1,649</s><small>Freedom · 25 contacts*</small><small>90 days · +18% GST</small></div><div class="hfj-our-cost"><span>🏡 HiFlatmate</span><strong>₹399</strong><small>25 places · 90 days</small></div></div><details class="hfj-comparison-note"><summary>About this comparison</summary><p>*Broker fee shown at approximately one month’s rent; actual fees may vary. NoBroker Freedom provides up to 25 owner contacts for 90 days at ₹1,649 plus 18% GST (₹1,945.82 total), checked on its live tenant-plan page on 21 November 2026. HiFlatmate All Access opens up to 25 available HiFlatmate places of your choice in 90 days, new places included. NoBroker also offers free access, premium filters and property alerts. This compares self-serve search access with All Access, not Concierge. Inventory and services differ. Rent and deposit are separate. Independent comparison; no affiliation.</p></details>`;
  }
  function founderCall(oid){return `<form class="hfj-founder-call" action="/api/founder-call" method="post" target="_blank"><input type="hidden" name="order_id" value="${esc(oid)}"><span aria-hidden="true">💬</span><div><b>Tell the founder how your search is going</b><p>Optional. Arrange a short call on WhatsApp.</p></div><button type="submit" class="hfj-btn">Ask for a founder call ↗</button></form>`;}
  async function trialAfterExit(){ /* The listing's primary action owns free eligibility. */ }
  function offerVisual(ctx){
    let preview=window.hfListingPreview?.(ctx.id);if(!preview){const el=[...document.querySelectorAll('[data-journey-id]')].find(x=>x.dataset.journeyId===ctx.id);try{preview={title:ctx.title,photos:JSON.parse(el?.dataset.journeyPhotos||'[]')};}catch(e){preview={};}}
    const photos=(preview?.photos||[]).filter(x=>/^\/p\/[a-zA-Z0-9_.-]+$/.test(x)).slice(0,3);
    return `<section class="hfj-offer-story">${photos.length?`<div class="hfj-offer-photos">${photos.map(x=>`<img src="${esc(x)}" alt="Photo of the selected home" decoding="async">`).join('')}</div>`:''}${ctx.id?`<p class="hfj-selected-home">${esc(preview?.title||ctx.title)}</p>`:''}</section>`;
  }
  function couponCard(q,e){
    const regular=quoteList(e).find(x=>x.tier===q.tier&&!x.offer_id),premium=q.tier==='concierge';
    return `<div class="hfj-plan-grid"><article class="hfj-plan-card hfj-tier-${q.tier}" aria-label="${esc(q.label)}">
      <p class="hfj-plan-summary">${premium?'An expert checks matches that fit your brief.':'Unlock up to 25 places in Bangalore.'}<span>${premium?'Includes 90-day All Access':'90 days. New listings included.'}</span></p>
      <div class="hfj-price">${regular&&regular.amount>q.amount?`<del aria-label="Regular price ${esc(rupees(regular.amount))}">${rupees(regular.amount)}</del>`:''}<strong>${rupees(q.amount)}</strong>${q.credit?'<span>extra</span>':''}</div>
      ${q.credit?`<p class="hfj-credit">${rupees(q.credit)} already paid and credited. Tier total: ${rupees(q.total)}.</p>`:''}
      ${q.guarantee?`<div class="hfj-card-guarantee"><b>✓ Money-back guarantee</b><p>Availability-checked match + confirmed viewing in 7 days, or your Concierge payment back.</p><details class="hfj-guarantee-details"><summary>How it works</summary><p>${esc(q.guarantee)} The clock starts at your first completed brief. An availability-checked match is one whose availability and fit with your agreed requirements we check with the poster. These checks do not verify anyone’s identity or include a property inspection. The viewing must be confirmed with you and the poster. A poster cancellation removes that milestone. A tenancy is not guaranteed. Upgrade refunds cover this Concierge payment; earlier credited purchases retain their own terms.</p></details></div>`:''}
      <div class="hfj-plan-actions"><button class="hfj-plan-cta" type="button" data-hfj-plan="${esc(q.plan)}"><span>${premium?'Find my match':'Unlock All Access'}</span><span aria-hidden="true">↗</span></button><p class="hfj-card-fine">One-time · taxes included · no auto-renewal</p></div>
    </article></div>`;
  }
  function offerHeader(qs,e){
    const offered=qs.filter(q=>q.offer_id);if(!offered.length)return '';
    const q=offered.reduce((a,b)=>a.expires_at<b.expires_at?a:b),regular=quoteList(e||{}).find(x=>x.tier===q.tier&&!x.offer_id),saving=regular?Math.max(0,regular.amount-q.amount):0,short=q.offer_window_seconds===180;
    return `<div class="hfj-deadline hfj-coupon-row${short?'':' hfj-deadline--legacy'}"><div class="hfj-ticket"><svg viewBox="0 0 180 76" aria-hidden="true"><defs><linearGradient id="hfj-ticket-fill" x2="1" y2="1"><stop stop-color="#fff6ce"/><stop offset="1" stop-color="#ffdf8d"/></linearGradient></defs><path d="M7 1H173L179 7 173 13 179 19 173 25 179 31 173 37 179 43 173 49 179 55 173 61 179 67 173 75H7L1 69 7 63 1 57 7 51 1 45 7 39 1 33 7 27 1 21 7 15 1 9Z" fill="url(#hfj-ticket-fill)" stroke="#dcae4c" stroke-width="1.2"/><path d="M144 10V66" fill="none" stroke="#c99b40" stroke-dasharray="3 3"/><path class="hfj-ticket-star" d="m161 27 3 7 8 1-6 5 2 8-7-4-7 4 2-8-6-5 8-1Z" fill="#c89a35"/></svg><span class="hfj-ticket-shine" aria-hidden="true"></span><div><small>One-time offer</small><strong>${rupees(saving)} <em>off</em></strong></div></div><div class="hfj-coupon-clock"><small>Expires in</small><strong data-hfj-clock role="timer" aria-label="Coupon time remaining">${clock(left(q))}</strong></div></div>`;
  }
  function offerFooter(premium){return `<div class="hfj-offer-footnote"><span>🔒 Razorpay</span>${premium?'':'<span>Availability can change.</span>'}</div>`+planFooter().slice(planFooter().indexOf('<details'));}
  function watchOffers(md,e,ctx){
    if(md.watching)return;const shown=quoteList(e).filter(q=>md.el.querySelector('[data-hfj-plan="'+q.plan+'"]')),qs=shown.filter(q=>q.offer_id);if(!qs.length)return;md.watching=true;
    if(!md.el.querySelector('.hfj-deadline')){const featured=shown.find(q=>q.tier==='month'&&q.offer_id)||shown.find(q=>q.tier==='concierge'&&q.offer_id);if(featured)md.el.querySelector('.hfj-tier-'+featured.tier+' .hfj-offer-meta').insertAdjacentHTML('beforeend','<div class="hfj-deadline hfj-picker-deadline"><small>Expires in</small><strong data-hfj-clock role="timer" aria-label="Offer time remaining"></strong></div>');}
    const expiry=qs.reduce((a,b)=>a.expires_at<b.expires_at?a:b);let expired=false;
    const tick=()=>{if(!md.el.isConnected)return;const seconds=left(expiry),n=md.el.querySelector('[data-hfj-clock]');if(n)n.textContent=clock(seconds);
      if(!seconds&&!expired){expired=true;clearInterval(timer);md.el.querySelectorAll('[data-hfj-plan]').forEach(b=>b.disabled=true);
        const focused=md.el.querySelector('.hfj-focused-offer'),deadline=md.el.querySelector('.hfj-deadline'),regular=quoteList(e).filter(q=>!q.offer_id&&shown.some(x=>x.tier===q.tier)).sort((a,b)=>['month','one','concierge'].indexOf(a.tier)-['month','one','concierge'].indexOf(b.tier)),holder=document.createElement('div');holder.innerHTML=focused?couponCard(regular[0],e):planGrid(regular,e);md.el.querySelector('.hfj-plan-grid').replaceWith(holder.firstElementChild);
        if(focused){deadline.innerHTML='<p role="status">Offer expired. Regular price applies.</p>';deadline.classList.add('hfj-deadline--ended');focused.classList.add('hfj-offer-expired');}else md.el.querySelector('.hfj-plan-grid').insertAdjacentHTML('beforebegin','<p class="hfj-note" role="status">Offer expired. Regular prices apply.</p>');
        md.el.querySelector('.hfj-offer-ribbon')?.remove();const change=md.el.querySelector('[data-offer-switch]');if(change)change.remove();
        bindCards(md,{quotes:Object.fromEntries(regular.map(q=>[q.plan,q]))},ctx);recall(ctx,null,{quotes:{}});track('retention_offer_expired',{item_id:ctx.id});
      }
    };const timer=setInterval(tick,1000);md.cleanup(()=>clearInterval(timer));md.offerTick=tick;tick();
  }
  function bindCards(md,e,ctx){watchOffers(md,e,ctx);md.el.querySelectorAll('[data-hfj-plan]').forEach(b=>b.onclick=()=>{
    if(busy||recovering)return;
    const q=e.quotes[b.dataset.hfjPlan];if(q.offer_id&&!left(q)){md.offerTick?.();return;}
    session.set('hfj:trial-after-offer:'+ctx.id,null);document.querySelectorAll('.hfj-trial-rescue').forEach(x=>x.remove());
    track('plan_selected',{item_id:ctx.id,plan:q.plan,value:q.amount/100,offer:!!q.offer_id});
    md.close('plan_selected');begin(q.plan,ctx,false,q).catch(showError);
  });}
  function recall(ctx,entry,e){
    const source=entry&&entry.isConnected?entry:[...document.querySelectorAll('[data-journey-id]')].find(x=>x.dataset.journeyId===ctx.id);
    const root=source?.querySelector('.hfj-exit')||document.querySelector('[data-retention-help]');if(!root)return;
    if(!e){catalog(ctx).then(x=>recall(ctx,source,x)).catch(()=>{});return;}
    const focus=e.offer_tier||session.get('hfj:offer-tier:'+ctx.id)||'month';
    const active=quoteList(e).filter(q=>q.offer_id&&q.tier===focus&&left(q)>0),expiry=active.sort((a,b)=>a.expires_at-b.expires_at)[0];
    root.innerHTML='<div class="hfj-offer-recall"><span aria-hidden="true">🎟️</span><div><b>'+ (expiry?'Your offer is still running':'Your contact options') +'</b><p>'+(expiry?'Time remaining: <span data-recall-clock>'+clock(left(expiry))+'</span>':'This offer has ended. Regular prices apply.')+'</p></div><button type="button">'+(expiry?'See my offer ↗':'See contact options ↗')+'</button></div>';
    root.querySelector('button').onclick=()=>expiry?rescue(ctx,'price',null,{entry:source,tier:focus}).catch(showError):options(ctx,source).catch(showError);
    if(expiry){const box=root.firstElementChild,timer=setInterval(()=>{if(!box.isConnected){clearInterval(timer);return;}const n=left(expiry);box.querySelector('[data-recall-clock]').textContent=clock(n);if(!n){clearInterval(timer);recall(ctx,source,{quotes:{}});}},1000);}
    trialAfterExit(ctx,root).catch(()=>{});
  }
  function limitNote(d){return `<p class="hfj-note">You opened ${Number(d.limitN)||25} places with your pass. Buy a new pass or unlock this place on its own.</p>`;}
  async function options(ctx,entry){
    if(layer||busy)return;track('unlock_intent',{item_id:ctx.id,page:location.pathname});
    const e=await catalog(ctx);
    const lim=ctx.id?await listing(ctx).catch(()=>({})):{};
    const qs=['month','one','concierge'].map(t=>cheapest(e,t)).filter(Boolean),founding=qs.some(q=>q.founder_offer);
    if(founding)track('founder_offer_viewed',{item_id:ctx.id});
    const md=modal('A good place starts with a hello.',intro('MAKE YOUR NEXT MOVE',ctx.title)+(lim&&lim.limit?limitNote(lim):'')+(founding?costAnchor(ctx):'')+planGrid(qs,e)+planFooter()+'<p class="hfj-status" role="status"></p>',reason=>{
      if(!['close_button','escape','backdrop'].includes(reason))return;
      track('pricing_dismissed',{item_id:ctx.id,close_reason:reason,trigger:'plan_picker_close'});
      if(founding){session.set('hfj:trial-after-offer:'+ctx.id,true);return;}
      rescue(ctx,'dismiss',null,{automatic:true,stage:'pricing',entry,close_reason:reason}).catch(showError);
    },'plans');
    if(!md)return;track('pricing_viewed',{item_id:ctx.id,free_available:false,layout:'comparison_cards',offer_active:qs.some(q=>!!q.offer_id),offer_cycle:e.offer_state?.cycle});bindCards(md,e,ctx);
  }
  async function rescue(ctx,reason,order_id,opts={}){
    const current=await catalog(ctx);if(quoteList(current).some(q=>q.founder_offer)){session.set('hfj:trial-after-offer:'+ctx.id,true);if(!layer&&!busy)await options(ctx,opts.entry);return;}
    if(layer||busy)return;
    const cycle=session.get('hfj:offer-state')?.cycle_key||'undiscovered';let key='hfj:v9:auto-offer:'+cycle+':'+(opts.stage||'checkout')+':'+(opts.tier||'month');
    if(opts.automatic&&session.get(key)){recall(ctx,opts.entry);track('retention_offer_suppressed',{reason,stage:opts.stage,suppression:'already_shown'});return;}
    const revision=modalRevision;
    let e;
    try{e=await request('/api/offers/retain',{listing_id:ctx.id||'',reason,order_id,offer_tier:opts.tier||undefined});}
    catch(err){
      if(err.code==='payment_unresolved'&&err.order_id){storage.set('hfj:pending',{order_id:err.order_id,ctx});setTimeout(()=>recover().catch(showError),0);return;}
      track('retention_offer_error',{reason,status:err.status||'network'});
      if(opts.automatic){offerLoadFailed(ctx,opts.entry);return;}throw err;
    }
    if(layer||busy||modalRevision!==revision){track('retention_offer_suppressed',{reason,suppression:'user_moved_on'});return;}
    const focus=e.offer_tier||opts.tier||'month',offer=cheapest(e,focus);
    const qs=offer?.offer_id?[offer]:[];
    if(!qs.length){
      track('retention_offer_unavailable',{reason});
      if(opts.automatic){recall(ctx,opts.entry,e);return;}
      const md=modal('Your current options','<p>This offer has ended. Your regular contact options are available.</p><button class="hfj-btn primary" data-options>See contact options</button>');
      if(md)md.el.querySelector('[data-options]').onclick=()=>{md.close();options(ctx).catch(showError);};return;
    }
    key='hfj:v9:auto-offer:'+(e.offer_state?.cycle_key||cycle)+':'+(opts.stage||'checkout')+':'+focus;session.set('hfj:offer-tier:'+ctx.id,focus);recall(ctx,opts.entry,e);
    const heading=focus==='concierge'?'Your Concierge offer.':'Your All Access offer.';
    const secondary=focus==='month'&&e.concierge_available?'See Concierge offer':focus==='concierge'&&e.month_available?'See All Access offer':'';
    const md=modal(heading,offerHeader(qs,e)+'<div class="hfj-offer-scroll"><div class="hfj-focused-layout">'+offerVisual(ctx)+'<div class="hfj-offer-details">'+couponCard(qs[0],e)+'</div></div>'+offerFooter(focus==='concierge')+(secondary?`<button type="button" class="hfj-offer-secondary" data-offer-switch>${secondary} ↗</button>`:'')+'</div>',close_reason=>{if(!['plan_selected','offer_switch'].includes(close_reason)){track('retention_offer_dismissed',{reason,item_id:ctx.id,close_reason});session.set('hfj:trial-after-offer:'+ctx.id,true);recall(ctx,opts.entry,e);}},'offers');
    if(md){md.el.querySelector('.hfj-dialog').classList.add('hfj-focused-offer');md.el.querySelectorAll('.hfj-offer-photos img').forEach(im=>{
      const fit=()=>{if(!im.naturalWidth||!im.parentElement)return;im.style.flexGrow=im.naturalWidth/im.naturalHeight;const images=[...im.parentElement.querySelectorAll('img')];if(images.every(x=>x.complete&&x.naturalWidth))im.parentElement.style.aspectRatio=images.reduce((sum,x)=>sum+x.naturalWidth/x.naturalHeight,0);};
      im.onload=fit;im.onerror=()=>{const strip=im.parentElement;im.remove();const next=strip?.querySelector('img');if(next)next.dispatchEvent(new Event('load'));else strip?.remove();};if(im.complete)fit();
    });const change=md.el.querySelector('[data-offer-switch]');if(change){md.el.querySelector('.hfj-plan-grid').appendChild(change);change.onclick=()=>{if(!left(qs[0])){md.offerTick?.();return;}track('retention_offer_switched',{item_id:ctx.id,from_tier:focus});md.close('offer_switch');rescue(ctx,'price',null,{entry:opts.entry,tier:focus==='month'?'concierge':'month'}).catch(showError);};}}
    if(!md)return;if(opts.automatic)session.set(key,true);
    track('retention_offer_viewed',{reason,item_id:ctx.id,tiers:qs.map(q=>q.tier),automatic:!!opts.automatic,offer_cycle:e.offer_state?.cycle,stage:opts.stage,close_reason:opts.close_reason});
    bindCards(md,e,ctx);
  }
  function offerLoadFailed(ctx,entry,text='We could not load your offer. You can try again when you’re ready.'){
    const source=entry&&entry.isConnected?entry:[...document.querySelectorAll('[data-journey-id]')].find(x=>x.dataset.journeyId===ctx.id);
    const root=source?.querySelector('.hfj-exit')||document.querySelector('[data-retention-help]');if(!root)return;
    root.innerHTML=`<div class="hfj-offer-recall"><div><b>${esc(text)}</b></div><button type="button">Check my options</button></div>`;
    root.querySelector('button').onclick=()=>options(ctx,source).catch(showError);
  }
  let paymentCoverState=null;
  function paymentCover(show){
    if(show&&!paymentCoverState){paymentCoverState={overflow:document.body.style.overflow};document.body.classList.add('hfj-checkout-open');document.body.style.overflow='hidden';const cover=document.createElement('div');cover.className='hfj-payment-cover';cover.setAttribute('aria-hidden','true');document.body.appendChild(cover);}
    if(!show&&paymentCoverState){document.body.classList.remove('hfj-checkout-open');document.body.style.overflow=paymentCoverState.overflow;paymentCoverState=null;document.querySelector('.hfj-payment-cover')?.remove();}
  }
  function paymentNotice(show){let n=document.querySelector('[data-hfj-payment-notice]');if(!show){n?.remove();return;}if(!n){n=document.createElement('div');n.dataset.hfjPaymentNotice='';n.className='hfj-payment-notice';n.setAttribute('role','status');n.textContent='🔒 Opening secure payment…';document.body.appendChild(n);}}
  function showError(e){const md=modal('We could not finish that',`<p>${esc(e.message||'Please try again.')}</p><a class="hfj-btn" href="/app/">Back to places</a><a href="mailto:support@hiflatmate.com" target="_blank" rel="noopener">Ask support for help</a>`);return md;}
  async function freeFlow(ctx,explicit=false){
    if(explicit)session.set('hfj:free-intent',{id:ctx.id,at:Date.now()});
    const intent=session.get('hfj:free-intent');
    if(!intent||intent.id!==ctx.id||Date.now()-intent.at>1800000)return;
    if(freeInFlight.has(ctx.id))return;freeInFlight.add(ctx.id);
    try{
      const m=await me(true);if(!m.user){track('free_verification_required',{item_id:ctx.id,needs_phone:true,needs_login:true});login(ctx,'free');return;}
      const selected=document.querySelector('[data-journey-id="'+ctx.id+'"]'),saved=session.get('hfj:selection');
      if(selected)ctx=context(selected);else if(saved&&saved.id===ctx.id)ctx=saved;
      const f=await request('/api/free/status');
      if(f.used_listing===ctx.id){session.set('hfj:free-intent',null);cache.delete(ctx.id);if(selected)await mount(selected);return;}
      if(!f.enabled||!f.eligible){track('free_unlock_unavailable',{item_id:ctx.id,reason:f.used_listing?'already_used':'ineligible'});await options(ctx,selected);return;}
      if(f.needs_phone){track('free_verification_required',{item_id:ctx.id,needs_phone:true});login(ctx,'free',true);return;}
      const buttons=document.querySelectorAll('[data-hfj-free]');buttons.forEach(b=>{b.disabled=true;b.textContent='Unlocking…';});
      track('free_unlock_started',{item_id:ctx.id});
      try{const j=await request('/api/free/claim',{listing_id:ctx.id});session.set('hfj:free-intent',null);track('free_unlock_completed',{item_id:ctx.id,plan:'free'});await finish(j,ctx);}
      catch(err){track('free_unlock_error',{item_id:ctx.id,reason:err.status||'network'});throw err;}
      finally{buttons.forEach(b=>{b.disabled=false;b.textContent='Unlock details for free';});}
    }finally{freeInFlight.delete(ctx.id);}
  }
  async function razorpay(){if(window.Razorpay)return;await new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='https://checkout.razorpay.com/v1/checkout.js';s.onload=resolve;s.onerror=()=>reject(new Error('Payment window could not load. Please try again.'));document.head.appendChild(s);});}
  async function begin(plan,ctx,direct,selected){
    if(busy||recovering)return;busy=true;let order;
    try{const m=await me(true);track('unlock_click',{item_id:ctx.id,plan,value:selected?selected.amount/100:PLANS[plan]?.[1],logged_in:!!m.user});
    if(!m.user){paymentNotice(false);busy=false;session.set('hfj:resume',{plan,id:ctx.id,title:ctx.title,label:ctx.label,selected,at:Date.now()});login(ctx,'resume');return;}
    const previous=storage.get('hfj:pending');if(previous){
      try{const state=await request('/api/pay/status/'+encodeURIComponent(previous.order_id));if(state.status==='unpaid'||state.status==='refunded')storage.del('hfj:pending');else{busy=false;await recover();return;}}catch(e){if(e.status===404)storage.del('hfj:pending');else throw e;}
    }
    const e=await catalog(ctx),tier=plan==='up_all'||plan.startsWith('month')?'month':plan.includes('concierge')?'concierge':'one',q=selected?.offer_id?e.quotes[plan]:cheapest(e,tier);
    if(!q)throw new Error('That plan is not currently available. Open contact options to see your current access.');
    if(selected&&(q.amount>selected.amount||(selected.offer_id&&(selected.amount!==q.amount||selected.offer_id!==q.offer_id))))throw new Error('Your offer has changed. Open contact options and review the current price.');
    plan=q.plan;track('checkout_terms_presented',{plan,value:q.amount/100,policy:q.policy_version});paymentNotice(true);
    await razorpay();order=await request('/api/pay/order',{plan,listing_id:ctx.id||null,expected_amount:q.amount,offer_id:q.offer_id,pricing_version:q.pricing_version});const pending={order_id:order.order_id,ctx,plan,at:Date.now(),checkout_opened:false};storage.set('hfj:pending',pending);
      const t=(n,p)=>track(n,Object.assign({item_id:ctx.id,plan,transaction_id:order.order_id,value:order.amount/100,currency:'INR',acquisition_cohort:order.quote?.acquisition_cohort},p||{}));
      let verifying=false,dismissed=false,expiryTimer;
      const stop=()=>{clearInterval(expiryTimer);document.removeEventListener('visibilitychange',checkExpiry);window.removeEventListener('focus',checkExpiry);paymentCover(false);};
      const dismiss=()=>{if(dismissed)return;dismissed=true;stop();busy=false;if(!verifying){t('payment_dismissed');recover(true).catch(showError);}};
      const deadline=order.quote||q;
      const checkExpiry=()=>{if(deadline.offer_id&&!left(deadline)&&!verifying&&!dismissed){t('checkout_offer_expired');try{checkout.close();}catch(e){t('payment_error',{step:'checkout_close'});}finally{dismiss();}}};
      const checkout=new Razorpay({key:order.key_id,amount:order.amount,currency:'INR',name:'HiFlatmate',description:order.description,order_id:order.order_id,prefill:order.prefill,hidden:{contact:true,email:true},...(q.offer_id?{timeout:Math.max(1,left(order.quote||q))}:q.founder_offer?{timeout:1800}:{}),theme:{color:'#d7899c'},
        modal:{backdropclose:false,ondismiss:dismiss},
        handler:async response=>{verifying=true;stop();try{await request('/api/pay/verify',response);busy=false;if(layer?.dataset.hfjPaymentOrder===order.order_id)layer.querySelector('.hfj-x').click();await recover(false,true);}catch(e){t('payment_error',{step:'verification'});busy=false;await recover(false,true).catch(showError);}finally{busy=false;}}});
      checkout.on('fault.close',dismiss);
      checkout.on('payment.failed',r=>t('payment_failed',{code:r&&r.error&&r.error.code}));paymentNotice(false);if(q.offer_id&&!left(deadline)){busy=false;await recover(true);return;}paymentCover(true);t('begin_checkout');checkout.open();pending.checkout_opened=true;storage.set('hfj:pending',pending);if(q.offer_id&&!dismissed&&!verifying){expiryTimer=setInterval(checkExpiry,1000);document.addEventListener('visibilitychange',checkExpiry);window.addEventListener('focus',checkExpiry);}
    }catch(e){paymentNotice(false);paymentCover(false);busy=false;track('payment_error',{item_id:ctx.id,plan,step:order?'checkout':'order',reason:e.status||'network'});throw e;}
  }
  let recovering=false;
  async function recover(cancelled,manual=false){
    const pending=storage.get('hfj:pending');if(recovering||layer||busy||!pending)return;
    if(!cancelled&&!manual&&(storage.get('hfj:recovery-dismissed:'+pending.order_id)||!pending.checkout_opened||!pending.at||Date.now()-pending.at>3600000))return;
    recovering=true;const recoveryMeta={plan:pending.plan,trigger:cancelled?'after_checkout_exit':'resume',transaction_id:pending.order_id};track('payment_recovery_started',recoveryMeta);
    const quiet=()=>{storage.set('hfj:recovery-dismissed:'+pending.order_id,Date.now());};
    try{const j=await request('/api/pay/status/'+encodeURIComponent(pending.order_id));track('payment_recovery_status',Object.assign({},recoveryMeta,{status:j.status,access_ready:!!j.ok}));
      if(j.listing_id&&!pending.ctx.id)pending.ctx.id=j.listing_id;
      if(j.ok){storage.del('hfj:pending');track('purchase',{transaction_id:j.order_id,plan:j.plan,item_id:j.listing_id,value:j.amount/100,currency:'INR',acquisition_cohort:j.acquisition_cohort});await finish(j,pending.ctx);return;}
      if(j.status==='unpaid'){
        storage.del('hfj:pending');quiet();
        const e=await catalog(pending.ctx),founding=quoteList(e).some(q=>q.founder_offer);
        if(cancelled&&!founding){await rescue(pending.ctx,'checkout',pending.order_id,{automatic:true,stage:'checkout',tier:pending.plan?.includes('concierge')?'concierge':'month'});return;}
        const md=modal('Your payment did not finish','<p>No completed payment was found. You can keep browsing or review your plans.</p><button class="hfj-btn primary" type="button" data-retry>Review plans</button>',quiet);
        if(md)md.el.querySelector('[data-retry]').onclick=()=>{md.close();options(pending.ctx).catch(showError);};return;
      }
      if(j.status==='refunded'){storage.del('hfj:pending');quiet();return;}
      const md=modal('Checking your payment','<p>If money has left your account, please avoid paying again. We will confirm access when the payment is verified.</p><button class="hfj-btn primary" type="button" data-recheck>Check payment status</button><p class="hfj-status" role="status"></p>',quiet);
      if(md){md.el.dataset.hfjPaymentOrder=pending.order_id;md.el.querySelector('[data-recheck]').onclick=()=>{md.close();recover(false,true).catch(showError);};}
    }catch(e){track('payment_recovery_error',Object.assign({},recoveryMeta,{status:typeof e.status==='number'?e.status:'network'}));if(e.status===404){storage.del('hfj:pending');quiet();}else if(manual&&e.status!==401)showError(e);}finally{recovering=false;}
  }
  async function finish(j,ctx){
    refresh();track('access_confirmed',{item_id:ctx.id,plan:j.plan,transaction_id:j.order_id||undefined,acquisition_cohort:j.acquisition_cohort});
    const expiry=j.expires_at?new Date(j.expires_at*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'}):'';
    const md=modal(j.plan==='free'?'Your free unlock is ready':'You’re in!',`<div class="hfj-success" aria-hidden="true">✓</div><p><b>${esc(j.label||PLANS[j.plan][0])} is active.</b></p><p>${j.plan==='free'||j.plan==='one'||j.plan==='one_x'?'This place’s contact is ready.':'Your pass is active, including new places added during your access.'}</p>${expiry?`<p class="hfj-note">Access until ${esc(expiry)}.</p>`:''}${j.order_id?`<p class="hfj-note">Order: ${esc(j.order_id)}</p>`:''}${j.brief?'<button class="hfj-btn primary" type="button" data-next>Tell us what you need</button>':ctx.id?'<button class="hfj-btn primary" type="button" data-next>Contact this flatmate</button>':'<a class="hfj-btn primary" href="/app/">Explore your unlocked places</a>'}${j.plan==='free'?'<p class="hfj-note">Your free unlock is saved to your account.</p>':'<p class="hfj-note">You can find paid orders in your account.</p>'+founderCall(j.order_id)}`);
    if(md){track(j.plan==='free'?'free_success_viewed':'payment_success_viewed',{item_id:ctx.id,plan:j.plan});const next=md.el.querySelector('[data-next]');if(next)next.onclick=async()=>{md.close();if(j.brief){brief(j.order_id).catch(showError);}else{const el=document.querySelector('[data-journey-id="'+ctx.id+'"]');if(el){await mount(el);el.scrollIntoView({behavior:'smooth',block:'center'});const a=el.querySelector('.primary');if(a)a.focus();}else location.href='/app/?open='+encodeURIComponent(ctx.id);}};
      if((j.plan==='one'||j.plan==='one_x')&&window.hfOffers){const up=document.createElement('button');up.type='button';up.className='hfj-btn';up.textContent='See your All Access upgrade price';up.onclick=()=>{md.close();hfOffers.paid(j.plan,0,p=>begin(p,ctx,true).catch(showError));};md.el.querySelector('.hfj-dialog').appendChild(up);}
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
    // owner, 8 Dec 2026: every answer gets a next step
    if(outcome==='spoke'){const md=modal('Good luck with this place','<p>Confirm the rent, the deposit and a viewing time with them. Never pay a deposit before you see the place.</p><a class="hfj-btn" href="'+esc(similarHref(ctx,false))+'">See similar places</a>');if(md)track('next_step_viewed',{item_id:ctx.id,outcome});return;}
    if(outcome==='waiting'){
      const paid=(await me().catch(()=>({}))).has_paid;
      const md=modal('While you wait','<p>Posters can take time to reply, and rooms get many messages. Contact 2 or 3 more places now for a faster answer.</p><a class="hfj-btn primary" href="'+esc(similarHref(ctx,false))+'">See similar places</a>'+(paid?'':'<button type="button" class="hfj-btn" data-hfj-more>See plans to contact more places</button>'));
      if(md){track('next_step_viewed',{item_id:ctx.id,outcome});const b=md.el.querySelector('[data-hfj-more]');if(b){b.onclick=()=>{md.close();track('more_places_clicked',{item_id:ctx.id,stage:'waiting'});options(ctx).catch(showError);};catalog(ctx).then(e=>{const q=cheapest(e,'month');if(q&&b.isConnected)b.textContent='Unlock up to 25 places for '+rupees(q.amount);}).catch(()=>{});}}
      return;}
    const text=outcome==='not_suitable'?'Let’s find a closer match.':'Thank you for telling us. We’ve saved your report so we can review this place.';
    const md=modal(outcome==='not_suitable'?'Find a better fit':'Let’s help you find another place',`<p>${text}</p><a class="hfj-btn primary" href="${esc(similarHref(ctx,true))}">See similar places you can call</a><a class="hfj-btn" href="/app/?alert=1">Get new matches by email</a><a href="mailto:support@hiflatmate.com?body=${encodeURIComponent('Hi HiFlatmate, I need help with place '+ctx.id+'. '+OUTCOMES[outcome]+'.')}" target="_blank" rel="noopener">Ask support for help</a><p class="hfj-note"><a href="/refund/" target="_blank">Refund policy</a></p>`);
    // Owner, 8 Dec 2026: "taken" and "not suitable" also show the plan as a second button. A report about our data
    // (contact did not work, post unavailable) gets help only, never a paid offer.
    if(md&&['already_taken','not_suitable'].includes(outcome)&&!(await me().catch(()=>({}))).has_paid){
      const b=document.createElement('button');b.type='button';b.className='hfj-btn';b.textContent='See plans to contact more places';
      b.onclick=()=>{md.close();track('more_places_clicked',{item_id:ctx.id,stage:outcome});options(ctx).catch(showError);};
      md.el.querySelector('.hfj-btn.primary')?.after(b);
      catalog(ctx).then(e=>{const q=cheapest(e,'month');if(q&&b.isConnected)b.textContent='Unlock up to 25 places for '+rupees(q.amount);}).catch(()=>{});
    }
    if(md)track('next_step_viewed',{item_id:ctx.id,outcome});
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
  async function receipts(el){try{const j=await request('/api/orders');el.innerHTML='<h3>Your paid orders</h3>'+(!j.orders.length?'<p class="hfj-note">No paid orders yet.</p>':j.orders.map(r=>`<div class="hfj-feedback"><b>${esc(r.label)}</b> · ${rupees(r.amount)}${r.status==='refunded'?' · Refunded':''}<br><small>Order ${esc(r.order_id)}<br>Access until ${esc(new Date(r.expires_at*1000).toLocaleDateString('en-IN'))}</small><p class="hfj-note">${esc(r.policy.summary)}</p>${r.status==='paid'?founderCall(r.order_id):''}${r.plan.includes('concierge')&&r.status!=='refunded'?`<p><button type="button" data-service="${esc(r.order_id)}">Your expert, brief and progress</button></p>`:''}</div>`).join(''));el.querySelectorAll('[data-service]').forEach(b=>b.onclick=()=>service(b.dataset.service).catch(showError));}catch(e){el.innerHTML='<p class="hfj-note">Sign in to see your paid orders.</p>';}}
  async function assistedOffer(ctx){const e=await catalog(ctx),q=cheapest(e,'concierge');if(!q){showError(new Error('Concierge is unavailable, or you already have a Concierge order. Check your account or ask support.'));return;}const md=modal('Your search, with a person beside you',intro('PERSONAL SUPPORT','Tell us what you need. Your representative helps you move from searching to viewing.')+planGrid([q],e)+planFooter(),null,'plans');if(md){track('assisted_offer_viewed');bindCards(md,e,ctx);}}
  async function upgrade(ctx){const e=await catalog(ctx),q=cheapest(e,'month');if(!q)return;const md=modal('Keep more options open',intro('KEEP YOUR OPTIONS OPEN','Your eligible Single payment is credited. This upgrade is optional.')+planGrid([q],e)+planFooter(),null,'plans');if(md){bindCards(md,e,ctx);}}
  const date=n=>n?new Date(n*1000).toLocaleString('en-IN',{day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit'}):'Not started';
  async function brief(oid){
    const j=await request('/api/concierge/service'+(oid?'?order_id='+encodeURIComponent(oid):'')),v=j.brief||{};
    const input=(k,label,type='text')=>`<label>${label}<input class="ph-no-capture" data-clarity-mask="true" name="${k}" type="${type}" value="${esc(v[k]||'')}" maxlength="200" required></label>`;
    const md=modal('Tell your expert what you need',`<p>Tell your expert what you like so they can start checking matches. Your 48-hour shortlist and 7-day guarantee clock start at the first complete submission. Later edits do not restart them.</p><form data-brief-form class="hfj-form ph-no-capture" data-clarity-mask="true">${input('areas','Preferred Bangalore areas')}${input('budget','Maximum monthly rent (₹)','number')}${input('move_in','Move-in date or timeframe')}${input('kind','Room, whole flat or PG')}${input('phone','Your mobile number','tel')}${input('callback_window','Best callback time, including date')}<label>Office / college (optional)<input name="office" value="${esc(v.office||'')}" maxlength="200"></label><label>Other needs: deposit, food, pets (optional)<textarea name="notes" maxlength="400">${esc(v.notes||'')}</textarea></label><button class="hfj-btn primary" type="submit">Send my brief to the team</button><p class="hfj-status" role="status"></p></form>`);
    if(md)md.el.querySelector('form').onsubmit=async ev=>{ev.preventDefault();const f=ev.target,b=f.querySelector('button');b.disabled=true;try{await request('/api/concierge/brief',Object.assign(Object.fromEntries(new FormData(f)),{order_id:j.order_id}));track('concierge_brief_sent',{fields:new FormData(f).size});md.close();await service(j.order_id);}catch(e){msg(md.el,e.message,true);b.disabled=false;}};
  }
  async function service(oid){const j=await request('/api/concierge/service'+(oid?'?order_id='+encodeURIComponent(oid):''));const matches=[...new Map(j.events.filter(e=>e.kind==='lead_verified'&&e.listing_id).map(e=>[e.listing_id,e])).values()];const md=modal('Your Concierge search',`<div class="hfj-premium hfj-panel"><h3>${j.representative?'Your representative: '+esc(j.representative):'Your personal representative'}</h3><p>${j.brief_at?'The team has your brief. '+(j.representative?'Your representative will contact you.':'We are assigning your representative.'):'Send your brief so we can call you and begin your search.'}</p>${j.callback_window?`<p>Preferred callback: ${esc(j.callback_window)}</p>`:''}</div>${matches.length?'<h3>Your availability-checked matches</h3>'+matches.map((e,i)=>`<a class="hfj-btn" href="/app/?open=${encodeURIComponent(e.listing_id)}">Open availability-checked match ${i+1}</a>`).join(''):''}<ol class="hfj-milestones"><li>${j.brief_at?'✓':'○'} Brief received ${j.brief_at?esc(date(j.brief_at)):''}</li><li>${j.representative?'✓':'○'} Personal representative ${esc(j.representative||'awaiting assignment')}</li><li>${j.verified_match?'✓':'○'} Availability-checked match fits your agreed requirements</li><li>${j.viewing_arranged?'✓':'○'} Viewing slot confirmed with you and the poster</li></ol>${j.brief_at?`<p>Shortlist due: ${esc(date(j.shortlist_due))}<br>Guarantee deadline: ${esc(date(j.deadline))}</p>`:''}<p class="hfj-note">${esc(j.policy.summary)}</p>${j.events.length?'<details><summary>Updates from your representative</summary>'+j.events.map(e=>`<p>${esc(e.kind==='lead_verified'?'Availability-checked match':e.kind.replaceAll('_',' '))} · ${esc(date(e.at))}${e.scheduled_at?'<br>Viewing: '+esc(date(e.scheduled_at)):''}<br>${esc(e.note||'')}</p>`).join('')+'</details>':''}<button type="button" class="hfj-btn primary" data-edit>${j.brief_at?'Update my brief':'Complete my brief'}</button>${j.refund_requested_at?'<p role="status">Your guarantee refund request is recorded. Support will review it; no refund has been issued yet.</p>':j.refund_eligible?'<button class="hfj-btn" data-refund>Request my Concierge guarantee refund</button>':''}<a class="hfj-btn" href="mailto:support@hiflatmate.com" target="_blank" rel="noopener">Speak to the team</a><p class="hfj-note">If a milestone is wrong or a poster cancels, tell support. You can request a review at any time.</p><p class="hfj-status" role="status"></p>`);if(!md)return;track('assisted_progress_viewed',{brief_complete:!!j.brief_at,refund_eligible:j.refund_eligible});md.el.querySelector('[data-edit]').onclick=()=>{md.close();brief(j.order_id).catch(showError);};const b=md.el.querySelector('[data-refund]');if(b)b.onclick=async()=>{b.disabled=true;try{await request('/api/concierge/refund-request',{order_id:j.order_id});track('assisted_refund_request_submitted');md.close();service(j.order_id).catch(showError);}catch(e){msg(md.el,e.message,true);b.disabled=false;}};}
  function boot(){scan();new MutationObserver(()=>{scan();document.querySelectorAll('[data-hfj-orders]').forEach(el=>{if(!seenNodes.has(el)){seenNodes.add(el);receipts(el);}});}).observe(document.body,{childList:true,subtree:true});const u=new URL(location.href),ctx={id:u.searchParams.get('open')||document.querySelector('[data-place]')?.dataset.place||'',title:document.title.split('|')[0].trim(),label:'Contact the flatmate'};
    if(u.searchParams.has('payment')){const oid=u.searchParams.get('payment');storage.set('hfj:pending',{order_id:oid,ctx,at:Date.now(),checkout_opened:true});u.searchParams.delete('payment');history.replaceState(history.state,'',u.pathname+u.search+u.hash);me().then(m=>{if(!m.user)login(ctx,'recover');else recover(false,true).catch(showError);});}
    else if(u.searchParams.has('free')){u.searchParams.delete('free');history.replaceState(history.state,'',u.pathname+u.search+u.hash);freeFlow(ctx).catch(showError);}
    else if(u.searchParams.has('resume')){u.searchParams.delete('resume');history.replaceState(history.state,'',u.pathname+u.search+u.hash);const p=session.get('hfj:resume');if(p&&Date.now()-p.at<3600000){session.set('hfj:resume',null);begin(p.plan,p,false,p.selected).catch(showError);}}
    else if(!u.searchParams.has('service')&&!u.searchParams.has('brief'))recover().catch(()=>{});
    if(u.searchParams.has('service')){u.searchParams.delete('service');history.replaceState(history.state,'',u.pathname+u.search+u.hash);me().then(m=>{if(m.user)service().catch(showError);else login(ctx,'service');});}
    if(u.searchParams.has('brief')){u.searchParams.delete('brief');history.replaceState(history.state,'',u.pathname+u.search+u.hash);me().then(m=>{if(m.user)brief().catch(showError);});}
    setTimeout(maybeFeedback,16000);
  }
  window.hfJourney={costAnchor,options,begin:(p,c,q)=>begin(p,c,false,q).catch(showError),refresh,contactHTML,receipts,scan,rescue:(c,r,o)=>rescue(c,r,o).catch(showError),assistedOffer:(c)=>assistedOffer(c||{id:'',title:'Your search'}).catch(showError),upgrade:(c)=>upgrade(c||{id:'',title:'Your search'}).catch(showError),brief:(o)=>brief(o).catch(showError),service:(o)=>service(o).catch(showError)};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
