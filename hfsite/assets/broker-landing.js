const filters = document.querySelectorAll('[data-filter]');
const cards = Array.from(document.querySelectorAll('.listing'));
const dialog = document.querySelector('#example');
dialog.setAttribute('aria-labelledby', 'dialog-title');
for (const button of filters) {
  button.addEventListener('click', () => {
    const kind = button.dataset.filter;
    const matches = cards.filter(card => kind === 'all' || card.dataset.kind === kind).slice(0,3);
    cards.forEach(card => {card.hidden = !matches.includes(card);});
    filters.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
    document.querySelector('#empty').hidden = matches.length > 0;
    document.querySelector('.cards').scrollLeft = 0;
  });
}
for (const button of document.querySelectorAll('[data-example]')) {
  button.addEventListener('click', () => {
    const card = button.closest('article');
    dialog.querySelector('.dialog-listing').textContent = card.querySelector('h3').textContent + ' · ' + card.querySelector('p').textContent;
    dialog.showModal();
  });
}
dialog.querySelector('.close').addEventListener('click', () => dialog.close());
dialog.addEventListener('click', e => {if (e.target === dialog && !dialog.matches(':hover')) dialog.close();});
const heroButton = document.querySelector('#hero-buy');
const phoneBar = document.querySelector('.phone-bar');
new IntersectionObserver(([entry]) => {phoneBar.hidden = entry.boundingClientRect.bottom >= 0;}, {threshold: [0,1]}).observe(heroButton);
// A jump link or restored scroll position can skip the intersection entirely.
function syncBar() {phoneBar.hidden = heroButton.getBoundingClientRect().bottom >= 0;}
window.addEventListener('scroll',syncBar,{passive:true});
window.addEventListener('pageshow',syncBar);
const film = document.querySelector('.film');
const player = film.querySelector('video');
const playButton = film.querySelector('.film-play');
film.classList.add('ready');
player.controls = false;
playButton.addEventListener('click', () => {
  film.classList.remove('ready');
  player.controls = true;
  player.play().catch(() => player.focus());
});
