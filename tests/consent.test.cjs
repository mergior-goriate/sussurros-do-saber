// Run with node --test tests/consent.test.cjs; no ad requests or external services.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const source=fs.readFileSync('static/js/main.js','utf8');
const helper=source.slice(source.indexOf('const readSiteConsent='),source.indexOf('window.sdsTrack='));
function evaluate(choice){
 const context={document:{cookie:choice===undefined?'':'cookie_consent_v3='+encodeURIComponent(JSON.stringify(choice))},window:{},Date};
 vm.createContext(context);vm.runInContext(helper+'\nthis.choice=readSiteConsent();pushAnalyticsEvent("article_view");',context);return context;
}
const valid={essential:true,analytics:true,ads:false,updatedAt:new Date().toISOString()};
test('consent gates analytics; no retrospective queue for rejected or invalid choices',()=>{
 for(const choice of [undefined,null,{}, {...valid,analytics:false},{...valid,analytics:'true'},{...valid,ads:1},{...valid,essential:false},{...valid,updatedAt:'invalid'},{...valid,updatedAt:'2000-01-01'},{...valid,updatedAt:'2099-01-01'}]){
   const context=evaluate(choice);assert.equal(context.window.dataLayer,undefined);
 }
 assert.equal(evaluate(valid).window.dataLayer.length,1);
});
test('malformed cookie fails closed',()=>{
 const context={document:{cookie:'cookie_consent_v3=%broken'},window:{},Date};vm.createContext(context);vm.runInContext(helper+'\nthis.choice=readSiteConsent();',context);assert.equal(context.choice,null);
});


function cmpHarness(monetizationEnabled=false){
 const button={disabled:true,textContent:'Gerir consentimento de publicidade',addEventListener(name,callback){this[name]=callback}};
 const bannerButton={hidden:true,addEventListener(name,callback){this[name]=callback}};
 const status={textContent:''};
 let external,timer,reloads=0;
 const context={window:{location:{reload(){reloads++}}},document:{currentScript:{dataset:{adsenseEnabled:String(monetizationEnabled)}},getElementById(id){return {googleCmpSettings:button,googleCmpBannerSettings:bannerButton,googleCmpStatus:status}[id]??null},createElement(){return {addEventListener(name,callback){this[name]=callback}}},head:{appendChild(script){assert.equal(context.window.adsbygoogle.pauseAdRequests,1);external=script}}},setTimeout(callback){timer=callback;return 1},clearTimeout(){}};
 vm.createContext(context);
 vm.runInContext(fs.readFileSync('static/js/google-cmp.js','utf8'),context);
 return {context,button,bannerButton,status,external,timeout:()=>timer(),reloads:()=>reloads};
}
test('CMP loads the current tag once while paused without legacy Auto ads commands',()=>{
 const h=cmpHarness();
 assert.match(h.external.src,/client=ca-pub-7920973591685812$/);
 assert.equal(h.external.crossOrigin,'anonymous');
 assert.equal(h.context.window.adsbygoogle.length,0);
 const googlefc=h.context.window.googlefc;
 let revoked=0;googlefc.showRevocationMessage=()=>revoked++;
 googlefc.callbackQueue[0].CONSENT_API_READY();
 assert.equal(h.button.disabled,false);
 h.button.click();
 assert.equal(revoked,0);
 googlefc.callbackQueue.at(-1).CONSENT_API_READY();
 assert.equal(revoked,1);
 assert.equal(h.bannerButton.hidden,false);
 h.bannerButton.click();
 googlefc.callbackQueue.at(-1).CONSENT_API_READY();
 assert.equal(revoked,2);
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
});
test('network error allows manual retry without unpausing ads',()=>{
 const h=cmpHarness();h.external.error();
 assert.match(h.status.textContent,/Não foi possível carregar/);
 assert.equal(h.bannerButton.hidden,true);
 assert.equal(h.button.disabled,false);h.button.click();
 assert.equal(h.reloads(),1);
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
});
test('timeout does not diagnose failure; late CMP response restores settings',()=>{
 const h=cmpHarness();h.timeout();
 assert.match(h.status.textContent,/ainda não disponibilizou/);
 const googlefc=h.context.window.googlefc;
 googlefc.callbackQueue[0].CONSENT_API_READY(); // method not defined yet
 googlefc.showRevocationMessage=()=>{};
 googlefc.callbackQueue[1].CONSENT_DATA_READY();
 assert.equal(h.button.disabled,false);
 assert.equal(h.button.textContent,'Gerir consentimento de publicidade');
 assert.match(h.status.textContent,/geridas pelo Google/);
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
});
test('non-European applicability must come from CMP, not a timeout',()=>{
 const h=cmpHarness();const googlefc=h.context.window.googlefc;
 googlefc.showRevocationMessage=()=>{throw Error('Must not revoke outside applicable message')};
 let callback;
 h.context.window.__tcfapi=(command,version,cb)=>{assert.equal(command,'addEventListener');assert.equal(version,0);callback=cb};
 googlefc.callbackQueue[0].CONSENT_API_READY();
 callback({gdprApplies:false},true);h.timeout();
 assert.equal(h.button.hidden,true);
 assert.equal(h.bannerButton.hidden,true);assert.equal(h.button.disabled,true);
 assert.match(h.status.textContent,/não se aplica/);
 h.button.click();assert.equal(h.reloads(),0);
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
});


test('monetization only resumes with a complete advertising decision from Google',()=>{
 const h=cmpHarness(true);
 const googlefc=h.context.window.googlefc;
 const update=googlefc.callbackQueue.find(entry=>entry.CONSENT_MODE_DATA_READY).CONSENT_MODE_DATA_READY;
 const consent={
  adStoragePurposeConsentStatus:1,
  adUserDataPurposeConsentStatus:1,
  adPersonalizationPurposeConsentStatus:1
 };
 googlefc.ConsentModePurposeStatusEnum={
  CONSENT_MODE_PURPOSE_STATUS_GRANTED:1,
  CONSENT_MODE_PURPOSE_STATUS_NOT_APPLICABLE:3
 };
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
 update();
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
 for(const status of [undefined,0,2,4,'1']){
  googlefc.getGoogleConsentModeValues=()=>({...consent,adUserDataPurposeConsentStatus:status});
  update();
  assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
 }
 googlefc.getGoogleConsentModeValues=()=>consent;
 update();
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,0);
 googlefc.getGoogleConsentModeValues=()=>({...consent,adStoragePurposeConsentStatus:2});
 update();
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
 googlefc.getGoogleConsentModeValues=()=>Object.fromEntries(Object.keys(consent).map(key=>[key,3]));
 update();
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,0);
 googlefc.showRevocationMessage=()=>{};
 googlefc.callbackQueue.find(entry=>entry.CONSENT_API_READY).CONSENT_API_READY();
 h.bannerButton.click();
 update();
 assert.equal(h.context.window.adsbygoogle.pauseAdRequests,1);
});
