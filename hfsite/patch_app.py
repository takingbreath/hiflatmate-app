"""Turn the sample list page into the logged-in app page (/app/)."""
p = 'app.tpl.html'
t = open(p).read()
def R(a, b, count=1):
    global t
    assert a in t, 'MISSING: ' + a[:90]
    t = t.replace(a, b, count)

# ---------- data paths and removed full text ----------
R("<img src=\"p/${p}\"", "<img src=\"/p/${p}\"")
R("<img class=\"th\" src=\"p/${r.photos[0]}\"", "<img class=\"th\" src=\"/p/${r.photos[0]}\"")
R("<source srcset=\"g/${g.key}.jpg\"", "<source srcset=\"https://media.giphy.com/media/${g.id}/480w_s.jpg\"")
R("<img src=\"g/${g.key}.webp\"", "<img src=\"https://media.giphy.com/media/${g.id}/giphy.webp\"")
R("(TEXTS&&TEXTS[r.id])||''", "''")
R("function loadTexts(){ if(TEXTS||textsP) return; textsP=fetch('texts.json').then(r=>r.json()).then(j=>{ TEXTS=j; update(); }).catch(()=>{ textsP=null; }); }", "function loadTexts(){}")

# ---------- interest: Facebook reactions + comments + saves on HiFlatmate ----------
R("const heat=r=>(r.cc||0)*2+(r.rc||0);", "let ME=null, ENT=[], ALERTS=[], STATS={saves:{},views7:{}}, LOCK={};\nconst base=r=>(r.cc||0)+(r.rc||0);\nconst interested=r=>base(r)+((STATS.saves||{})[r.id]||0);\nconst heat=r=>interested(r);")
R("return Math.max(6, v[Math.floor(v.length*0.15)]||0); })();", "return Math.max(5, v[Math.floor(v.length*0.15)]||0); })();")
R("const v=DATA.filter(r=>OFFER.has(r.kind)&&!HIDE.has(r.id)).map(heat)", "const v=DATA.filter(r=>OFFER.has(r.kind)&&!HIDE.has(r.id)).map(base)")
R("function interest(r){ const c=r.cc||0, x=r.rc||0; return [c?c+(c===1?' comment':' comments'):null, x?x+(x===1?' reaction':' reactions'):null].filter(Boolean).join(' and '); }",
  "function interest(r){ const n=interested(r); return n?`${n} ${n===1?'person':'people'} interested`:''; }")
R("`<span class=\"hot\">🔥 Lots of interest</span>`", "`<span class=\"hot\">🔥 In demand</span>`")

# ---------- state: near a place, deposit, prompt ----------
R("const S={limit:PAGE,", "const S={near:null,radius:5,dep:0,ai:'',limit:PAGE,")
R("const byDate=()=>", """const RAD=Math.PI/180; function km(a,b,c,d){ const x=Math.sin((c-a)*RAD/2)**2+Math.cos(a*RAD)*Math.cos(c*RAD)*Math.sin((d-b)*RAD/2)**2; return 12742*Math.asin(Math.sqrt(x)); }
const distTo=r=>S.near&&r.lat!=null?km(r.lat,r.lng,S.near.lat,S.near.lng):null;
const DEPOSITS=[[0,'Any deposit'],[25000,'₹25k'],[50000,'₹50k'],[100000,'₹1L'],[200000,'₹2L']];
const POPULAR=['Manyata Tech Park','Embassy Tech Village','Bagmane Tech Park','International Tech Park Bangalore','RMZ Ecospace','Embassy Golf Links Business Park','Global Technology Park Bellandur','Electronic City Phase 1','Prestige Tech Park','Christ University','Indian Institute of Science','Kempegowda International Airport'];
const byDate=()=>""")
R("  if(skip!=='max'&&S.max&&!(r.rent&&r.rent<=S.max)) return false;",
  "  if(skip!=='max'&&S.max&&!(r.rent&&r.rent<=S.max)) return false;\n  if(skip!=='dep'&&S.dep&&!(r.depositAmt&&r.depositAmt<=S.dep)) return false;\n  if(skip!=='near'&&S.near){ const d=distTo(r); if(d==null||d>S.radius) return false; }")
R("l.sort((a,b)=>S.sort==='hot'?", "l.sort((a,b)=>S.sort==='near'?((distTo(a)??1e9)-(distTo(b)??1e9)):S.sort==='hot'?")
R("const moreCount=()=>S.kinds.size+S.bhk.size+S.homes.size+S.vibes.size+S.must.size;", "const moreCount=()=>S.kinds.size+S.bhk.size+S.homes.size+S.vibes.size+S.must.size+(S.dep?1:0);")

# ---------- card: metro, distance, people interested ----------
R("${metaLine(r)}${r.quote?`<p class=\"quote\">“${esc(r.quote)}”</p>`:''}</div></article>`;",
  "${metaLine(r)}${extraLine(r)}${r.quote?`<p class=\"quote\">“${esc(r.quote)}”</p>`:''}</div></article>`;")
R("const rentHTML=", """function extraLine(r){ const parts=[]; const d=distTo(r); if(d!=null) parts.push(`<span class="dist">${ic('briefcase','s')}${d.toFixed(1)} km from ${esc(S.near.name)}</span>`); if(r.metro) parts.push(`<span>🚇 ${r.metroKm} km to ${esc(r.metro)} metro</span>`); const n=interested(r); if(n) parts.push(`<span class="intr">👀 ${n} ${n===1?'person':'people'} interested</span>`); return parts.length?`<div class="extra">${parts.join('')}</div>`:''; }
const rentHTML=""")

# ---------- header: prompt bar, account ----------
R("""<label class="search">${ic('magnifying-glass')}<input id="q" type="search" placeholder="Search a society, street or word" autocomplete="off" aria-label="Search"></label>""",
  """<form class="search prompt" id="promptf" role="search">${ic('sparkle')}<input id="q" type="search" placeholder="Try: 2BHK near Manyata under 30k" autocomplete="off" aria-label="Describe the place you want"><button class="go" type="submit">Search</button></form>""")
R("<span id=\"r-save\"></span></div></header>", "<span id=\"r-save\"></span><button class=\"acct\" data-act=\"acct\" id=\"r-acct\" aria-label=\"Your account\"></button></div></header>")
R("<main class=\"gut\"><div class=\"wrap\"><div class=\"rhead\" id=\"r-head\"></div>", "<main class=\"gut\"><div class=\"wrap\"><div id=\"r-ai\"></div><div class=\"rhead\" id=\"r-head\"></div>")

# ---------- pills and panels ----------
R("const by=DATES.find(d=>d[0]===S.by)[1],", "const by=(DATES.find(d=>d[0]===S.by)||[,dShort(S.by)])[1],")
R("bud=S.max?'Up to '+kfmt(S.max):'Any budget',", "bud=S.max?'Up to '+kfmt(S.max)+(S.dep?' · dep. '+kfmt(S.dep):''):(S.dep?'Deposit up to '+kfmt(S.dep):'Any budget'),")
R("+q('budget','currency-inr',bud,S.max>0)+q('who','users-three',fr,S.forG!=='any')+",
  "+q('budget','currency-inr',bud,S.max>0||S.dep>0)+q('who','users-three',fr,S.forG!=='any')+q('near','briefcase',S.near?S.radius+' km of '+S.near.name:'Office or college',!!S.near,'Near')+")
R("""  if(S.panel==='budget') return `<h3>Highest rent per month</h3><div class="opts">${BUDGETS.map(([v,l])=>opt('max',v,v?'Up to '+l:l,S.max===v,v?cnt('max',r=>r.rent&&r.rent<=v):null)).join('')}</div>`;""",
  """  if(S.panel==='budget') return budgetHTML();
  if(S.panel==='near') return nearHTML();""")
R("function update(){", """function budgetHTML(){ return `<h3>Highest rent per month</h3><div class="opts">${BUDGETS.map(([v,l])=>opt('max',v,v?'Up to '+l:l,S.max===v,v?cnt('max',r=>r.rent&&r.rent<=v):null)).join('')}</div><h3>Highest deposit</h3><div class="opts">${DEPOSITS.map(([v,l])=>opt('dep',v,v?'Up to '+l:l,S.dep===v,v?cnt('dep',r=>r.depositAmt&&r.depositAmt<=v):null)).join('')}</div>`; }
function nearHTML(){ return `<h3>Where do you go every day? We sort places by distance from it.</h3><form class="nearf" id="nearf"><input id="nearq" placeholder="Office, college or metro station" value="${S.near?esc(S.near.name):''}" autocomplete="off"><button class="btn" type="submit">Set place</button></form><div class="opts">${POPULAR.map(p=>opt('nearp',p,esc(p),S.near&&S.near.name===p)).join('')}</div><h3>Within</h3><div class="opts">${[2,5,10,15].map(k=>opt('radius',k,k+' km',S.radius===k,S.near?cnt('near',r=>r.lat!=null&&km(r.lat,r.lng,S.near.lat,S.near.lng)<=k):null)).join('')}${S.near?`<button class="opt" data-act="nearclear">Clear place</button>`:''}</div><p class="note">Distances are straight-line and use the area or society in the post, so they are approximate.</p>`; }
async function setNear(q){ q=String(q||'').trim(); if(!q) return; const key=q.toLowerCase(); let hit=Object.entries(PLACES).find(([n])=>n.toLowerCase()===key)||Object.entries(PLACES).find(([n])=>key.length>3&&n.toLowerCase().includes(key)); let pl=hit?{name:hit[0],lat:hit[1][0],lng:hit[1][1]}:null; if(!pl){ try{ const j=await (await fetch('/api/geocode?q='+encodeURIComponent(q))).json(); pl=j.place; }catch(e){} } if(!pl){ toast('We could not find that place. Try a nearby landmark or area.'); return; } S.near=pl; if(S.sort==='best') S.sort='near'; S.panel=null; update(); }
function update(){""")
R("${[['best','Best match'],['hot','Most interest'],", "${[['best','Best match'],...(S.near?[['near','Nearest to '+S.near.name]]:[]),['hot','Most interest'],")
R("<div class=\"vseg\" role=\"group\" aria-label=\"View\">", "<button class=\"btn alertb\" data-act=\"alert\">🔔 Alert me</button><div class=\"vseg\" role=\"group\" aria-label=\"View\">")

# ---------- more filters holds every filter ----------
R("""  return `<div class="fs"><h4>Type of place</h4>""", """  return `<div class="fs"><h4>Move in by</h4><div class="opts">${DATES.map(([v,l])=>opt('by',v,v==='now'?'Available today':v==='any'?l:'By '+l,S.by===v)).join('')}</div></div>
  <div class="fs"><h4>Area</h4><div class="opts">${opt('area','','Any area',S.areas.size===0)}${[...new Set(DATA.filter(r=>OFFER.has(r.kind)&&r.loc&&!HIDE.has(r.id)).map(r=>r.loc))].map(x=>[x,cnt('area',r=>r.loc===x)]).sort((a,b)=>b[1]-a[1]).map(([x,c])=>opt('area',x,esc(x),S.areas.has(x),c)).join('')}</div></div>
  <div class="fs">${budgetHTML().replace(/<h3>/g,'<h4>').replace(/<\\/h3>/g,'</h4>')}</div>
  <div class="fs"><h4>Who is it for</h4><div class="opts">${[['any','Anyone'],['Female','Women'],['Male','Men']].map(([v,l])=>opt('for',v,l,S.forG===v)).join('')}</div></div>
  <div class="fs"><h4>Near your office or college</h4>${nearHTML().replace(/<h3>/g,'<p class="hint">').replace(/<\\/h3>/g,'</p>')}</div>
  <div class="fs"><h4>Type of place</h4>""")
R("""<div class="fs"><h4>Must-haves</h4><p class="hint">Only places whose post says so.</p>${row('must',MUST.map(m=>[m,(TAG_I[m]?ic(TAG_I[m],'s'):'')+m]),v=>S.must.has(v),v=>cnt('must',r=>has(r,v)))}</div>`;""",
  """<div class="fs"><h4>Must-haves</h4><p class="hint">Only places whose post says so.</p>${row('must',MUST.map(m=>[m,(TAG_I[m]?ic(TAG_I[m],'s'):'')+m]),v=>S.must.has(v),v=>cnt('must',r=>has(r,v)))}</div>
  <div class="fs"><h4>Sort by</h4>${row('sortp',[['best','Best match'],...(S.near?[['near','Nearest']]:[]),['hot','Most interest'],['new','Newest'],['soon','Move-in soonest'],['rent','Lowest rent']],v=>S.sort===v)}</div>`;""")

# ---------- detail: interest, metro, distance, paywall ----------
R("const more=[['BHK',r.bhk],['Rent as posted',r.rentText],['Maintenance',r.maint===0?'Included':r.maint?inr(r.maint):null],['Balcony',r.balcony?'Yes':null],['Nearby',r.near],['Posted',ago(r.posted)+' by '+r.poster]].filter(x=>x[1]);",
  "const more=[['BHK',r.bhk],['Rent as posted',r.rentText],['Maintenance',r.maint===0?'Included':r.maint?inr(r.maint):null],['Balcony',r.balcony?'Yes':null],['Nearby',r.near],['Nearest metro',r.metro?`${r.metro} (${r.metroKm} km, approx.)`:null],['Posted',ago(r.posted)]].filter(x=>x[1]);\n  const L=LOCK[r.id], open=L&&L.link, d=distTo(r);")
R("const addr=r.society&&!(r.area||'').toLowerCase().includes(r.society.toLowerCase())?r.society+', '+(r.area||r.loc||''):(r.area||r.loc||'');",
  "const LL=LOCK[r.id]||{}; const addr=LL.link?(LL.society&&!(LL.area||'').toLowerCase().includes(LL.society.toLowerCase())?LL.society+', '+(LL.area||r.loc||''):(LL.area||r.loc||'')):(r.loc||'Bangalore')+' · exact society after unlock';")
R("""${interest(r)?`<div class="interest">${heat(r)>=HOT?'🔥 ':''}${interest(r)} on Facebook · posted ${ago(r.posted)}</div>`:`<div class="interest">Posted ${ago(r.posted)}</div>`}</div>""",
  """<div class="interest">${heat(r)>=HOT?'🔥 In demand · ':''}${interest(r)?interest(r)+' · ':''}posted ${ago(r.posted)}${r.metro?` · 🚇 ${r.metroKm} km to ${esc(r.metro)} metro`:''}${d!=null?` · ${d.toFixed(1)} km from ${esc(S.near.name)}`:''}</div></div>""")
R("""    <details><summary>${ic('caret-right','s')}More details and the full post</summary><dl class="facts">${more.map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl><div class="posttext">${TEXTS?esc(TEXTS[r.id]||''):'Loading the post…'}</div></details>""",
  """    ${offer?lockBlock(r):''}
    <details><summary>${ic('caret-right','s')}More details</summary><dl class="facts">${more.map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl></details>""")
R("""<div class="sh-foot"><a class="btn pri" href="${r.link}" target="_blank" rel="noopener">Contact on Facebook ${ic('arrow-square-out','s')}</a>""",
  """<div class="sh-foot">${open?`<a class="btn pri" href="${esc(L.link)}" target="_blank" rel="noopener">Contact on Facebook ${ic('arrow-square-out','s')}</a>`:offer?`<button class="btn pri" data-act="pay" data-v="month">🔓 Unlock contact</button>`:''}""")
R("function bindTracks(root){", """function lockBlock(r){ const L=LOCK[r.id];
  if(!L) return `<div class="pay"><p class="note">Checking your access…</p></div>`;
  if(L.link) return `<div class="sec unlocked"><h4>Contact and full post</h4><p>${ic('check-circle','s')} Unlocked. Message the person who posted it on Facebook.</p><p><a class="btn pri" href="${esc(L.link)}" target="_blank" rel="noopener">Contact on Facebook ${ic('arrow-square-out','s')}</a></p>${L.society?`<p><b>Society:</b> ${esc(L.society)}</p>`:''}<div class="posttext">${esc(L.text||'')}</div></div>`;
  return `<div class="pay" id="paybox"><h4>🔒 Contact, full post and exact address</h4><p>Message the person who posted it, read the whole post and see the society name.${heat(r)>=HOT?' This one is in demand, so it may go fast.':''}</p>
  <div class="plans"><button class="plan best" data-act="pay" data-v="month"><em>Best value</em><b>₹699</b><span>All ${DATA.filter(x=>OFFER.has(x.kind)&&!HIDE.has(x.id)).length} places for 30 days</span></button><button class="plan" data-act="pay" data-v="one" data-id="${r.id}"><b>₹499</b><span>Only this place, 30 days</span></button></div>
  <p class="note">One-time payment, inclusive of taxes, no auto-renewal. <a href="/refund/" target="_blank">Refund policy</a></p></div>`; }
async function fetchLock(id){ try{ const r=await fetch('/api/listing/'+encodeURIComponent(id)); if(r.status===401){ location.href='/login/?next='+encodeURIComponent('/app/'); return; } LOCK[id]=r.ok?await r.json():{need:'pay'}; }catch(e){ LOCK[id]={need:'pay'}; } if(S.open===id) update(); }
function loadRzp(){ return window.Razorpay?Promise.resolve():new Promise((res,rej)=>{ const s=document.createElement('script'); s.src='https://checkout.razorpay.com/v1/checkout.js'; s.onload=res; s.onerror=rej; document.head.appendChild(s); }); }
async function pay(plan,id){ let j; try{ const r=await fetch('/api/pay/order',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({plan,listing_id:id||S.open})}); j=await r.json(); if(!r.ok){ toast(j.detail||'Payment could not start. Please try again.'); return; } await loadRzp(); }catch(e){ toast('Payment could not start. Please check your connection.'); return; }
  new Razorpay({key:j.key_id,amount:j.amount,currency:'INR',name:'HiFlatmate',description:j.description,order_id:j.order_id,prefill:j.prefill,theme:{color:'#232946'},
    handler:async resp=>{ const v=await fetch('/api/pay/verify',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(resp)}); if(v.ok){ toast('Payment done. Contact unlocked.'); LOCK={}; await loadMe(); if(S.open) fetchLock(S.open); } else toast('We could not confirm the payment. Write to support@hiflatmate.com with your order id.'); }}).open(); }
function toast(msg){ let el=document.getElementById('toast'); if(!el){ el=document.createElement('div'); el.id='toast'; el.className='toast'; el.setAttribute('role','status'); document.body.appendChild(el); } el.textContent=msg; el.hidden=false; clearTimeout(el._t); el._t=setTimeout(()=>{ el.hidden=true; },4200); }
async function loadMe(){ try{ const j=await (await fetch('/api/me')).json(); ME=j.user; ENT=j.entitlements||[]; ALERTS=j.alerts||[]; if(j.saved) S.saved=new Set(j.saved); }catch(e){} return ME; }
function acctHTML(){ const pass=ENT.find(e=>e.kind==='all'); return `<div class="sh-head"><h2>Your account</h2><button class="x" data-act="close" aria-label="Close">${ic('x')}</button></div><div class="sh-body">
  <div class="sec"><p>Logged in as <b>${esc(ME?(ME.phone?'+91 '+ME.phone:ME.email||ME.name||'you'):'')}</b></p></div>
  <div class="sec"><h4>Your plan</h4><p>${pass?'Monthly pass: every contact is unlocked.':ENT.length?ENT.length+' place(s) unlocked.':'Free plan. Unlock a contact for ₹499, or all of them for ₹699 for 30 days.'}</p></div>
  <div class="sec"><h4>Email alerts</h4>${ALERTS.length?ALERTS.map(a=>{ const f=JSON.parse(a.filters||'{}'); return `<p>🔔 ${esc((f.areas||[]).join(', ')||'All areas')}${f.max?' · up to '+kfmt(f.max):''} → ${esc(a.email)} <button class="linkbtn" data-act="alertoff" data-v="${a.id}">Turn off</button></p>`; }).join(''):'<p class="note">No alerts yet. Use “Alert me” above the list.</p>'}</div>
  <div class="sec"><p><a href="/pricing/">Pricing</a> · <a href="/refund/">Refunds</a> · <a href="/contact/">Contact us</a></p><button class="btn" data-act="logout">Log out</button></div></div>`; }
function alertHTML(){ const areas=[...S.areas]; return `<div class="sh-head"><h2>Get new places by email</h2><button class="x" data-act="close" aria-label="Close">${ic('x')}</button></div><div class="sh-body">
  <p>We email you when a new place comes up for: <b>${esc(areas.join(', ')||'any area in '+S.city)}</b>${S.max?`, rent up to ${kfmt(S.max)}`:''}${S.forG!=='any'?`, for ${S.forG==='Female'?'women':'men'}`:''}${S.near?`, within ${S.radius} km of ${esc(S.near.name)}`:''}. Change the filters on the list first to narrow it.</p>
  <form id="alertf" class="nearf"><input id="alertemail" type="email" required placeholder="you@example.com" value="${esc(ME&&ME.email||'')}" autocomplete="email"><button class="btn pri" type="submit">Turn on alert</button></form>
  <p class="note">One short email when there is something new. Turn it off any time from your account.</p></div>`; }
function bindTracks(root){""")

# ---------- events ----------
R("  if(a==='open'){ loadTexts(); S.panel=null; S.open=v;", "  if(a==='open'){ fetch('/api/view',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({id:v})}).catch(()=>{}); if(!LOCK[v]) fetchLock(v); S.panel=null; S.open=v;")
R("  else if(a==='save') tog(S.saved,v);", """  else if(a==='save'){ const on=!S.saved.has(v); tog(S.saved,v); STATS.saves=STATS.saves||{}; STATS.saves[v]=Math.max(0,(STATS.saves[v]||0)+(on?1:-1)); fetch('/api/save',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({id:v,on})}).catch(()=>{}); }
  else if(a==='pay'){ pay(v,t.dataset.id); return; }
  else if(a==='acct'){ openSheet('acct',acctHTML()); return; }
  else if(a==='alert'){ openSheet('alert',alertHTML()); return; }
  else if(a==='alertoff'){ fetch('/api/alerts/'+v,{method:'DELETE'}).then(loadMe).then(()=>{ if(S.sheet==='acct') sheet.innerHTML=acctHTML(); }); return; }
  else if(a==='logout'){ fetch('/api/logout',{method:'POST'}).finally(()=>{ location.href='/'; }); return; }
  else if(a==='dep'){ S.dep=+v; }
  else if(a==='nearp'){ setNear(v); return; }
  else if(a==='radius'){ S.radius=+v; }
  else if(a==='nearclear'){ S.near=null; if(S.sort==='near') S.sort='best'; }
  else if(a==='sortp'){ S.sort=v; }
  else if(a==='aiclear'){ S.ai=''; Object.assign(S,{by:'2026-12-01',noDate:true,max:0,dep:0,areas:new Set(),forG:'any',kinds:new Set(),bhk:new Set(),homes:new Set(),vibes:new Set(),must:new Set(),near:null,q:'',sort:'best'}); const q=document.getElementById('q'); if(q) q.value=''; }""")
R("else if(a==='clear'){ Object.assign(S,{by:'2026-12-01',noDate:true,max:0,", "else if(a==='clear'){ Object.assign(S,{ai:'',near:null,dep:0,by:'2026-12-01',noDate:true,max:0,")
R("document.addEventListener('input',e=>{ if(e.target.id==='q'){ S.q=e.target.value; loadTexts(); update(); } });",
  """document.addEventListener('submit',e=>{ e.preventDefault(); if(e.target.id==='promptf'){ runParse(document.getElementById('q').value); } else if(e.target.id==='nearf'){ setNear(document.getElementById('nearq').value); } else if(e.target.id==='alertf'){ const email=document.getElementById('alertemail').value; fetch('/api/alerts',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({email,city:S.city,areas:[...S.areas],max:S.max||null,for:S.forG!=='any'?S.forG:null,kinds:[...S.kinds],near:S.near?{...S.near,radius:S.radius}:null})}).then(async r=>{ const j=await r.json(); if(r.ok){ toast('Alert is on. We sent a confirmation email.'); closeSheet(); loadMe(); } else toast(j.detail||'Could not turn on the alert.'); }); } });
async function runParse(q){ q=String(q||'').trim(); if(!q){ S.ai=''; S.q=''; update(); return; } S.ai=q; document.getElementById('r-ai').innerHTML=`<div class="aiq">✨ Reading “${esc(q)}”…</div>`;
  const areas=[...new Set(DATA.map(r=>r.loc).filter(Boolean))];
  try{ const r=await fetch('/api/parse',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({q,areas})}); const j=await r.json(); if(!r.ok) throw 0; applyParse(j.filters||{}, j.near); }catch(e){ S.q=q; update(); } }
function applyParse(f,near){ Object.assign(S,{by:'any',noDate:true,max:0,dep:0,areas:new Set(),forG:'any',kinds:new Set(),bhk:new Set(),homes:new Set(),vibes:new Set(),must:new Set(),near:null,q:'',sort:'best'});
  const locs=[...new Set(DATA.map(r=>r.loc).filter(Boolean))];
  (f.kinds||[]).forEach(k=>OFFER.has(k)&&S.kinds.add(k)); (f.bhk||[]).forEach(b=>S.bhk.add(b));
  if(f.max_rent) S.max=+f.max_rent; if(f.max_deposit) S.dep=+f.max_deposit; if(f.for==='Female'||f.for==='Male') S.forG=f.for;
  (f.areas||[]).forEach(a=>{ const m=locs.find(l=>l.toLowerCase()===String(a).toLowerCase())||locs.find(l=>l.toLowerCase().includes(String(a).toLowerCase())||String(a).toLowerCase().includes(l.toLowerCase())); if(m) S.areas.add(m); });
  if(near){ S.near=near; S.radius=+f.radius_km||5; S.sort='near'; }
  if(f.by&&/^\\d{4}-\\d{2}-\\d{2}$/.test(f.by)) S.by=f.by<TODAY?'now':f.by;
  (f.must||[]).forEach(m=>MUST.includes(m)&&S.must.add(m)); (f.vibe||[]).forEach(v=>S.vibes.add(v));
  if(f.words&&f.words.length&&!f.kinds&&!f.areas&&!near&&!f.max_rent) S.q=f.words.join(' ');
  update(); }""")
R("document.addEventListener('change',e=>{ if(e.target.id==='sort'){ S.sort=e.target.value; update(); } });",
  "document.addEventListener('change',e=>{ if(e.target.id==='sort'){ S.sort=e.target.value; update(); } });\nconst PLACES=__PLACES__;")
R("shell(); sizeClass();", """async function boot(){ await loadMe(); if(!ME){ location.replace('/login/?next='+encodeURIComponent(location.pathname+location.search)); return; }
  fetch('/api/stats').then(r=>r.json()).then(j=>{ STATS=j; update(); }).catch(()=>{});
  shell(); sizeClass(); const q=new URLSearchParams(location.search).get('q'); if(q){ document.getElementById('q').value=q; runParse(q); } }
boot();""")

# ---------- update(): account button and AI line ----------
R("  document.getElementById('r-q').innerHTML=pills();", """  document.getElementById('r-acct').innerHTML=ic('user');
  const ai=document.getElementById('r-ai'); if(ai) ai.innerHTML=S.ai?`<div class="aiq">✨ Showing places for “${esc(S.ai)}” <button class="linkbtn" data-act="aiclear">Clear</button></div>`:'';
  document.getElementById('r-q').innerHTML=pills();""")

# ---------- styles ----------
R("@media (prefers-reduced-motion:reduce)", """.prompt{max-width:560px;padding-right:4px}
.prompt .go{height:34px;border:0;background:var(--blush);color:var(--navy);font-weight:800;padding:0 14px;cursor:pointer}
.acct{width:42px;height:42px;border:2px solid var(--lav);background:transparent;color:var(--white);display:grid;place-items:center;flex:none}
.extra{display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12.5px;color:var(--muted);margin-top:2px}
.extra .intr{color:var(--navy);font-weight:700}
.extra .dist{color:var(--navy);font-weight:700;display:inline-flex;align-items:center;gap:4px}
.alertb{height:38px;padding:0 12px;font-size:13px}
.aiq{margin-top:16px;padding:10px 14px;background:var(--white);border:2px dashed var(--lav);font-weight:600;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.nearf{display:flex;gap:8px;flex-wrap:wrap}
.nearf input{flex:1 1 220px;min-width:0;height:44px;border:2px solid var(--navy);padding:0 12px;font:inherit;background:var(--white);color:var(--ink)}
.pay{border:2px solid var(--edge);box-shadow:4px 4px 0 var(--edge);padding:16px;background:var(--page)}
.pay h4{margin:0 0 6px;font-family:var(--display);font-weight:400;font-size:19px}
.pay p{margin:0 0 12px}
.plans{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px}
.plan{position:relative;display:flex;flex-direction:column;align-items:flex-start;gap:2px;padding:14px;border:2px solid var(--edge);background:var(--white);text-align:left;cursor:pointer}
.plan b{font-family:var(--display);font-weight:400;font-size:26px}
.plan span{font-size:13px;color:var(--muted);font-weight:600}
.plan.best{background:var(--blush)}
.plan em{position:absolute;top:-11px;right:8px;background:var(--navy);color:var(--white);font-style:normal;font-size:11px;font-weight:800;padding:2px 8px}
.unlocked p{margin:0 0 10px}
.toast{position:fixed;left:50%;bottom:calc(20px + env(safe-area-inset-bottom,0px));transform:translateX(-50%);z-index:60;background:var(--navy);color:var(--white);padding:12px 16px;font-weight:700;box-shadow:4px 4px 0 var(--blush);max-width:calc(100% - 32px)}
#frame.narrow .prompt .go{padding:0 10px}
#frame.narrow .alertb{order:3}
@media (prefers-reduced-motion:reduce)""")
open(p, 'w').write(t)
print('patched OK')
