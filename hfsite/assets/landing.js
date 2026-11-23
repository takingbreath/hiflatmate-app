/* Owner-selected results-first entry. Organic pages remain indexable and available. */
(function () {
  'use strict';
  var u=new URL(location.href), campaigns=['p5-locality-rooms-72h','p6-city-flexible-72h','p7-relocation-72h','p8-whole-flats-72h','p3-nobroker-rooms','p4-community-rooms'];
  // End the old 50/50 assignment. Historical exposure events are left intact.
  try{document.cookie='hf_city_entry_v1=; Max-Age=0; Path=/; Secure; SameSite=Lax';sessionStorage.removeItem('hf_city_entry_v1');}catch(e){}
  var paid=u.searchParams.get('utm_source')==='google'&&campaigns.includes(u.searchParams.get('utm_campaign'));
  if(!paid)return;
  window.hfLanding={entry_flow:'results-first-2026-11-23'};
  if(!/^\/bangalore\//.test(u.pathname))return;
  var parts=u.pathname.split('/').filter(Boolean),need=parts[1]||'';
  // Never replace a deliberately selected listing with generic results.
  if(parts.includes('r')||parts.includes('questions')||parts.includes('rent-report'))return;
  if(need==='female')u.searchParams.set('for','Female');
  else if(need==='male')u.searchParams.set('for','Male');
  else if(need==='whole-flats')u.searchParams.set('kind','flat');
  else if(need==='rooms')u.searchParams.set('kind','room');
  else if(need==='pg')u.searchParams.set('kind','pg');
  else if(need==='under-15000')u.searchParams.set('max','15000');
  else if(need==='near'&&parts[2])u.searchParams.set('near',decodeURIComponent(parts[2]).replace(/-/g,' '));
  else if(need&&need!=='page'){u.searchParams.set('area',decodeURIComponent(need).replace(/-/g,' '));if(parts[2]==='female')u.searchParams.set('for','Female');}
  if(!u.searchParams.has('kind')&&u.searchParams.get('utm_campaign')==='p8-whole-flats-72h')u.searchParams.set('kind','flat');
  u.searchParams.delete('hf_lpv');u.pathname='/app/';window.hfLandingRedirecting=true;
  location.replace(u.pathname+u.search+u.hash);
}());
