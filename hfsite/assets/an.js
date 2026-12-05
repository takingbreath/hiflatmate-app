/* HiFlatmate analytics: Google Analytics 4 (for Google Ads) and PostHog (funnels). Loaded after the page, so it never slows the first view.
   hfTrack(name, params) sends one event to both. hfIdentify(user) ties the browser to the logged-in user (u_<id>), the same id the server uses.
   Every event carries page_type (landing, app, city, area, place, need, near, login, pricing, info) and logged_in.
   Verified account contacts go only to PostHog person profiles from the API, never GA4 or ordinary event properties. */
(function () {
  if(window.hfLandingRedirecting)return;
  var GA = '', PH = '', PHHOST = 'https://us.i.posthog.com', CL = '';
  var q = [], ready = false;
  // A separate first-party health signal reports loader failures, never browsing
  // actions, URLs, contacts or error text.
  var healthSeen = {}, healthPage = '', healthTimer;
  try { healthPage = window.crypto.randomUUID().replace(/-/g, ''); } catch (e) { healthPage = (Date.now().toString(16) + Math.random().toString(16).slice(2) + '00000000000000000000000000000000').slice(0,32); }
  // The navigation response carries an independent, per-document reference.
  var edgePage = '';
  try {
    var nav = performance.getEntriesByType('navigation')[0];
    var metric = nav.serverTiming.find(function (row) { return row.name === 'hfpage'; });
    if (/^[0-9a-f-]{36}$/.test(metric.description)) edgePage = metric.description;
  } catch (e) {}
  function coverageAllowed() {
    return navigator.doNotTrack !== '1' && navigator.globalPrivacyControl !== true &&
      !(window.posthog && typeof window.posthog.has_opted_out_capturing === 'function' && window.posthog.has_opted_out_capturing());
  }
  // Corroborate key product requests against the document's received events.
  if (edgePage && window.fetch) {
    var nativeFetch = window.fetch.bind(window);
    window.fetch = function (input, init) {
      try {
        if (typeof input === 'string' && /^\/api\/(view|free\/claim|auth\/otp\/start|contact\/attempt|pay\/order|concierge\/brief)$/.test(input) && coverageAllowed()) {
          init = Object.assign({}, init);
          init.headers = new Headers(init.headers);
          init.headers.set('X-HF-Page', edgePage);
        }
      } catch (e) {}
      return nativeFetch(input, init);
    };
  }
  function health(stage, status) {
    try {
      if (healthSeen[stage] || !/^(www\.)?hiflatmate\.com$/.test(location.hostname) || navigator.doNotTrack === '1' || navigator.globalPrivacyControl === true) return;
      if (window.posthog && typeof window.posthog.has_opted_out_capturing === 'function' && window.posthog.has_opted_out_capturing()) return;
      healthSeen[stage] = true;
      var data = {page_type:pageType(location.pathname), pending:Math.min(q.length,1000), diagnostic_test:measurement().is_internal_traffic};
      if (Number.isInteger(status) && status >= 0 && status <= 599) data.status = status;
      var url = '/api/measurement/health/' + stage + '?p=' + healthPage, body = JSON.stringify(data);
      if (edgePage) url += '&d=' + edgePage;
      if (data.diagnostic_test) url += '&qa=1';
      if (navigator.sendBeacon && navigator.sendBeacon(url, new Blob([body], {type:'application/json'}))) return;
      if (window.fetch) window.fetch(url, {method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:body,keepalive:true}).catch(function(){});
    } catch (e) {} // Failure reporting must never interfere with access or checkout.
  }
  function pageType(p) {
    if (p === '/' || p === '/index.html') return 'landing';
    if (p.indexOf('/app/') === 0) return 'app';
    if (p.indexOf('/login/') === 0) return 'login';
    if (p.indexOf('/pricing/') === 0) return 'pricing';
    if (/^\/brokers(\/|$)/.test(p)) return 'brokers';   // B2B broker pages (1 Dec 2026); events carry product:'broker'
    if (/^\/bangalore\/questions\/[^/]+\//.test(p)) return 'question';
    if (/^\/bangalore\/questions\/$/.test(p)) return 'question_hub';
    if (/^\/guides\//.test(p)) return 'guide';
    if (/^\/bangalore\/[^/]+\/r\//.test(p)) return 'place';
    if (/^\/bangalore\/(page\/\d+\/)?$/.test(p)) return 'city';
    if (/^\/bangalore\/near\//.test(p)) return 'near';
    if (/^\/bangalore\/(female|male|rooms|whole-flats|pg|under-15000)\//.test(p)) return 'need';
    if (/^\/bangalore\/rent-report\//.test(p)) return 'rent_report';
    if (/^\/bangalore\//.test(p)) return 'area';
    if (/^\/near\//.test(p)) return 'near';
    if (/^\/(female|rooms|whole-flats|under-15000)\//.test(p)) return 'need';
    return 'info';
  }
  // Reserved cohort fields describe this release and known internal traffic, never identity/contact values.
  var MEASUREMENT_VERSION = 'acquisition-2026-11-20-v1', internalBrowser = false;
  // Manual QA must opt in before its first event; this flag changes analytics only, never access.
  try { var testMode = new URL(location.href).searchParams.get('hf_test'); if(testMode==='0')localStorage.removeItem('hf_internal_browser'); internalBrowser = testMode === '1'; } catch (e) {}
  try { internalBrowser = internalBrowser || localStorage.getItem('hf_internal_browser') === '1'; if(internalBrowser)localStorage.setItem('hf_internal_browser','1'); } catch (e) {}
  var landingContext=window.hfLanding||{};
  var base = Object.assign({ page_type: pageType(location.pathname), logged_in: false, identity_class: 'anonymous_unclassified' },landingContext);
  function measurement() {
    try { internalBrowser=internalBrowser||localStorage.getItem('hf_internal_browser')==='1'; } catch (e) {}
    var host = location.hostname.toLowerCase(), prod = /^(www\.)?hiflatmate\.com$/.test(host);
    var internal = internalBrowser || !prod;   // a local or preview host is always a test (1 Dec 2026: local broker tests reached the default funnels)
    return {measurement_version:MEASUREMENT_VERSION, event_source:'browser', site_host:host,
      environment:prod?'production':'nonproduction',
      landing_experiment:base.landing_experiment,landing_variant:base.landing_variant,is_internal_traffic:internal, traffic_type:internal?'internal':'external', identity_class:base.identity_class};
  }
  // Also decorate SDK pageviews/autocapture without changing their $-prefixed internal fields.
  window.hfMeasurementEvent = function(event) {
    if(!event)return event;
    var p=event.properties||{}, m=measurement();
    event.properties=Object.assign({},m,p,{event_source:'browser',site_host:m.site_host,environment:m.environment,
      measurement_version:p.measurement_version||m.measurement_version,
      is_internal_traffic:p.is_internal_traffic===true||m.is_internal_traffic});
    return event;
  };
  function registerContext() {
    var context = Object.assign({}, base, measurement());
    try { window.gtag('set', context); } catch (e) {}
    send(['register', context]);
  }
  // Ad source (sales plan, 20 Nov 2026): the first and the last outside visit with campaign tags (utm_*, gclid, fbclid, rdt_cid, ...)
  // or from another site. Kept 30 days in the first-party cookie hf_src. The API saves it on new users and on each order, so MONS per channel is exact.
  // Direct visits and clicks inside the site do not change it. Our own emails use hf_m=..., never utm, so they do not hide the ad that brought the person.
  try {
    var SK = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'gclid', 'gbraid', 'wbraid', 'fbclid', 'rdt_cid', 'msclkid'];
    var sp = new URL(location.href).searchParams, now = {}, got = false, rf = '';
    SK.forEach(function (k) { var v = sp.get(k); if (v) { now[k] = v.slice(0, 160); got = true; } });
    try { rf = document.referrer ? new URL(document.referrer).hostname : ''; } catch (e) {}
    if (!got && rf && rf !== location.hostname && !/(^|\.)hiflatmate\.com$/.test(rf) && !/(^|\.)razorpay\.com$/.test(rf) && rf !== 'accounts.google.com') { now.ref = rf.slice(0, 80); got = true; }
    if (got) {
      Object.assign(now,window.hfLanding||{});now.lp = location.pathname.slice(0, 120); now.t = Math.floor(Date.now() / 1000);
      var old = {}; try { old = JSON.parse(decodeURIComponent((document.cookie.match(/(?:^|; )hf_src=([^;]*)/) || [])[1] || '')) || {}; } catch (e) {}
      document.cookie = 'hf_src=' + encodeURIComponent(JSON.stringify({ f: old.f || now, l: now })) + '; Max-Age=2592000; Path=/; SameSite=Lax; Secure';
    }
  } catch (e) {}
  // Ad pixels: empty id = off. Fill an id when its ad account exists. Meta purchases also go from the server (META_PIXEL_ID + META_CAPI_TOKEN
  // link Google Ads to GA4 () and import the GA4 key event "purchase".
  var META = '', RDT = '';
  if (META) { !function (f, b, e, v, n) { if (f.fbq) return; n = f.fbq = function () { n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments) }; if (!f._fbq) f._fbq = n; n.push = n; n.loaded = !0; n.version = '2.0'; n.queue = [] }(window, document); window.fbq('init', META); window.fbq('track', 'PageView'); }
  if (RDT) { window.rdt = window.rdt || function () { window.rdt.sendEvent ? window.rdt.sendEvent.apply(window.rdt, arguments) : window.rdt.callQueue.push(arguments) }; window.rdt.callQueue = window.rdt.callQueue || []; window.rdt('init', RDT); window.rdt('track', 'PageVisit'); }
  var ADMAP = { view_item: ['ViewContent', 'ViewContent'], begin_checkout: ['InitiateCheckout', 'AddToCart'], purchase: ['Purchase', 'Purchase'], sign_up: ['CompleteRegistration', 'SignUp'], alert_created: ['Lead', 'Lead'] };
  function adEvent(name, p) {
    var m = ADMAP[name]; if (!m) return;
    var d = p.value != null ? { value: p.value, currency: p.currency || 'INR' } : {};
    try { if (META) window.fbq('track', m[0], d, p.transaction_id ? { eventID: String(p.transaction_id) } : {}); } catch (e) {}
    try { if (RDT) window.rdt('track', m[1], p.transaction_id ? { value: p.value, currency: 'INR', conversionId: String(p.transaction_id) } : {}); } catch (e) {}
  }
  // Question pages: every event carries question=<slug>. A visitor who came from a question page carries from_q=<slug>
  // (URL param from_q, kept in sessionStorage) on every later event in this browser session: app_loaded, view_item, unlock_click, purchase.
  try {
    var qm0 = location.pathname.match(/^\/bangalore\/questions\/([a-z0-9-]+)\//);
    if (qm0) { base.question = qm0[1]; sessionStorage.setItem('hf_from_q', qm0[1]); }
    var fq0 = new URL(location.href).searchParams.get('from_q');
    if (fq0 && /^[a-z0-9-]{1,80}$/.test(fq0)) sessionStorage.setItem('hf_from_q', fq0);
    var sq0 = sessionStorage.getItem('hf_from_q');
    if (sq0) base.from_q = sq0;
  } catch (e) {}
  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };
  // Queue configuration before any interaction event; the network script still loads later.
  window.gtag('js', new Date()); window.gtag('config', GA, Object.assign({page_type:base.page_type},measurement()));
  function run(x) {
    var ph = window.posthog;
    if (x[0] === 'capture') { ph.capture(x[1], x[2], x[3] ? {timestamp:new Date(x[3])} : undefined); }
    else if (x[0] === 'identify') {
      var prior=ph.get_distinct_id&&ph.get_distinct_id();
      if(prior&&/^u_\d+$/.test(prior)&&prior!==x[1])ph.reset();
      ph.identify(x[1], x[2]);
    }
    else if (x[0] === 'register') { ph.register(x[1]); }
    else if (x[0] === 'reset') { ph.reset(); }
    else if (x[0] === 'signed_out') { var prior=ph.get_distinct_id&&ph.get_distinct_id();if(prior&&/^u_\d+$/.test(prior))ph.reset(); }
  }
  // Events sent before the tools load are kept in sessionStorage, so a click that opens the next page is not lost.
  var CARRY = 'hf_carry';
  function carry() { try { sessionStorage.setItem(CARRY, JSON.stringify(q.filter(function (x) { return x[0] === 'capture'; }))); } catch (e) {} }
  function send(x) { if (ready) { try { run(x); } catch (e) { health('local_capture_error'); } } else { q.push(x); if (x[0] === 'capture') carry(); } }
  try { (JSON.parse(sessionStorage.getItem(CARRY) || '[]') || []).forEach(function (x) { if(!x[2].measurement_version)x[2].measurement_version='legacy-unversioned';try { var gaProps=Object.assign({},x[2]);delete gaProps.hf_document_id;window.gtag('event', x[1], gaProps); } catch (e) {} q.push(x); }); } catch (e) {}
  window.hfTrack = function (name, params) {
    var p = {}, k; params = params || {};
    for (k in base) p[k] = base[k];
    for (k in params) if (params[k] !== undefined && params[k] !== null) p[k] = params[k];
    Object.assign(p, measurement()); // callers cannot override cohort or known-internal classification
    if(name==='purchase'&&p.transaction_id&&!p.items)p.items=[{item_id:p.plan||p.item_id||'access',item_name:p.plan||'HiFlatmate access',price:p.value,quantity:1}];
    try { window.gtag('event', name, p); } catch (e) {}
    adEvent(name, p);
    var phProps = edgePage && coverageAllowed() ? Object.assign({}, p, {hf_document_id:edgePage}) : p;
    send(['capture', name, phProps, Date.now()]);
  };
  window.hfTrack('hf_page_view');
  if(base.landing_experiment&&new URL(location.href).searchParams.get('utm_campaign')==='p6-city-flexible-72h')window.hfTrack('landing_experiment_viewed',{entry_path:location.pathname}); // versioned entry event; keep existing SDK pageviews for historical dashboards
  (window.__hfq || []).forEach(function (x) { window.hfTrack(x[0], x[1]); }); window.__hfq = [];
  window.hfIdentify = function (user, props) {
    window.hfIdentify._known=true;
    if (!user || !user.id) { if(window.hfIdentify._id)window.hfReset();else{base.logged_in = false; base.identity_class='anonymous_unclassified';send(['signed_out']); registerContext();} return; }
    var internal=String(user.id)==='1'||user.analytics_internal===true;
    if (internal) {
      internalBrowser=true;
      try { localStorage.setItem('hf_internal_browser','1'); } catch (e) {}
      // Only unsent events in this page can be reclassified; sent prelogin history remains uncertain.
      q.forEach(function(x){if(x[0]==='capture')x[2].is_internal_traffic=true;});carry();
    }
    var id = 'u_' + user.id;
    window.hfIdentify._id = id; base.logged_in = true; base.identity_class='authenticated';
    try { window.gtag('set', { user_id: id }); } catch (e) {}
    registerContext();
    // Profile contact enrichment is server-only. Never copy /api/me or caller properties into shared event/GA context.
    var profile={account_id:id};
    if(String(user.id)==='1'||typeof user.analytics_internal==='boolean'){profile.is_internal_user=internal;profile.$internal_or_test_user=internal;}
    send(['identify', id, profile]);
  };
  window.hfReset = function () { window.hfIdentify._id = null; base.logged_in = false; base.identity_class='anonymous_unclassified';try{window.gtag('set',{user_id:null});}catch(e){}send(['reset']);registerContext(); };

  // Login that finished on another page (Google sign-in comes back with ?login=google&new=1).
  try {
    var u = new URL(location.href), how = u.searchParams.get('login');
    if (how === 'google' || how === 'phone') {
      if (u.searchParams.get('new') === '1') window.hfTrack('sign_up', { method: how });
      window.hfTrack('login', { method: how });
      u.searchParams.delete('login'); u.searchParams.delete('new');
      history.replaceState(history.state, '', u.pathname + (u.search || '') + u.hash);
    }
  } catch (e) {}

  function loadPostHogScript(url, retry) {
    var script = document.createElement('script');
    script.async = true;
    script.crossOrigin = 'anonymous';
    script.src = url;
    script.onload = function () { health('sdk_asset_loaded'); };
    script.onerror = function () {
      script.onerror = null;
      if (retry) {
        health('sdk_script_failed');
        return;
      }
      health('sdk_script_error');
      // One retry on the same provider URL. Privacy preferences and blockers
      // still apply. The full bundle includes the recorder.
      setTimeout(function () {
        if (!ready && coverageAllowed()) loadPostHogScript(url, true);
      }, 700);
    };
    document.head.appendChild(script);
  }
  function load() {
    try { var s = document.createElement('script'); s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA; document.head.appendChild(s); } catch (e) {} // One provider must not prevent another from starting.
    if (META) { var fs = document.createElement('script'); fs.async = true; fs.src = 'https://connect.facebook.net/en_US/fbevents.js'; document.head.appendChild(fs); }
    if (RDT) { var rs = document.createElement('script'); rs.async = true; rs.src = 'https://www.redditstatic.com/ads/pixel.js'; document.head.appendChild(rs); }
    if (coverageAllowed()) {
      var queue = window.posthog || [];
      if (!queue.__SV) {
        window.posthog = queue;
        queue.__SV = 1;
        queue._i = [];
        queue.init = function (token, config) {
          queue.people = queue.people || [];
          'capture register register_once unregister identify alias reset group set_config get_distinct_id'.split(' ').forEach(function (method) {
            queue[method] = function () { queue.push([method].concat(Array.prototype.slice.call(arguments))); };
          });
          queue.people.set = function () { queue.people.push(['set'].concat(Array.prototype.slice.call(arguments))); };
          queue._i.push([token, config, 'posthog']);
          loadPostHogScript(config.api_host.replace('.i.posthog.com','-assets.i.posthog.com')+'/static/array.full.js',false);
        };
      }
      window.posthog.init(PH, { api_host: PHHOST, person_profiles: 'identified_only',
        disable_session_recording: measurement().environment!=='production', disable_surveys: true,
        capture_pageview: 'history_change', capture_pageleave: true, autocapture: true,
        capture_performance:{web_vitals:true,network_timing:false}, enable_recording_console_log:false,
        session_recording:{maskAllInputs:true,maskTextSelector:'.hfj-credit,.ph-mask,[data-replay-private],[data-clarity-mask="true"]',
          blockSelector:'.ph-no-capture,[data-clarity-mask="true"],iframe,object,embed',
          recordHeaders:false,recordBody:false,captureJsonLd:false,
          maskAttributeFn:function(name,value){return /^(value|data-.*|placeholder|title|aria-label)$/i.test(name)?'[masked]':value;},
          maskCapturedNetworkRequestFn:function(request){if(request.name){try{var u=new URL(request.name,location.origin);request.name=u.origin+u.pathname;}catch(e){return null;}}delete request.requestBody;delete request.responseBody;delete request.requestHeaders;delete request.responseHeaders;return request;}},
        before_send:window.hfMeasurementEvent,
        on_request_error:function(response){health('sdk_request_error',response&&response.statusCode);},
        loaded:function(ph){var old=ph.get_distinct_id&&ph.get_distinct_id();if(window.hfIdentify._known&&old&&/^u_\d+$/.test(old)&&old!==window.hfIdentify._id)ph.reset();ph.register(Object.assign({},base,measurement()));ready=true;clearTimeout(healthTimer);health('sdk_ready');q.forEach(function(x){try{run(x);}catch(e){health('local_capture_error');}});q=[];try{sessionStorage.removeItem(CARRY);}catch(e){}} });
    }
    // Microsoft Clarity (pages that do not have it inline yet; the app page still loads it inline)
    if (!window.clarity) { (function (c, l, a, r, i, t, y) { c[a] = c[a] || function () { (c[a].q = c[a].q || []).push(arguments) }; t = l.createElement(r); t.async = 1; t.src = 'https://www.clarity.ms/tag/' + i; y = l.getElementsByTagName(r)[0]; y.parentNode.insertBefore(t, y); })(window, document, 'clarity', 'script', CL); }
  }
  // Load after the first interaction or DOM readiness, with no dependency on photos.
  var started = false, EV = ['pointerdown', 'keydown', 'touchstart', 'scroll', 'mousemove'];
  function start() { if (started) return; started = true; EV.forEach(function (e) { window.removeEventListener(e, start, true); });
    health('bootstrap');healthTimer=setTimeout(function(){if(!ready)health('sdk_ready_timeout');},8000);
    try { load(); } catch(e) { health('loader_error'); }
  }
  EV.forEach(function (e) { window.addEventListener(e, start, { capture: true, passive: true, once: true }); });
  function later() { setTimeout(start,0); }
  // Start at DOM readiness so a slow photo cannot hold up the first visit.
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', later, {once:true}); else later();

  // One page per question: say which question was read (page_type "question" rides on every event).
  if (base.page_type === 'question') { var qm = location.pathname.match(/^\/bangalore\/questions\/([^/]+)\//); if (qm) window.hfTrack('question_view', { question: qm[1] }); }

  var seenCards=new Set(),seenGroups=new Set(),seenResults=false;
  var cardObserver=typeof IntersectionObserver==='function'?new IntersectionObserver(function(entries){entries.forEach(function(e){if(!e.isIntersecting||e.intersectionRatio<0.5)return;var id=e.target.getAttribute('data-listing-card');if(!id||seenCards.has(id))return;seenCards.add(id);var g=e.target.closest('[data-result-group]'),group=g?g.getAttribute('data-result-group'):'exact';window.hfTrack('listing_card_seen',{item_id:id,result_group:group});if(group!=='exact'&&!seenGroups.has(group)){seenGroups.add(group);window.hfTrack('alternative_results_seen',{result_group:group});}if(!seenResults){seenResults=true;window.hfTrack('listing_results_seen');}});},{threshold:0.5}):null;
  var observedCards=new WeakSet();
  function observeCards(){if(!cardObserver)return;document.querySelectorAll('[data-listing-card]').forEach(function(c){if(!observedCards.has(c)){observedCards.add(c);cardObserver.observe(c);}});}
  observeCards();document.addEventListener('hf:cards-rendered',observeCards);
  document.addEventListener('submit',function(e){if(e.target.matches('[data-browse-form]'))window.hfTrack('browse_search_clicked',{entry:location.pathname});},true);
  // Clicks that matter on every page.
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target : null; if (!t) return;
    var a = t.closest('[data-wa]');
    if (a) { window.hfTrack('generate_lead', { method: 'whatsapp_support', page: location.pathname }); return; }
    var al = t.closest('[data-alert]');
    if (al) { window.hfTrack('alert_signup_click', { from: location.pathname }); return; }
    // Page containers also carry data-contact as a display label; only actionable controls represent contact clicks.
    var c = t.closest('a[data-contact], button[data-contact]');
    if (c) { window.hfTrack('contact_click', { item_id: c.getAttribute('data-contact'), method: c.getAttribute('data-hfj-method') || 'post' }); return; }
    var card=t.closest('[data-listing-card]');if(card&&!t.closest('[data-act=slide],[data-act=save],.dots,.vibe-slide a'))window.hfTrack('listing_card_clicked',{item_id:card.getAttribute('data-listing-card'),result_group:(card.closest('[data-result-group]')||{}).dataset?.resultGroup||'exact'});
    var browse=t.closest('a[data-app-link]');if(browse)window.hfTrack('browse_search_clicked',{entry:location.pathname,filter:browse.getAttribute('data-app-link')||'all'});
    var l = t.closest('a[href]');
    if (l && /^\/login\//.test(l.getAttribute('href') || '')) window.hfTrack('login_click', { from: location.pathname });
  }, true);
})();
/* Truecaller return (owner, 5 Dec 2026, broker login loop). When /login/ opens the Truecaller sheet without a tap,
   Chrome shows the page BEFORE /login/ when the user comes back from Truecaller. /login/ noted its request in this
   tab (sessionStorage hf_tc_pending); this takes the user back to /login/ once, where the request finishes: logged in,
   or the other login options. Never on /login/ itself, never twice, only within 3 minutes of the sheet. */
(function () {
  function back() {
    try {
      if (window.hfLandingRedirecting || /^\/login\//.test(location.pathname)) return;
      var p = JSON.parse(sessionStorage.getItem('hf_tc_pending') || 'null');
      if (!p || p.back || typeof p.login !== 'string' || !/^\/login\/(\?|$)/.test(p.login) || !(Date.now() - p.at < 180000)) return;
      p.back = 1; sessionStorage.setItem('hf_tc_pending', JSON.stringify(p));
      location.assign(p.login);
    } catch (e) {}
  }
  back();
  window.addEventListener('pageshow', function (ev) { if (ev.persisted) back(); });
})();
