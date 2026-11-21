const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {JSDOM}=require('jsdom');
const template=fs.readFileSync(__dirname+'/../hfsite/app.tpl.html','utf8');
const source=template.slice(template.indexOf('function media(r,big){'),template.indexOf('window.hfListingPreview='));
function render(photos,big=false,gif='chosen'){
 const ctx={GIFS:{chosen:{id:'fixtureGif',line:'Sunny and social',src:'Fixture',w:320,h:240}},esc:s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),ic:()=>'',KIND_S:{room:'Room'}};
 vm.createContext(ctx);vm.runInContext(source,ctx);
 const dom=new JSDOM('<div class="media">'+ctx.media({id:'a',photos,gif,bhk:'2BHK',kind:'room'},big)+'</div>');return dom.window.document;
}
test('outer gallery is first photo, selected vibe GIF, then all remaining photos in order',()=>{
 const d=render(['first.jpg','second.jpg','third.jpg']),slides=[...d.querySelector('.track').children];
 assert.equal(slides.length,4);assert.match(slides[0].querySelector('img').getAttribute('src'),/first.jpg/);assert(slides[1].classList.contains('vibe-slide'));assert.match(slides[1].querySelector('img').dataset.src,/fixtureGif\/giphy.webp/);assert.match(slides[2].querySelector('img').dataset.src,/second.jpg/);assert.match(slides[3].querySelector('img').dataset.src,/third.jpg/);assert.equal(d.querySelectorAll('.dots i').length,4);
});
test('opened listing carousel retains photo-only order and the real photo count',()=>{
 const d=render(['first.jpg','second.jpg'],true);assert.equal(d.querySelector('.track').children.length,2);assert.equal(d.querySelector('.vibe-slide'),null);assert.match(d.querySelector('.pcount').textContent,/1 \/ 2/);assert.match(d.querySelectorAll('.track img')[1].getAttribute('src'),/second.jpg/);
});
test('a one-photo card gets a second vibe slide and working navigation controls',()=>{
 const d=render(['first.jpg']);assert.equal(d.querySelector('.track').children.length,2);assert.equal(d.querySelectorAll('[data-act="slide"]').length,2);
});
test('missing photos show the selected illustration first and the honest placeholder second',()=>{
 const d=render([]);assert(d.querySelector('.track').firstElementChild.classList.contains('vibe-slide'));assert(d.querySelector('.track').children[1].classList.contains('nophoto'));assert.match(d.querySelector('.vibe-slide img').getAttribute('src'),/fixtureGif/);assert.match(d.querySelector('.vibe-slide').textContent,/No photos shared/);const plain=render(['first.jpg'],false,'missing');assert.equal(plain.querySelector('.vibe-slide'),null);assert.equal(plain.querySelector('.track').children.length,1);
});
test('vibe slides defer loading, offer a reduced-motion still, and preserve attribution',()=>{
 const d=render(['first.jpg']),v=d.querySelector('.vibe-slide');assert.equal(v.querySelector('img').getAttribute('src'),null);assert.match(v.querySelector('source').media,/prefers-reduced-motion/);assert.match(v.querySelector('source').dataset.srcset,/480w_s.jpg/);assert.equal(v.querySelector('a').href,'https://giphy.com/gifs/fixtureGif');assert.match(v.textContent,/Sunny and social/);
});
