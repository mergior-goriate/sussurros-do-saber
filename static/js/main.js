window.sdsText=window.sdsText||(text=>text);
window.sdsHTML=window.sdsHTML||(text=>window.sdsText(text).replace(/[&<>"\']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","\'":"&#39;"}[c])));
const $=s=>document.querySelector(s),menu=$('#menuToggle'),nav=$('#mainNav'),searchToggle=$('#searchToggle'),searchPanel=$('#searchPanel');
menu?.addEventListener('click',()=>{if(!nav)return;const open=nav.classList.toggle('open');menu.setAttribute('aria-expanded',String(open));menu.setAttribute('aria-label',open?window.sdsText("Fechar menu"):window.sdsText("Abrir menu"));if(open&&searchPanel&&!searchPanel.classList.contains('hidden')){searchPanel.classList.add('hidden');searchToggle?.setAttribute('aria-expanded','false');searchToggle?.setAttribute('aria-label',window.sdsText("Abrir pesquisa"))}});
searchToggle?.addEventListener('click',()=>{searchPanel.classList.toggle('hidden');const open=!searchPanel.classList.contains('hidden');searchToggle.setAttribute('aria-expanded',String(open));searchToggle.setAttribute('aria-label',open?window.sdsText("Fechar pesquisa"):window.sdsText("Abrir pesquisa"));if(open){closeMobileNav();searchPanel.querySelector('input').focus()}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(nav?.classList.contains('open')){closeMobileNav();menu?.focus()}else if(searchPanel&&!searchPanel.classList.contains('hidden')){searchToggle.click();searchToggle.focus()}}});
let sessionTheme='light';try{sessionTheme=sessionStorage.getItem('theme')||'light'}catch{}
const brandLogoSource=$('.brand-link source[data-dark-srcset]');
const updateBrandLogo=dark=>{if(brandLogoSource)brandLogoSource.srcset=dark?brandLogoSource.dataset.darkSrcset:brandLogoSource.dataset.lightSrcset};
document.documentElement.classList.toggle('dark',sessionTheme==='dark');
updateBrandLogo(sessionTheme==='dark');
const themeToggle=$('#themeToggle');themeToggle?.setAttribute('aria-pressed',String(sessionTheme==='dark'));themeToggle?.addEventListener('click',()=>{document.documentElement.classList.toggle('dark');const dark=document.documentElement.classList.contains('dark');updateBrandLogo(dark);try{sessionStorage.setItem('theme',dark?'dark':'light')}catch{}themeToggle.setAttribute('aria-pressed',String(dark))});
let scrollFrame=0;
const scrollTasks=[];
const scheduleScrollUpdate=()=>{if(scrollFrame)return;scrollFrame=requestAnimationFrame(()=>{scrollFrame=0;const h=document.documentElement,total=h.scrollHeight-h.clientHeight,top=h.scrollTop,percent=total>0?top/total*100:0;const progress=$('#readingProgress');if(progress)progress.style.width=`${percent}%`;scrollTasks.forEach(task=>task(top,percent))})};
addEventListener('scroll',scheduleScrollUpdate,{passive:true});
const backToTop=$('#backToTop');
if(backToTop){
  const updateBackToTop=()=>{backToTop.hidden=window.scrollY<320};
  updateBackToTop();
  scrollTasks.push(updateBackToTop);
  backToTop.addEventListener('click',()=>window.scrollTo({top:0,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'}));
}

$('#newsletterForm')?.addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget, button=form.querySelector('button'), message=$('#newsletterMessage');
  if(button.disabled)return;
  button.disabled=true;
  message.textContent=window.sdsText("A confirmar...");
  try{
    const response=await fetch('/api/newsletter',{
      method:'POST',
      headers:{'Content-Type':'application/json','X-SDS-Language':document.documentElement.lang},
      body:JSON.stringify({email:form.elements.email.value})
    });
    const result=await response.json();
    message.textContent=result.message || window.sdsText("Não foi possível concluir agora.");
    if(result.ok)form.reset();
  }catch{
    message.textContent=window.sdsText("Não foi possível concluir agora.");
  }finally{
    button.disabled=false;
  }
});

$('#calculateStats')?.addEventListener('click',()=>{
  const tokens=$('#dataValues').value.trim().split(/[,;\s]+/).filter(Boolean);
  const values=tokens.map(Number), output=$('#statsResult');
  if(!values.length || !values.every(Number.isFinite)){
    output.textContent=window.sdsText("Introduza valores válidos.");
    return;
  }
  values.sort((a,b)=>a-b);
  const middle=Math.floor(values.length/2);
  const median=values.length%2 ? values[middle] : values[middle-1]/2+values[middle]/2;
  const mean=values.reduce((sum,value)=>sum+value/values.length,0);
  const range=values.at(-1)-values[0];
  if(!Number.isFinite(range) || !Number.isFinite(mean)){
    output.textContent=window.sdsText("Introduza valores válidos.");
    return;
  }
  const format=new Intl.NumberFormat(document.documentElement.lang,{maximumSignificantDigits:14});
  const average=new Intl.NumberFormat(document.documentElement.lang,{minimumFractionDigits:2,maximumFractionDigits:2});
  output.innerHTML=`<div><strong>${values.length}</strong><span>N</span></div>
    <div><strong>${average.format(mean)}</strong><span>${window.sdsHTML("Média")}</span></div>
    <div><strong>${format.format(median)}</strong><span>${window.sdsHTML("Mediana")}</span></div>
    <div><strong>${format.format(range)}</strong><span>${window.sdsHTML("Amplitude")}</span></div>`;
});

$('#generateCitation')?.addEventListener('click',()=>{const v=id=>$(id).value.trim(),a=v('#citeAuthor'),y=v('#citeYear'),t=v('#citeTitle'),j=v('#citeJournal');$('#citationResult').textContent=a&&y&&t&&j?`${a} (${y}). ${t}. ${j}.`:window.sdsText("Preencha todos os campos.")});
const terms=[[window.sdsText("Amostra"),window.sdsText("Parte de uma população seleccionada para o estudo.")],[window.sdsText("Correlação"),window.sdsText("Medida da associação entre duas variáveis.")],[window.sdsText("Endófito"),window.sdsText("Organismo que vive no interior de uma planta sem causar dano aparente.")],[window.sdsText("Hipótese"),window.sdsText("Proposição verificável que orienta uma investigação.")],['Microbiota',window.sdsText("Conjunto de microrganismos presentes num ambiente.")],[window.sdsText("Variável"),window.sdsText("Característica que pode assumir valores ou categorias diferentes.")]];
const glossaryList=$('#glossaryList');
const normalizeTerm=value=>value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
function renderGlossary(query){
  if(!glossaryList)return;
  const search=normalizeTerm(query);
  const matches=terms.filter(term=>normalizeTerm(term.join(' ')).includes(search));
  if(!matches.length){
    glossaryList.textContent=window.sdsText("Nenhum conceito encontrado.");
    return;
  }
  glossaryList.innerHTML=matches.map(([term,definition])=>
    `<div class="term"><strong>${window.sdsHTML(term)}</strong><p>${window.sdsHTML(definition)}</p></div>`
  ).join('');
}
renderGlossary($('#glossarySearch')?.value || '');
$('#glossarySearch')?.addEventListener('input',event=>renderGlossary(event.target.value));

let proseSize=1.13;$('#increaseFont')?.addEventListener('click',()=>{$('.prose-article').style.fontSize=`${proseSize=Math.min(1.45,proseSize+.08)}rem`});$('#decreaseFont')?.addEventListener('click',()=>{$('.prose-article').style.fontSize=`${proseSize=Math.max(.95,proseSize-.08)}rem`});$('#shareArticle')?.addEventListener('click',async()=>{try{if(navigator.share)await navigator.share({title:document.title,url:location.href});else{await navigator.clipboard.writeText(location.href);$('#shareMessage').textContent=window.sdsText("Ligação copiada.")}}catch{}});
const quiz=[{q:window.sdsText("Qual organelo produz a maior parte do ATP?"),o:[window.sdsText("Núcleo"),window.sdsText("Mitocôndria"),window.sdsText("Ribossoma")],a:1},{q:window.sdsText("O valor de p é usado principalmente para:"),o:[window.sdsText("Medir a amostra"),window.sdsText("Avaliar evidência contra a hipótese nula"),window.sdsText("Calcular a média")],a:1},{q:window.sdsText("Bactérias endofíticas vivem:"),o:[window.sdsText("Dentro dos tecidos vegetais"),window.sdsText("Apenas na água"),window.sdsText("Somente no solo")],a:0}];let qi=0,score=0;function showQuiz(){if(!$('#quizQuestion'))return;const x=quiz[qi];$('#quizQuestion').textContent=`${qi+1}. ${x.q}`;$('#quizOptions').innerHTML=x.o.map((o,i)=>`<button data-answer="${i}">${window.sdsHTML(o)}</button>`).join('');$('#quizFeedback').textContent='';$('#nextQuestion').classList.add('hidden');document.querySelectorAll('[data-answer]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-answer]').forEach(x=>x.disabled=true);const ok=Number(b.dataset.answer)===x.a;if(ok)score++;b.classList.add(ok?'correct':'wrong');$('#quizFeedback').textContent=ok?window.sdsText("Correcto!"):window.sdsText("Resposta correcta: ")+x.o[x.a];$('#nextQuestion').classList.remove('hidden')})}$('#nextQuestion')?.addEventListener('click',()=>{qi++;if(qi<quiz.length)showQuiz();else $('#quizBox').innerHTML=`<div class="quiz-score"><strong>${score}/${quiz.length}</strong><p>${window.sdsHTML("Desafio concluído.")}</p><button class="primary-btn mt-4" data-reload-page>${window.sdsHTML("Tentar novamente")}</button></div>`});showQuiz();


// Comportamento responsivo da navegação
const desktopNav=matchMedia('(min-width: 1024px)');
const closeMobileNav=()=>{if(nav?.classList.contains('open')){nav.classList.remove('open');menu?.setAttribute('aria-expanded','false');menu?.setAttribute('aria-label',window.sdsText("Abrir menu"))}};
desktopNav.addEventListener?.('change',e=>{if(e.matches)closeMobileNav()});
nav?.querySelectorAll('a').forEach(link=>link.addEventListener('click',closeMobileNav));
document.addEventListener('click',e=>{if(!desktopNav.matches&&nav?.classList.contains('open')&&!nav.contains(e.target)&&!menu?.contains(e.target))closeMobileNav()});
document.querySelectorAll('.article-markdown table').forEach(table=>{if(table.parentElement?.classList.contains('table-wrapper'))return;const wrap=document.createElement('div');wrap.className='table-wrapper';wrap.setAttribute('role','region');wrap.setAttribute('aria-label',window.sdsText("Tabela com deslocamento horizontal"));wrap.tabIndex=0;table.parentNode.insertBefore(wrap,table);wrap.appendChild(table)});



// Invalid, stale and malformed choices never grant optional processing.
const readSiteConsent=()=>{
  try{
    const raw=document.cookie.split('; ').find(value=>value.startsWith('cookie_consent_v3='));
    if(!raw)return null;
    const c=JSON.parse(decodeURIComponent(raw.slice('cookie_consent_v3='.length)));
    const age=Date.now()-Date.parse(c.updatedAt);
    return c.essential===true&&typeof c.analytics==='boolean'&&typeof c.ads==='boolean'&&Number.isFinite(age)&&age>=0&&age<15552000000?c:null;
  }catch{return null}
};
// Google Tag Manager, Consent Mode v2 e eventos essenciais
const pushAnalyticsEvent=(event,parameters={})=>{
  if(readSiteConsent()?.analytics!==true)return;
  window.dataLayer=window.dataLayer||[];
  window.dataLayer.push({event,...parameters});
};
window.sdsTrack=pushAnalyticsEvent;
window.sdsHasAnalyticsConsent=()=>readSiteConsent()?.analytics===true;

(()=>{
  const banner=document.querySelector('#cookieConsent');
  if(!banner)return;
  const preferences=document.querySelector('#cookiePreferences');
  const analytics=document.querySelector('#analyticsConsent');
  const customize=document.querySelector('#cookieCustomize');
  const accept=document.querySelector('#cookieAccept');
  const reject=document.querySelector('#cookieReject');
  const save=document.querySelector('#cookieSave');
  const settings=document.querySelector('#cookieSettingsLink');
  const cookieName='cookie_consent_v3';
  const read=readSiteConsent;
  const updateGoogleConsent=consent=>{
    const state=consent.analytics?'granted':'denied';
    // Advertising defaults to denied in the page head. Only the CMP manages advertising signals.
    if(typeof window.gtag==='function')window.gtag('consent','update',{
      analytics_storage:state,
      functionality_storage:'granted',
      security_storage:'granted'
    });
    pushAnalyticsEvent('consent_update',{analytics_consent:state});
  };
  const activateOptionalScripts=consent=>{
    document.querySelectorAll('script[type="text/plain"][data-cookie-category]').forEach(source=>{
      const category=source.dataset.cookieCategory;
      // Advertising remains suspended pending a verified certified CMP integration.
      if(category!=='analytics'||consent.analytics!==true)return;
      const script=document.createElement('script');
      [...source.attributes].forEach(attribute=>{
        if(!['type','data-cookie-category'].includes(attribute.name))script.setAttribute(attribute.name,attribute.value);
      });
      script.text=source.text;
      source.replaceWith(script);
    });
  };
  const persist=consent=>{
    const previous=read();
    const withdrawing=previous?.analytics===true&&consent.analytics!==true;
    const secure=location.protocol==='https:'?'; Secure':'';
    document.cookie=cookieName+'='+encodeURIComponent(JSON.stringify(consent))+'; Max-Age=15552000; Path=/; SameSite=Lax'+secure;
    updateGoogleConsent(consent);
    if(withdrawing){dispatchEvent(new CustomEvent('cookieconsentchange',{detail:consent}));location.reload();return}
    banner.hidden=true;
    activateOptionalScripts(consent);
    dispatchEvent(new CustomEvent('cookieconsentchange',{detail:consent}));
  };
  const open=()=>{
    const current=read();
    analytics.checked=Boolean(current?.analytics);
    preferences.hidden=true;
    save.hidden=true;
    accept.hidden=false;
    customize.setAttribute('aria-expanded','false');
    banner.hidden=false;
    setTimeout(()=>accept.focus(),0);
  };
  customize.addEventListener('click',()=>{
    const expanded=preferences.hidden;
    preferences.hidden=!expanded;
    save.hidden=!expanded;
    accept.hidden=expanded;
    customize.setAttribute('aria-expanded',String(expanded));
  });
  accept.addEventListener('click',()=>persist({essential:true,analytics:true,ads:false,updatedAt:new Date().toISOString()}));
  reject.addEventListener('click',()=>persist({essential:true,analytics:false,ads:false,updatedAt:new Date().toISOString()}));
  save.addEventListener('click',()=>persist({essential:true,analytics:analytics.checked,ads:false,updatedAt:new Date().toISOString()}));
  settings?.addEventListener('click',open);
  const current=read();
  if(current){updateGoogleConsent(current);activateOptionalScripts(current)}else open();
})();

(()=>{
  const pagePath=location.pathname;
  const pageType=pagePath.startsWith('/artigo/')?'article':pagePath==='/'?'home':pagePath.split('/').filter(Boolean)[0]||'home';
  pushAnalyticsEvent('page_context',{page_type:pageType});
  if(pageType==='article'){
    pushAnalyticsEvent('article_view',{
      article_title:document.querySelector('h1')?.textContent?.trim().slice(0,150)||document.title.slice(0,150),
      article_path:pagePath
    });
  }
  document.querySelector('#searchPanel')?.addEventListener('submit',()=>pushAnalyticsEvent('search',{search_location:'header'}));
  document.querySelector('#shareArticle')?.addEventListener('click',()=>pushAnalyticsEvent('share',{method:navigator.share?'native':'copy_link',content_type:'article'}));
  document.querySelector('#newsletterForm')?.addEventListener('submit',()=>pushAnalyticsEvent('newsletter_submit',{form_location:'site'}));
  document.querySelector('#contactForm')?.addEventListener('submit',()=>pushAnalyticsEvent('contact_submit',{form_location:'contact_page'}));
  document.addEventListener('click',event=>{
    const bookmark=event.target.closest('.bookmark');
    if(bookmark)pushAnalyticsEvent('bookmark_toggle',{article_id:String(bookmark.dataset.id||'')});
    const link=event.target.closest('a[href]');
    if(!link)return;
    try{
      const target=new URL(link.href,location.href);
      if(target.origin!==location.origin)pushAnalyticsEvent('outbound_click',{link_domain:target.hostname});
    }catch{}
  });
  const sent=new Set();
  scrollTasks.push((_top,scrollPercent)=>{
    if(document.documentElement.scrollHeight-innerHeight<=0)return;
    const percent=Math.round(scrollPercent);
    [25,50,75,90].forEach(depth=>{
      if(percent>=depth&&!sent.has(depth)){
        sent.add(depth);
        pushAnalyticsEvent('scroll_depth',{percent_scrolled:depth,page_type:pageType});
      }
    });
  });
})();


// Mantém cartões e artigos legíveis quando uma origem externa remove ou bloqueia a imagem.
const applyImageFallback = (image) => {
  if (!(image instanceof HTMLImageElement) || image.hasAttribute('data-reader-avatar') || image.dataset.fallbackApplied === 'true') return;
  image.dataset.fallbackApplied = 'true';
  image.removeAttribute('srcset');
  image.removeAttribute('sizes');
  image.src = '/static/img/image-fallback.svg';
  if (!image.alt) image.alt = window.sdsText("Imagem temporariamente indisponível");
};

document.addEventListener('error', (event) => {
  applyImageFallback(event.target);
}, true);

document.querySelectorAll('img').forEach((image) => {
  if (/^https?:/.test(image.currentSrc || image.src)) image.referrerPolicy = 'no-referrer';
  if (image.complete && image.naturalWidth === 0) applyImageFallback(image);
});


document.addEventListener('click', (event) => {
  if (event.target.closest('[data-reload-page]')) window.location.reload();
});




