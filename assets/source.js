/* How a visitor found the site (an ad, a search, a post), so a form they choose to send tells
   NestIsrael where it came from. Nothing is sent on its own: only with a form the visitor submits.
   Kept for this visit only, and for 90 days only if the visitor agreed in the cookie bar. */
(function(){
  var KEYS=['utm_source','utm_medium','utm_campaign','utm_content','utm_term','gclid','gbraid','wbraid','fbclid'];
  var AGE=90*864e5;
  function agreed(){try{return localStorage.getItem('nest-ads-consent')==='yes';}catch(e){return false;}}
  function fresh(v){return v&&typeof v==='object'&&!(v.at&&Date.now()-v.at>AGE)?v:null;}
  function read(k){
    var v=null;try{v=JSON.parse(sessionStorage.getItem(k)||'null');}catch(e){}
    if(!v&&agreed())try{v=JSON.parse(localStorage.getItem(k)||'null');}catch(e){}
    return fresh(v);
  }
  function write(k,v){var s=JSON.stringify(v);try{sessionStorage.setItem(k,s);}catch(e){}if(agreed())try{localStorage.setItem(k,s);}catch(e){}}

  var q=new URLSearchParams(location.search),t={},any=false;
  KEYS.forEach(function(k){var v=q.get(k);if(v){t[k]=v.slice(0,200);any=true;}});
  var from='';try{from=document.referrer?new URL(document.referrer).hostname:'';}catch(e){}
  if(from&&!/(^|\.)nestisrael\.com$/.test(from)){t.referrer=from;any=true;}
  if(any){
    t.landing=location.pathname.slice(0,200);t.at=Date.now();
    if(!read('nest-src-first'))write('nest-src-first',t);
    write('nest-src-last',t);
  }

  window.NestSource={
    get:function(){var f=read('nest-src-first'),l=read('nest-src-last');return {first:f||l||{landing:location.pathname.slice(0,200)},last:l||f||null};},
    /* a random reference that ties a form to the booking made right after it */
    ref:function(){var a=new Uint8Array(16);crypto.getRandomValues(a);return Array.prototype.map.call(a,function(n){return ('0'+n.toString(16)).slice(-2);}).join('');}
  };

  /* links straight to the booking calendar carry the source after the #, which never reaches any server but the calendar page */
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href^="https://book.nestisrael.com"]');
    if(!a||a.hash)return;
    a.hash=new URLSearchParams({touch:JSON.stringify(NestSource.get())}).toString();
  },true);
})();
