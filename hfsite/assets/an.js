/* HiFlatmate analytics: Google Analytics 4 (for Google Ads) and PostHog (funnels). Loaded after the page, so it never slows the first view.
   hfTrack(name, params) sends one event to both. hfIdentify(user) ties the browser to the logged-in user (u_<id>), the same id the server uses.
   Every event carries page_type (landing, app, city, area, place, need, near, login, pricing, info) and logged_in.
   No phone numbers, emails or names go to analytics. */
(function () {
  var GA = '', PH = '', PHHOST = 'https://us.i.posthog.com', CL = '';
  var q = [], ready = false;
  function pageType(p) {
    if (p === '/' || p === '/index.html') return 'landing';
    if (p.indexOf('/app/') === 0) return 'app';
    if (p.indexOf('/login/') === 0) return 'login';
    if (p.indexOf('/pricing/') === 0) return 'pricing';
    if (/^\/bangalore\/questions\/[^/]+\//.test(p)) return 'question';
    if (/^\/bangalore\/questions\/$/.test(p)) return 'question_hub';
    if (/^\/guides\//.test(p)) return 'guide';
    if (/^\/bangalore\/[^/]+\/r\//.test(p)) return 'place';
    if (/^\/bangalore\/(page\/\d+\/)?$/.test(p)) return 'city';
    if (/^\/bangalore\//.test(p)) return 'area';
    if (/^\/near\//.test(p)) return 'near';
    if (/^\/(female|rooms|whole-flats|under-15000)\//.test(p)) return 'need';
    return 'info';
  }
  var base = { page_type: pageType(location.pathname) };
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
  function run(x) {
    var ph = window.posthog;
    if (x[0] === 'capture') { ph.capture(x[1], x[2]); }
    else if (x[0] === 'identify') { ph.identify(x[1], x[2]); }
    else if (x[0] === 'register') { ph.register(x[1]); }
    else if (x[0] === 'reset') { ph.reset(); }
  }
  // Events sent before the tools load are kept in sessionStorage, so a click that opens the next page is not lost.
  var CARRY = 'hf_carry';
  function carry() { try { sessionStorage.setItem(CARRY, JSON.stringify(q.filter(function (x) { return x[0] === 'capture'; }))); } catch (e) {} }
  function send(x) { if (ready) { try { run(x); } catch (e) {} } else { q.push(x); if (x[0] === 'capture') carry(); } }
  try { (JSON.parse(sessionStorage.getItem(CARRY) || '[]') || []).forEach(function (x) { try { window.gtag('event', x[1], x[2]); } catch (e) {} q.push(x); }); } catch (e) {}
  window.hfTrack = function (name, params) {
    var p = {}, k; params = params || {};
    for (k in base) p[k] = base[k];
    for (k in params) if (params[k] !== undefined && params[k] !== null) p[k] = params[k];
    try { window.gtag('event', name, p); } catch (e) {}
    send(['capture', name, p]);
  };
  (window.__hfq || []).forEach(function (x) { window.hfTrack(x[0], x[1]); }); window.__hfq = [];
  window.hfIdentify = function (user, props) {
    if (!user || !user.id) { base.logged_in = false; send(['register', { logged_in: false }]); return; }
    var id = 'u_' + user.id;
    if (window.hfIdentify._id === id) return;
    window.hfIdentify._id = id; base.logged_in = true;
    try { window.gtag('set', { user_id: id }); } catch (e) {}
    send(['register', { logged_in: true }]);
    send(['identify', id, props || {}]);
  };
  window.hfReset = function () { window.hfIdentify._id = null; base.logged_in = false; send(['reset']); };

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

  function load() {
    var s = document.createElement('script'); s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA; document.head.appendChild(s);
    window.gtag('js', new Date()); window.gtag('config', GA, { page_type: base.page_type });
    !function (t, e) { var o, n, p, r; e.__SV || (window.posthog = e, e._i = [], e.init = function (i, s, a) { function g(t, e) { var o = e.split('.'); 2 == o.length && (t = t[o[0]], e = o[1]), t[e] = function () { t.push([e].concat(Array.prototype.slice.call(arguments, 0))) } } (p = t.createElement('script')).type = 'text/javascript', p.crossOrigin = 'anonymous', p.async = !0, p.src = s.api_host.replace('.i.posthog.com', '-assets.i.posthog.com') + '/static/array.js', (r = t.getElementsByTagName('script')[0]).parentNode.insertBefore(p, r); var u = e; for (void 0 !== a ? u = e[a] = [] : a = 'posthog', u.people = u.people || [], u.toString = function (t) { var e = 'posthog'; return 'posthog' !== a && (e += '.' + a), t || (e += ' (stub)'), e }, u.people.toString = function () { return u.toString(1) + '.people (stub)' }, o = 'init capture register register_once unregister identify alias reset group set_config get_distinct_id people.set'.split(' '), n = 0; n < o.length; n++) g(u, o[n]); e._i.push([i, s, a]) }, e.__SV = 1) }(document, window.posthog || []);
    window.posthog.init(PH, { api_host: PHHOST, person_profiles: 'identified_only', disable_session_recording: true, disable_surveys: true, capture_pageview: 'history_change', capture_pageleave: true, autocapture: true });
    // Microsoft Clarity (pages that do not have it inline yet; the app page still loads it inline)
    if (!window.clarity) { (function (c, l, a, r, i, t, y) { c[a] = c[a] || function () { (c[a].q = c[a].q || []).push(arguments) }; t = l.createElement(r); t.async = 1; t.src = 'https://www.clarity.ms/tag/' + i; y = l.getElementsByTagName(r)[0]; y.parentNode.insertBefore(t, y); })(window, document, 'clarity', 'script', CL); }
    window.posthog.register(base);
    ready = true;
    q.forEach(function (x) { try { run(x); } catch (e) {} }); q = [];
    try { sessionStorage.removeItem(CARRY); } catch (e) {}
  }
  // Load the tools after the first interaction, or when the browser is idle some seconds after load (SEO layer 2: keeps them off the first view).
  var started = false, EV = ['pointerdown', 'keydown', 'touchstart', 'scroll', 'mousemove'];
  function start() { if (started) return; started = true; EV.forEach(function (e) { window.removeEventListener(e, start, true); }); load(); }
  EV.forEach(function (e) { window.addEventListener(e, start, { capture: true, passive: true, once: true }); });
  function later() { setTimeout(function () { (window.requestIdleCallback || function (f) { setTimeout(f, 1); })(start, { timeout: 4000 }); }, 5000); }
  if (document.readyState === 'complete') later(); else window.addEventListener('load', later);

  // One page per question: say which question was read (page_type "question" rides on every event).
  if (base.page_type === 'question') { var qm = location.pathname.match(/^\/bangalore\/questions\/([^/]+)\//); if (qm) window.hfTrack('question_view', { question: qm[1] }); }

  // Clicks that matter on every page.
  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target : null; if (!t) return;
    var a = t.closest('[data-wa]');
    if (a) { window.hfTrack('generate_lead', { method: 'whatsapp_help', page: location.pathname }); return; }
    var al = t.closest('[data-alert]');
    if (al) { window.hfTrack('alert_signup_click', { from: location.pathname }); return; }
    var c = t.closest('[data-contact]');
    if (c) { window.hfTrack('contact_click', { item_id: c.getAttribute('data-contact') }); return; }
    var l = t.closest('a[href]');
    if (l && /^\/login\//.test(l.getAttribute('href') || '')) window.hfTrack('login_click', { from: location.pathname });
  }, true);
})();
