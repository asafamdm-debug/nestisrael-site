/* Measurement for NestIsrael, loaded only after the visitor agrees in the cookie bar.
   Meta Pixel: dataset NestIsrael website (2568569257001206), NestIsrael business portfolio.
   Google Analytics 4: property NestIsrael website, stream nestisrael.com (G-5Y2K0KZ6L9).
   Nothing is sent to Meta or Google without consent. */
(function(){
  var META='2568569257001206', GA='G-5Y2K0KZ6L9', KEY='nest-ads-consent';
  function get(){try{return localStorage.getItem(KEY)}catch(e){return null}}
  function set(v){try{localStorage.setItem(KEY,v)}catch(e){}}
  var queue=[], loaded=false;

  /* Each site event, with its Meta and Google names. */
  var MAP={
    Lead:{meta:'Lead',ga:'generate_lead'},                       /* asked for the guide */
    Contact:{meta:'Contact',ga:'contact'},                       /* opened WhatsApp or the booking calendar */
    IntroQuestionnaire:{meta:'CompleteRegistration',ga:'intro_questionnaire_sent'},
    ConsultQuestionnaire:{meta:'SubmitApplication',ga:'consult_questionnaire_sent'},
    JoinGroup:{meta:'JoinGroup',ga:'join_group',custom:true},     /* Flying Home join button */
    GuideOpen:{meta:'ViewGuide',ga:'guide_open',custom:true},
    Experiment:{meta:'Experiment',ga:'experiment_view',custom:true}
  };

  function send(ev,p,id){
    var m=MAP[ev]||{meta:ev,ga:ev.toLowerCase(),custom:true};
    p=p||{};
    var ab=NestPixel.variants(); for(var k in ab) p['exp_'+k]=ab[k];
    if(window.fbq){ if(m.custom) fbq('trackCustom',m.meta,p,id?{eventID:id}:{}); else fbq('track',m.meta,p,id?{eventID:id}:{}); }
    if(window.gtag) gtag('event',m.ga,p);
  }

  function load(){
    if(loaded)return; loaded=true;
    !function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');
    fbq('init',META);fbq('track','PageView');
    var g=document.createElement('script');g.async=true;g.src='https://www.googletagmanager.com/gtag/js?id='+GA;document.head.appendChild(g);
    window.dataLayer=window.dataLayer||[];window.gtag=function(){dataLayer.push(arguments);};
    gtag('js',new Date());
    gtag('config',GA,NestPixel.variantParams());
    queue.splice(0).forEach(function(a){send(a[0],a[1],a[2]);});
  }

  window.NestPixel={
    /* other scripts call NestPixel.track('Lead') etc.; held until consent, dropped if refused */
    track:function(ev,p,id){ if(loaded) send(ev,p,id); else if(get()!=='no') queue.push([ev,p,id]); },
    /* A/B test: a random variant kept on this device, so a visitor always sees the same version.
       It holds no personal data and is only sent to Meta and Google with consent. */
    ab:function(name,list){
      var k='nest-ab-'+name,v=null;
      try{v=localStorage.getItem(k)}catch(e){}
      if(list.indexOf(v)<0){v=list[Math.floor(Math.random()*list.length)];try{localStorage.setItem(k,v)}catch(e){}}
      (NestPixel._ab=NestPixel._ab||{})[name]=v;
      return v;
    },
    variants:function(){return NestPixel._ab||{};},
    variantParams:function(){var o={},a=NestPixel.variants();for(var k in a)o['exp_'+k]=a[k];return o;}
  };

  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href*="book.nestisrael.com"],a[href*="wa.me/"],a[href*="facebook.com/groups/"],a[href$=".pdf"]');
    if(!a)return;
    if(a.href.indexOf('facebook.com/groups/')>-1) NestPixel.track('JoinGroup',{content_name:'Flying Home'});
    else if(/\.pdf$/.test(a.href)) NestPixel.track('GuideOpen',{content_name:a.pathname});
    else NestPixel.track('Contact',{content_name:a.href.indexOf('wa.me')>-1?'WhatsApp':'Booking link'});
  },true);

  var c=get();
  if(c==='yes'){load();return;}
  if(c==='no')return;
  function bar(){
    var he=document.documentElement.lang==='he';
    var d=document.createElement('div');
    d.setAttribute('role','region');d.setAttribute('aria-label',he?'הסכמה לעוגיות':'Cookie choice');
    d.style.cssText='position:fixed;inset-inline-start:16px;inset-inline-end:16px;bottom:16px;z-index:9999;max-width:380px;background:#0B3254;color:#FBFAF7;border-radius:14px;padding:14px 16px;font:14px/1.45 "Instrument Sans",Heebo,system-ui,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.25);display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center';
    var t=document.createElement('p');t.style.cssText='margin:0;flex:1 1 100%';
    t.innerHTML=he?'נשמח להשתמש בעוגיות של Meta ו-Google כדי למדוד את המודעות שלנו ואת השימוש באתר. <a href="/privacy.html" style="color:#E3AA3E">פרטיות</a>'
                  :'May we use Meta and Google cookies to measure our ads and how the site is used? <a href="/privacy.html" style="color:#E3AA3E">Privacy</a>';
    function btn(label,yes){var b=document.createElement('button');b.type='button';b.textContent=label;
      b.style.cssText='min-height:40px;padding:0 16px;border-radius:999px;font:600 14px inherit;font-family:inherit;cursor:pointer;'+'background:transparent;color:#FBFAF7;border:1.5px solid #B9C6D2';
      b.addEventListener('click',function(){set(yes?'yes':'no');d.remove();if(yes)load();else queue.length=0;});return b;}
    d.appendChild(t);d.appendChild(btn(he?'לא, תודה':'No thanks',false));d.appendChild(btn(he?'מאשר/ת':'Allow',true));
    document.body.appendChild(d);
  }
  if(document.body)bar();else document.addEventListener('DOMContentLoaded',bar);
})();
