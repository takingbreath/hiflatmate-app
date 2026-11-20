/* HiFlatmate upsell ladder (sales plan, 20 Nov 2026): ₹249 → ₹499 → ₹699 → ₹2,499. Used by the place pages (hf.js) and the app.
   The server decides who may buy each offer (GET /api/offers, checked again by /api/pay/order). This file only asks at the right moment:
   - bump:      a single place was picked → "all places for ₹200 more" (before the payment window opens)
   - dismissed: the payment window closed without a payment → "this place for ₹249 for 24 hours"
   - paid:      a single place was paid → "all places for ₹200" (24 hours)
   - concierge: "We find it for you" (₹2,499, or ₹1,799 for pass holders) and its brief form after payment
   No back-button tricks: Google Ads refuses landing pages that stop the back button. */
(function () {
  if (window.hfOffers) return;
  var PRICE = { one: 499, month: 699, one_x: 249, month_x: 449, up_all: 200, concierge: 2499, up_concierge: 1799 };
  var T = function (n, x) { try { window.hfTrack ? hfTrack(n, x || {}) : (window.__hfq = window.__hfq || []).push([n, x || {}]); } catch (e) {} };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var cssDone = false;
  function css() {
    if (cssDone) return; cssDone = true;
    var s = document.createElement('style');
    s.textContent = '.hfo-scrim{position:fixed;inset:0;background:rgba(20,22,40,.45);z-index:9998;display:flex;align-items:flex-end;justify-content:center}' +
      '@media(min-width:640px){.hfo-scrim{align-items:center}}' +
      '.hfo{background:#fff;color:#232946;width:100%;max-width:440px;border-radius:20px 20px 0 0;padding:22px 20px 20px;font-family:Figtree,system-ui,sans-serif;box-shadow:0 -6px 30px rgba(0,0,0,.18);max-height:92vh;overflow:auto}' +
      '@media(min-width:640px){.hfo{border-radius:20px}}' +
      '.hfo h3{margin:0 0 8px;font-size:21px;line-height:1.25;letter-spacing:-.01em}.hfo p{margin:0 0 10px;font-size:15px;line-height:1.5;color:#3a3f5c}' +
      '.hfo .hfo-b{display:flex;flex-direction:column;gap:10px;margin-top:16px}' +
      '.hfo button{font:inherit;font-weight:700;font-size:16px;padding:13px 16px;border-radius:14px;border:2px solid #232946;cursor:pointer;background:#fff;color:#232946}' +
      '.hfo button.y{background:#FFA3B6;box-shadow:0 4px 0 0 #232946}.hfo button.y:active{transform:translateY(4px);box-shadow:none}' +
      '.hfo button.n{border-color:transparent;font-weight:600;color:#5b6080;padding:8px}' +
      '.hfo label{display:block;font-size:13px;font-weight:600;margin:10px 0 4px}.hfo input,.hfo textarea,.hfo select{width:100%;box-sizing:border-box;font:inherit;font-size:15px;padding:10px 12px;border:2px solid #d4d8f0;border-radius:12px}' +
      '.hfo .hfo-x{position:absolute;opacity:0}';
    document.head.appendChild(s);
  }
  // one sheet at a time; resolves true (yes) or false (no / closed)
  function ask(o) {
    css();
    return new Promise(function (done) {
      var sc = document.createElement('div'); sc.className = 'hfo-scrim';
      sc.innerHTML = '<div class="hfo" role="dialog" aria-modal="true" aria-labelledby="hfo-h"><h3 id="hfo-h">' + esc(o.title) + '</h3>' + o.body +
        '<div class="hfo-b"><button type="button" class="y">' + esc(o.yes) + '</button><button type="button" class="n">' + esc(o.no) + '</button></div></div>';
      var end = function (v) { sc.remove(); document.removeEventListener('keydown', key); done(v); };
      var key = function (e) { if (e.key === 'Escape') end(false); };
      sc.addEventListener('click', function (e) { if (e.target === sc) end(false); });
      sc.querySelector('.y').addEventListener('click', function () { end(true); });
      sc.querySelector('.n').addEventListener('click', function () { end(false); });
      document.addEventListener('keydown', key);
      document.body.appendChild(sc); sc.querySelector('.y').focus();
    });
  }
  var cache = {};
  function eligible(lid) {
    var k = lid || '';
    if (cache[k] && Date.now() - cache[k].t < 15000) return Promise.resolve(cache[k].v);
    return fetch('/api/offers' + (lid ? '?listing_id=' + encodeURIComponent(lid) : ''), { credentials: 'same-origin' })
      .then(function (r) { return r.ok ? r.json() : {}; }).catch(function () { return {}; })
      .then(function (v) { cache[k] = { t: Date.now(), v: v }; return v; });
  }
  function fresh() { cache = {}; }

  var api = {
    PRICE: PRICE,
    eligible: eligible,
    // before the payment window: one place → all places for ₹200 more
    bump: function (plan, n) {
      if (plan !== 'one' && plan !== 'one_x') return Promise.resolve(plan);
      var to = plan === 'one' ? 'month' : 'month_x', a = PRICE[plan], b = PRICE[to];
      return ask({ title: 'Every place for ₹' + (b - a) + ' more?',
        body: '<p>This place only: ₹' + a + ' for 30 days.</p><p><b>Every place: ₹' + b + ' for 3 months.</b> Includes places open today and every new one that comes in during the 3 months.</p>' +
          '<p>Good rooms go fast. If this one is already taken, you can call the next one at once.</p>',
        yes: 'Yes, every place for ₹' + b, no: 'No, just this place for ₹' + a })
        .then(function (ok) { T('offer_bump', { from_plan: plan, to_plan: ok ? to : plan, accepted: ok }); return ok ? to : plan; });
    },
    // the payment window closed without a payment: this place for ₹249 (24 hours, once)
    dismissed: function (plan, lid, pay) {
      if (!lid || !/^(one|month)$/.test(plan)) return;
      fresh();
      eligible(lid).then(function (e) {
        if (!e.one_x) return;
        T('offer_view', { offer: 'one_x', item_id: lid });
        return ask({ title: 'Just this place for ₹249',
          body: '<p>For the next 24 hours, you can unlock only this place for <b>₹249</b> instead of ₹499.</p><p>You get the contact, the full post and the exact location, when the post gives one.</p>',
          yes: 'Unlock this place for ₹249', no: 'No, thanks' })
          .then(function (ok) { T('offer_downsell', { accepted: ok, item_id: lid }); if (ok) pay('one_x'); });
      });
    },
    // a single place was paid: all places for ₹200 (24 hours)
    paid: function (plan, n, pay) {
      if (plan !== 'one' && plan !== 'one_x') return;
      fresh();
      eligible().then(function (e) {
        if (!e.up_all) return;
        T('offer_view', { offer: 'up_all' });
        return ask({ title: 'Add every place for ₹200',
          body: '<p>You have this place now. For ₹200 more, you get every place for 3 months: places open today and every new one that comes in.</p><p>If this place is taken or does not fit, you can call the next one at once. This price holds for 24 hours.</p>',
          yes: 'Yes, add every place for ₹200', no: 'No, thanks' })
          .then(function (ok) { T('offer_upgrade', { accepted: ok }); if (ok) pay('up_all'); });
      });
    },
    // "We find it for you": ₹2,499, or ₹1,799 for pass holders. Shown only while the server says it is open.
    concierge: function (pay, why) {
      fresh();
      return eligible().then(function (e) {
        var plan = e.up_concierge ? 'up_concierge' : (e.concierge ? 'concierge' : '');
        if (!plan) return false;
        T('offer_view', { offer: plan, why: why || '' });
        return ask({ title: 'Assisted: let us find your match',
          body: '<p>Tell us what you need. We contact the people who posted, check which places are still free, and send you a shortlist of up to 5 within 48 hours. We also help you book the visits.</p>' +
            (plan === 'up_concierge' ? '<p>You already paid ₹699, so it costs <b>₹1,799</b>.</p>' : '<p><b>₹2,499</b>, and it includes all places for 3 months.</p>'),
          yes: 'Find it for me for ₹' + PRICE[plan].toLocaleString('en-IN'), no: 'No, thanks' })
          .then(function (ok) { T('offer_concierge', { accepted: ok, plan: plan, why: why || '' }); if (ok) pay(plan); return ok; });
      });
    },
    // after a "We find it for you" payment: the brief
    brief: function () {
      css();
      var sc = document.createElement('div'); sc.className = 'hfo-scrim';
      sc.innerHTML = '<form class="hfo" role="dialog" aria-modal="true" aria-labelledby="hfo-h"><h3 id="hfo-h">What should we find for you?</h3>' +
        '<p>We start as soon as we have this. Fill what you know.</p>' +
        '<label for="hfo-o">Office or college</label><input id="hfo-o" name="office" maxlength="200">' +
        '<label for="hfo-a">Areas you like (optional)</label><input id="hfo-a" name="areas" maxlength="200">' +
        '<label for="hfo-bu">Highest rent a month</label><input id="hfo-bu" name="budget" inputmode="numeric" maxlength="20">' +
        '<label for="hfo-m">Move-in date</label><input id="hfo-m" name="move_in" maxlength="40" placeholder="for example 1 December">' +
        '<label for="hfo-k">Room or whole flat</label><select id="hfo-k" name="kind"><option>Room in a shared flat</option><option>Whole flat</option><option>PG</option><option>Any</option></select>' +
        '<label for="hfo-f">Flatmates</label><select id="hfo-f" name="for"><option>Any</option><option>Women only</option><option>Men only</option></select>' +
        '<label for="hfo-p">Your WhatsApp number</label><input id="hfo-p" name="phone" inputmode="tel" maxlength="20">' +
        '<label for="hfo-n">Anything else (food, pets, lease, budget for deposit)</label><textarea id="hfo-n" name="notes" rows="3" maxlength="400"></textarea>' +
        '<div class="hfo-b"><button type="submit" class="y">Send to the team</button></div></form>';
      document.body.appendChild(sc);
      var f = sc.querySelector('form');
      f.addEventListener('submit', function (e) {
        e.preventDefault();
        var d = {}; Array.prototype.forEach.call(f.elements, function (x) { if (x.name && x.value) d[x.name] = x.value; });
        fetch('/api/concierge/brief', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(d) })
          .then(function (r) { if (!r.ok) throw 0; T('concierge_brief_sent', { fields: Object.keys(d).length }); f.innerHTML = '<h3>Thank you. We are on it.</h3><p>You get the shortlist within 48 hours on WhatsApp or by email. Questions: support@hiflatmate.com.</p><div class="hfo-b"><button type="button" class="y">Close</button></div>'; f.querySelector('button').addEventListener('click', function () { sc.remove(); }); })
          .catch(function () { alert('We could not send it. Please write to support@hiflatmate.com.'); });
      });
    },
    // the person marks an unlocked place "already taken"
    taken: function (lid, pay) {
      return fetch('/api/taken', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ id: lid }) })
        .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
        .then(function (j) { if (j && j.offer && pay) false /* Feedback recovery comes before any service offer. */; return j; });
    }
  };
  window.hfOffers = api;
})();
