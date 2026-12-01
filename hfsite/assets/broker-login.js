/* The shared sign-in keeps its existing Google, OTP and return-path handling. */
(function () {
  function apply() {
    const heading = document.querySelector('.lcard h1');
    if (!heading) return;
    const verify = new URLSearchParams(location.search).get('verify') === '1';
    document.title = 'Broker login · HiFlatmate';
    if (!verify) {
      heading.textContent = 'Log in for brokers';
      document.querySelector('.lcard .sub').textContent = 'Open your broker dashboard, choose a plan or manage API credits.';
    }
    const logo = document.querySelector('.hdr .logo');
    logo.href = '/brokers/';
    const tag = document.createElement('small');
    tag.textContent = 'For brokers';
    logo.append(tag);
    const links = [['Pricing', '/brokers/#pricing'], ['API', '/brokers/api/'], ['Docs', '/brokers/api/docs/']];
    const nav = document.querySelector('.hdr nav');
    nav.replaceChildren(...links.map(([text,href]) => {
      const a = document.createElement('a'); a.href = href; a.textContent = text; return a;
    }));
    const back = document.querySelector('#browse-back');
    back.href = '/brokers/'; back.textContent = 'Back to HiFlatmate for Brokers';
    document.querySelector('#login-context').textContent = '';
    document.querySelectorAll('a[href="/terms/"]').forEach(a => { a.href='/brokers/terms/'; a.textContent='Broker terms'; });
    document.querySelectorAll('.foot a[href="/pricing/"]').forEach(a => {a.href='/brokers/#pricing';});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', apply, {once:true});
  else apply();
})();
