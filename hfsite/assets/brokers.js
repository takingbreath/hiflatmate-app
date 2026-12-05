/* HiFlatmate for brokers: landing, dashboard and docs behaviour (1 Dec 2026).
   Contract: docs/strategy/broker-build-contracts.md (section B). Every analytics event goes to the same PostHog project
   through window.hfTrack (an.js) with product:'broker'. Contacts on the dashboard are masked from session recordings
   (data-clarity-mask, ph-no-capture). Never name the listing source in any text. */
(function () {
  'use strict';
  var page = document.body.getAttribute('data-bpage') || '';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function inr(n) { return '₹' + Math.round(n).toLocaleString('en-IN'); }
  function money(paise) { // paise -> "₹49,999" or "₹8,999.82"
    paise = Math.round(paise || 0);
    if (paise % 100 === 0) return inr(paise / 100);
    return '₹' + (paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function track(name, props) {
    var p = Object.assign({ product: 'broker' }, props || {});
    try { if (window.hfTrack) window.hfTrack(name, p); else (window.__hfq = window.__hfq || []).push([name, p]); } catch (e) {}
  }
  function api(path, opts) {
    opts = opts || {};
    var init = { method: opts.method || 'GET', credentials: 'same-origin', headers: { Accept: 'application/json' } };
    if (opts.body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opts.body); }
    return fetch(path, init).then(function (r) {
      return r.text().then(function (t) { var j = {}; try { j = t ? JSON.parse(t) : {}; } catch (e) { j = { detail: t }; } return { r: r, j: j }; });
    });
  }
  function errText(j, fallback) { var d = j && (j.detail || j.error || j.message); return typeof d === 'string' && d.length < 300 ? d : fallback; }
  function when(v) { // unix seconds, ms or ISO -> Date
    if (v == null || v === '') return null;
    if (typeof v === 'number') return new Date(v < 1e12 ? v * 1000 : v);
    var d = new Date(v); return isNaN(d) ? null : d;
  }
  function day(v) { var d = when(v); return d ? d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : ''; }
  function toast(msg) { var t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg; document.body.appendChild(t); setTimeout(function () { t.remove(); }, 3500); }

  // ---------- price ladder (landing and dashboard) ----------
  var price = null;
  function loadPrice() {
    return api('/api/broker/price').then(function (x) { if (x.r.ok && x.j && x.j.price_paise) price = x.j; return price; }).catch(function () { return null; });
  }


  // ---------- landing ----------
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function sectionViews() {
    var seen = {};
    if (!('IntersectionObserver' in window)) return;
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        var s = e.target.getAttribute('data-sec'); if (seen[s]) return; seen[s] = 1;
        track('broker_section_view', { section: s, page: page });
        if (s === 'pricing') track('broker_pricing_view');
      });
    }, { threshold: 0.35 });
    $$('[data-sec]').forEach(function (el) { io.observe(el); });
  }
  function whenVisible(el, start, stop) { // run an animation only while it is on screen and the tab is visible
    var on = false, vis = !('IntersectionObserver' in window);
    function upd() { var want = vis && !document.hidden; if (want && !on) { on = true; start(); } else if (!want && on) { on = false; stop(); } }
    if (!vis) new IntersectionObserver(function (es) { vis = es[0].isIntersecting; upd(); }, { threshold: 0.2 }).observe(el);
    document.addEventListener('visibilitychange', upd); upd();
  }
  // price staircase, drawn from the live price (landing pricing card and the dashboard annual card)
  // Owner, 5 Dec 2026: "Add more steps to that stepper. Show it till 1 lakh": the next steps go up to Rs 1,00,000
  // (Rs 99,999 while the price rises Rs 5,000 from Rs 49,999), at least 2 of them, 14 bars at most. The price has no
  // top on the server (hfapi/broker_plan.py ladder), so no text says the price stops there.
  var BASE = 4999900, TOP = 10000000;
  function drawLadder(p) {
    var box = $('[data-ladder]'); if (!box || !p || p.left_at_price == null) return;
    var step = (p.next_price_paise || p.price_paise + 500000) - p.price_paise, slots = p.slots_per_step || 3, left = p.left_at_price;
    if (!(step > 0)) step = 500000;
    var past = Math.max(0, Math.round((p.price_paise - BASE) / step)), steps = [];
    for (var k = Math.min(past, 2); k > 0; k--) steps.push(['past', p.price_paise - k * step]);
    steps.push(['now', p.price_paise]);
    for (k = 1; (p.price_paise + k * step <= TOP || steps.length < 5) && steps.length < 14; k++) steps.push(['next', p.price_paise + k * step]);
    var last = steps.length - 1;
    $('.steps', box).classList.toggle('long', steps.length > 6);   // smaller labels; a narrow card keeps only the current and the last label
    var tick = '<svg viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    $('.steps', box).innerHTML = steps.map(function (s, i) {
      var inner = '', lab = money(s[1]);
      if (s[0] === 'past') { inner = tick; lab = '<s>' + lab + '</s>'; }
      else if (s[0] === 'now') { for (var j = 0; j < slots; j++) inner += '<i class="' + (j < left ? 'open' : 'sold') + '"></i>'; lab = '<b>' + lab + '</b>'; }
      return '<div class="st ' + s[0] + (s[0] === 'next' && i < last ? ' mid' : '') + (i === last ? ' top' : '') + '"><span class="pr">' + lab + '</span><span class="bar" style="height:' + (30 + i * 9) + 'px">' + inner + '</span></div>';
    }).join('');
    $('.steps', box).setAttribute('aria-label', 'Price steps: ' + left + ' of ' + slots + ' plans left at ' + money(p.price_paise) + ', then ' + money(p.price_paise + step) + (last > 3 ? ', and so on to ' + money(steps[last][1]) : '') + '.');
    $('[data-ladder-cap]', box).innerHTML = '<b>' + left + ' of ' + slots + ' left at ' + money(p.price_paise) + '.</b> Price rises ' + money(step) + ' after every ' + slots + ' sales.';
  }
  function landing() {
    var u = new URL(location.href);
    track('broker_landing_view', { src: u.searchParams.get('src') || u.searchParams.get('utm_source') || '', referrer_host: document.referrer ? (function () { try { return new URL(document.referrer).hostname; } catch (e) { return ''; } })() : '' });
    loadPrice().then(function (p) {
      if (!p) return;
      var amount = money(p.price_paise);
      var left = p.left_at_price != null ? p.left_at_price + ' left at this price' : '';
      $('[data-price-amt]').textContent = amount;
      $('[data-price-sticky]').textContent = amount + ' + GST';
      $('[data-left-sticky]').textContent = left || 'Annual plan';
      $('[data-quote-only]').hidden = false;
      if (p.total_paise) $('[data-total]').textContent = money(p.total_paise) + ' including GST';
      $$('[data-final-left]').forEach(function (el) {
        el.textContent = amount + ' + GST a year' + (left ? ' · ' + left : '');
      });
      if (p.left_at_price != null) {
        drawLadder(p);
        $('[data-ladder]').hidden = false;
      }
    });
    sectionViews();
  }

  // ---------- API landing: request -> JSON -> CRM row ----------
  function apiLanding() {
    track('broker_api_landing_view');
    sectionViews();
    var f = $('[data-flow]'); if (!f || reduce) return;
    var timers = [];
    function clear() { timers.forEach(clearTimeout); timers = []; }
    function cycle() {
      f.classList.remove('s1', 's2', 's3'); f.classList.add('s0');
      timers.push(setTimeout(function () { f.classList.add('s1'); }, 400));
      timers.push(setTimeout(function () { f.classList.add('s2'); }, 1600));
      timers.push(setTimeout(function () { f.classList.add('s3'); }, 2700));
      timers.push(setTimeout(cycle, 7000));
    }
    whenVisible(f, cycle, function () { clear(); f.classList.remove('s0', 's1', 's2', 's3'); });
  }

  // ---------- docs: language tabs (one choice for every code box), copy, current section ----------
  function docs() {
    track('broker_api_docs_view');
    var lang = 'curl'; try { lang = localStorage.getItem('hf_api_lang') || 'curl'; } catch (e) {}
    function setLang(l) {
      lang = l; try { localStorage.setItem('hf_api_lang', l); } catch (e) {}
      $$('[data-cbox]').forEach(function (b) {
        $$('button[data-lang]', b).forEach(function (t) { t.setAttribute('aria-selected', t.getAttribute('data-lang') === l ? 'true' : 'false'); });
        $$('pre[data-lang]', b).forEach(function (pre) { pre.hidden = pre.getAttribute('data-lang') !== l; });
      });
    }
    setLang(lang);
    document.addEventListener('click', function (e) {
      var t = e.target.closest && e.target.closest('button[data-lang]');
      if (t) { setLang(t.getAttribute('data-lang')); track('broker_api_docs_lang', { lang: lang }); return; }
      var c = e.target.closest && e.target.closest('[data-copy]');
      if (!c) return;
      var box = c.closest('[data-cbox]'), pre = $$('pre', box).filter(function (p) { return !p.hidden; })[0];
      if (!pre || !navigator.clipboard) return;
      navigator.clipboard.writeText(pre.innerText).then(function () { c.textContent = 'Copied'; setTimeout(function () { c.textContent = 'Copy'; }, 1500); }, function () {});
      track('broker_api_docs_copy', { section: (c.closest('section') || {}).id || '' });
    });
    var nav = $('[data-dnav]'); if (!nav) return;
    if (window.matchMedia('(max-width: 979px)').matches) { var d = $('details', nav); if (d) d.open = false; }
    $$('a', nav).forEach(function (a) { a.addEventListener('click', function () { if (window.matchMedia('(max-width: 979px)').matches) { var d2 = $('details', nav); if (d2) d2.open = false; } }); });
    if (!('IntersectionObserver' in window)) return;
    var links = {}; $$('a', nav).forEach(function (a) { links[a.getAttribute('href').slice(1)] = a; });
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        $$('a.on', nav).forEach(function (a) { a.classList.remove('on'); });
        var a = links[e.target.id]; if (a) a.classList.add('on');
      });
    }, { rootMargin: '-15% 0px -75% 0px' });
    $$('section.ds').forEach(function (s) { io.observe(s); });
  }

  // ---------- shared: buttons and login link ----------
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('[data-cta]');
    if (!a) return;
    track('broker_cta_click', { cta: a.getAttribute('data-cta'), page: page });
    var href = a.getAttribute('href') || '';
    if (href.indexOf('/brokers/app/') === 0) track('broker_signup_start', { cta: a.getAttribute('data-cta') });
  });
  if (page !== 'app') {
    api('/api/me').then(function (x) {
      if (x.r.ok && x.j && x.j.user) accountMenu(x.j.user, false);   // logged in: the account menu with Dashboard and Log out
    }).catch(function () {});
  }
  if (page === 'landing') landing();
  if (page === 'api') apiLanding();
  if (page === 'docs') docs();
  if (page !== 'app') return;

  // =====================================================================
  // Dashboard /brokers/app/ (owner, 1 Dec 2026: same design as the landing; payment first, invoice details after;
  // the annual plan and API credit are two separate checkouts)
  // =====================================================================
  var root = $('#bapp');
  var S = { me: null, account: null, options: null, places: [], cursor: null, total: 0, filters: {}, selected: {}, leads: {}, searches: [] };
  var STATES = { '01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh', '05': 'Uttarakhand', '06': 'Haryana',
    '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh', '10': 'Bihar', '11': 'Sikkim', '12': 'Arunachal Pradesh', '13': 'Nagaland',
    '14': 'Manipur', '15': 'Mizoram', '16': 'Tripura', '17': 'Meghalaya', '18': 'Assam', '19': 'West Bengal', '20': 'Jharkhand', '21': 'Odisha',
    '22': 'Chhattisgarh', '23': 'Madhya Pradesh', '24': 'Gujarat', '26': 'Dadra and Nagar Haveli and Daman and Diu', '27': 'Maharashtra',
    '29': 'Karnataka', '30': 'Goa', '31': 'Lakshadweep', '32': 'Kerala', '33': 'Tamil Nadu', '34': 'Puducherry',
    '35': 'Andaman and Nicobar Islands', '36': 'Telangana', '37': 'Andhra Pradesh', '38': 'Ladakh' };
  var GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
  var PACKS = [10000, 25000, 50000, 100000];
  var LEAD = 200; // rupees of credit for one contact with a phone
  var CLOSED = { filled: 'Poster said filled', deleted: 'Post deleted', taken: 'Reported taken', expired: 'Expired' };
  var KIND_SHORT = { 'Room in shared flat': 'Room in shared flat', 'Whole flat for rent': 'Whole flat', 'PG / co-living': 'PG' };
  var TICK = '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 12 5 5L20 6"/></svg>';
  var ICON = {
    phone: '<path d="m7 3 3 5-2 2c1.3 2.7 3.3 4.7 6 6l2-2 5 3-1 3c-.3 1-1.3 1.5-2.3 1.4C9.7 20.3 3.7 14.3 2.6 6.3 2.5 5.3 3 4.3 4 4Z"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    shield: '<path d="M12 3 4 6v6c0 4.5 3.4 7.8 8 9 4.6-1.2 8-4.5 8-9V6Z"/><path d="m9 12 2 2 4-4"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
    sheet: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 9v11"/>',
    lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    code: '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M14 5l-4 14"/>',
    repeat: '<path d="M17 2l4 4-4 4"/><path d="M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4"/><path d="M21 13v2a3 3 0 0 1-3 3H3"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'
  };
  function ico(k) { return '<span class="ba-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + ICON[k] + '</svg></span>'; }

  function hasPlan(a) { var e = a && when(a.ends_at); return !!(a && a.plan === 'annual' && e && e > new Date()); }
  function hasCredit(a) { return !!(a && (a.credit_paise || 0) > 0); }
  function billed(a) { return !!(a && a.company && a.billing_state && a.invoice_email); }
  function bhkTxt(b) { if (b == null || b === '') return ''; var s = String(b).toUpperCase().replace(/\s/g, ''); return /BHK|RK/.test(s) ? s : s + ' BHK'; }
  function leadsLeft(a) { return a.leads_left != null ? a.leads_left : (a.units_left || 0) / 2; }
  function n(x) { return (+x || 0).toLocaleString('en-IN'); }

  function start() {
    api('/api/broker/me').then(function (x) {
      if (x.r.status === 401) {
        track('broker_signup_start', { from: 'app' });
        location.replace('/login/?next=' + encodeURIComponent(location.pathname + location.search));
        return;
      }
      if (!x.r.ok) { root.innerHTML = '<div class="ba-card"><p>We could not load your dashboard.</p><button class="ba-btn" type="button" onclick="location.reload()">Try again</button></div>'; return; }
      S.me = x.j; S.account = x.j.account || null;
      try { if (window.hfIdentify && x.j.user) window.hfIdentify(x.j.user); } catch (e) {}   // tie this browser to u_<id>, as the server events are
      accountMenu(x.j.user, true);
      return Promise.all([loadPrice(), api('/api/broker/options').then(function (o) { S.options = o.r.ok ? o.j : null; }).catch(function () {})]).then(route);
    }).catch(function () { root.innerHTML = '<div class="ba-card"><p>We could not reach the server. Check your connection and try again.</p></div>'; });
  }
  function opts() {
    var o = S.options || {}, st = o.states && o.states.length && o.states[0].code ? o.states : Object.keys(STATES).map(function (k) { return { code: k, name: STATES[k] }; });
    st = st.slice().sort(function (x, y) { return x.name < y.name ? -1 : 1; });
    return {
      areas: o.areas || [], kinds: o.kinds && o.kinds.length ? o.kinds : ['Room in shared flat', 'Whole flat for rent', 'PG / co-living'],
      furn: o.furn && o.furn.length ? o.furn : ['Fully furnished', 'Semi furnished', 'Unfurnished'], states: st
    };
  }
  function go(view) { // view: '' | 'annual' | 'credits'
    var u = new URL(location.href);
    if (view) u.searchParams.set('buy', view); else u.searchParams.delete('buy');
    history.pushState(null, '', u.pathname + u.search);
    route();
    window.scrollTo(0, 0);
  }
  window.addEventListener('popstate', function () { if (S.me) route(); });
  function route() {
    var buy = new URL(location.href).searchParams.get('buy');
    if (buy === 'credits') return checkoutCredits();
    if (buy === 'annual' && !hasPlan(S.account)) return checkoutAnnual();
    var want = S.openTab || new URL(location.href).searchParams.get('tab'); S.openTab = null;
    if (['places', 'leads', 'searches', 'plan', 'api', 'account'].indexOf(want) < 0) want = null;
    shell(buy === 'annual' ? 'plan' : want);
  }
  function openTab(name) { // from the account menu: works on the checkout pages too
    if ($('#tab-' + name)) { tab(name); window.scrollTo(0, 0); return; }
    S.openTab = name; go('');
  }

  // ---------- checkout: annual plan (its own page; nothing about API credit) ----------
  function annualPoints() {
    return [
      ['phone', '250 numbers to call in a year', 'Open a place and get the poster’s number, with Call and WhatsApp in one tap. About ₹200 a lead.'],
      ['clock', 'New places a few times a day', 'Flats and rooms across Bangalore, so you can call before other brokers do.'],
      ['shield', 'Broker posts filtered out', 'You reach owners and tenants. Places we know are taken are marked, and you never spend a lead on them.'],
      ['sun', 'Your areas in your inbox at 9 AM', 'Save a search and get its new places every morning.'],
      ['sheet', 'Download to Excel', 'Take your list into a sheet to plan calls and follow-ups.'],
      ['repeat', 'Reopen free, all year', 'A number you opened stays open. Renew before the year ends and your price stays the same.']
    ];
  }
  function pointsHTML(list) { return '<ul class="ba-points">' + list.map(function (p) { return '<li>' + ico(p[0]) + '<div><b>' + esc(p[1]) + '</b><span>' + esc(p[2]) + '</span></div></li>'; }).join('') + '</ul>'; }
  function ladderBox() { return '<div class="ladder" data-ladder hidden><div class="steps"></div><p class="tier-note" data-ladder-cap></p></div>'; }
  function annualCard(renew) {
    var a = S.account, pp = renew && a && a.price_paise ? { price_paise: a.price_paise } : price;
    if (!pp) return '<div class="price-card"><p>The price could not load. Please refresh the page.</p></div>';
    var gst = pp.gst_paise != null ? pp.gst_paise : Math.round(pp.price_paise * 0.18), total = pp.total_paise || pp.price_paise + gst;
    return '<div class="price-card ba-pay"><p class="plan-label">' + (renew ? 'Renew the annual plan' : 'Annual plan') + '</p>' +
      '<p class="amount">' + money(pp.price_paise) + ' <small>+ GST a year</small></p><p class="total">' + money(total) + ' including GST</p>' +
      '<ul>' + ['250 leads for 365 days', 'All of Bangalore, new places every day', 'GST invoice. No auto renewal.'].map(function (t) { return '<li>' + TICK + esc(t) + '</li>'; }).join('') + '</ul>' +
      (renew ? '<p class="tier-note">Your price stays ' + money(pp.price_paise) + ' + GST. The new year starts when the current one ends.</p>' : ladderBox()) +
      '<button class="cta" type="button" id="bpayannual">Pay ' + money(pp.price_paise) + ' + GST</button>' +   // owner: the GST total shows in Razorpay
      '<p class="ba-fine">' + ico('lock') + 'Secure payment by Razorpay. We ask for your invoice details after you pay.</p></div>';
  }
  function bindAnnual(scope, renew) {
    var b = $('#bpayannual', scope); if (!b) return;
    if (!renew && price) { drawLadder(price); var l = $('[data-ladder]', scope); if (l && price.left_at_price != null) l.hidden = false; }
    b.addEventListener('click', function () {
      track('broker_checkout_start', { kind: 'annual', renewal: !!renew });
      pay({ kind: 'annual' }, b);
    });
  }
  function checkoutAnnual() {
    track('broker_checkout_view', { kind: 'annual' });
    root.innerHTML = '<section class="ba-co"><a class="ba-back" href="/brokers/app/" data-nav="">← Browse places first</a><div class="ba-co-grid">' +
      '<div><p class="ba-eyebrow">For rental brokers in Bangalore</p><h1>Call new owners <em>before other brokers.</em></h1>' +
      '<p class="ba-lede">One payment for the year. You pay first, then tell us where to send your GST invoice.</p>' + pointsHTML(annualPoints()) + '</div>' +
      '<div>' + annualCard(false) + '<p class="ba-other">Building your own software? <a href="/brokers/app/?buy=credits" data-nav="credits">Buy API credit instead</a></p></div></div></section>';
    bindAnnual(root, false); navLinks(root);
  }

  // ---------- checkout: API credit (its own page; nothing about the annual plan's leads) ----------
  function creditCard() {
    return '<div class="price-card ba-pay"><p class="plan-label">API credit</p>' +
      '<div class="ba-packs" role="radiogroup" aria-label="Credit amount">' + PACKS.map(function (r, i) {
        return '<button type="button" role="radio" data-pack="' + r + '" aria-checked="' + (i === 0) + '"><b>' + inr(r) + '</b><span>' + n(r / LEAD) + ' contacts</span></button>';
      }).join('') + '</div>' +
      '<label class="ba-field">Another amount, from ₹5,000<input type="number" inputmode="numeric" min="5000" step="500" id="ccustom" placeholder="₹"></label>' +
      '<p class="ba-sum" id="csum"></p><button class="cta" type="button" id="bpaycredit">Pay</button><p class="ba-err" id="cerr" hidden></p>' +
      '<p class="ba-fine">' + ico('lock') + 'Secure payment by Razorpay. We ask for your invoice details after you pay.</p></div>';
  }
  function bindCredit(scope) {
    var chosen = PACKS[0], packs = $$('[data-pack]', scope), custom = $('#ccustom', scope);
    function upd() {
      var gst = Math.round(chosen * 100 * 0.18), total = chosen * 100 + gst;
      $('#csum', scope).innerHTML = inr(chosen) + ' credit + GST ' + money(gst) + ' = <b>' + money(total) + '</b><span>About ' + n(Math.floor(chosen / LEAD)) + ' contacts with a phone</span>';
      $('#bpaycredit', scope).textContent = 'Pay ' + inr(chosen) + ' + GST';
    }
    packs.forEach(function (b) { b.addEventListener('click', function () { chosen = +b.getAttribute('data-pack'); custom.value = ''; packs.forEach(function (x) { x.setAttribute('aria-checked', x === b ? 'true' : 'false'); }); upd(); }); });
    custom.addEventListener('input', function () { var v = Math.round(+custom.value || 0); if (v) { chosen = v; packs.forEach(function (x) { x.setAttribute('aria-checked', 'false'); }); upd(); } });
    $('#bpaycredit', scope).addEventListener('click', function () {
      var err = $('#cerr', scope); err.hidden = true;
      if (chosen < 5000) { err.hidden = false; err.textContent = 'The smallest top-up is ₹5,000.'; return; }
      if (chosen > 1000000) { err.hidden = false; err.textContent = 'The largest top-up is ₹10,00,000. Add the rest in a second payment.'; return; }
      track('broker_checkout_start', { kind: 'credit', credit: chosen });
      pay({ kind: 'credit', credit_paise: chosen * 100 }, $('#bpaycredit', scope));
    });
    upd();
  }
  function checkoutCredits() {
    track('broker_checkout_view', { kind: 'credit' });
    var a = S.account;
    root.innerHTML = '<section class="ba-co"><a class="ba-back" href="/brokers/app/" data-nav="">← Dashboard</a><div class="ba-co-grid">' +
      '<div><p class="ba-eyebrow">HiFlatmate API</p><h1>Pay only for <em>the contacts you unlock.</em></h1>' +
      '<p class="ba-lede">Prepaid credit for the API. No monthly fee and no plan to buy.' + (hasCredit(a) ? ' You have <b>' + money(a.credit_paise) + '</b> now.' : '') + '</p>' +
      pointsHTML([
        ['phone', '₹200 a contact with a phone', '₹100 when the poster shared no number. Plus GST.'],
        ['code', 'Searching is free', 'Pull places, areas, rents and changes as JSON. You pay only when you unlock a contact.'],
        ['repeat', 'A second unlock costs nothing', 'Retry safely. The same place always returns the same contact for free.'],
        ['clock', 'Valid for 365 days', 'The oldest credit is used first. Unused credit is not refunded.']
      ]) + '<p class="ba-other"><a href="/brokers/api/docs/">Read the API docs</a></p></div>' +
      '<div>' + creditCard() + '<p class="ba-other">Want the dashboard, the 9 AM email and 250 leads? <a href="/brokers/app/?buy=annual" data-nav="annual">See the annual plan</a></p></div></div></section>';
    bindCredit(root); navLinks(root);
  }
  function navLinks(scope) {
    $$('[data-nav]', scope).forEach(function (l) { l.addEventListener('click', function (e) { if (e.metaKey || e.ctrlKey) return; e.preventDefault(); go(l.getAttribute('data-nav')); }); });
  }

  // ---------- after payment: success, then invoice details (can wait) ----------
  function paidView(kind, o) {
    var a = S.account || {}, credit = kind === 'credit';
    var head = credit ? '<h1>' + money(o.breakdown ? o.breakdown.taxable_paise : 0) + ' credit <em>is ready to use.</em></h1>'
      : '<h1>Payment received. <em>Your plan is active.</em></h1>';
    var sub = credit ? 'Create an API key next. Your credit is valid for 365 days.' : 'You have ' + leadsLeft(a) + ' leads until ' + day(a.period_ends_at || a.ends_at) + '.';
    root.innerHTML = '<section class="ba-done"><span class="ba-check" aria-hidden="true">' + TICK + '</span>' + head + '<p class="ba-lede">' + esc(sub) + '</p>' +
      (billed(a) ? '<p class="ba-lede">Your GST invoice is on its way to ' + esc(a.invoice_email) + '.</p><button class="cta" type="button" id="bnext">' + (credit ? 'Create an API key' : 'Find places to call') + '</button>'
        : '<div class="ba-card ba-inv"><h2>Where should we send <em>your GST invoice?</em></h2><p class="ba-muted">Takes a minute. Add your GSTIN to claim the tax credit.</p><div id="dbill"></div></div>') +
      '</section>';
    history.replaceState(null, '', location.pathname); window.scrollTo(0, 0);   // a reload must not open the checkout again
    function next() { go(''); tab(credit ? 'api' : 'places'); }
    if (billed(a)) $('#bnext').addEventListener('click', next);
    else billingForm($('#dbill'), { submit: 'Send my invoice', later: true }, function (saved) { if (saved) toast('Thank you. Your invoice is on its way.'); next(); });
  }

  // ---------- dashboard shell ----------
  function meterHTML() {
    var a = S.account, out = [];
    if (hasPlan(a)) {
      out.push('<span><b>' + leadsLeft(a) + '</b> leads left</span>');
      out.push('<span>Plan until <b>' + esc(day(a.period_ends_at || a.ends_at)) + '</b></span>');
    }
    if (hasCredit(a)) out.push('<span><b>' + money(a.credit_paise) + '</b> credit</span>');
    return out.join('');
  }
  function refreshMeter() { var m = $('#bmeter'); if (m) m.innerHTML = meterHTML(); notes(); selSync(); }
  function shell(first) {
    var a = S.account, who = (a && a.company) || (S.me.user && (S.me.user.name || S.me.user.phone)) || '';
    root.innerHTML = '<div class="ba-head"><div><p class="ba-eyebrow">' + esc(who) + '</p><h1>Your <em>leads</em></h1></div><div class="ba-meter" id="bmeter">' + meterHTML() + '</div></div>' +
      '<div id="bnote"></div>' +
      '<div class="ba-tabs" role="tablist">' + [['places', 'Places'], ['leads', 'My leads'], ['searches', 'Saved searches'], ['plan', 'Annual plan'], ['api', 'API'], ['account', 'Account']].map(function (t) {
        return '<button type="button" role="tab" id="tab-' + t[0] + '" aria-controls="p-' + t[0] + '" aria-selected="false" data-tab="' + t[0] + '">' + t[1] + '</button>';
      }).join('') + '</div>' +
      ['places', 'leads', 'searches', 'plan', 'api', 'account'].map(function (k) { return '<section class="ba-panel" role="tabpanel" id="p-' + k + '" aria-labelledby="tab-' + k + '" hidden></section>'; }).join('');
    $$('[data-tab]').forEach(function (b) { b.addEventListener('click', function () { tab(b.getAttribute('data-tab')); }); });
    notes();
    tab(first || 'places');
  }
  function tab(name) {
    if (S.tabSeen !== name) { S.tabSeen = name; track('broker_tab_view', { tab: name, paid: hasPlan(S.account) || hasCredit(S.account) }); }
    $$('[data-tab]').forEach(function (b) { b.setAttribute('aria-selected', b.getAttribute('data-tab') === name ? 'true' : 'false'); });
    $$('.ba-panel').forEach(function (p) { p.hidden = p.id !== 'p-' + name; });
    var tb = $('#tab-' + name), bar = tb && tb.parentNode;   // phone: the chosen tab scrolls into view
    if (bar && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = Math.max(0, tb.offsetLeft - bar.offsetLeft - 16);
    if (name === 'places' && !$('#plist')) placesPanel();
    if (name === 'leads') leadsPanel(false);
    if (name === 'searches') searchesPanel();
    if (name === 'plan') planPanel();
    if (name === 'api') apiPanel();
    if (name === 'account') accountPanel();
  }
  function notes() { // one short line at a time; the most urgent first
    var box = $('#bnote'); if (!box) return;
    var a = S.account;
    if (a && a.invoice_waiting && !billed(a)) {
      box.innerHTML = '<div class="ba-note"><p><b>Your GST invoice is waiting.</b> Tell us where to send it.</p><button class="ba-btn" type="button" data-to="account">Add invoice details</button></div>';
    } else if (!hasPlan(a) && !hasCredit(a)) {
      box.innerHTML = '<div class="ba-note"><p><b>Browsing is free.</b> Get the annual plan to open numbers: 250 leads for a year.</p><a class="cta" href="/brokers/app/?buy=annual" data-nav="annual">Get annual plan</a></div>';
    } else if (hasPlan(a) && leadsLeft(a) <= 10) {
      box.innerHTML = '<div class="ba-note"><p><b>' + leadsLeft(a) + ' leads left.</b> Renew the plan, or add credit for extra contacts at ₹200 each + GST.</p><button class="ba-btn" type="button" data-to="plan">See options</button></div>';
    } else box.innerHTML = '';
    $$('[data-to]', box).forEach(function (b) { b.addEventListener('click', function () { tab(b.getAttribute('data-to')); }); });
    navLinks(box);
  }

  // ---------- places ----------
  function sel(name, label, values, cur, anyText) {
    return '<label class="ba-field">' + label + '<select name="' + name + '"><option value="">' + (anyText || 'Any') + '</option>' + values.map(function (v) {
      var val = Array.isArray(v) ? v[0] : v, txt = Array.isArray(v) ? v[1] : v;
      return '<option value="' + esc(val) + '"' + (String(cur) === String(val) ? ' selected' : '') + '>' + esc(txt) + '</option>';
    }).join('') + '</select></label>';
  }
  var AGES = [['0-7', 'In the last 7 days'], ['8-15', '8 to 15 days ago'], ['16-30', '16 to 30 days ago'], ['31-', 'More than 30 days ago']];
  function ageOf(f) { return f.min_days != null || f.max_days != null ? (f.min_days || 0) + '-' + (f.max_days != null ? f.max_days : '') : ''; }
  function placesPanel() {
    var o = opts(), f = S.filters, p = $('#p-places'), areas = f.area || [];
    var more = !!(f.rent_min || f.furn || f.status || f.q || f.has_phone === '0');
    p.innerHTML = '<form class="ba-filters" id="ffilters">' +
      '<div class="ba-field ba-areas"><span>Areas</span><details class="areas"><summary id="areasum">' + (areas.length ? esc(areas.join(', ')) : 'All areas') + '</summary><div class="list"><input type="search" class="ba-afind" placeholder="Find an area" aria-label="Find an area">' +
      (o.areas.length ? o.areas.map(function (a) { return '<label><input type="checkbox" name="area" value="' + esc(a) + '"' + (areas.indexOf(a) >= 0 ? ' checked' : '') + '>' + esc(a) + '</label>'; }).join('') : '<p class="ba-muted">No area list yet.</p>') +
      '</div></details></div>' +
      sel('kind', 'Type', o.kinds.map(function (k) { return [k, KIND_SHORT[k] || k]; }), f.kind) +
      sel('age', 'First posted', AGES, ageOf(f), 'Any time') +
      sel('bhk', 'BHK', [['1', '1 BHK'], ['2', '2 BHK'], ['3', '3 BHK'], ['4', '4+ BHK']], f.bhk) +
      '<label class="ba-field">Rent up to<input name="rent_max" type="number" inputmode="numeric" min="0" step="500" value="' + esc(f.rent_max || '') + '" placeholder="₹ any"></label>' +
      '<label class="ba-check-field"><input type="checkbox" name="has_phone" value="1"' + (f.has_phone === '1' ? ' checked' : '') + '> With phone only</label>' +
      '<details class="ba-more"' + (more ? ' open' : '') + '><summary>More filters</summary><div class="ba-more-grid">' +
      '<label class="ba-field">Rent from<input name="rent_min" type="number" inputmode="numeric" min="0" step="500" value="' + esc(f.rent_min || '') + '" placeholder="₹"></label>' +
      sel('furn', 'Furnishing', o.furn, f.furn) +
      sel('status', 'Status', [['all', 'Live and taken'], ['closed', 'Taken only']], f.status, 'Live only') +
      '<label class="ba-field ba-wide">Search words<input name="q" type="search" value="' + esc(f.q || '') + '" placeholder="Society, road, landmark"></label>' +
      '</div></details>' +
      '<div class="ba-factions"><button class="ba-btn ink" type="submit">Show places</button><button class="ba-link" type="button" id="bsave">Save this search</button></div>' +
      '</form>' +
      '<div class="ba-toolbar"><p><b id="bcount">Loading…</b> <span id="fsum">' + esc(filterSummary(f)) + '</span></p><div><span class="ba-muted ba-cost">Opening a contact uses 1 lead (½ without a phone). Reopening is free.</span><button class="ba-btn" type="button" id="bexport">' + ico('sheet') + 'Excel</button></div></div>' +
      '<div class="ba-selbar" id="bselbar" hidden><label class="ba-check-field"><input type="checkbox" id="bselall" aria-label="Select all places for Excel"> Select all</label><span class="ba-muted" id="bselnote" aria-live="polite"></span></div>' +
      '<div class="ba-list" id="plist"></div><div class="ba-moreplaces"><button class="ba-btn" type="button" id="bmore" hidden>Show more places</button></div>';
    var form = $('#ffilters');
    form.addEventListener('submit', function (e) { e.preventDefault(); S.filters = readFilters(form); fetchPlaces(false); $('#fsum').textContent = filterSummary(S.filters); });
    form.addEventListener('change', function (e) { if (e.target.name === 'area') { var a = readFilters(form).area || []; $('#areasum').textContent = a.length ? a.join(', ') : 'All areas'; } });
    var ad = $('details.areas', form), af = $('.ba-afind', form);
    af.addEventListener('input', function () { var q = af.value.trim().toLowerCase(); $$('.list label', ad).forEach(function (l) { l.hidden = !!q && l.textContent.toLowerCase().indexOf(q) < 0; }); });
    af.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
    ad.addEventListener('toggle', function () { if (ad.open) af.focus(); });
    document.addEventListener('click', function (e) { if (ad.open && !ad.contains(e.target)) ad.open = false; });
    ad.addEventListener('keydown', function (e) { if (e.key === 'Escape') { ad.open = false; $('summary', ad).focus(); } });
    $('#bsave').addEventListener('click', function () { S.filters = readFilters(form); saveSearchDialog(); });
    $('#bexport').addEventListener('click', function () { S.filters = readFilters(form); exportDialog(); });
    $('#bmore').addEventListener('click', function () { fetchPlaces(true); });
    $('#bselall').addEventListener('change', function (e) { selectAll(e.target.checked); });
    fetchPlaces(false);
  }
  function readFilters(form) {
    var fd = new FormData(form), f = {};
    fd.forEach(function (v, k) {
      if (v === '' || v == null) return;
      if (k === 'area') (f.area = f.area || []).push(v);
      else if (k === 'age') { var m = String(v).split('-'); f.min_days = m[0]; if (m[1]) f.max_days = m[1]; }   // "8-15" -> min 8, max 15
      else f[k] = v;
    });
    return f;
  }
  function query(f, cursor) {
    var q = new URLSearchParams();
    Object.keys(f).forEach(function (k) { if (k === 'area') f.area.forEach(function (a) { q.append('area', a); }); else q.set(k, f[k]); });
    if (cursor) q.set('cursor', cursor);
    q.set('limit', '50');
    return q.toString();
  }
  function fetchPlaces(more) {
    var list = $('#plist'), btn = $('#bmore');
    if (!more) { S.places = []; S.cursor = null; list.innerHTML = '<p class="ba-empty">Loading places…</p>'; }
    btn.disabled = true;
    api('/api/broker/places?' + query(S.filters, more ? S.cursor : null)).then(function (x) {
      btn.disabled = false;
      if (!x.r.ok) { $('#bcount').textContent = ''; list.innerHTML = '<p class="ba-empty">' + esc(errText(x.j, 'We could not load places. Please try again.')) + '</p>'; selSync(); return; }
      var ps = x.j.places || [];
      S.cursor = x.j.next_cursor || null; S.total = x.j.total != null ? x.j.total : S.total;
      if (!more) list.innerHTML = '';
      S.places = S.places.concat(ps);
      if (!S.places.length) list.innerHTML = '<p class="ba-empty">No places match these filters. Try fewer filters.</p>';
      ps.forEach(function (pl) { if (S.selected[pl.place_id]) S.selected[pl.place_id] = pl; list.insertAdjacentHTML('beforeend', placeHTML(pl)); bindPlace(list.lastElementChild, pl); });
      btn.hidden = !S.cursor; selSync();
      $('#bcount').textContent = (S.total != null ? n(S.total) : S.places.length) + ' places';
      var fk = Object.keys(S.filters).filter(function (k) { var v = S.filters[k]; return v != null && v !== '' && !(Array.isArray(v) && !v.length); });
      track('broker_places_search', { more: !!more, filters: fk.sort().join(','), areas: (S.filters.area || []).length, results: S.total != null ? S.total : S.places.length, paid: hasPlan(S.account) || hasCredit(S.account) });
    }).catch(function () { btn.disabled = false; list.innerHTML = '<p class="ba-empty">We could not reach the server.</p>'; selSync(); });
  }
  // ---------- ticks: Select all, up to what the account can open (owner, 5 Dec 2026: "Add a Select All checkbox on the
  // top ... Limit the maximum selection to the number of credits they have"). A ticked place counts what its number
  // costs in the Excel: 1 lead with a phone, half a lead without, from the plan leads first, then credit (Rs 200 /
  // Rs 100), in the same order as the server (hfapi/broker_plan.py export_plan). Places opened before and places that
  // are not live cost nothing, so they can always be ticked. Select all ticks the places on screen from the top.
  var LEAD_PAISE = { 2: 20000, 1: 10000 };   // units (half a lead each) -> credit price, as LEAD_PAISE in broker_plan.py
  function tickCost(p) { return p.opened || S.leads[p.place_id] || p.status !== 'live' ? 0 : (p.has_phone ? 2 : 1); }
  function purse() { var a = S.account || {}; return { units: hasPlan(a) ? (a.units_left != null ? +a.units_left || 0 : Math.round(leadsLeft(a) * 2)) : 0, paise: +a.credit_paise || 0 }; }
  function payTick(b, u) { if (!u) return true; if (b.units >= u) { b.units -= u; return true; } if (b.paise >= LEAD_PAISE[u]) { b.paise -= LEAD_PAISE[u]; return true; } return false; }
  function purseAfterTicks() { var b = purse(); Object.keys(S.selected).forEach(function (id) { payTick(b, tickCost(S.selected[id])); }); return b; }
  function fullText(left) {
    var paid = hasPlan(S.account) || hasCredit(S.account);
    return ' ' + (left ? n(left) + ' place' + (left === 1 ? ' is' : 's are') + ' not ticked. ' : '') +
      (paid ? '<b>Your leads and credit cover no more places.</b> <a href="/brokers/app/?buy=credits" data-nav="credits">Add credit</a>'
        : '<b>Opening contacts needs the annual plan.</b> <a href="/brokers/app/?buy=annual" data-nav="annual">Get annual plan</a>');
  }
  function selSync(extra) {
    var bar = $('#bselbar'), all = $('#bselall'), note = $('#bselnote'); if (!bar) return;
    var boxes = $$('#plist .ba-row .sel'), on = boxes.filter(function (x) { return x.checked; }).length;
    bar.hidden = !boxes.length;
    all.checked = !!boxes.length && on === boxes.length; all.indeterminate = on > 0 && on < boxes.length;
    var a = S.account || {}, k = Object.keys(S.selected).length, b0 = purse(), b = purseAfterTicks(), u = (b0.units - b.units) / 2, c = b0.paise - b.paise, cap = [];
    if (hasPlan(a)) cap.push(n(leadsLeft(a)) + ' lead' + (leadsLeft(a) === 1 ? '' : 's') + ' left');
    if (hasCredit(a)) cap.push(money(a.credit_paise) + ' credit');
    var t = k ? n(k) + ' selected · ' + (u || c ? 'uses ' + (u ? n(u) + ' lead' + (u === 1 ? '' : 's') : '') + (u && c ? ' and ' : '') + (c ? money(c) + ' credit' : '') : 'no new leads') + '.'
      : cap.length ? 'Ticks stop at your ' + cap.join(' and ') + '.' : 'Places you opened and taken places can be ticked.';
    note.innerHTML = esc(t) + (extra || '');
    navLinks(note);
  }
  function tickPlace(p, box) {
    if (!box.checked) { untick(p.place_id); selSync(); return; }
    if (!payTick(purseAfterTicks(), tickCost(p))) { box.checked = false; track('broker_select_capped', { from: 'tick' }); selSync(fullText(0)); return; }
    S.selected[p.place_id] = p; selSync();
  }
  function untick(id) { var keep = {}; Object.keys(S.selected).forEach(function (k) { if (k !== id) keep[k] = S.selected[k]; }); S.selected = keep; }
  function selectAll(on) {
    var rows = $$('#plist .ba-row'), byId = {};
    S.places.forEach(function (p) { byId[p.place_id] = p; });
    if (!on) { S.selected = {}; rows.forEach(function (r) { var x = $('.sel', r); if (x) x.checked = false; }); track('broker_select_all', { on: false }); selSync(); return; }
    var b = purseAfterTicks(), added = 0, left = 0;
    rows.forEach(function (r) {
      var x = $('.sel', r), p = byId[r.getAttribute('data-id')];
      if (!x || !p || S.selected[p.place_id]) return;
      if (payTick(b, tickCost(p))) { S.selected[p.place_id] = p; x.checked = true; added++; } else left++;
    });
    if (!added && left) return selectAll(false);   // nothing more fits: a second click clears the ticks
    track('broker_select_all', { on: true, added: added, left_out: left, shown: rows.length });
    selSync(left ? fullText(left) : '');
  }
  function chipsHTML(p) {
    var c = [];
    if (p.status === 'closed') c.push(['closed', (p.closed && CLOSED[p.closed.reason]) || 'Taken']);
    else if (p.status === 'held') c.push(['closed', 'On hold for review']);
    else if ((p.days_on_market || 0) <= 1) c.push(['new', 'New today']);
    if (p.rent_change && p.rent_change < 0) c.push(['down', 'Rent cut ' + inr(Math.abs(p.rent_change))]);
    if ((p.reposts || 1) > 1) c.push(['', 'Reposted']); // the count is held back until the repost check (review 1 Dec 2026)
    if (!p.has_phone) c.push(['off', 'No phone']);
    return c.length ? '<div class="ba-chips">' + c.map(function (x) { return '<span class="ba-chip ' + x[0] + '">' + esc(x[1]) + '</span>'; }).join('') + '</div>' : '';
  }
  function actHTML(p) {
    if (p.opened || S.leads[p.place_id]) return '<button class="ba-btn sm" type="button" data-show>Show contact</button>';
    if (p.status !== 'live') return '<span class="ba-muted">' + (p.status === 'held' ? 'On hold' : 'Taken') + '</span>';
    return '<button class="ba-btn sm" type="button" data-open title="Uses ' + (p.has_phone ? '1 lead' : 'half a lead') + '">' + ico('phone') + 'Open contact</button>';
  }
  function placeHTML(p, o) {
    o = o || {};
    var k = p.kind || '', b = bhkTxt(p.bhk);   // same words as the landing cards
    var what = k.indexOf('Whole') === 0 ? (b ? b + ' whole flat' : 'Whole flat') : k.indexOf('PG') === 0 ? 'PG room' : (b ? 'Room in ' + b + ' flat' : 'Room in a shared flat');
    var meta = [o.note, p.soc, p.posted ? 'Posted ' + day(p.posted) : '', p.furn, p['for'], p.deposit ? 'Deposit ' + inr(p.deposit) : ''].filter(Boolean).join(' · ');
    return '<article class="ba-row' + (p.status !== 'live' && !o.mine ? ' off' : '') + (o.mine ? ' mine' : '') + '" data-id="' + esc(p.place_id) + '">' +
      (o.mine ? '' : '<input class="sel" type="checkbox" aria-label="Select for Excel"' + (S.selected[p.place_id] ? ' checked' : '') + '>') +
      (p.photo ? '<img class="ph" src="' + esc(p.photo) + '" alt="" loading="lazy" decoding="async">' : '<span class="ph none" aria-hidden="true">' + ico(p.kind && p.kind.indexOf('Whole') === 0 ? 'sheet' : 'phone') + '</span>') +
      '<div class="main"><h3>' + esc(p.area || 'Place') + ' <span>' + esc(what) + '</span></h3><p>' + esc(meta) + '</p>' + chipsHTML(p) + '</div>' +
      '<div class="side"><div class="rent">' + (p.rent ? inr(p.rent) : '') + '</div><div class="act">' + actHTML(p) + '</div></div>' +
      '<div class="slot"></div></article>';
  }
  function bindPlace(el, p) {
    var tick = $('.sel', el);
    if (tick) tick.addEventListener('change', function (e) { tickPlace(p, e.target); });
    var o = $('[data-open]', el), s = $('[data-show]', el);
    if (o) o.addEventListener('click', function () { openLead(el, p, o); });
    if (s) s.addEventListener('click', function () { showLead(el, p, s); });
  }
  function openLead(el, p, btn) {
    var slot = $('.slot', el);
    if (!hasPlan(S.account) && !hasCredit(S.account)) {
      slot.innerHTML = '<div class="ba-lead"><p><b>Get the annual plan to open this number.</b> 250 leads for a year.</p><a class="cta" href="/brokers/app/?buy=annual" data-nav="annual">Get annual plan</a></div>';
      navLinks(slot); track('broker_open_without_plan', { place_id: p.place_id }); return;
    }
    btn.disabled = true; btn.textContent = 'Opening…';
    api('/api/broker/open', { method: 'POST', body: { place_id: p.place_id } }).then(function (x) {
      if (x.r.ok && x.j.lead) {
        S.leads[p.place_id] = x.j.lead; p.opened = true;
        if (x.j.account) { S.account = x.j.account; refreshMeter(); }
        track('broker_lead_opened', { place_id: p.place_id, has_phone: !!p.has_phone, units: x.j.units, paise: x.j.paise, via: 'dashboard' });
        $('.act', el).innerHTML = actHTML(p); bindPlace(el, p);
        slot.innerHTML = leadHTML(x.j.lead); var sb = $('[data-show]', el); if (sb) sb.textContent = 'Hide contact'; return;
      }
      btn.disabled = false; btn.innerHTML = ico('phone') + 'Open contact';
      if (x.r.status === 402) {
        slot.innerHTML = '<div class="ba-lead"><p><b>No leads left.</b> Renew the annual plan, or add credit for extra contacts: ₹200 each with a phone, ₹100 without, + GST.</p><div class="ba-actions"><button class="ba-btn" type="button" data-to="plan">See options</button></div></div>';
        $('[data-to]', slot).addEventListener('click', function () { tab('plan'); });
      } else if (x.r.status === 409) {
        slot.innerHTML = '<div class="ba-lead">This place is taken or on hold. Nothing was used.</div>';
      } else slot.innerHTML = '<div class="ba-lead">' + esc(errText(x.j, 'We could not open this contact. Nothing was used. Please try again.')) + '</div>';
    }).catch(function () { btn.disabled = false; btn.textContent = 'Try again'; });
  }
  function showLead(el, p, btn) {
    var slot = $('.slot', el);
    if (slot.innerHTML) { slot.innerHTML = ''; btn.textContent = 'Show contact'; return; }
    if (S.leads[p.place_id]) { slot.innerHTML = leadHTML(S.leads[p.place_id]); btn.textContent = 'Hide contact'; return; }
    btn.disabled = true;
    api('/api/broker/lead/' + encodeURIComponent(p.place_id)).then(function (x) {
      btn.disabled = false;
      if (x.r.ok && x.j.lead) { S.leads[p.place_id] = x.j.lead; slot.innerHTML = leadHTML(x.j.lead); btn.textContent = 'Hide contact'; }
      else slot.innerHTML = '<div class="ba-lead">' + esc(errText(x.j, 'We could not load this contact.')) + '</div>';
    }).catch(function () { btn.disabled = false; });
  }
  function phoneParts(ph) {
    var d = String(ph || '').replace(/\D/g, '');
    if (d.length === 10) d = '91' + d;
    return { show: d.length === 12 && d.indexOf('91') === 0 ? '+91 ' + d.slice(2, 7) + ' ' + d.slice(7) : '+' + d, tel: '+' + d, wa: d };
  }
  function safeUrl(u) { return /^(https?:|mailto:|tel:)/i.test(u || '') ? u : ''; }
  function leadHTML(l) {
    var c = l.contacts || {}, people = (c.people || []).filter(function (x) { return x && x.phone; }), seen = {}, h = '';
    people.forEach(function (x) { seen[String(x.phone).replace(/\D/g, '').slice(-10)] = 1; });
    (c.phones || []).forEach(function (ph) { var k = String(ph).replace(/\D/g, '').slice(-10); if (!seen[k]) { seen[k] = 1; people.push({ phone: ph }); } });
    if (people.length) {
      h += '<div class="people">' + people.map(function (x) {
        var p = phoneParts(x.phone);
        return '<div class="person"><div><div class="num">' + esc(p.show) + '</div>' + (x.name || x.role ? '<div class="ba-muted">' + esc([x.name, x.role].filter(Boolean).join(' · ')) + '</div>' : '') + '</div>' +
          '<div class="ba-actions"><a class="cta sm" href="tel:' + esc(p.tel) + '">Call</a><a class="ba-btn sm" href="https://wa.me/' + esc(p.wa) + '" target="_blank" rel="noopener">WhatsApp</a></div></div>';
      }).join('') + '</div>';
    }
    var extra = [];
    (c.whatsapp || []).forEach(function (u) { if (safeUrl(u)) extra.push('<a class="ba-btn sm" href="' + esc(u) + '" target="_blank" rel="noopener">WhatsApp link</a>'); });
    (c.emails || []).forEach(function (m) { extra.push('<a class="ba-btn sm" href="mailto:' + esc(m) + '">' + esc(m) + '</a>'); });
    (c.links || []).forEach(function (u) { if (safeUrl(u)) extra.push('<a class="ba-btn sm" href="' + esc(u) + '" target="_blank" rel="noopener nofollow">Contact link</a>'); });
    if (extra.length) h += '<div class="ba-actions">' + extra.join('') + '</div>';
    if (!people.length && !extra.length) h += '<p>The poster shared no phone number. Use the post link to message them.</p>';
    if (l.text) h += '<div class="text">' + esc(l.text) + '</div>';
    var links = [], loc = l.location;
    if (loc && (safeUrl(loc.maps) || (loc.lat && loc.lng))) links.push('<a class="ba-link" target="_blank" rel="noopener" href="' + esc(safeUrl(loc.maps) || ('https://www.google.com/maps?q=' + loc.lat + ',' + loc.lng)) + '">Map location</a>');
    if (safeUrl(l.post_url)) links.push('<a class="ba-link" target="_blank" rel="noopener nofollow" href="' + esc(l.post_url) + '">Open the post</a>');
    if (links.length) h += '<div class="ba-actions">' + links.join('') + '</div>';
    return '<div class="ba-lead ph-no-capture" data-clarity-mask="true">' + h + '</div>';
  }

  // ---------- dialogs ----------
  function dialog(title, html) {
    var d = document.createElement('div'); d.className = 'dlg ba-dlg'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', title);
    d.innerHTML = '<div class="in"><button class="x" type="button" aria-label="Close">×</button><h2>' + esc(title) + '</h2>' + html + '</div>';
    document.body.appendChild(d);
    function close() { d.remove(); document.removeEventListener('keydown', key); }
    function key(e) { if (e.key === 'Escape') close(); }
    $('.x', d).addEventListener('click', close);
    d.addEventListener('click', function (e) { if (e.target === d) close(); });
    document.addEventListener('keydown', key);
    var f = $('input,button:not(.x),select', d); if (f) f.focus();
    return { el: d, close: close };
  }
  function filterSummary(f) {
    var o = [(f.area && f.area.length) ? f.area.join(', ') : 'all of Bangalore'];   // where first, then the rest
    if (f.kind) o.push(KIND_SHORT[f.kind] || f.kind);
    if (f.bhk) o.push(f.bhk + ' BHK');
    if (f.rent_min || f.rent_max) o.push((f.rent_min ? inr(+f.rent_min) : '₹0') + ' to ' + (f.rent_max ? inr(+f.rent_max) : 'any rent'));
    if (f.furn) o.push(f.furn);
    if (f.has_phone === '1') o.push('with phone'); if (f.has_phone === '0') o.push('without phone');
    if (f.status) o.push(f.status === 'closed' ? 'taken only' : 'live and taken');
    if (f.reposted) o.push('reposted');
    var age = AGES.filter(function (x) { return x[0] === ageOf(f); })[0];
    if (age) o.push('first posted ' + age[1].toLowerCase()); else if (f.max_days) o.push('first posted up to ' + f.max_days + ' days ago');
    if (f.q) o.push('“' + f.q + '”');
    return 'in ' + o.join(' · ');
  }
  function saveSearchDialog() {
    var name = filterSummary(S.filters).replace(/^in /, '');
    var dl = dialog('Save this search', '<form class="ba-form" id="fsave"><p class="ba-muted">' + esc(name) + '</p>' +
      '<label class="ba-field">Name<input name="name" required maxlength="60" value="' + esc(name.charAt(0).toUpperCase() + name.slice(1, 60)) + '"></label>' +
      '<label class="ba-check-field"><input type="checkbox" name="email_daily" checked> Email me its new places every morning at 9</label>' +
      (!hasPlan(S.account) && !hasCredit(S.account) ? '<p class="ba-muted">The 9 AM email starts when you get the annual plan.</p>' : billed(S.account) ? '' : '<p class="ba-muted">The email goes to your invoice email. Add it under Invoices.</p>') +
      '<button class="cta" type="submit">Save search</button><p class="ba-err" id="saveerr" hidden></p></form>');
    $('#fsave').addEventListener('submit', function (e) {
      e.preventDefault();
      var fd = new FormData(e.target), body = { name: fd.get('name'), filters: S.filters, email_daily: !!fd.get('email_daily') };
      api('/api/broker/searches', { method: 'POST', body: body }).then(function (x) {
        if (!x.r.ok) { var er = $('#saveerr'); er.hidden = false; er.textContent = errText(x.j, 'We could not save this search.'); return; }
        S.searches = x.j.searches || S.searches; track('broker_search_saved', { email_daily: body.email_daily });
        dl.close(); toast('Search saved.');
      });
    });
  }
  function exportDialog() {
    if (!hasPlan(S.account) && !hasCredit(S.account)) {
      track('broker_export_without_plan');
      var pl = dialog('Download to Excel', '<p class="ba-muted">Excel download comes with the annual plan, with 250 leads for a year.</p><div class="ba-actions" style="margin-top:16px"><a class="cta" href="/brokers/app/?buy=annual" data-nav="annual">Get annual plan</a></div>');
      $$('[data-nav]', pl.el).forEach(function (l) { l.addEventListener('click', function (e) { e.preventDefault(); pl.close(); go('annual'); }); });
      return;
    }
    var nSel = Object.keys(S.selected).length;
    var dl = dialog('Download to Excel', '<form class="ba-form" id="fexp">' +
      '<label class="ba-check-field"><input type="radio" name="scope" value="filter" checked> All ' + esc(S.total != null ? n(S.total) : '') + ' places in this list</label>' +
      (nSel ? '<label class="ba-check-field"><input type="radio" name="scope" value="selected"> Only the ' + nSel + ' place' + (nSel === 1 ? '' : 's') + ' you ticked</label>' : '') +
      '<label class="ba-check-field"><input type="checkbox" name="contacts"> Add phone numbers (opens new leads)</label>' +
      '<p class="ba-muted">Without numbers, the file is free. Places you opened before are always free.</p>' +
      '<div id="exprev" class="ba-sum" aria-live="polite"></div>' +
      '<div class="ba-actions"><button class="cta" type="submit" id="bdl">Download</button></div><p class="ba-err" id="experr" hidden></p></form>');
    var form = $('#fexp'), prev = $('#exprev'), dlb = $('#bdl'), err = $('#experr'), checked = false;
    function body() {
      var fd = new FormData(form), b = { filters: S.filters, contacts: !!fd.get('contacts') };
      if (fd.get('scope') === 'selected') b.place_ids = Object.keys(S.selected);
      return b;
    }
    function preview() { // the cost shows before any lead is spent
      err.hidden = true; prev.textContent = 'Checking the cost…'; dlb.disabled = true;
      api('/api/broker/export/preview', { method: 'POST', body: body() }).then(function (x) {
        if (!x.r.ok) { prev.textContent = ''; err.hidden = false; err.textContent = errText(x.j, 'We could not check this download.'); return; }
        var j = x.j, t = '<b>' + n(j.rows || 0) + ' rows.</b> ';
        if (body().contacts) {
          t += 'Uses <b>' + ((j.units || 0) / 2) + ' leads</b>' + (j.paise ? ' and <b>' + money(j.paise) + '</b> of credit' : '') + ' for ' + (j.new_leads || 0) + ' new numbers.';
          if (j.units_left_after != null) t += ' Leads left after: ' + (j.units_left_after / 2) + '.';
        } else t += 'Public facts only. Nothing is used.';
        if (j.ok === false) t += '<br><b>Not enough leads or credit.</b> Tick fewer places.';
        prev.innerHTML = t; dlb.disabled = j.ok === false || !j.rows; checked = true;
      });
    }
    form.addEventListener('change', preview);
    preview();
    form.addEventListener('submit', function (e) {
      e.preventDefault(); if (!checked) return;
      dlb.disabled = true; dlb.textContent = 'Preparing…';
      var b = body(); b.confirm = true;
      fetch('/api/broker/export', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(function (r) {
        if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(errText(j, 'The download failed. Nothing was used.')); });
        var cd = r.headers.get('Content-Disposition') || '', m = cd.match(/filename="?([^";]+)"?/);
        return r.blob().then(function (blob) {
          var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = m ? m[1] : 'hiflatmate-leads.xlsx';
          document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
          track('broker_export', { contacts: b.contacts, scope: b.place_ids ? 'selected' : 'filter' });
          dl.close(); toast('Your file is downloading.');
          refreshMe(); if ($('#plist')) fetchPlaces(false);
        });
      }).catch(function (ex) { dlb.disabled = false; dlb.textContent = 'Download'; err.hidden = false; err.textContent = ex.message; });
    });
  }
  function refreshMe() {
    return api('/api/broker/me').then(function (x) { if (x.r.ok) { S.me = x.j; S.account = x.j.account || null; refreshMeter(); } });
  }

  // ---------- saved searches ----------
  function searchesPanel() {
    var p = $('#p-searches'); p.innerHTML = '<p class="ba-empty">Loading…</p>';
    api('/api/broker/searches').then(function (x) {
      S.searches = (x.r.ok && x.j.searches) || [];
      if (!S.searches.length) { p.innerHTML = '<div class="ba-card ba-blank">' + ico('sun') + '<h2>Your areas, <em>every morning.</em></h2><p class="ba-muted">Set filters on Places and press Save this search. Its new places come by email at 9 AM.</p><button class="ba-btn" type="button" data-to="places">Go to places</button></div>'; $('[data-to]', p).addEventListener('click', function () { tab('places'); }); return; }
      p.innerHTML = '<div class="ba-list">' + S.searches.map(function (s) {
        return '<div class="ba-row ba-srow" data-sid="' + esc(s.id) + '"><div class="main"><h3>' + esc(s.name) + '</h3><p>' + esc(filterSummary(s.filters || {})) + '</p></div>' +
          '<div class="ba-actions"><button class="ba-btn sm" type="button" data-apply>Show places</button>' +
          '<label class="ba-check-field"><input type="checkbox" data-mail' + (s.email_daily ? ' checked' : '') + '> 9 AM email</label>' +
          '<button class="ba-link" type="button" data-del>Delete</button></div></div>';
      }).join('') + '</div><p class="ba-muted ba-after">Up to 10 saved searches. The email goes to your invoice email when there are new places.</p>';
      $$('[data-sid]', p).forEach(function (row) {
        var s = S.searches.filter(function (z) { return String(z.id) === row.getAttribute('data-sid'); })[0];
        $('[data-apply]', row).addEventListener('click', function () { S.filters = s.filters || {}; var pl = $('#p-places'); pl.innerHTML = ''; tab('places'); });
        $('[data-mail]', row).addEventListener('change', function (e) {
          api('/api/broker/searches', { method: 'POST', body: { id: s.id, name: s.name, filters: s.filters, email_daily: e.target.checked } }).then(function (x) {
            if (!x.r.ok) { e.target.checked = !e.target.checked; toast(errText(x.j, 'We could not change the email setting.')); } else toast(e.target.checked ? 'Morning email on.' : 'Morning email off.');
          });
        });
        $('[data-del]', row).addEventListener('click', function () {
          if (!confirm('Delete the saved search “' + s.name + '”?')) return;
          api('/api/broker/searches/' + encodeURIComponent(s.id), { method: 'DELETE' }).then(function () { searchesPanel(); });
        });
      });
    });
  }

  // ---------- annual plan tab ----------
  function annualPitch(p) {
    var ended = S.account && S.account.price_paise;   // had a plan before
    p.innerHTML = '<div class="ba-co-grid ba-inpanel"><div><h2>' + (ended ? 'Your plan has ended. <em>Renew to call first.</em>' : 'Open every number <em>and call first.</em>') + '</h2>' +
      pointsHTML(annualPoints()) + '</div><div>' + annualCard(false) + '</div></div>';
    bindAnnual(p, false);
  }
  function planPanel() {
    var p = $('#p-plan'), a = S.account;
    if (!hasPlan(a)) { annualPitch(p); return; }
    var total = (a.units_total || 500) / 2, left = leadsLeft(a), used = total - left;
    p.innerHTML = '<div class="ba-co-grid ba-inpanel"><div class="ba-card"><p class="plan-label">Annual plan</p><h2>' + left + ' <em>leads left</em></h2>' +
      '<div class="ba-bar" role="img" aria-label="' + used + ' of ' + total + ' leads used"><i style="width:' + Math.min(100, Math.round(used / total * 100)) + '%"></i></div>' +
      '<p class="ba-muted">' + used + ' of ' + total + ' used · active until ' + esc(day(a.period_ends_at || a.ends_at)) + '</p>' +
      '<ul class="ba-ticks">' + (a.price_paise ? '<li>' + TICK + 'Your price: ' + money(a.price_paise) + ' + GST a year. It stays when you renew.</li>' : '') + '<li>' + TICK + 'Numbers you opened stay free to reopen.</li></ul>' +
      '<p class="ba-other">Out of leads before the year ends? Add credit for extra contacts at ₹200 each + GST. <a href="/brokers/app/?buy=credits" data-nav="credits">Add credit</a></p></div>' +
      '<div>' + annualCard(true) + '</div></div>';
    bindAnnual(p, true); navLinks(p);
  }

  // ---------- API tab: credit and keys (separate from the plan) ----------
  function apiPanel(newKey) {
    var p = $('#p-api'), a = S.account, me = S.me || {};
    var keys = (me.keys || []).filter(function (k) { return !k.revoked_at; });
    var h = '<div class="ba-co-grid ba-inpanel"><div class="ba-card"><p class="plan-label">API credit</p><h2>' + money(a ? a.credit_paise || 0 : 0) + '</h2>' +
      '<p class="ba-muted">₹200 a contact with a phone, ₹100 without, + GST. Valid 365 days from each top-up; the oldest is used first.' + (hasPlan(a) ? ' In the dashboard, credit is used only after your plan leads.' : '') + '</p>';
    if (a && a.credits && a.credits.length) h += '<table class="ba-table"><thead><tr><th>Credit left</th><th>Valid until</th></tr></thead><tbody>' + a.credits.map(function (c) { return '<tr><td>' + money(c.paise_left) + '</td><td>' + esc(day(c.expires_at)) + '</td></tr>'; }).join('') + '</tbody></table>';
    h += '<a class="' + (keys.length || !a ? 'cta' : 'ba-btn') + '" href="/brokers/app/?buy=credits" data-nav="credits">Add API credit</a></div>';   // one strong button: the next step
    h += '<div class="ba-card"><p class="plan-label">API keys</p><h2>Connect <em>your software.</em></h2><p class="ba-muted">Send the key as a Bearer token. It shows once when you create it. <a href="/brokers/api/docs/">Read the docs</a></p>' +
      (newKey ? '<div class="ba-keynote" role="status"><b>Your new key. Copy it now: it will not show again.</b><code class="keyshow">' + esc(newKey) + '</code><button class="ba-btn sm" type="button" id="bcopy">Copy key</button></div>' : '') +
      (keys.length ? '<table class="ba-table"><thead><tr><th>Key</th><th>Created</th><th>Last used</th><th></th></tr></thead><tbody>' + keys.map(function (k) {
        return '<tr><td><code>' + esc(k.prefix) + '…</code></td><td>' + esc(day(k.created_at)) + '</td><td>' + esc(day(k.last_used_at) || 'Never') + '</td><td><button class="ba-link" type="button" data-revoke="' + esc(k.id) + '">Revoke</button></td></tr>';
      }).join('') + '</tbody></table>' : '') +
      (a ? '<button class="' + (keys.length ? 'ba-btn' : 'cta') + '" type="button" id="bkey">Create a key</button>' : '<p class="ba-muted">Add API credit first. Then create your key here.</p>') + '</div></div>';
    p.innerHTML = h; navLinks(p);
    var cp = $('#bcopy', p);
    if (cp) cp.addEventListener('click', function () {
      (navigator.clipboard ? navigator.clipboard.writeText(newKey) : Promise.reject()).then(function () { cp.textContent = 'Copied'; toast('Key copied.'); },
        function () { var r = document.createRange(); r.selectNodeContents($('.keyshow', p)); var sl = getSelection(); sl.empty(); sl.addRange(r); toast('Key selected. Copy it with your keyboard.'); });
    });
    var kb = $('#bkey');
    if (kb) kb.addEventListener('click', function () {
      kb.disabled = true;
      api('/api/broker/keys', { method: 'POST', body: {} }).then(function (x) {
        kb.disabled = false;
        if (!x.r.ok) { toast(errText(x.j, 'We could not create a key.')); return; }
        track('broker_api_key_created');
        var key = x.j.key;
        api('/api/broker/me').then(function (y) { if (y.r.ok) { S.me = y.j; S.account = y.j.account || S.account; } apiPanel(key); },
                                   function () { apiPanel(key); });
      });
    });
    $$('[data-revoke]', p).forEach(function (b) {
      b.addEventListener('click', function () {
        if (!confirm('Revoke this key? Calls with it stop at once.')) return;
        api('/api/broker/keys/' + encodeURIComponent(b.getAttribute('data-revoke')), { method: 'DELETE' }).then(function () { refreshMe().then(apiPanel); });
      });
    });
  }

  // ---------- invoices tab: invoice details and invoices ----------
  var KIND_NAME = { annual: 'Annual plan', credit: 'API credit' };
  function accountPanel() {
    var p = $('#p-account'), me = S.me || {}, u = me.user || {}, a = S.account || {}, pays = me.payments || [];
    var login = [u.name, u.phone ? phoneParts(u.phone).show : '', u.email].filter(Boolean);
    var use = hasPlan(a) ? '<p>Annual plan until <b>' + esc(day(a.period_ends_at || a.ends_at)) + '</b></p><p><b>' + leadsLeft(a) + '</b> of ' + ((a.units_total || 500) / 2) + ' leads left</p>'
      : '<p>No annual plan yet. Browsing places is free.</p>';
    if (hasCredit(a)) use += '<p><b>' + money(a.credit_paise) + '</b> API credit</p>';
    p.innerHTML = '<div class="ba-acgrid ba-inpanel">' +
      '<div class="ba-card ph-no-capture" data-clarity-mask="true"><p class="plan-label">Your login</p><p class="ba-who">' + (login.length ? login.map(esc).join('<br>') : 'Logged in') + '</p>' +
        '<p class="ba-muted">To change your phone or email, write to <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a>.</p>' +
        '<div class="ba-actions"><button class="ba-btn" type="button" data-logout>Log out</button></div></div>' +
      '<div class="ba-card"><p class="plan-label">Plan and use</p>' + use + (me.leads_opened ? '<p class="ba-muted">' + n(me.leads_opened) + ' contact' + (me.leads_opened === 1 ? '' : 's') + ' opened in all. Reopening is free.</p>' : '') +
        '<div class="ba-actions"><button class="ba-btn sm" type="button" data-to="leads">My leads</button><button class="ba-btn sm" type="button" data-to="plan">' + (hasPlan(a) ? 'Annual plan' : 'Get annual plan') + '</button></div></div>' +
      '<div class="ba-card"><p class="plan-label">Payments and invoices</p>' + (pays.length ? '<table class="ba-table"><thead><tr><th>Date</th><th>For</th><th>Paid</th><th>Invoice</th></tr></thead><tbody>' + pays.map(function (x) {
          return '<tr><td>' + esc(day(x.paid_at)) + '</td><td>' + esc(KIND_NAME[x.kind] || x.kind) + '</td><td>' + money(x.total_paise) + '<br><small class="ba-muted">' + money(x.taxable_paise) + ' + ' + money(x.gst_paise) + ' GST</small></td><td>' +
            (x.invoice_url ? '<a href="' + esc(x.invoice_url) + '" target="_blank" rel="noopener">' + esc(x.invoice) + '</a>' : '<button class="ba-link" type="button" data-tobill>Add details</button>') + '</td></tr>';
        }).join('') + '</tbody></table>' : '<p class="ba-muted">No payments yet.</p>') + '</div>' +
      (pays.length || billed(a) ? '<div class="ba-card" id="billcard"><p class="plan-label">Invoice details</p>' + (a.invoice_waiting ? '<p class="ba-muted">Add these to get your GST invoice.</p>' : '') + '<div id="billform"></div></div>' : '') +   // asked after payment, not before
      '</div><p class="ba-muted ba-after">Questions: <a href="mailto:support@hiflatmate.com">support@hiflatmate.com</a></p>';
    if ($('#billform')) billingForm($('#billform'), {}, function () { refreshMe().then(function () { accountPanel(); }); });
    $$('[data-to]', p).forEach(function (b) { b.addEventListener('click', function () { tab(b.getAttribute('data-to')); }); });
    $$('[data-tobill]', p).forEach(function (b) { b.addEventListener('click', function () { var c = $('#billcard'); c.scrollIntoView({ behavior: 'smooth', block: 'start' }); var i = $('input', c); if (i) setTimeout(function () { i.focus(); }, 300); }); });
    $$('[data-logout]', p).forEach(function (b) { b.addEventListener('click', function () { logout(b); }); });
  }

  // ---------- My leads: every contact this account opened ----------
  function leadsPanel(more) {
    var p = $('#p-leads');
    if (!more) { S.leadCursor = 0; p.innerHTML = '<p class="ba-empty">Loading your leads…</p>'; }
    var btn = $('#lmore', p); if (btn) btn.disabled = true;
    api('/api/broker/leads?cursor=' + (S.leadCursor || 0)).then(function (x) {
      if (!x.r.ok) { p.innerHTML = '<p class="ba-empty">' + esc(errText(x.j, 'We could not load your leads. Please try again.')) + '</p>'; return; }
      var ls = x.j.leads || [];
      if (!more) {
        if (!ls.length) {
          p.innerHTML = '<div class="ba-card ba-blank">' + ico('phone') + '<h2>Numbers you open <em>stay here.</em></h2><p class="ba-muted">Open a contact on Places. It stays in this list, and reopening it is free.</p><button class="ba-btn" type="button" data-to="places">Go to places</button></div>';
          $('[data-to]', p).addEventListener('click', function () { tab('places'); }); return;
        }
        S.leadIds = x.j.place_ids || [];
        var canXl = hasPlan(S.account) || hasCredit(S.account);
        p.innerHTML = '<div class="ba-toolbar"><p><b>' + n(x.j.total) + '</b> contacts opened, newest first. Reopening is free.</p>' +
          (canXl ? '<div><button class="ba-btn" type="button" id="bleadxl">' + ico('sheet') + 'Excel of my leads</button></div>' : '') + '</div>' +
          '<div class="ba-list" id="llist"></div><div class="ba-moreplaces"><button class="ba-btn" type="button" id="lmore" hidden>Show more</button></div>';
        $('#lmore', p).addEventListener('click', function () { leadsPanel(true); });
        if (canXl) $('#bleadxl', p).addEventListener('click', function () { leadsExcel(this); });
      }
      var list = $('#llist', p);
      ls.forEach(function (l) {
        S.leads[l.place_id] = l; l.opened = true;
        list.insertAdjacentHTML('beforeend', placeHTML(l, { mine: true, note: 'Opened ' + day(l.opened_at) }));
        bindPlace(list.lastElementChild, l);
      });
      S.leadCursor = x.j.next_cursor || 0;
      var mb = $('#lmore', p); mb.hidden = !x.j.next_cursor; mb.disabled = false;
      if (!more) track('broker_leads_view', { total: x.j.total });
    }).catch(function () { p.innerHTML = '<p class="ba-empty">We could not reach the server.</p>'; });
  }
  function leadsExcel(btn) { // opened numbers are free, so this file uses no lead
    var ids = S.leadIds || []; if (!ids.length) return;
    btn.disabled = true; var t = btn.innerHTML; btn.textContent = 'Preparing…';
    fetch('/api/broker/export', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ place_ids: ids, contacts: true, confirm: true }) }).then(function (r) {
      if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(errText(j, 'The download failed. Nothing was used.')); });
      var cd = r.headers.get('Content-Disposition') || '', m = cd.match(/filename="?([^";]+)"?/);
      return r.blob().then(function (blob) {
        var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = m ? m[1].replace('places', 'my-leads') : 'hiflatmate-my-leads.xlsx';
        document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
        track('broker_export', { contacts: true, scope: 'my_leads' }); toast('Your file is downloading.');
      });
    }).catch(function (ex) { toast(ex.message); }).then(function () { btn.disabled = false; btn.innerHTML = t; });
  }

  // ---------- account menu and log out (every broker page) ----------
  function logout(btn) {
    if (btn) btn.disabled = true;
    track('broker_logout');
    function done() { try { if (window.hfReset) window.hfReset(); } catch (e) {} location.href = '/brokers/'; }
    api('/api/logout', { method: 'POST' }).then(done, done);
  }
  function accountMenu(u, inApp) {
    if (!u) return;
    var a = (S && S.account) || {}, name = a.company || u.name || '', sub = u.phone ? phoneParts(u.phone).show : (u.email || '');
    var first = (name || sub || '?').replace(/^\+91\s*/, '').trim().charAt(0).toUpperCase();
    $$('[data-login-link]').forEach(function (link) {
      var w = document.createElement('div'); w.className = 'ba-acct';
      w.innerHTML = '<button type="button" class="ba-acct-btn" aria-haspopup="true" aria-expanded="false" aria-label="Your account"><span class="av" aria-hidden="true">' + esc(first) + '</span><span class="nm">' + esc(inApp ? 'Account' : 'Dashboard') + '</span><svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg></button>' +
        '<div class="ba-acct-menu" hidden><div class="who ph-no-capture" data-clarity-mask="true"><b>' + esc(name || 'Your account') + '</b>' + (sub ? '<span>' + esc(sub) + '</span>' : '') + '</div>' +
        '<a href="/brokers/app/" data-goto="places">' + (inApp ? 'Places' : 'Open dashboard') + '</a><a href="/brokers/app/?tab=leads" data-goto="leads">My leads</a><a href="/brokers/app/?tab=account" data-goto="account">Account and invoices</a>' +
        '<a href="mailto:support@hiflatmate.com">Help</a><button type="button" data-logout>Log out</button></div>';
      link.parentNode.replaceChild(w, link);
      var b = $('.ba-acct-btn', w), m = $('.ba-acct-menu', w);
      function set(open) { m.hidden = !open; b.setAttribute('aria-expanded', open ? 'true' : 'false'); }
      b.addEventListener('click', function () { set(m.hidden); });
      document.addEventListener('click', function (e) { if (!w.contains(e.target)) set(false); });
      w.addEventListener('keydown', function (e) { if (e.key === 'Escape') { set(false); b.focus(); } });
      $$('[data-goto]', m).forEach(function (g) { g.addEventListener('click', function (e) { if (!inApp) return; e.preventDefault(); set(false); openTab(g.getAttribute('data-goto')); }); });
      $('[data-logout]', m).addEventListener('click', function () { logout(this); });
    });
  }
  function billingForm(el, o, done) {
    var a = S.account || {}, st = opts().states, me = (S.me && S.me.user) || {};
    if (billed(a) && !o.later && !el.getAttribute('data-edit')) {
      el.innerHTML = '<p class="ba-billed"><b>' + esc(a.company) + '</b>' + (a.gstin ? '<br>GSTIN ' + esc(a.gstin) : '') + '<br>' + esc(STATES[a.billing_state] || a.billing_state) + '<br>' + esc(a.invoice_email) + '</p><button class="ba-link" type="button">Change</button>';
      $('button', el).addEventListener('click', function () { el.setAttribute('data-edit', '1'); billingForm(el, o, done); });
      return;
    }
    el.innerHTML = '<form class="ba-form" novalidate>' +
      '<label class="ba-field">Your name or company<input name="company" required maxlength="120" value="' + esc(a.company || me.name || '') + '" autocomplete="organization"></label>' +
      '<label class="ba-field">Email for the invoice<input name="invoice_email" type="email" required maxlength="120" value="' + esc(a.invoice_email || me.email || '') + '" autocomplete="email"></label>' +
      '<label class="ba-field">GSTIN <small>Optional. Add it to claim the tax credit.</small><input name="gstin" maxlength="15" value="' + esc(a.gstin || '') + '" autocapitalize="characters" spellcheck="false"></label>' +
      '<label class="ba-field" data-statebox>State<select name="billing_state" required>' + st.map(function (s) { return '<option value="' + esc(s.code) + '"' + ((a.billing_state || '29') === s.code ? ' selected' : '') + '>' + esc(s.name) + '</option>'; }).join('') + '</select></label>' +
      '<div class="ba-actions"><button class="cta" type="submit">' + esc(o.submit || 'Save') + '</button>' + (o.later ? '<button class="ba-link" type="button" data-later>Do this later</button>' : '') + '</div><p class="ba-err" hidden></p></form>';
    var f = $('form', el), err = $('.ba-err', el), g = f.elements.gstin, stBox = $('[data-statebox]', f);
    function gstState() { // a GSTIN already names the state, so the state field hides
      var v = g.value.trim().toUpperCase();
      if (GSTIN.test(v) && STATES[v.slice(0, 2)]) { f.elements.billing_state.value = v.slice(0, 2); stBox.hidden = true; } else stBox.hidden = false;
    }
    g.addEventListener('input', gstState); gstState();
    var later = $('[data-later]', f);
    if (later) later.addEventListener('click', function () { track('broker_billing_later'); done(false); });
    f.addEventListener('submit', function (e) {
      e.preventDefault(); err.hidden = true;
      var fd = new FormData(f), b = { company: String(fd.get('company') || '').trim(), gstin: String(fd.get('gstin') || '').replace(/\s/g, '').toUpperCase(), billing_state: fd.get('billing_state'), invoice_email: String(fd.get('invoice_email') || '').trim() };
      var bad = b.company.length < 2 ? 'Add your name or company.' : !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(b.invoice_email) ? 'Add a valid email for the invoice.' : b.gstin && !GSTIN.test(b.gstin) ? 'This GSTIN does not look right. Check it, or leave it empty.' : '';
      if (bad) { err.hidden = false; err.textContent = bad; return; }
      var btn = $('button[type=submit]', f); btn.disabled = true;
      api('/api/broker/billing', { method: 'POST', body: b }).then(function (x) {
        btn.disabled = false;
        if (!x.r.ok) { err.hidden = false; err.textContent = errText(x.j, 'We could not save your details.'); return; }
        S.account = x.j.account; track('broker_billing_saved', { has_gstin: !!b.gstin, billing_state: b.billing_state, after_payment: !!o.later });
        el.removeAttribute('data-edit');
        done(true);
      }).catch(function () { btn.disabled = false; err.hidden = false; err.textContent = 'We could not reach the server. Please try again.'; });
    });
  }

  // ---------- payment ----------
  var rzLoading = null;
  function razorpay() {
    if (window.Razorpay) return Promise.resolve();
    if (rzLoading) return rzLoading;
    rzLoading = new Promise(function (ok, no) { var s = document.createElement('script'); s.src = 'https://checkout.razorpay.com/v1/checkout.js'; s.onload = ok; s.onerror = function () { rzLoading = null; no(new Error('load')); }; document.head.appendChild(s); });
    return rzLoading;
  }
  function pay(body, btn) {
    var label = btn ? btn.textContent : '';
    function reset() { if (btn) { btn.disabled = false; btn.textContent = label; } }
    if (btn) { btn.disabled = true; btn.textContent = 'Starting a secure payment…'; }
    api('/api/broker/pay/order', { method: 'POST', body: body }).then(function (x) {
      if (!x.r.ok) { reset(); toast(errText(x.j, 'The payment could not start. Nothing was charged.')); return; }
      var o = x.j;
      track('broker_order_created', { kind: body.kind, amount: o.amount / 100, taxable: o.breakdown ? o.breakdown.taxable_paise / 100 : null });
      return razorpay().then(function () {
        var rz = new window.Razorpay({
          key: o.key_id, amount: o.amount, currency: o.currency || 'INR', order_id: o.order_id,
          name: 'HiFlatmate for Brokers', description: o.description || (body.kind === 'annual' ? 'Annual plan' : 'API credit'),
          prefill: o.prefill || {}, theme: { color: '#533266' },
          handler: function (resp) {
            if (btn) btn.textContent = 'Confirming your payment…';
            api('/api/broker/pay/verify', { method: 'POST', body: resp }).then(function (v) {
              if (!v.r.ok) { reset(); toast(errText(v.j, 'We could not confirm the payment yet. If money left your account, it will show here within minutes.')); return; }
              S.account = v.j.account || S.account;
              track('broker_paid', { kind: body.kind, amount: o.amount / 100 });
              if (body.kind === 'credit') track('broker_credit_topup', { credit: body.credit_paise / 100, amount: o.amount / 100 });
              api('/api/broker/me').then(function (y) { if (y.r.ok) { S.me = y.j; S.account = y.j.account || S.account; } paidView(body.kind, o); });
            });
          },
          modal: { ondismiss: function () { reset(); track('broker_checkout_closed', { kind: body.kind }); } }
        });
        rz.open();
      });
    }).catch(function () { reset(); toast('The payment could not start. Please try again.'); });
  }

  start();
})();
