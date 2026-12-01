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
  function ladderText(p) {
    if (!p || p.left_at_price == null) return '';
    var t = ' · ' + p.left_at_price + ' of ' + (p.slots_per_step || 3) + ' left at this price';
    if (p.next_price_paise) t += ' · next price ' + money(p.next_price_paise);
    return t;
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
  // hero: new places drop into the product list at the top, the oldest row leaves at the bottom
  function heroFeed() {
    var ul = $('[data-wlist]'), poolEl = $('[data-wpool]');
    if (!ul || !poolEl || reduce) return;
    var pool = []; try { pool = JSON.parse(poolEl.textContent) || []; } catch (e) {}
    if (!pool.length) return;
    var i = 0, timer = null;
    function drop(el) { if (el && el.parentNode) el.parentNode.removeChild(el); }
    function step() {
      var it = pool[i++ % pool.length];
      var li = document.createElement('li'); li.className = 'wr in flash';
      li.innerHTML = it.h + '<div class="wt"><b>' + esc(it.t) + '</b><span>' + esc(it.s) + '</span></div><div class="wrent">' + esc(it.r) +
        '</div><span class="tag new">New</span><span class="wcall">Call</span>';
      ul.insertBefore(li, ul.firstChild);
      requestAnimationFrame(function () { requestAnimationFrame(function () { li.classList.remove('in'); }); });
      var rows = $$('.wr', ul);
      // the third row stops being "New"; the list keeps five rows
      if (rows[2]) { var t = $('.tag.new', rows[2]); if (t) { t.className = 'tag'; t.textContent = 'Today'; } }
      if (rows.length > 5) { var last = rows[rows.length - 1]; last.classList.add('in'); setTimeout(function () { drop(last); }, 520); }
      timer = setTimeout(step, 3600);
    }
    whenVisible(ul, function () { timer = setTimeout(step, 1800); }, function () { clearTimeout(timer); });
  }
  // price staircase: same markup as build_brokers.ladder(), drawn from the live price
  var BASE = 4999900;
  function drawLadder(p) {
    var box = $('[data-ladder]'); if (!box || !p || p.left_at_price == null) return;
    var step = (p.next_price_paise || p.price_paise + 500000) - p.price_paise, slots = p.slots_per_step || 3, left = p.left_at_price;
    var past = Math.max(0, Math.round((p.price_paise - BASE) / step)), steps = [];
    for (var k = Math.min(past, 2); k > 0; k--) steps.push(['past', p.price_paise - k * step]);
    steps.push(['now', p.price_paise]);
    for (k = 1; steps.length < 6; k++) steps.push(['next', p.price_paise + k * step]);
    var tick = '<svg viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    $('.steps', box).innerHTML = steps.map(function (s, i) {
      var inner = '', lab = money(s[1]);
      if (s[0] === 'past') { inner = tick; lab = '<s>' + lab + '</s>'; }
      else if (s[0] === 'now') { for (var j = 0; j < slots; j++) inner += '<i class="' + (j < left ? 'open' : 'sold') + '"></i>'; lab = '<b>' + lab + '</b>'; }
      return '<div class="st ' + s[0] + '"><span class="pr">' + lab + '</span><span class="bar" style="height:' + (30 + i * 9) + 'px">' + inner + '</span></div>';
    }).join('');
    $('.steps', box).setAttribute('aria-label', 'Price steps: ' + left + ' of ' + slots + ' plans left at ' + money(p.price_paise) + ', then ' + money(p.price_paise + step) + '.');
    $('[data-ladder-cap]', box).innerHTML = '<b>' + left + ' of ' + slots + ' left at ' + money(p.price_paise) + '.</b> Price rises ' + money(step) + ' after every ' + slots + ' sales.';
  }
  function landing() {
    var u = new URL(location.href);
    track('broker_landing_view', { src: u.searchParams.get('src') || u.searchParams.get('utm_source') || '', referrer_host: document.referrer ? (function () { try { return new URL(document.referrer).hostname; } catch (e) { return ''; } })() : '' });
    var calcCost = 5899882; // ₹49,999 + 18% GST, in paise; replaced by the live price
    loadPrice().then(function (p) {
      if (!p) return;
      calcCost = p.total_paise || calcCost;
      var amt = money(p.price_paise), left = p.left_at_price != null ? p.left_at_price + ' left at this price' : '';
      $$('[data-price-text]').forEach(function (el) { el.textContent = amt + ' + GST a year.'; });
      $$('[data-price-amt]').forEach(function (el) { el.textContent = amt; });
      $$('[data-price-sticky]').forEach(function (el) { el.textContent = amt + ' + GST'; });
      $$('[data-left-text]').forEach(function (el) { el.textContent = left ? left + '.' : ''; });
      $$('[data-left-sticky]').forEach(function (el) { el.textContent = left || 'Annual plan'; });
      $$('[data-final-left]').forEach(function (el) { el.textContent = amt + ' + GST a year.' + (left ? ' ' + left + '.' : ''); });
      drawLadder(p);
      calc();
    });
    sectionViews();
    heroFeed();
    // the phone bar at the bottom shows only after the hero button has left the screen
    var bar = $('[data-sticky]'), heroCta = $('.hero .cta');
    if (bar && heroCta && 'IntersectionObserver' in window) {
      new IntersectionObserver(function (es) { bar.classList.toggle('away', es[0].isIntersecting); }).observe(heroCta);
    } else if (bar) bar.classList.remove('away');
    // payback line: one deal at one month's rent
    var box = $('[data-calc]'), used = false;
    function calc() {
      if (!box) return;
      var rent = +$('[data-in=rent]', box).value, cost = calcCost / 100;
      var n = Math.max(1, Math.ceil(cost / rent));
      $('[data-out=rent]', box).textContent = inr(rent);
      $('[data-out=cost]', box).textContent = inr(Math.round(cost));
      $('[data-out=deals]', box).textContent = n + (n === 1 ? ' deal' : ' deals');
    }
    if (box) {
      $('[data-in=rent]', box).addEventListener('input', function () { calc(); if (!used) { used = true; track('broker_calculator_used'); } });
      calc();
    }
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
      if (x.r.ok && x.j && x.j.user) $$('[data-login-link]').forEach(function (a) { a.textContent = 'Dashboard'; a.href = '/brokers/app/'; });
    }).catch(function () {});
  }
  if (page === 'landing') landing();
  if (page === 'api') apiLanding();
  if (page === 'docs') docs();
  if (page !== 'app') return;

  // =====================================================================
  // Dashboard /brokers/app/
  // =====================================================================
  var root = $('#bapp');
  var S = { me: null, account: null, options: null, places: [], cursor: null, total: 0, filters: {}, selected: {}, leads: {}, searches: [] };
  var STATES = ['Andaman and Nicobar Islands', 'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chandigarh', 'Chhattisgarh',
    'Dadra and Nagar Haveli and Daman and Diu', 'Delhi', 'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jammu and Kashmir', 'Jharkhand',
    'Karnataka', 'Kerala', 'Ladakh', 'Lakshadweep', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Odisha',
    'Puducherry', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand', 'West Bengal'];
  var GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
  var PACKS = [10000, 25000, 50000, 100000];
  var CLOSED = { filled: 'poster said filled', deleted: 'post deleted', taken: 'reported taken', expired: 'expired' };
  var KIND_SHORT = { 'Room in shared flat': 'Room in shared flat', 'Whole flat for rent': 'Whole flat', 'PG / co-living': 'PG' };

  function hasPlan(a) { var e = a && when(a.ends_at); return !!(a && a.plan === 'annual' && e && e > new Date()); }
  function hasCredit(a) { return !!(a && (a.credit_paise || 0) > 0); }
  function billed(a) { return !!(a && a.company && a.billing_state); }
  function bhkTxt(b) { if (b == null || b === '') return ''; var s = String(b).toUpperCase().replace(/\s/g, ''); return /BHK|RK/.test(s) ? s : s + ' BHK'; }

  function start() {
    api('/api/broker/me').then(function (x) {
      if (x.r.status === 401) {
        track('broker_signup_start', { from: 'app' });
        location.replace('/login/?next=' + encodeURIComponent(location.pathname + location.search));
        return;
      }
      if (!x.r.ok) { root.innerHTML = '<div class="box"><p>We could not load your dashboard. Please try again.</p><button class="btn" type="button" onclick="location.reload()">Try again</button></div>'; return; }
      S.me = x.j; S.account = x.j.account || null;
      $$('[data-login-link]').forEach(function (a) { a.textContent = 'Dashboard'; a.href = '/brokers/app/'; });
      return Promise.all([loadPrice(), api('/api/broker/options').then(function (o) { S.options = o.r.ok ? o.j : null; }).catch(function () {})]).then(shell);
    }).catch(function () { root.innerHTML = '<div class="box"><p>We could not reach the server. Check your connection and try again.</p></div>'; });
  }
  function opts() {
    var o = S.options || {};
    return {
      areas: o.areas || [], kinds: o.kinds && o.kinds.length ? o.kinds : ['Room in shared flat', 'Whole flat for rent', 'PG / co-living'],
      furn: o.furn && o.furn.length ? o.furn : ['Furnished', 'Semi-furnished', 'Unfurnished'], states: o.states && o.states.length ? o.states : STATES
    };
  }

  // ---------- shell ----------
  function meterHTML() {
    var a = S.account, out = [];
    if (hasPlan(a)) {
      out.push('<span>Leads left <b>' + (a.leads_left != null ? a.leads_left : (a.units_left || 0) / 2) + '</b> of ' + ((a.units_total || 500) / 2) + '</span>');
      out.push('<span>Plan ends <b>' + esc(day(a.ends_at)) + '</b></span>');
    }
    if (a && (a.credit_paise || hasPlan(a))) out.push('<span>Credit <b>' + money(a.credit_paise || 0) + '</b></span>');
    if (!out.length) out.push('<span>No plan yet</span>');
    return out.join('');
  }
  function refreshMeter() { var m = $('#bmeter'); if (m) m.innerHTML = meterHTML(); }
  function shell() {
    var a = S.account, name = (a && a.company) || (S.me.user && (S.me.user.name || S.me.user.phone)) || '';
    root.innerHTML = '<div class="apphead"><div><h1 style="font-size:28px;margin:0">Your leads</h1><div class="muted small">' + esc(name) + '</div></div><div class="meter" id="bmeter">' + meterHTML() + '</div></div>' +
      '<div id="bonboard"></div>' +
      '<div class="tabs" role="tablist">' + [['places', 'Places'], ['searches', 'Saved searches'], ['stats', 'Rent statistics'], ['account', 'Account']].map(function (t, i) {
        return '<button type="button" role="tab" id="tab-' + t[0] + '" aria-controls="p-' + t[0] + '" aria-selected="' + (i === 0) + '" data-tab="' + t[0] + '">' + t[1] + '</button>';
      }).join('') + '</div>' +
      '<section class="panel" role="tabpanel" id="p-places" aria-labelledby="tab-places"></section>' +
      '<section class="panel" role="tabpanel" id="p-searches" aria-labelledby="tab-searches" hidden></section>' +
      '<section class="panel" role="tabpanel" id="p-stats" aria-labelledby="tab-stats" hidden></section>' +
      '<section class="panel" role="tabpanel" id="p-account" aria-labelledby="tab-account" hidden></section>';
    $$('[data-tab]').forEach(function (b) { b.addEventListener('click', function () { tab(b.getAttribute('data-tab')); }); });
    onboarding(); placesPanel();
    var buy = new URL(location.href).searchParams.get('buy');
    if (buy === 'annual' || buy === 'credits') { tab('account'); setTimeout(function () { var el = $(buy === 'annual' ? '#buy-annual' : '#buy-credits'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 80); }
  }
  function tab(name) {
    $$('[data-tab]').forEach(function (b) { b.setAttribute('aria-selected', b.getAttribute('data-tab') === name ? 'true' : 'false'); });
    $$('.panel').forEach(function (p) { p.hidden = p.id !== 'p-' + name; });
    if (name === 'searches') searchesPanel();
    if (name === 'stats') statsPanel();
    if (name === 'account') accountPanel();
  }
  function onboarding() {
    var box = $('#bonboard'); if (!box) return;
    var a = S.account;
    if (hasPlan(a) || hasCredit(a)) { box.innerHTML = ''; return; }
    box.innerHTML = '<div class="box soft"><h3>Start with the annual plan</h3><p class="muted" style="margin-bottom:12px">Browse every place for free below. To open contacts, buy the annual plan (250 leads) or add credits.</p>' +
      '<div class="btn-row"><button class="btn pri" type="button" data-go="annual">Get the annual plan' + (price ? ' · ' + money(price.price_paise) + ' + GST' : '') + '</button><button class="btn" type="button" data-go="credits">Add credits</button></div></div>';
    $$('[data-go]', box).forEach(function (b) { b.addEventListener('click', function () { tab('account'); var el = $(b.getAttribute('data-go') === 'annual' ? '#buy-annual' : '#buy-credits'); if (el) el.scrollIntoView({ behavior: 'smooth' }); }); });
  }

  // ---------- places ----------
  function sel(name, label, values, cur, anyText) {
    return '<label>' + label + '<select name="' + name + '"><option value="">' + (anyText || 'Any') + '</option>' + values.map(function (v) {
      var val = Array.isArray(v) ? v[0] : v, txt = Array.isArray(v) ? v[1] : v;
      return '<option value="' + esc(val) + '"' + (String(cur) === String(val) ? ' selected' : '') + '>' + esc(txt) + '</option>';
    }).join('') + '</select></label>';
  }
  function placesPanel() {
    var o = opts(), f = S.filters, p = $('#p-places');
    var areas = f.area || [];
    p.innerHTML = '<details class="fbox" id="fbox"' + (window.innerWidth >= 900 || Object.keys(f).length ? ' open' : '') + '><summary class="btn sm">Filters</summary>' +
      '<form class="box filters" id="ffilters">' +
      '<div class="wide"><label>Areas</label><details class="areas"><summary id="areasum">' + (areas.length ? esc(areas.join(', ')) : 'All areas') + '</summary><div class="list">' +
      (o.areas.length ? o.areas.map(function (a) { return '<label><input type="checkbox" name="area" value="' + esc(a) + '"' + (areas.indexOf(a) >= 0 ? ' checked' : '') + '>' + esc(a) + '</label>'; }).join('') : '<p class="muted small">No area list yet.</p>') +
      '</div></details></div>' +
      sel('kind', 'Type', o.kinds, f.kind) +
      sel('bhk', 'BHK', [['1', '1 BHK'], ['2', '2 BHK'], ['3', '3 BHK'], ['4', '4+ BHK']], f.bhk) +
      '<label>Rent from<input name="rent_min" type="number" inputmode="numeric" min="0" step="500" value="' + esc(f.rent_min || '') + '" placeholder="₹"></label>' +
      '<label>Rent up to<input name="rent_max" type="number" inputmode="numeric" min="0" step="500" value="' + esc(f.rent_max || '') + '" placeholder="₹"></label>' +
      sel('furn', 'Furnishing', o.furn, f.furn) +
      sel('has_phone', 'Phone', [['1', 'With phone'], ['0', 'Without phone']], f.has_phone) +
      sel('status', 'Status', [['all', 'Live and closed'], ['closed', 'Closed only']], f.status, 'Live only') +
      '<label>Days on market up to<input name="max_days" type="number" inputmode="numeric" min="0" value="' + esc(f.max_days || '') + '"></label>' +
      '<label class="chk"><input type="checkbox" name="reposted" value="1"' + (f.reposted ? ' checked' : '') + '> Reposted only</label>' +
      '<label class="wide">Search words<input name="q" type="search" value="' + esc(f.q || '') + '" placeholder="Society, road, landmark"></label>' +
      '<div class="wide btn-row"><button class="btn pri sm" type="submit">Show places</button><button class="btn sm" type="button" id="bsave">Save this search</button></div>' +
      '</form></details>' +
      '<div class="toolbar"><div><div class="small" id="fsum">' + esc(filterSummary(f)) + '</div><div class="muted small" id="bcount"></div></div><div class="btn-row"><button class="btn sm" type="button" id="bexport">Export to Excel</button></div></div>' +
      '<div class="plist" id="plist"><p class="empty">Loading places…</p></div><div style="text-align:center;margin-top:14px"><button class="btn" type="button" id="bmore" hidden>Show more</button></div>';
    var form = $('#ffilters');
    form.addEventListener('submit', function (e) { e.preventDefault(); S.filters = readFilters(form); fetchPlaces(false); if (window.innerWidth < 900) $('#fbox').open = false; $('#fsum').textContent = filterSummary(S.filters); });
    form.addEventListener('change', function (e) { if (e.target.name === 'area') { var a = readFilters(form).area || []; $('#areasum').textContent = a.length ? a.join(', ') : 'All areas'; } });
    $('#bsave').addEventListener('click', function () { S.filters = readFilters(form); saveSearchDialog(); });
    $('#bexport').addEventListener('click', function () { S.filters = readFilters(form); exportDialog(); });
    $('#bmore').addEventListener('click', function () { fetchPlaces(true); });
    fetchPlaces(false);
  }
  function readFilters(form) {
    var fd = new FormData(form), f = {};
    fd.forEach(function (v, k) {
      if (v === '' || v == null) return;
      if (k === 'area') (f.area = f.area || []).push(v); else f[k] = v;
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
    if (!more) { S.places = []; S.cursor = null; list.innerHTML = '<p class="empty">Loading places…</p>'; }
    btn.disabled = true;
    api('/api/broker/places?' + query(S.filters, more ? S.cursor : null)).then(function (x) {
      btn.disabled = false;
      if (!x.r.ok) { list.innerHTML = '<p class="empty">' + esc(errText(x.j, 'We could not load places. Please try again.')) + '</p>'; return; }
      var ps = x.j.places || [];
      S.cursor = x.j.next_cursor || null; S.total = x.j.total != null ? x.j.total : S.total;
      if (!more) list.innerHTML = '';
      S.places = S.places.concat(ps);
      if (!S.places.length) list.innerHTML = '<p class="empty">No places match these filters.</p>';
      ps.forEach(function (pl) { list.insertAdjacentHTML('beforeend', placeHTML(pl)); bindPlace(list.lastElementChild, pl); });
      btn.hidden = !S.cursor;
      $('#bcount').textContent = (S.total != null ? S.total.toLocaleString('en-IN') : S.places.length) + ' places · browsing is free';
    }).catch(function () { btn.disabled = false; list.innerHTML = '<p class="empty">We could not reach the server.</p>'; });
  }
  function chipsHTML(p) {
    var c = [];
    if (p.status === 'closed') c.push(['closed', 'Closed' + (p.closed ? ': ' + (CLOSED[p.closed.reason] || p.closed.reason) + (p.closed.at ? ' · ' + day(p.closed.at) : '') : '')]);
    else if (p.status === 'held') c.push(['closed', 'On hold for review']);
    else if ((p.days_on_market || 0) <= 1) c.push(['new', 'New today']);
    if ((p.reposts || 1) > 1) c.push(['', 'Reposted ' + p.reposts + '×']);
    if (p.rent_change) c.push([p.rent_change < 0 ? 'down' : 'up', 'Rent ' + (p.rent_change < 0 ? '↓ ' : '↑ ') + inr(Math.abs(p.rent_change))]);
    if ((p.days_on_market || 0) > 1) c.push(['', p.days_on_market + ' days on market']);
    c.push(p.has_phone ? ['ok', 'Phone ✓'] : ['off', 'No phone']);
    return '<div class="chips">' + c.map(function (x) { return '<span class="chip ' + x[0] + '">' + esc(x[1]) + '</span>'; }).join('') + '</div>';
  }
  function actHTML(p) {
    if (p.opened || S.leads[p.place_id]) return '<button class="btn sm" type="button" data-show>Show contact</button><span class="muted small">Opened · free to view again</span>';
    if (p.status !== 'live') return '<button class="btn sm" type="button" disabled>' + (p.status === 'held' ? 'On hold' : 'Closed') + '</button><span class="muted small">Nothing to pay</span>';
    return '<button class="btn pri sm" type="button" data-open>Open contact (' + (p.has_phone ? '1 lead' : '½ lead') + ')</button>';
  }
  function placeHTML(p) {
    var meta1 = [KIND_SHORT[p.kind] || p.kind, bhkTxt(p.bhk), p.area, p.soc].filter(Boolean).join(' · ');
    var meta2 = [p.posted ? 'Posted ' + day(p.posted) : '', p.deposit ? 'Deposit ' + inr(p.deposit) : '', p.furn, p['for'], p.avail ? 'Move-in ' + day(p.avail) : ''].filter(Boolean).join(' · ');
    return '<article class="pl' + (p.status !== 'live' ? ' closed' : '') + '" data-id="' + esc(p.place_id) + '"><div class="top">' +
      '<input class="sel" type="checkbox" aria-label="Select for export"' + (S.selected[p.place_id] ? ' checked' : '') + '>' +
      (p.photo ? '<img class="ph" src="' + esc(p.photo) + '" alt="" loading="lazy" decoding="async">' : '') +
      '<div class="main"><div class="t">' + esc(p.title || meta1) + '</div><div class="m">' + esc(meta1) + '</div><div class="m">' + esc(meta2) + '</div></div>' +
      '<div class="rent">' + (p.rent ? inr(p.rent) : '') + '</div></div>' + chipsHTML(p) +
      '<div class="act">' + actHTML(p) + '</div><div class="slot"></div></article>';
  }
  function bindPlace(el, p) {
    $('.sel', el).addEventListener('change', function (e) { if (e.target.checked) S.selected[p.place_id] = 1; else delete S.selected[p.place_id]; });
    var o = $('[data-open]', el), s = $('[data-show]', el);
    if (o) o.addEventListener('click', function () { openLead(el, p, o); });
    if (s) s.addEventListener('click', function () { showLead(el, p, s); });
  }
  function openLead(el, p, btn) {
    btn.disabled = true; btn.textContent = 'Opening…';
    api('/api/broker/open', { method: 'POST', body: { place_id: p.place_id } }).then(function (x) {
      var slot = $('.slot', el);
      if (x.r.ok && x.j.lead) {
        S.leads[p.place_id] = x.j.lead; p.opened = true;
        if (x.j.account) { S.account = x.j.account; refreshMeter(); onboarding(); }
        track('broker_lead_opened', { place_id: p.place_id, has_phone: !!p.has_phone, units: x.j.units, paise: x.j.paise, via: 'dashboard' });
        $('.act', el).innerHTML = actHTML(p); bindPlace(el, p);
        slot.innerHTML = leadHTML(x.j.lead); var sb = $('[data-show]', el); if (sb) sb.textContent = 'Hide contact'; return;
      }
      btn.disabled = false; btn.textContent = 'Open contact (' + (p.has_phone ? '1 lead' : '½ lead') + ')';
      if (x.r.status === 402) {
        slot.innerHTML = '<div class="leadbox"><p><b>No leads or credit left.</b> Add credits to keep opening contacts: ₹200 per place with a phone, ₹100 without, plus GST.</p><button class="btn pri sm" type="button" data-credits>Add credits</button></div>';
        $('[data-credits]', slot).addEventListener('click', function () { tab('account'); var b = $('#buy-credits'); if (b) b.scrollIntoView({ behavior: 'smooth' }); });
      } else if (x.r.status === 409) {
        slot.innerHTML = '<div class="leadbox">This place is closed or on hold. Nothing was charged.</div>';
      } else slot.innerHTML = '<div class="leadbox">' + esc(errText(x.j, 'We could not open this contact. Nothing was charged. Please try again.')) + '</div>';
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
      else slot.innerHTML = '<div class="leadbox">' + esc(errText(x.j, 'We could not load this contact.')) + '</div>';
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
        return '<div class="person"><div style="flex-basis:100%"><div class="num">' + esc(p.show) + '</div>' + (x.name || x.role ? '<div class="muted small">' + esc([x.name, x.role].filter(Boolean).join(' · ')) + '</div>' : '') + '</div>' +
          '<a class="btn pri sm" href="https://wa.me/' + esc(p.wa) + '" target="_blank" rel="noopener">WhatsApp</a><a class="btn sm" href="tel:' + esc(p.tel) + '">Call</a></div>';
      }).join('') + '</div>';
    }
    var extra = [];
    (c.whatsapp || []).forEach(function (u) { if (safeUrl(u)) extra.push('<a class="btn sm" href="' + esc(u) + '" target="_blank" rel="noopener">WhatsApp link</a>'); });
    (c.emails || []).forEach(function (m) { extra.push('<a class="btn sm" href="mailto:' + esc(m) + '">' + esc(m) + '</a>'); });
    (c.links || []).forEach(function (u) { if (safeUrl(u)) extra.push('<a class="btn sm" href="' + esc(u) + '" target="_blank" rel="noopener nofollow">Contact link</a>'); });
    if (extra.length) h += '<div class="btn-row" style="margin-bottom:8px">' + extra.join('') + '</div>';
    if (!people.length && !extra.length) h += '<p>The poster shared no phone number. Use the post link to message them.</p>';
    if (l.text) h += '<div class="text">' + esc(l.text) + '</div>';
    var links = [];
    var loc = l.location;
    if (loc && (safeUrl(loc.maps) || (loc.lat && loc.lng))) links.push('<a class="btn sm" target="_blank" rel="noopener" href="' + esc(safeUrl(loc.maps) || ('https://www.google.com/maps?q=' + loc.lat + ',' + loc.lng)) + '">Map location</a>');
    if (safeUrl(l.post_url)) links.push('<a class="btn sm" target="_blank" rel="noopener nofollow" href="' + esc(l.post_url) + '">Open post</a>');
    if (links.length) h += '<div class="btn-row">' + links.join('') + '</div>';
    if (l.post_url) h += '<p class="muted small" style="margin:8px 0 0">The post link can ask you to join the place where it was posted. The phone number works without it.</p>';
    return '<div class="leadbox ph-no-capture" data-clarity-mask="true">' + h + '</div>';
  }

  // ---------- dialogs ----------
  function dialog(title, html) {
    var d = document.createElement('div'); d.className = 'dlg'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'true'); d.setAttribute('aria-label', title);
    d.innerHTML = '<div class="in"><button class="x" type="button" aria-label="Close">×</button><h3>' + esc(title) + '</h3>' + html + '</div>';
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
    var o = [];
    if (f.area && f.area.length) o.push(f.area.join(', '));
    if (f.kind) o.push(KIND_SHORT[f.kind] || f.kind);
    if (f.bhk) o.push(f.bhk + ' BHK');
    if (f.rent_min || f.rent_max) o.push((f.rent_min ? inr(+f.rent_min) : '₹0') + '–' + (f.rent_max ? inr(+f.rent_max) : 'any'));
    if (f.furn) o.push(f.furn);
    if (f.has_phone === '1') o.push('with phone'); if (f.has_phone === '0') o.push('without phone');
    if (f.status) o.push(f.status === 'closed' ? 'closed only' : 'live and closed');
    if (f.reposted) o.push('reposted');
    if (f.max_days) o.push('≤ ' + f.max_days + ' days on market');
    if (f.q) o.push('“' + f.q + '”');
    return o.length ? o.join(' · ') : 'All places';
  }
  function saveSearchDialog() {
    var dl = dialog('Save this search', '<form class="form" id="fsave"><p class="muted small" style="margin:0">' + esc(filterSummary(S.filters)) + '</p>' +
      '<label>Name<input name="name" required maxlength="60" value="' + esc(filterSummary(S.filters).slice(0, 60)) + '"></label>' +
      '<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="checkbox" name="email_daily" checked> Email me new places daily at 9:00 AM</label>' +
      '<p class="muted small" style="margin:0">The email shows public facts only. It spends no leads. Up to 10 saved searches.</p>' +
      '<button class="btn pri" type="submit">Save</button><p class="err" id="saveerr" hidden></p></form>');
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
    var nSel = Object.keys(S.selected).length;
    var dl = dialog('Export to Excel', '<form class="form" id="fexp">' +
      '<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="radio" name="scope" value="filter" checked> Places that match the current filter (' + esc(S.total != null ? S.total.toLocaleString('en-IN') : '') + ')</label>' +
      '<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="radio" name="scope" value="selected"' + (nSel ? '' : ' disabled') + '> Only the ' + nSel + ' rows you selected</label>' +
      '<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="checkbox" name="contacts" checked> Include contacts (opens new leads)</label>' +
      '<p class="muted small" style="margin:0">Without contacts, the file has public facts only and spends nothing. Places you opened before are free.</p>' +
      '<div id="exprev" class="sum" aria-live="polite"></div>' +
      '<div class="btn-row"><button class="btn" type="button" id="bprev">Check the cost</button><button class="btn pri" type="submit" id="bdl" disabled>Download</button></div><p class="err" id="experr" hidden></p></form>');
    var form = $('#fexp'), prev = $('#exprev'), dlb = $('#bdl'), err = $('#experr');
    function body() {
      var fd = new FormData(form), b = { filters: S.filters, contacts: !!fd.get('contacts') };
      if (fd.get('scope') === 'selected') b.place_ids = Object.keys(S.selected);
      return b;
    }
    form.addEventListener('change', function () { dlb.disabled = true; prev.innerHTML = ''; });
    $('#bprev').addEventListener('click', function () {
      err.hidden = true; prev.textContent = 'Checking…';
      api('/api/broker/export/preview', { method: 'POST', body: body() }).then(function (x) {
        if (!x.r.ok) { prev.textContent = ''; err.hidden = false; err.textContent = errText(x.j, 'We could not check this export.'); return; }
        var j = x.j, t = '<b>' + (j.rows || 0).toLocaleString('en-IN') + ' rows.</b> ';
        if (body().contacts) {
          t += 'This export opens <b>' + (j.new_leads || 0) + ' new leads</b> (' + (j.with_phone || 0) + ' with phone, ' + (j.without_phone || 0) + ' without)';
          if (j.units) t += ' = <b>' + (j.units / 2) + '</b> leads';
          if (j.paise) t += ' and <b>' + money(j.paise) + '</b> of credit';
          t += '.';
          if (j.units_left_after != null) t += ' Leads left after: ' + (j.units_left_after / 2) + '.';
          if (j.credit_left_after != null && (j.paise || hasCredit(S.account))) t += ' Credit left after: ' + money(j.credit_left_after) + '.';
          t += ' Already opened places are free.';
        } else t += 'Public facts only. Nothing is spent.';
        if (j.ok === false) t += '<br><b>Not enough leads or credit for this export.</b> Add credits or pick fewer rows.';
        prev.innerHTML = t; dlb.disabled = j.ok === false || !j.rows;
      });
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault(); dlb.disabled = true; dlb.textContent = 'Preparing…';
      var b = body(); b.confirm = true;
      fetch('/api/broker/export', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) }).then(function (r) {
        if (!r.ok) return r.json().catch(function () { return {}; }).then(function (j) { throw new Error(errText(j, 'The export failed. Nothing was charged.')); });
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
    return api('/api/broker/me').then(function (x) { if (x.r.ok) { S.me = x.j; S.account = x.j.account || null; refreshMeter(); onboarding(); } });
  }

  // ---------- saved searches ----------
  function searchesPanel() {
    var p = $('#p-searches'); p.innerHTML = '<p class="empty">Loading…</p>';
    api('/api/broker/searches').then(function (x) {
      S.searches = (x.r.ok && x.j.searches) || [];
      if (!S.searches.length) { p.innerHTML = '<div class="box"><p>No saved searches yet. Set filters on the <b>Places</b> tab and press <b>Save this search</b>. Turn on the daily email to get new places each morning at 9:00.</p></div>'; return; }
      p.innerHTML = '<div class="plist">' + S.searches.map(function (s) {
        return '<div class="pl" data-sid="' + esc(s.id) + '"><div class="t">' + esc(s.name) + '</div><div class="m">' + esc(filterSummary(s.filters || {})) + '</div>' +
          '<div class="act"><button class="btn sm pri" type="button" data-apply>Show places</button>' +
          '<label class="chk" style="display:flex;gap:6px;align-items:center;font-size:14px"><input type="checkbox" data-mail' + (s.email_daily ? ' checked' : '') + '> Daily email</label>' +
          '<button class="linkbtn" type="button" data-del>Delete</button></div></div>';
      }).join('') + '</div><p class="muted small" style="margin-top:10px">Up to 10 saved searches. Emails go to your invoice email at 9:00 AM when there are new places.</p>';
      $$('[data-sid]', p).forEach(function (row) {
        var s = S.searches.filter(function (z) { return String(z.id) === row.getAttribute('data-sid'); })[0];
        $('[data-apply]', row).addEventListener('click', function () { S.filters = s.filters || {}; tab('places'); placesPanel(); });
        $('[data-mail]', row).addEventListener('change', function (e) {
          api('/api/broker/searches', { method: 'POST', body: { id: s.id, name: s.name, filters: s.filters, email_daily: e.target.checked } }).then(function (x) {
            if (!x.r.ok) { e.target.checked = !e.target.checked; toast(errText(x.j, 'We could not change the email setting.')); } else toast(e.target.checked ? 'Daily email on.' : 'Daily email off.');
          });
        });
        $('[data-del]', row).addEventListener('click', function () {
          if (!confirm('Delete the saved search “' + s.name + '”?')) return;
          api('/api/broker/searches/' + encodeURIComponent(s.id), { method: 'DELETE' }).then(function () { searchesPanel(); });
        });
      });
    });
  }

  // ---------- rent statistics ----------
  function statsPanel() {
    var p = $('#p-stats'), o = opts();
    if (p.getAttribute('data-ready')) return;
    p.setAttribute('data-ready', '1');
    p.innerHTML = '<form class="box filters" id="fstats">' + sel('area', 'Area', o.areas, '', 'All areas') + sel('kind', 'Type', o.kinds, '') +
      sel('bhk', 'BHK', [['1', '1 BHK'], ['2', '2 BHK'], ['3', '3 BHK'], ['4', '4+ BHK']], '') +
      '<label>Period<select name="days"><option value="30">Last 30 days</option><option value="90">Last 90 days</option></select></label>' +
      '<div class="btn-row" style="align-self:end"><button class="btn pri sm" type="submit">Show</button></div></form><div id="statsout"></div>' +
      '<p class="muted small">Asking rents of live places, broker posts left out. A row needs at least 5 places.</p>';
    var f = $('#fstats');
    f.addEventListener('submit', function (e) { e.preventDefault(); loadStats(); });
    function loadStats() {
      var q = new URLSearchParams(); new FormData(f).forEach(function (v, k) { if (v) q.set(k, v); });
      var out = $('#statsout'); out.innerHTML = '<p class="empty">Loading…</p>';
      api('/api/broker/stats/rent?' + q).then(function (x) {
        var rows = (x.r.ok && x.j.rows) || [];
        if (!rows.length) { out.innerHTML = '<p class="empty">Too few places for this choice.</p>'; return; }
        out.innerHTML = '<div class="dtable box" style="padding:0"><table class="wide"><thead><tr><th>Area</th><th>Type</th><th>BHK</th><th>Places</th><th>25%</th><th>Median</th><th>75%</th></tr></thead><tbody>' +
          rows.map(function (r) { return '<tr><td>' + esc(r.area || 'All') + '</td><td>' + esc(KIND_SHORT[r.kind] || r.kind || 'All') + '</td><td>' + esc(bhkTxt(r.bhk) || 'All') + '</td><td class="n">' + (r.n || 0) + '</td><td class="n">' + inr(r.p25) + '</td><td class="n"><b>' + inr(r.median) + '</b></td><td class="n">' + inr(r.p75) + '</td></tr>'; }).join('') +
          '</tbody></table></div>';
      });
    }
    loadStats();
  }

  // ---------- account, billing, payments, keys ----------
  function accountPanel() {
    var p = $('#p-account'), a = S.account, me = S.me || {};
    var plan = hasPlan(a);
    var h = '';
    // plan
    h += '<div class="box" id="buy-annual"><h3>Annual plan</h3>';
    if (plan) {
      var used = (a.units_used || 0) / 2, total = (a.units_total || 500) / 2, left = a.leads_left != null ? a.leads_left : (a.units_left || 0) / 2;
      h += '<p>Active until <b>' + esc(day(a.ends_at)) + '</b>. Your price: <b>' + money(a.price_paise) + ' + GST</b> (it stays when you renew before the end date).</p>' +
        '<div class="ladderbar"><div style="height:10px;border-radius:5px;background:var(--line);overflow:hidden"><div style="height:100%;width:' + Math.min(100, Math.round(used / total * 100)) + '%;background:var(--navy)"></div></div>' +
        '<div class="lbl">' + used + ' of ' + total + ' leads used · ' + left + ' left</div></div>';
    } else {
      h += '<p class="muted">250 leads a year, the dashboard, the daily email, Excel export and rent statistics.</p>';
    }
    h += '<div id="annualbuy"></div></div>';
    // credits
    h += '<div class="box" id="buy-credits"><h3>Credits</h3><p>Balance: <b>' + money(a ? a.credit_paise || 0 : 0) + '</b></p>';
    if (a && a.credits && a.credits.length) h += '<div class="dtable"><table><thead><tr><th>Credit left</th><th>Valid until</th></tr></thead><tbody>' + a.credits.map(function (c) { return '<tr><td>' + money(c.paise_left) + '</td><td>' + esc(day(c.expires_at)) + '</td></tr>'; }).join('') + '</tbody></table></div>';
    h += '<p class="muted small">₹200 per lead with a phone, ₹100 without, plus GST. ' + (plan ? 'Used after your plan leads. ' : '') + 'Valid 365 days from each top-up; the oldest credit is used first.</p><div id="creditbuy"></div></div>';
    // billing
    h += '<div class="box" id="billing"><h3>Billing details</h3><div id="billform"></div></div>';
    // invoices
    var inv = me.invoices || [];
    h += '<div class="box"><h3>Invoices</h3>' + (inv.length ? '<div class="dtable"><table><thead><tr><th>Number</th><th>Date</th><th>Total</th></tr></thead><tbody>' + inv.map(function (i) {
      return '<tr><td><a href="' + esc(i.url || ('/api/broker/invoice/' + encodeURIComponent(i.number))) + '" target="_blank" rel="noopener">' + esc(i.number) + '</a></td><td>' + esc(day(i.at)) + '</td><td class="n">' + money(i.total_paise) + '</td></tr>';
    }).join('') + '</tbody></table></div>' : '<p class="muted">No invoices yet.</p>') + '</div>';
    // keys
    var keys = (me.keys || []).filter(function (k) { return !k.revoked_at; });
    h += '<div class="box" id="keys"><h3>API keys</h3><p class="muted small">Use a key with the <a href="/brokers/api/docs/">API</a>. A key shows once when you create it.</p><div id="newkey"></div>' +
      (keys.length ? '<div class="dtable"><table><thead><tr><th>Key</th><th>Created</th><th>Last used</th><th></th></tr></thead><tbody>' + keys.map(function (k) {
        return '<tr><td><code>' + esc(k.prefix) + '…</code></td><td>' + esc(day(k.created_at)) + '</td><td>' + esc(day(k.last_used_at) || 'never') + '</td><td><button class="linkbtn" type="button" data-revoke="' + esc(k.id) + '">Revoke</button></td></tr>';
      }).join('') + '</tbody></table></div>' : '') +
      '<button class="btn sm" type="button" id="bkey"' + (billed(a) ? '' : ' disabled') + '>Create a key</button>' + (billed(a) ? '' : '<p class="muted small">Add billing details first.</p>') + '</div>';
    p.innerHTML = h;
    billingForm($('#billform'), false);
    annualBuy($('#annualbuy'));
    creditBuy($('#creditbuy'));
    var kb = $('#bkey');
    if (kb) kb.addEventListener('click', function () {
      kb.disabled = true;
      api('/api/broker/keys', { method: 'POST', body: {} }).then(function (x) {
        kb.disabled = false;
        if (!x.r.ok) { toast(errText(x.j, 'We could not create a key.')); return; }
        $('#newkey').innerHTML = '<div class="note"><b>Copy this key now.</b> It will not show again.<div class="keyshow" id="keytxt">' + esc(x.j.key) + '</div><button class="btn sm" type="button" id="bcopy">Copy</button></div>';
        $('#bcopy').addEventListener('click', function () { try { navigator.clipboard.writeText(x.j.key); toast('Key copied.'); } catch (e) {} });
        track('broker_api_key_created');
        refreshMe();
      });
    });
    $$('[data-revoke]', p).forEach(function (b) {
      b.addEventListener('click', function () {
        if (!confirm('Revoke this key? Calls with it stop at once.')) return;
        api('/api/broker/keys/' + encodeURIComponent(b.getAttribute('data-revoke')), { method: 'DELETE' }).then(function () { refreshMe().then(accountPanel); });
      });
    });
  }
  function billingForm(el, forPayment, done) {
    var a = S.account || {}, o = opts(), me = (S.me && S.me.user) || {};
    if (billed(a) && !forPayment && !el.getAttribute('data-edit')) {
      el.innerHTML = '<p>' + esc(a.company) + (a.gstin ? '<br>GSTIN ' + esc(a.gstin) : '') + '<br>' + esc(a.billing_state) + (a.invoice_email ? '<br>' + esc(a.invoice_email) : '') + '</p><button class="linkbtn" type="button">Change</button>';
      $('button', el).addEventListener('click', function () { el.setAttribute('data-edit', '1'); billingForm(el, false); });
      return;
    }
    el.innerHTML = '<form class="form" novalidate>' +
      '<label>Company or trade name<input name="company" required maxlength="120" value="' + esc(a.company || '') + '" autocomplete="organization"></label>' +
      '<label>GSTIN <span class="hint">Optional. 15 characters, for input tax credit.</span><input name="gstin" maxlength="15" value="' + esc(a.gstin || '') + '" autocapitalize="characters" spellcheck="false"></label>' +
      '<label>Billing state<select name="billing_state" required><option value="">Choose</option>' + o.states.map(function (s) { return '<option' + (a.billing_state === s || (!a.billing_state && s === 'Karnataka') ? ' selected' : '') + '>' + esc(s) + '</option>'; }).join('') + '</select></label>' +
      '<label>Email for invoices<input name="invoice_email" type="email" required maxlength="120" value="' + esc(a.invoice_email || me.email || '') + '" autocomplete="email"></label>' +
      '<button class="btn pri" type="submit">' + (forPayment ? 'Continue to payment' : 'Save') + '</button><p class="err" hidden></p></form>';
    var f = $('form', el), err = $('.err', el);
    f.addEventListener('submit', function (e) {
      e.preventDefault(); err.hidden = true;
      var fd = new FormData(f), b = { company: String(fd.get('company') || '').trim(), gstin: String(fd.get('gstin') || '').trim().toUpperCase(), billing_state: fd.get('billing_state'), invoice_email: String(fd.get('invoice_email') || '').trim() };
      var bad = !b.company ? 'Add your company or trade name.' : b.gstin && !GSTIN.test(b.gstin) ? 'This GSTIN does not look right. Check it, or leave it empty.' : !b.billing_state ? 'Choose your billing state.' : !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(b.invoice_email) ? 'Add a valid email for invoices.' : '';
      if (bad) { err.hidden = false; err.textContent = bad; return; }
      api('/api/broker/billing', { method: 'POST', body: b }).then(function (x) {
        if (!x.r.ok) { err.hidden = false; err.textContent = errText(x.j, 'We could not save your details.'); return; }
        S.account = x.j.account; track('broker_billing_saved', { has_gstin: !!b.gstin, billing_state: b.billing_state });
        el.removeAttribute('data-edit');
        if (done) done(); else accountPanel();
      });
    });
  }
  function annualBuy(el) {
    var a = S.account, plan = hasPlan(a);
    var pp = plan && a.price_paise ? { price_paise: a.price_paise, gst_paise: Math.round(a.price_paise * 0.18) } : price;
    if (!pp) { el.innerHTML = '<p class="muted">The price could not load. Please refresh the page.</p>'; return; }
    var gst = pp.gst_paise != null ? pp.gst_paise : Math.round(pp.price_paise * 0.18), total = pp.total_paise || pp.price_paise + gst;
    el.innerHTML = '<p class="sum">' + money(pp.price_paise) + ' + GST ' + money(gst) + ' = <b>' + money(total) + '</b>' + (!plan && price ? '<span>' + esc(ladderText(price)) + '</span>' : '') + '</p>' +
      '<button class="btn pri" type="button" id="bpayannual">' + (plan ? 'Renew for a year · ' : 'Get the annual plan · ') + money(total) + '</button>' +
      (plan ? '<p class="muted small">The new year starts when the current one ends.</p>' : '');
    $('#bpayannual').addEventListener('click', function () { needBilling(el, function () { pay({ kind: 'annual' }, total); }); });
  }
  function creditBuy(el) {
    var chosen = 10000;
    el.innerHTML = '<div class="packs" role="group" aria-label="Credit amount">' + PACKS.map(function (r) { return '<button type="button" data-pack="' + r + '" aria-pressed="' + (r === chosen) + '">' + inr(r) + '</button>'; }).join('') + '</div>' +
      '<label class="form" style="margin-top:10px"><span style="font-weight:700;font-size:14px;color:var(--navy)">Or another amount (from ₹5,000)</span><input type="number" inputmode="numeric" min="5000" step="500" id="ccustom" placeholder="₹"></label>' +
      '<p class="sum" id="csum" style="margin-top:10px"></p><button class="btn pri" type="button" id="bpaycredit">Add credits</button><p class="err" id="cerr" hidden></p>';
    function upd() {
      var gst = Math.round(chosen * 100 * 0.18), total = chosen * 100 + gst;
      $('#csum').innerHTML = 'Credit ' + inr(chosen) + ' + GST ' + money(gst) + ' = <b>' + money(total) + '</b>' + (total > 10000000 ? '<br>Above ₹1,00,000: pay by card or net banking.' : '');
      $('#bpaycredit').textContent = 'Pay ' + money(total);
      return total;
    }
    $$('[data-pack]', el).forEach(function (b) { b.addEventListener('click', function () { chosen = +b.getAttribute('data-pack'); $('#ccustom').value = ''; $$('[data-pack]', el).forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); }); upd(); }); });
    $('#ccustom').addEventListener('input', function (e) { var v = Math.round(+e.target.value || 0); if (v) { chosen = v; $$('[data-pack]', el).forEach(function (x) { x.setAttribute('aria-pressed', 'false'); }); upd(); } });
    $('#bpaycredit').addEventListener('click', function () {
      var err = $('#cerr'); err.hidden = true;
      if (chosen < 5000) { err.hidden = false; err.textContent = 'The smallest top-up is ₹5,000.'; return; }
      var total = upd();
      needBilling(el, function () { pay({ kind: 'credit', credit_paise: chosen * 100 }, total); });
    });
    upd();
  }
  function needBilling(el, then) {
    if (billed(S.account)) { then(); return; }
    var dl = dialog('Your billing details', '<p class="muted small">For your GST invoice.</p><div id="dbill"></div>');
    billingForm($('#dbill', dl.el), true, function () { dl.close(); then(); });
  }
  var rzLoading = null;
  function razorpay() {
    if (window.Razorpay) return Promise.resolve();
    if (rzLoading) return rzLoading;
    rzLoading = new Promise(function (ok, no) { var s = document.createElement('script'); s.src = 'https://checkout.razorpay.com/v1/checkout.js'; s.onload = ok; s.onerror = function () { rzLoading = null; no(new Error('load')); }; document.head.appendChild(s); });
    return rzLoading;
  }
  function pay(body, shownTotal) {
    var busy = dialog('Payment', '<p>Starting a secure payment…</p>');
    api('/api/broker/pay/order', { method: 'POST', body: body }).then(function (x) {
      if (!x.r.ok) { busy.close(); toast(errText(x.j, 'The payment could not start. Nothing was charged.')); return; }
      var o = x.j;
      track('broker_order_created', { kind: body.kind, amount: o.amount / 100, taxable: o.breakdown ? o.breakdown.taxable_paise / 100 : null });
      return razorpay().then(function () {
        busy.close();
        var rz = new window.Razorpay({
          key: o.key_id, amount: o.amount, currency: o.currency || 'INR', order_id: o.order_id,
          name: 'HiFlatmate for brokers', description: o.description || (body.kind === 'annual' ? 'Annual plan' : 'Credits'),
          prefill: o.prefill || {}, theme: { color: '#232946' },
          handler: function (resp) {
            var wait = dialog('Payment', '<p>Confirming your payment…</p>');
            api('/api/broker/pay/verify', { method: 'POST', body: resp }).then(function (v) {
              wait.close();
              if (!v.r.ok) { toast(errText(v.j, 'We could not confirm the payment yet. If money left your account, it will show here within minutes.')); refreshMe().then(accountPanel); return; }
              S.account = v.j.account || S.account;
              track('broker_paid', { kind: body.kind, amount: o.amount / 100 });
              if (body.kind === 'credit') track('broker_credit_topup', { credit: body.credit_paise / 100, amount: o.amount / 100 });
              toast(body.kind === 'annual' ? 'Your annual plan is active.' : 'Credits added.');
              refreshMe().then(function () { accountPanel(); onboarding(); });
            });
          },
          modal: { ondismiss: function () { track('broker_checkout_closed', { kind: body.kind }); } }
        });
        rz.open();
      });
    }).catch(function () { try { busy.close(); } catch (e) {} toast('The payment could not start. Please try again.'); });
  }

  start();
})();
