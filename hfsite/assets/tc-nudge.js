/* Truecaller login sheet at high-intent moments in /app/ (owner, 4 Dec 2026).
   A guest on an Android browser who shows intent (opens places, searches, filters, sees the locked contact part)
   gets the Truecaller sheet on the tap that shows that intent. One tap on Continue logs them in; the page stays
   where it is (hf:access makes the app reload the user). Never mandatory: Back or "use another number" closes it.
   Browsers open another app only during a tap, so the sheet opens only from a tap event (navigator.userActivation).
   Limits: once per tab; not for 24 h after the user cancels a Truecaller sheet; not for logged-in users, iPhone,
   desktop or in-app browsers. Server side: /api/auth/truecaller/* (hfapi/truecaller.py). Scores from PostHog,
   30 days to 4 Dec 2026: people who searched logged in later 18%, tapped a place card 17%, filtered 15%,
   opened a place 12%, saw the locked part 12%. */
(function () {
  var ua = navigator.userAgent || '';
  if (!/Android/i.test(ua) || /iPhone|iPad|iPod/i.test(ua) || /; wv\)|FBAN|FBAV|Instagram|Snapchat|Line\//i.test(ua)) return;
  var SHOWN = 'hf_tc_nudge', DECLINED = 'hf_tc_declined', DAY = 86400000;
  var POINTS = { view_item: 1, free_unlock_entry_viewed: 1, photo_browse: 1, filter_applied: 1, search: 2, view_changed: 1, room_preference_selected: 1 };
  var TAPS = { view_item: 1, listing_card_clicked: 1, photo_browse: 1, filter_applied: 1, search: 1, view_changed: 1, room_preference_selected: 1 };
  var NEED = 2, MIN_MS = 15000, t0 = Date.now();
  var score = 0, req = null, reqAt = 0, preparing = null, busy = false, done = false, leaving = false, lastUnlock = 0, trigger = '';
  function store(get, k, v) { try { return get ? (get === 's' ? sessionStorage : localStorage).getItem(k) : (k === SHOWN ? sessionStorage : localStorage).setItem(k, v); } catch (e) { return get ? '1' : null; } }
  function guest() { try { return !ME; } catch (e) { return false; } }   // ME: the app's signed-in user (null for guests)
  function allowed() { return !done && !busy && !leaving && guest() && !store('s', SHOWN) && Date.now() - (+store('l', DECLINED) || 0) > DAY; }
  function track(n, p) { try { orig && orig.call(window, n, p || {}); } catch (e) {} }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.detail || 'error'); return j; }); });
  }
  function prepare() {
    if (req && Date.now() - reqAt < 8 * 60000) return Promise.resolve(req);
    if (!preparing) preparing = post('/api/auth/truecaller/start', {}).then(function (j) { req = j; reqAt = Date.now(); return j; }).catch(function () { return null; }).then(function (j) { preparing = null; return j; });
    return preparing;
  }
  function activeTap() { var a = navigator.userActivation; return !!(a && a.isActive); }
  function launch() {
    prepare().then(function (r) {
      if (!r || !allowed() || !activeTap() || Date.now() - lastUnlock < 3000) return;
      busy = true; req = null; store(0, SHOWN, '1');
      track('login_nudge_shown', { method: 'truecaller', trigger: trigger, score: score });
      location.href = r.url;
      setTimeout(function () { if (document.hasFocus() && !opened) { track('truecaller_auto_blocked', { source: 'nudge', trigger: trigger }); until = Math.min(until, Date.now() + 60000); } }, 600);
      watch(r.nonce);
    });
  }
  var opened = false, until = 0, timer = null, inflight = false;
  function watch(nonce) {
    until = Date.now() + 180000;
    function step() {
      if (done || inflight) return;
      if (Date.now() > until) { busy = false; return; }
      inflight = true;
      post('/api/auth/truecaller/poll', { nonce: nonce }).then(function (j) {
        inflight = false;
        if (j.status === 'verified') {
          done = true; busy = false;
          if (j.new_user) track('sign_up', { method: 'truecaller', source: 'nudge' });
          track('login', { method: 'truecaller', new_user: !!j.new_user, source: 'nudge', trigger: trigger });
          document.dispatchEvent(new Event('hf:access'));   // the app reloads the user and redraws, the open place stays
          try { if (typeof toast === 'function') toast('You are logged in.'); } catch (e) {}
          return;
        }
        if (j.status === 'opened' || j.status === 'checking') { if (!opened) { opened = true; track('truecaller_opened', { source: 'nudge', trigger: trigger }); track('login_started', { method: 'truecaller', source: 'nudge' }); } }
        else if (j.status === 'rejected') { busy = false; store(0, DECLINED, String(Date.now())); track('truecaller_rejected', { source: 'nudge', trigger: trigger }); return; }
        else if (j.status !== 'waiting') { busy = false; track('login_error', { method: 'truecaller', step: 'verify', source: 'nudge', reason: String(j.status).slice(0, 20) }); return; }
        timer = setTimeout(step, document.hidden ? 3000 : 1200);
      }, function () { inflight = false; busy = false; });
    }
    document.addEventListener('visibilitychange', function () { if (!document.hidden && busy && !done) { clearTimeout(timer); step(); } });
    step();
  }
  function observe(name) {
    if (name === 'unlock_intent' || name === 'free_unlock_entry_clicked') { lastUnlock = Date.now(); return; }   // the login page opens the sheet itself
    if (!allowed()) return;
    score += POINTS[name] || 0;
    if (score >= 1 && POINTS[name]) prepare();
    if (score >= NEED && TAPS[name] && Date.now() - t0 >= MIN_MS && activeTap()) { trigger = name; setTimeout(launch, 400); }   // let the tapped place or results show first
  }
  window.addEventListener('pagehide', function () { leaving = true; });
  var orig = window.hfTrack;
  window.hfTrack = function (name) { try { observe(name); } catch (e) {} if (orig) return orig.apply(this, arguments); (window.__hfq = window.__hfq || []).push([name, arguments[1] || {}]); };
})();
