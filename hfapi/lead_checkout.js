(() => {
  const page = location.pathname;
  const status = document.getElementById('payment-status');
  const say = message => {status.textContent = message;};
  let gateway;
  function sdk() {
    if (window.Razorpay) return Promise.resolve();
    if (!gateway) {
      gateway = new Promise((resolve,reject) => {
        const script = document.createElement('script');
        script.src = 'https://checkout.razorpay.com/v1/checkout.js';
        script.onload = resolve;
        script.onerror = () => reject(Error('Razorpay could not load. Try again.'));
        document.head.append(script);
      });
      gateway.catch(() => {gateway = null;});
    }
    return gateway;
  }
  async function post(path,body) {
    const response = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Error(typeof data.detail==='string'?data.detail:'Could not check the payment. Try again shortly.');
    return data;
  }
  function show(state) {
    if (state==='paid'||state==='claimed'||state==='expired'||state==='refunded') {location.replace(page);return;}
    say(state==='pending'?'We’re checking your payment. If money was debited, use Check payment before trying again.':'Payment has not been confirmed yet.');
    if (check) check.hidden=false;
  }
  const pay = document.getElementById('pay');
  let check = document.getElementById('check');
  if (pay && !check) {
    check = document.createElement('button');
    check.className='secondary';
    check.textContent='Check payment';
    check.hidden=true;
    pay.insertAdjacentElement('afterend',check);
  }
  check?.addEventListener('click',async() => {
    check.disabled=true;
    say('Checking your payment…');
    try {show((await post(page+'status')).status);}
    catch(e) {say(e.message);}
    finally {check.disabled=false;}
  });
  pay?.addEventListener('click',async() => {
    pay.disabled=true;
    say('Opening Razorpay…');
    try {
      await sdk();
      const order = await post(page+'start');
      if (order.status!=='open'||!order.order_id) {show(order.status);pay.disabled=false;return;}
      let verifying = false;
      const checkout = new window.Razorpay({key:order.key,order_id:order.order_id,amount:order.amount,currency:'INR',
        name:'HiFlatmate',description:order.label,timeout:order.timeout,theme:{color:'#d7899c'},
        modal:{backdropclose:false,ondismiss:() => {
          if (!verifying) {pay.disabled=false;say('');check.hidden=false;}
        }},
        handler:async result => {
          verifying = true;
          say('Verifying your payment…');
          try {show((await post(page+'verify',result)).status);}
          catch(e) {say(e.message);check.hidden=false;}
          finally {pay.disabled=false;}
        }});
      checkout.on('payment.failed',() => {say('Razorpay reported an unsuccessful payment. Check its status if money was debited.');check.hidden=false;});
      checkout.open();
    } catch(e) {say(e.message);pay.disabled=false;check.hidden=false;}
  });
  document.getElementById('claim')?.addEventListener('click',async e => {
    const button=e.currentTarget;
    button.disabled=true;
    try {location.href=(await post(page+'claim')).next;}
    catch(err) {say(err.message);button.disabled=false;}
  });
  document.getElementById('switch')?.addEventListener('click',async e => {
    const button=e.currentTarget;
    button.disabled=true;
    try {await post('/api/logout');location.href=page+'sign-in';}
    catch(err) {say(err.message);button.disabled=false;}
  });
})();
