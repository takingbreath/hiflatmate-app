/* HiFlatmate public pages: login state, office-first search box, unlock on place pages, save, report. */
(function () {
  const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => [...(el || document).querySelectorAll(s)];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  function toast(msg) { let el = $('#toast'); if (!el) { el = document.createElement('div'); el.id = 'toast'; el.className = 'toast'; el.setAttribute('role', 'status'); document.body.appendChild(el); } el.textContent = msg; el.hidden = false; clearTimeout(el._t); el._t = setTimeout(() => { el.hidden = true; }, 4200); }
  const here = () => location.pathname + location.search;
  const login = () => { location.href = '/login/?next=' + encodeURIComponent(here()); };
  let ME = null;

  // ---------- photo gallery arrows and counter ----------
  document.querySelectorAll('.galw').forEach(w => {
    const g = w.querySelector('.gal'), imgs = g.children.length, pc = w.querySelector('.pc-i');
    const step = () => (g.firstElementChild ? g.firstElementChild.getBoundingClientRect().width + 10 : g.clientWidth);
    const idx = () => Math.round(g.scrollLeft / step());
    let told = false; const pl = document.querySelector('[data-place]'); const tell = () => { if (told) return; told = true; window.hfTrack && hfTrack('photo_browse', { item_id: pl ? pl.dataset.place : '', where: 'place_page', photos: imgs }); };
    w.querySelectorAll('.garrow').forEach(b => b.addEventListener('click', () => { tell(); const i = Math.max(0, Math.min(imgs - 1, idx() + (b.classList.contains('r') ? 1 : -1))); g.scrollTo({ left: i * step(), behavior: 'smooth' }); }));
    g.addEventListener('scroll', () => { if (pc) pc.textContent = Math.min(imgs, idx() + 1); if (idx() > 0) tell(); }, { passive: true });
  });

  // ---------- "Is my rent fair?" (rent report, area pages): runs in the browser; the rent typed is never sent or stored ----------
  $$('[data-rentfair]').forEach(box => {
    const f = box.querySelector('form'), out = box.querySelector('.rf-out'), selA = f.elements.a, selK = f.elements.k;
    const KN = { room_in_shared_flat: 'single rooms', whole_flat_1bhk: 'whole 1BHK flats', whole_flat_2bhk: 'whole 2BHK flats', whole_flat_3bhk: 'whole 3BHK flats', pg: 'PG places' };
    const pre = box.dataset.rentfair || '';
    const add = n => { if ([...selA.options].some(o => o.value === n)) return; const o = document.createElement('option'); o.value = n; o.textContent = n; selA.appendChild(o); };
    if (pre) { add(pre); selA.value = pre; }
    let J = null;
    const load = () => J ? Promise.resolve(J) : fetch('/data/bangalore-rent-report.json').then(r => r.json()).then(j => {
      J = j; j.areas.filter(a => Object.values(a.kinds).some(k => k.deciles)).forEach(a => add(a.area)); if (pre) selA.value = pre; return j; });
    ['focusin', 'pointerenter', 'touchstart'].forEach(e => box.addEventListener(e, () => { load().catch(() => {}); }, { once: true, passive: true }));
    const r5 = x => Math.max(5, Math.min(95, Math.round(x / 5) * 5));
    function say(d, n, kind, where, date) {
      const r = parseInt(String(f.elements.r.value).replace(/[^0-9]/g, ''), 10);
      if (r < d[0]) return `This rent is lower than about 90% or more of the ${n} live posts for ${kind} in ${where} (as of ${date}).`;
      if (r > d[8]) return `This rent is higher than about 90% or more of the ${n} live posts for ${kind} in ${where} (as of ${date}).`;
      let p = 50;
      for (let i = 0; i < 8; i++) if (r <= d[i + 1]) { p = 10 * (i + 1) + (d[i + 1] > d[i] ? 10 * (r - d[i]) / (d[i + 1] - d[i]) : 0); break; }
      return p <= 50 ? `This rent is lower than about ${r5(100 - p)}% of the ${n} live posts for ${kind} in ${where} (as of ${date}).`
                     : `This rent is higher than about ${r5(p)}% of the ${n} live posts for ${kind} in ${where} (as of ${date}).`;
    }
    f.addEventListener('submit', e => {
      e.preventDefault();
      const r = parseInt(String(f.elements.r.value).replace(/[^0-9]/g, ''), 10);
      if (!r) { out.textContent = 'Type the monthly rent in rupees, for example 18000.'; return; }
      out.textContent = 'Checking…';
      load().then(j => {
        const k = selK.value, an = selA.value, kind = KN[k] || 'places';
        const date = new Date(j.as_of).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
        const a = an && j.areas.find(x => x.area === an), s = a && a.kinds[k], c = (j.city.city_kinds || {})[k];
        if (s && s.deciles) { out.textContent = say(s.deciles, s.rent_n, kind, an, date); return; }
        if (c && c.deciles) { out.textContent = (an ? `Too few posts for ${kind} in ${an}. Across Bangalore: ` : '') + say(c.deciles, c.rent_n, kind, 'Bangalore', date); return; }
        out.textContent = `Too few posts for ${kind} to compare yet.`;
      }).catch(() => { out.textContent = 'The data did not load. Please try again.'; });
    });
  });

  // ---------- WhatsApp help links carry the page address ----------
  document.querySelectorAll('[data-wa]').forEach(a => { a.href = 'https://wa.me/000000000000?text=' + encodeURIComponent('Hi HiFlatmate, I need help.\nPage: ' + location.href); });
  if (document.querySelector('.stickycta')) document.body.classList.add('has-cta');

  // ---------- login state and poster photos (photos for everyone since 19 Nov) ----------
  fetch('/api/me').then(r => r.json()).then(j => {
    ME = j.user || null;
    window.hfIdentify && hfIdentify(ME);
    const a = $('#acct');
    if (ME && a) { a.textContent = 'Account'; a.href = '/app/?acct=1'; }
    $$('.ini[data-p]').forEach(el => { const p = el.dataset.p; if (!p) return; const im = new Image(); im.alt = ''; im.onload = () => { el.textContent = ''; el.appendChild(im); }; im.src = '/api/avatar/' + encodeURIComponent(p); });
    if (ME) $$('a[data-alert]').forEach(x => { x.href = x.dataset.alert; });   // question pages: logged in = straight to the alert sheet
    document.dispatchEvent(new CustomEvent('hf:me'));
  }).catch(() => {});

  // ---------- search box (landing page) ----------
  const form = $('#sform');
  if (form) {
    const q = $('#sq'), box = $('#sugg'), clear = $('#sclear');
    let SUG = null, items = [], on = -1;
    const load = () => SUG ? Promise.resolve(SUG) : fetch('/assets/suggest.json').then(r => r.json()).then(j => {
      SUG = j.s.concat(j.o.map(o => ({ t: o[5] ? 'c' : 'o', n: o[0], a: o[1], c: o[2], l: o[6] || '', near: 1, u: o[7] || ('/app/?near=' + encodeURIComponent(o[0] + (o[6] ? ', ' + o[6] : '')) + '&lat=' + o[3] + '&lng=' + o[4]), lat: o[3], lng: o[4] })));
      return SUG; });
    const norm = s => s.toLowerCase().replace(/[^a-z0-9]/g, '');
    const toggles = () => $$('.tg[aria-pressed="true"]').map(b => b.dataset.t);
    $$('.tg').forEach(b => b.addEventListener('click', () => { const on = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', on ? 'true' : 'false'); window.hfTrack && hfTrack('filter_applied', { filter: 'landing_toggle', filter_value: b.dataset.t, on }); }));
    function target(it) {
      const t = toggles();
      if (!t.length) return it.u;
      const base = it.t === 'a' && !it.near ? 'area=' + encodeURIComponent(it.n) : (it.u.includes('lat=') ? it.u.split('?')[1] : 'near=' + encodeURIComponent(it.n) + (it.lat ? '&lat=' + it.lat + '&lng=' + it.lng : ''));
      return '/app/?' + base + '&' + t.join('&');
    }
    function render(text) {
      const n = norm(text);
      if (n.length < 2 || !SUG) { box.hidden = true; items = []; return; }
      const score = it => { const m = norm(it.n); return m.startsWith(n) ? 0 : (m.includes(n) ? 1 : (it.n.toLowerCase().split(/\s+/).some(w => w.startsWith(text.toLowerCase().trim())) ? 1 : 9)); };
      const hits = SUG.map(it => [score(it), it]).filter(x => x[0] < 9).sort((a, b) => a[0] - b[0] || b[1].c - a[1].c);
      const groups = [['o', 'Offices and tech parks'], ['c', 'Colleges'], ['a', 'Areas'], ['m', 'Metro stations']];
      items = []; let h = '';
      for (const [t, label] of groups) {
        const g = hits.filter(x => x[1].t === t).slice(0, t === 'o' ? 5 : 3).map(x => x[1]);
        if (!g.length) continue;
        h += `<div class="grp">${label}</div>`;
        for (const it of g) { const i = items.push(it) - 1; h += `<a href="${esc(target(it))}" role="option" data-i="${i}"><b>${esc(it.n)}${(it.l || it.a) ? ` <small>${esc([it.l, it.a ? 'near ' + it.a : ''].filter(Boolean).join(', '))}</small>` : ''}</b><span>${it.c ? it.c + (t === 'a' && !it.near ? ' places' : ' places in 5 km') : 'see nearby'}</span></a>`; }
      }
      const raw = text.trim();
      h += `<div class="grp">Anything else</div><a href="/app/?near=${encodeURIComponent(raw)}${toggles().length ? '&' + toggles().join('&') : ''}" role="option" data-i="-3"><b>Find “${esc(raw)}” on the map</b><span>places nearby</span></a><a href="/app/?q=${encodeURIComponent(raw)}${toggles().length ? '&' + toggles().join('&') : ''}" role="option" data-i="-2"><b>Search all posts for “${esc(raw)}”</b><span></span></a>`;
      box.innerHTML = h; box.hidden = false; on = -1;
      const local = items.length;
      clearTimeout(render._t);
      if (local < 2 && raw.length >= 4) render._t = setTimeout(() => mapLookup(raw), 450);
    }
    const seen = {};
    async function mapLookup(raw) {
      let pl = seen[raw];
      if (pl === undefined) { try { pl = (await (await fetch('/api/geocode?q=' + encodeURIComponent(raw))).json()).place || null; } catch (e) { pl = null; } seen[raw] = pl; window.hfTrack && hfTrack('map_lookup', { search_term: raw.slice(0, 100), found: !!pl, place: pl ? pl.name : undefined }); }
      if (!pl || q.value.trim() !== raw || box.hidden) return;
      const t = toggles();
      const u = '/app/?near=' + encodeURIComponent(pl.name) + '&lat=' + pl.lat + '&lng=' + pl.lng + (t.length ? '&' + t.join('&') : '');
      const html = `<div class="grp">On the map</div><a href="${esc(u)}" role="option"><b>${esc(pl.name)}${pl.area ? ` <small>${esc(pl.area)}</small>` : ''}</b><span>places nearby</span></a>`;
      const anyElse = [...box.querySelectorAll('.grp')].find(g => g.textContent === 'Anything else');
      if (anyElse) anyElse.insertAdjacentHTML('beforebegin', html); else box.insertAdjacentHTML('beforeend', html);
    }
    q.addEventListener('focus', () => load().then(() => render(q.value)));
    q.addEventListener('input', () => { clear.hidden = !q.value; load().then(() => render(q.value)); });
    clear.addEventListener('click', () => { q.value = ''; clear.hidden = true; box.hidden = true; q.focus(); });
    q.addEventListener('keydown', e => {
      const links = $$('a', box);
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (!links.length) return; on = (on + (e.key === 'ArrowDown' ? 1 : -1) + links.length) % links.length; links.forEach((a, i) => a.classList.toggle('on', i === on)); }
      else if (e.key === 'Escape') box.hidden = true;
      else if (e.key === 'Enter' && on >= 0 && links[on]) { e.preventDefault(); location.href = links[on].href; }
    });
    document.addEventListener('click', e => { if (!form.contains(e.target)) box.hidden = true; });
    const KIND = { o: 'office', c: 'college', a: 'area', m: 'metro' };
    box.addEventListener('click', e => { const a = e.target.closest('a'); if (!a || !window.hfTrack) return; const i = a.dataset.i == null ? null : +a.dataset.i; const it = i != null && i >= 0 ? items[i] : null; hfTrack('search', { search_term: q.value.trim().slice(0, 100), how: 'suggestion', result_type: it ? (it.near && it.t === 'a' ? 'area_near' : KIND[it.t] || it.t) : i === -3 ? 'map_text' : i === -2 ? 'all_posts' : 'map', pick: (a.querySelector('b') || a).textContent.trim().slice(0, 60), toggles: toggles().join(',') || undefined }); }, true);
    form.addEventListener('submit', e => {
      e.preventDefault();
      const raw = q.value.trim(), t = toggles();
      const exact = SUG && raw && SUG.find(it => norm(it.n) === norm(raw));
      window.hfTrack && hfTrack('search', { search_term: raw.slice(0, 100), how: exact ? 'enter_exact' : 'enter_text', result_type: exact ? (KIND[exact.t] || exact.t) : (raw ? 'all_posts' : 'browse'), toggles: t.join(',') || undefined });
      if (exact) { location.href = target(exact); return; }
      if (!raw) { location.href = t.length ? '/app/?' + t.join('&') : '/bangalore/'; return; }
      location.href = '/app/?q=' + encodeURIComponent(raw) + (t.length ? '&' + t.join('&') : '');
    });
  }

  // ---------- copy and share the link of a place ----------
  $$('[data-copy]').forEach(b => b.addEventListener('click', () => {
    const u = b.dataset.copy, done = () => { b.textContent = '✅ Copied'; setTimeout(() => { b.textContent = '🔗 Copy'; }, 2000); window.hfTrack && hfTrack('share', { method: 'copy', page: 'place' }); };
    const old = () => { const i = $('#shl'); if (i) { i.focus(); i.select(); try { document.execCommand('copy'); done(); } catch (e) {} } };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(u).then(done, old); else old();
  }));
  $$('[data-share]').forEach(b => { if (!navigator.share) return; b.hidden = false; b.addEventListener('click', () => navigator.share({ title: document.title, url: b.dataset.share }).then(() => window.hfTrack && hfTrack('share', { method: 'native', page: 'place' })).catch(() => {})); });
  $$('#shl').forEach(i => i.addEventListener('focus', () => i.select()));

  // ---------- place page: unlock, save, report ----------
  const main = $('[data-place]');
  if (main) {
    const id = main.dataset.place, lock = $('#lock'), out = $('#unlocked');
    fetch('/api/view', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id }) }).catch(() => {});
    window.hfTrack && hfTrack('view_item', { item_id: id, page: 'place', area: main.dataset.area || undefined, kind: main.dataset.kind || undefined, price: main.dataset.rent ? +main.dataset.rent : undefined });
    const md = t => esc(t || '').replace(/^#{1,6}\s*(.+)$/gm, '<b>$1</b>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/^[ \t]*[*\-][ \t]+/gm, '• ');
    async function check() {
      let r; try { r = await fetch('/api/listing/' + encodeURIComponent(id)); } catch (e) { return; }
      if (r.status === 200) {
        const d = await r.json();
        $('.plans', lock).hidden = true;
        window.hfTrack && hfTrack('contact_viewed', { item_id: id, page: 'place' });
        const host = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return 'link'; } }, ph = d.phones || [], b = [];
        const ROLE = {owner: 'Owner', flatmate: 'Flatmate', poster: 'Posted it', caretaker: 'Caretaker'}, waSvg = ($('.person .wa svg') || {}).outerHTML || '';
        const people = (d.people || ph.map(p => ({phone: p}))).map(p => `<div class="person"><div class="pn"><b>${esc(p.name || 'Phone')}</b>${ROLE[p.role] ? `<span>${ROLE[p.role]}</span>` : ''}</div><div class="pc"><a class="call" data-contact="${esc(id)}" href="tel:+91${p.phone}">📞 ${p.phone.slice(0, 5)} ${p.phone.slice(5)}</a><a class="wa" data-contact="${esc(id)}" href="https://wa.me/91${p.phone}" target="_blank" rel="noopener">${waSvg}<span>WhatsApp</span></a></div></div>`).join('');
        $$('.preview', lock).forEach(x => x.hidden = true);
        (d.people && d.people.length ? [] : d.whatsapp || []).filter(u => !ph.some(p => u.includes(p))).forEach(u => b.push(`<a class="btn" data-contact="${esc(id)}" href="${esc(u)}" target="_blank" rel="noopener">💬 WhatsApp</a>`));
        (d.emails || []).forEach(e => b.push(`<a class="btn" data-contact="${esc(id)}" href="mailto:${esc(e)}">✉️ ${esc(e)}</a>`));
        (d.maps || []).forEach((u, i) => b.push(`<a class="btn" href="${esc(u)}" target="_blank" rel="noopener">📍 Exact location${d.maps.length > 1 ? ' ' + (i + 1) : ''}</a>`));
        (d.forms || []).forEach(u => b.push(`<a class="btn" href="${esc(u)}" target="_blank" rel="noopener">📝 Poster’s form</a>`));
        (d.links || []).forEach(u => b.push(`<a class="btn" href="${esc(u)}" target="_blank" rel="noopener nofollow">🔗 ${esc(host(u))}</a>`));
        out.innerHTML = `<p>✅ Unlocked. Message the person who posted it.</p>${people}${b.length ? `<div class="contacts">${b.join('')}</div>` : ''}<p><a class="btn pri" data-contact="${esc(id)}" href="${esc(d.link)}" target="_blank" rel="noopener nofollow">${esc(ph.length ? 'Open the original post' : (main.dataset.contact || 'Contact the poster'))}</a></p>${d.society ? `<p><b>Society:</b> ${esc(d.society)}</p>` : ''}${d.text ? `<h3>Full post</h3><div class="posttext">${md(d.text)}</div>` : ''}`;
        out.innerHTML += `<p class="note"><button class="linkbtn" data-taken type="button">Already taken? Tell us</button></p>`;
        out.hidden = false;
        $('[data-taken]', out).addEventListener('click', async e => {
          e.target.disabled = true; window.hfTrack && hfTrack('taken_click', { item_id: id, page: 'place' });
          const j = window.hfOffers && await hfOffers.taken(id, p => pay(p));
          toast(j ? 'Thank you. This helps the next person.' : 'Could not send. Please try again.');
        });
        // the third different contact opened in this browser: offer "We find it for you" once (only while the team takes such orders)
        try {
          const seen = new Set(JSON.parse(localStorage.getItem('hf_cv') || '[]')); seen.add(id); localStorage.setItem('hf_cv', JSON.stringify([...seen].slice(-50)));
          if (seen.size >= 3 && !sessionStorage.getItem('hf_cc') && window.hfOffers) { sessionStorage.setItem('hf_cc', '1'); setTimeout(() => hfOffers.concierge(p => pay(p), 'third_contact'), 1500); }
        } catch (e) {}
      }
    }
    document.addEventListener('hf:me', () => { if (ME) check(); });
    function loadRzp() { return window.Razorpay ? Promise.resolve() : new Promise((res, rej) => { const s = document.createElement('script'); s.src = 'https://checkout.razorpay.com/v1/checkout.js'; s.onload = res; s.onerror = rej; document.head.appendChild(s); }); }
    const N = +lock.dataset.n || 0, PRICE = (window.hfOffers && hfOffers.PRICE) || { one: 499, month: 699 };
    async function pay(plan) {
      const T = (n, x) => window.hfTrack && hfTrack(n, Object.assign({ item_id: id, plan, value: PRICE[plan], currency: 'INR', page: 'place' }, x || {}));
      T('unlock_click', { logged_in: !!ME });
      if (!ME) { T('login_required', { reason: 'unlock' }); login(); return; }
      if (window.hfOffers) { const p2 = await hfOffers.bump(plan, N); if (p2 !== plan) return pay2(p2, T); }
      return pay2(plan, T);
    }
    async function pay2(plan, T0) {
      const T = (n, x) => window.hfTrack && hfTrack(n, Object.assign({ item_id: id, plan, value: PRICE[plan], currency: 'INR', page: 'place' }, x || {}));
      let j;
      try { const r = await fetch('/api/pay/order', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ plan, listing_id: id }) }); j = await r.json(); if (r.status === 401) { T('login_required', { reason: 'unlock' }); login(); return; } if (!r.ok) { T('payment_error', { step: 'order', reason: String(j.detail || r.status).slice(0, 80) }); toast(j.detail || 'Payment could not start. Please try again.'); return; } await loadRzp(); }
      catch (e) { T('payment_error', { step: 'order', reason: 'network' }); toast('Payment could not start. Please check your connection.'); return; }
      T('begin_checkout', { transaction_id: j.order_id });
      const rz = new Razorpay({ key: j.key_id, amount: j.amount, currency: 'INR', name: 'HiFlatmate', description: j.description, order_id: j.order_id, prefill: j.prefill, theme: { color: '#232946' },
        modal: { ondismiss: () => { T('payment_dismissed', { transaction_id: j.order_id }); window.hfOffers && hfOffers.dismissed(plan, id, p => pay(p)); } },
        handler: async resp => { const v = await fetch('/api/pay/verify', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(resp) }); if (v.ok) { T('purchase', { transaction_id: j.order_id, value: j.amount / 100 }); toast('Payment done. Contact unlocked.'); check(); const vj = await v.json().catch(() => ({})); if (window.hfOffers) { if (vj.brief) hfOffers.brief(); else hfOffers.paid(plan, N, p => pay2(p)); } } else { T('payment_error', { step: 'verify', transaction_id: j.order_id }); toast('We could not confirm the payment. Write to support@hiflatmate.com with your order id.'); } } });
      rz.on('payment.failed', r => { const er = (r && r.error) || {}; T('payment_failed', { transaction_id: j.order_id, code: er.code, reason: er.reason, step: er.step, source: er.source }); });
      rz.open();
    }
    $$('[data-pay]').forEach(b => b.addEventListener('click', () => pay(b.dataset.pay)));
    // "We find it for you" shows only while the team takes such orders. Links from our emails open an offer (?offer=249, ?concierge=1).
    window.hfOffers && hfOffers.eligible().then(e => { if (e.concierge) $$('[data-pay="concierge"]').forEach(b => { b.hidden = false; }); });
    document.addEventListener('hf:me', () => {
      if (!ME || !window.hfOffers) return; const q = new URL(location.href).searchParams;
      if (q.get('offer') === '249') hfOffers.dismissed('one', id, p => pay(p));
      else if (q.get('concierge') === '1') hfOffers.concierge(p => pay2(p), 'link');
    }, { once: true });
    const saveB = $('[data-save]');
    saveB && saveB.addEventListener('click', async () => {
      if (!ME) { window.hfTrack && hfTrack('login_required', { reason: 'save', item_id: id }); login(); return; }
      const r = await fetch('/api/save', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id, on: true }) });
      window.hfTrack && hfTrack('save_place', { item_id: id, on: true, page: 'place' });
      toast(r.ok ? 'Saved. Find it under Saved in the search page.' : 'Could not save. Please try again.');
    });
    async function report(reason) {
      window.hfTrack && hfTrack('report_place', { item_id: id, reason });
      const r = await fetch('/api/report', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id, reason }) }).catch(() => null);
      toast(r && r.ok ? 'Thank you. We review it within 2 working days.' : 'Could not send. Write to support@hiflatmate.com.');
    }
    const rep = $('[data-report]'), cl = $('[data-claim]');
    rep && rep.addEventListener('click', () => report('report'));
    cl && cl.addEventListener('click', () => report('claim-remove'));
  }
})();
