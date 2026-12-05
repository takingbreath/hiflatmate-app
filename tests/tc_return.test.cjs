// Truecaller return step in an.js (owner, 5 Dec 2026, broker login loop): after an automatic sheet, Chrome shows the
// page before /login/; this takes the user back to /login/ once, where the noted request finishes.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM,VirtualConsole}=require('jsdom');
const src=fs.readFileSync(__dirname+'/../hfsite/assets/an.js','utf8'),hook=src.slice(src.indexOf('/* Truecaller return'));
function run(url,pending){
  const vc=new VirtualConsole(),navs=[];vc.on('jsdomError',e=>{ if(/navigation/i.test(e.message))navs.push(e.message); });
  const dom=new JSDOM('<!doctype html><p>x</p>',{url:'https://fixture.invalid'+url,runScripts:'outside-only',virtualConsole:vc});
  if(pending)dom.window.sessionStorage.setItem('hf_tc_pending',JSON.stringify(pending));
  dom.window.eval(hook);
  const p=JSON.parse(dom.window.sessionStorage.getItem('hf_tc_pending')||'null');dom.window.close();return {navs,p};
}
const note=(o={})=>Object.assign({nonce:'p'.repeat(32),at:Date.now()-4000,login:'/login/?next=%2Fbrokers%2Fapp%2F'},o);
test('the page before /login/ takes the user back to /login/ once',()=>{
  const r=run('/brokers/app/?buy=credits',note());assert.equal(r.navs.length,1);assert.equal(r.p.back,1);
  const again=run('/brokers/app/?buy=credits',note({back:1}));assert.equal(again.navs.length,0);});
test('nothing happens on /login/, without a note, with an old note or a foreign target',()=>{
  for(const [url,p] of [['/login/?next=%2Fapp%2F',note()],['/app/',null],['/app/',note({at:Date.now()-4*60000})],
    ['/app/',note({login:'//evil.example/login/'})],['/app/',note({login:'https://evil.example/login/'})],['/app/',note({login:'/loginx/'})]]){
    const r=run(url,p);assert.equal(r.navs.length,0,url+' '+JSON.stringify(p));if(p)assert.equal(r.p.back,undefined);}});
