/* Same-budget P6 landing test. Runs before analytics; no account, price or consent changes. */
(function () {
  'use strict';
  var experiment = 'city-entry-2026-11-21', key = 'hf_city_entry_v1';
  var end = Date.parse('2026-11-24T08:00:00+05:30'), u = new URL(location.href), saved;
  try { saved = JSON.parse(decodeURIComponent((document.cookie.match(/(?:^|; )hf_city_entry_v1=([^;]*)/) || [])[1] || 'null')); } catch (e) {}
  try { saved = saved || JSON.parse(sessionStorage.getItem(key) || 'null'); } catch (e) {}
  if (!saved || saved.experiment !== experiment || !['app', 'city'].includes(saved.variant)) saved = null;
  if(!saved&&u.searchParams.get('utm_campaign')==='p6-city-flexible-72h'&&['app','city'].includes(u.searchParams.get('hf_lpv')))saved={experiment:experiment,variant:u.searchParams.get('hf_lpv')};
  var entry = u.pathname === '/bangalore/' && u.searchParams.get('utm_source') === 'google' && u.searchParams.get('utm_campaign') === 'p6-city-flexible-72h' && Date.now() < end;
  if (entry && !saved) {
    var value;
    try { var bits = new Uint32Array(1); crypto.getRandomValues(bits); value = bits[0] / 4294967296; } catch (e) { value = Math.random(); }
    saved = {experiment: experiment, variant: value < 0.5 ? 'app' : 'city'};
    try { document.cookie = key + '=' + encodeURIComponent(JSON.stringify(saved)) + '; Max-Age=2592000; Path=/; Secure; SameSite=Lax'; } catch (e) {}
    try { sessionStorage.setItem(key, JSON.stringify(saved)); } catch (e) {}
  }
  if (saved) window.hfLanding = {landing_experiment: saved.experiment, landing_variant: saved.variant};
  if (!entry || !saved) return;
  // URL parameters carry attribution through the redirect even when cookie storage is unavailable.
  u.searchParams.set('hf_lpv', saved.variant);
  if (saved.variant === 'app') {
    u.pathname = '/app/';
    window.hfLandingRedirecting = true;
    location.replace(u.pathname + u.search + u.hash);
  } else {
    history.replaceState(history.state, '', u.pathname + u.search + u.hash);
  }
}());
