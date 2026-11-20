/* Compatibility bridge. All displayed and charged prices come from the server quote catalog. */
(function(){
  const ctx=id=>({id:id||'',title:'Your selected place',label:'Contact the flatmate'});
  window.hfOffers={
    eligible:id=>fetch('/api/offers?listing_id='+encodeURIComponent(id||''),{credentials:'same-origin'}).then(r=>r.json()),
    bump:p=>Promise.resolve(p),
    dismissed:(p,id)=>window.hfJourney&&hfJourney.options(ctx(id)),
    paid:()=>window.hfJourney&&hfJourney.upgrade(),
    concierge:()=>window.hfJourney&&hfJourney.assistedOffer(),
    brief:()=>window.hfJourney&&hfJourney.brief(),
    taken:id=>fetch('/api/taken',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({id})}).then(r=>r.json())
  };
})();
