/* Meta Pixel for NestIsrael, loaded only after the visitor agrees.
   The consent card: small and light, bottom-start corner, two buttons of equal weight.
   Dataset: NestIsrael website (2568569257001206), in the NestIsrael business portfolio. */
(function(){
  var ID='2568569257001206', KEY='nest-ads-consent';
  function get(){try{return localStorage.getItem(KEY)}catch(e){return null}}
  function set(v){try{localStorage.setItem(KEY,v)}catch(e){}}
  function load(){
    if(window.fbq)return;
    !function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');
    fbq('init',ID);fbq('track','PageView');
  }
  /* other scripts call NestPixel.track('Lead') etc.; nothing is sent without consent */
  window.NestPixel={track:function(ev,p,id){if(window.fbq)fbq('track',ev,p||{},id?{eventID:id}:{});}};
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href*="book.nestisrael.com"],a[href*="wa.me/"]');
    if(a)NestPixel.track('Contact',{content_name:a.href.indexOf('wa.me')>-1?'WhatsApp':'Booking link'});
  },true);
  var c=get();
  if(c==='yes'){load();return;}
  if(c==='no')return;
  function bar(){
    var he=document.documentElement.lang==='he';
    var d=document.createElement('div');
    d.setAttribute('role','region');d.setAttribute('aria-label',he?'הסכמה לעוגיות':'Cookie choice');
    d.className='nest-consent';
    d.style.cssText='position:fixed;inset-inline-start:16px;bottom:16px;z-index:9999;width:min(340px,calc(100vw - 32px));background:var(--raise,#FFFFFF);color:var(--ink,#0B3254);border-radius:3px;padding:16px 18px 18px;font:14.5px/1.5 "Instrument Sans",Heebo,system-ui,sans-serif;border:1px solid var(--line,#E0DACF);box-shadow:0 18px 40px -24px rgba(11,50,84,.35);display:flex;flex-wrap:wrap;gap:12px 10px;align-items:center';
    var t=document.createElement('p');t.style.cssText='margin:0;flex:1 1 100%';
    t.innerHTML=he?'נשמח להשתמש בעוגייה של Meta כדי למדוד את המודעות שלנו. <a href="/privacy.html" style="color:inherit;text-underline-offset:3px">פרטיות</a>'
                  :'May we use a Meta cookie to measure our ads? <a href="/privacy.html" style="color:inherit;text-underline-offset:3px">Privacy</a>';
    function btn(label,yes){var b=document.createElement('button');b.type='button';b.textContent=label;
      b.style.cssText='flex:1 1 0;min-height:44px;padding:0 14px;border-radius:2px;font-family:inherit;font-size:14.5px;font-weight:500;line-height:1.2;cursor:pointer;background:transparent;color:inherit;border:1px solid currentColor';
      b.addEventListener('click',function(){set(yes?'yes':'no');d.remove();if(yes)load();});return b;}
    d.appendChild(t);d.appendChild(btn(he?'לא, תודה':'No thanks',false));d.appendChild(btn(he?'מאשר/ת':'Allow',true));
    document.body.appendChild(d);
  }
  if(document.body)bar();else document.addEventListener('DOMContentLoaded',bar);
})();
