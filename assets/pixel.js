/* Meta Pixel for NestIsrael, loaded only after the visitor agrees.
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
    d.style.cssText='position:fixed;inset-inline:12px;bottom:12px;z-index:9999;max-width:560px;margin-inline:auto;background:#0B3254;color:#FBFAF7;border-radius:18px;padding:16px 18px;font:15px/1.45 "Instrument Sans",Heebo,system-ui,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.25);display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center';
    var t=document.createElement('p');t.style.cssText='margin:0;flex:1 1 260px';
    t.innerHTML=he?'נשמח להשתמש בעוגייה של Meta כדי למדוד את המודעות שלנו. <a href="/privacy.html" style="color:#E3AA3E">פרטיות</a>'
                  :'May we use a Meta cookie to measure our ads? <a href="/privacy.html" style="color:#E3AA3E">Privacy</a>';
    function btn(label,yes){var b=document.createElement('button');b.type='button';b.textContent=label;
      b.style.cssText='min-height:44px;padding:0 18px;border-radius:999px;font:600 15px inherit;font-family:inherit;cursor:pointer;'+(yes?'background:#E3AA3E;color:#0B3254;border:0':'background:transparent;color:#FBFAF7;border:1.5px solid #B9C6D2');
      b.addEventListener('click',function(){set(yes?'yes':'no');d.remove();if(yes)load();});return b;}
    d.appendChild(t);d.appendChild(btn(he?'לא, תודה':'No thanks',false));d.appendChild(btn(he?'מאשר/ת':'Allow',true));
    document.body.appendChild(d);
  }
  if(document.body)bar();else document.addEventListener('DOMContentLoaded',bar);
})();
