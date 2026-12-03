/* Google Privacy & messaging: load the publisher tag with ad requests paused.
 * https://developers.google.com/funding-choices/fc-api-docs
 * https://support.google.com/adsense/answer/9042142
 */
(()=>{
  'use strict';
  const monetizationEnabled=document.currentScript?.dataset.adsenseEnabled==='true';
  const button=document.getElementById('googleCmpSettings');
  const status=document.getElementById('googleCmpStatus');
  const bannerButton=document.getElementById('googleCmpBannerSettings');
  if(!button||!status||window.sdsGoogleCmpBootstrapped)return;
  window.sdsGoogleCmpBootstrapped=true;
  window.adsbygoogle=window.adsbygoogle||[];
  window.adsbygoogle.pauseAdRequests=1;
  window.googlefc=window.googlefc||{};
  window.googlefc.callbackQueue=window.googlefc.callbackQueue||[];
  let ready=false,notApplicable=false,listening=false,retry=false;
  const label=button.textContent;
  let preferencesOpened=false;
  const updateAdvertising=()=>{
    const enumValues=window.googlefc.ConsentModePurposeStatusEnum;
    const granted=enumValues?.CONSENT_MODE_PURPOSE_STATUS_GRANTED;
    const notApplicable=enumValues?.CONSENT_MODE_PURPOSE_STATUS_NOT_APPLICABLE;
    if(preferencesOpened||granted===undefined||notApplicable===undefined||
       typeof window.googlefc.getGoogleConsentModeValues!=='function')return;
    const consent=window.googlefc.getGoogleConsentModeValues();
    const values=[consent?.adStoragePurposeConsentStatus,consent?.adUserDataPurposeConsentStatus,
      consent?.adPersonalizationPurposeConsentStatus];
    const approved=values.every(value=>value===granted||value===notApplicable);
    window.adsbygoogle.pauseAdRequests=approved?0:1;
  };
  if(monetizationEnabled){
    window.googlefc.callbackQueue.push({CONSENT_MODE_DATA_READY:updateAdvertising});
  }
  const report=(message,canRetry)=>{
    if(ready||notApplicable)return;
    status.textContent=message;
    retry=canRetry;
    button.disabled=!canRetry;
    button.textContent=canRetry?'Tentar carregar as opções de publicidade':label;
  };
  const timer=setTimeout(()=>report('O Google ainda não disponibilizou as opções de publicidade para esta visita. Os anúncios continuam suspensos.',true),10000);
  const unavailable=()=>{
    clearTimeout(timer);
    report('Não foi possível carregar as opções de publicidade do Google. Os anúncios continuam suspensos.',true);
  };
  const updateReady=()=>{
    if(notApplicable)return;
    if(typeof window.googlefc.showRevocationMessage!=='function')return;
    ready=true;retry=false;
    clearTimeout(timer);
    button.hidden=false;
    if(bannerButton)bannerButton.hidden=false;
    button.disabled=false;
    button.textContent=label;
    status.textContent=monetizationEnabled
      ? 'As escolhas de publicidade são geridas pelo Google.'
      : 'As escolhas de publicidade são geridas pelo Google. Os anúncios continuam suspensos.';
  };
  window.googlefc.callbackQueue.push({CONSENT_API_READY:()=>{
    updateReady();
    if(listening||typeof window.__tcfapi!=='function')return;
    listening=true;
    // Read applicability from the real CMP; never infer location from a timeout.
    window.__tcfapi('addEventListener',0,(data,success)=>{
      if(!success||!data)return;
      if(monetizationEnabled&&data.eventStatus==='cmpuishown')window.adsbygoogle.pauseAdRequests=1;
      if(data.gdprApplies===false){
        notApplicable=true;ready=false;retry=false;
        clearTimeout(timer);
        button.hidden=true;button.disabled=true;
        if(bannerButton)bannerButton.hidden=true;
        status.textContent=monetizationEnabled
          ? 'Segundo o Google, a mensagem de consentimento europeu não se aplica a esta visita.'
          : 'Segundo o Google, a mensagem de consentimento europeu não se aplica a esta visita. Os anúncios continuam suspensos.';
      }else if(data.gdprApplies===true){
        notApplicable=false;
        updateReady();
      }
    });
  }});
  // Methods may become available after the framework API or after a slow response.
  window.googlefc.callbackQueue.push({CONSENT_DATA_READY:updateReady});
  const openPreferences=()=>{
    if(!ready||notApplicable)return;
    preferencesOpened=true;
    window.adsbygoogle.pauseAdRequests=1;
    window.googlefc.callbackQueue.push({CONSENT_API_READY:()=>{
      if(typeof window.googlefc.showRevocationMessage==='function')window.googlefc.showRevocationMessage();
    }});
  };
  button.addEventListener('click',()=>{
    if(retry){window.location.reload();return}
    openPreferences();
  });
  bannerButton?.addEventListener('click',openPreferences);
  // Current AdSense tags initialise Auto ads themselves. Do not queue the legacy
  // enable_page_level_ads command: it causes a duplicate-configuration TagError.
  const script=document.createElement('script');
  script.async=true;
  script.crossOrigin='anonymous';
  script.src='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7920973591685812';
  script.addEventListener('error',unavailable,{once:true});
  document.head.appendChild(script);
})();

