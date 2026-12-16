window.sdsText=window.sdsText||(text=>text);
window.sdsHTML=window.sdsHTML||(text=>window.sdsText(text).replace(/[&<>"\']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","\'":"&#39;"}[c])));
(() => {
  const dialog = document.getElementById('reader-dialog');
  const form = document.getElementById('reader-auth-form');
  if (!dialog || !form) return;
  const status = document.getElementById('reader-auth-status');
  const googleArea = document.getElementById('reader-google');
  const googleStatus = document.getElementById('reader-google-status');
  let mode = 'login', csrf = '', pending = null, opener = null;
  let stateRequest = null, googleRequest = null, googleBusy = false, importRequest = null;
  let authenticated = false, articleIds = new Set(), picture = '';
  const avatars = document.querySelectorAll('[data-reader-avatar]');
  avatars.forEach(image => image.addEventListener('error', () => {
    image.hidden = true; image.removeAttribute('src');
    const button = image.closest('.reader-header-login');
    if (button) {button.classList.remove('reader-has-avatar'); button.querySelector('[data-reader-login-label]').hidden = false;}
  }));
  const root = document.querySelector('[data-reader-journal]');
  const slug = root?.dataset.readerJournal;
  const save = root?.querySelector('.journal-save-btn');
  const alert = root?.querySelector('.journal-alert-btn');
  const message = document.getElementById('journal-action-status');
  const feedback = document.getElementById('reader-action-feedback');
  const report = text => {
    if (message) message.textContent = text;
    if (feedback) {feedback.textContent = text; feedback.hidden = !text;}
  };
  let values = {saved: false, following: false};
  const api = async (path, data) => {
    const response = await fetch(path, {method: data ? 'POST' : 'GET', body: data,
      credentials: 'same-origin', headers: {Accept: 'application/json'}});
    const result = await response.json().catch(() => ({ok: false, message: window.sdsText("Não foi possível concluir. Tente novamente.")}));
    if (!response.ok || !result.ok) {
      const error = new Error(result.message || window.sdsText("Não foi possível concluir. Tente novamente."));
      error.code = response.status; throw error;
    }
    return result;
  };
  const post = (path, fields = {}) => {
    const data = new FormData(); data.set('csrf_token', csrf);
    const premiumIntent=document.querySelector('input[name="premium_return"]')?.value;
    if(premiumIntent && ['/conta/entrar','/conta/google/entrar'].includes(path))data.set('premium_return',premiumIntent);
    for (const [key, value] of Object.entries(fields)) data.set(key, String(value));
    return api(path, data);
  };
  const render = () => {
    document.querySelectorAll('.bookmark').forEach(button => {
      const saved = articleIds.has(String(button.dataset.id));
      if (!button.querySelector('svg')) button.textContent = saved ? '♥' : '♡';
      button.classList.toggle('saved', saved);
      button.setAttribute('aria-pressed', String(saved));
    });
    for (const [button, key, icon] of [[save, 'saved', 'bookmark'], [alert, 'following', 'bell']]) {
      button?.setAttribute('aria-pressed', String(values[key]));
      const image = button?.querySelector('i');
      if (image) image.className = (values[key] ? 'fa-solid' : 'fa-regular') + ' fa-' + icon;
    }
    avatars.forEach(image => {
      image.hidden = !authenticated || !picture;
      if (authenticated && picture) {if (image.getAttribute('src') !== picture) image.src = picture;}
      else image.removeAttribute('src');
    });
    document.querySelectorAll('.reader-header-login').forEach(button => {
      const label = button.querySelector('[data-reader-login-label]');
      label.textContent = authenticated ? 'Conta' : window.sdsText("Entrar");
      label.hidden = authenticated && !!picture;
      button.classList.toggle('reader-has-avatar', authenticated && !!picture);
      button.setAttribute('aria-label', authenticated ? window.sdsText("Abrir a minha conta") : window.sdsText("Entrar"));
      button.querySelector('.reader-account-chevron').hidden = !authenticated;
    });
  };
  const sessionState = () => {
    if (!stateRequest) stateRequest = api('/conta/sessao').then(state => {
      csrf = state.csrf; authenticated = state.authenticated; picture = state.picture || '';
      document.querySelectorAll('.reader-header-notifications').forEach(link => {
        const count = Math.max(0, Number(state.notification_count) || 0);
        link.hidden = !authenticated;
        link.setAttribute('aria-label', count ? window.sdsText("Notificações: ") + count + window.sdsText(" actualizações") : window.sdsText("Notificações"));
        const badge = link.querySelector('[data-reader-notification-count]');
        badge.hidden = !count; badge.textContent = count > 99 ? '99+' : String(count);
      });
      document.querySelectorAll('[data-notice-count]').forEach(el => {el.textContent = String(Math.max(0, Number(state.notification_count) || 0));});
      articleIds = new Set((state.saved_articles || []).map(String)); render(); return state;
    }).finally(() => {stateRequest = null;});
    return stateRequest;
  };
  const reveal = document.getElementById('reader-reveal');
  const setPasswordVisible = visible => {
    form.elements.password.type = visible ? 'text' : 'password';
    reveal.setAttribute('aria-pressed', String(visible));
  };
  reveal.addEventListener('click', () => setPasswordVisible(form.elements.password.type === 'password'));
  const setMode = value => {
    mode = value; const register = mode === 'register';
    setPasswordVisible(false);
    document.getElementById('reader-recover').hidden = register;
    document.getElementById('reader-name-label').hidden = !register;
    form.elements.name.required = register; form.elements.password.minLength = register ? 12 : 1;
    form.elements.password.autocomplete = register ? 'new-password' : 'current-password';
    document.getElementById('reader-password-help').hidden = !register;
    if (register) form.elements.password.setAttribute('aria-describedby', 'reader-password-help');
    else form.elements.password.removeAttribute('aria-describedby');
    document.querySelector('#reader-submit span').textContent = register ? window.sdsText("Criar conta") : window.sdsText("Entrar");
    dialog.querySelectorAll('[data-reader-mode]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.readerMode === mode)));
    status.textContent = '';
  };
  const readLegacy = key => {
    try {const value = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(value) ? value : [];}
    catch {return [];}
  };
  const importLegacy = () => {
    if (importRequest) return importRequest;
    importRequest = (async () => {
      const ids = [...new Set(readLegacy('savedArticles').map(String))];
      const slugs = [...new Set(readLegacy('savedJournalArticles').filter(v => v && typeof v.slug === 'string').map(v => v.slug))];
      const entries = ids.map(value => ['article_ids', value]).concat(slugs.map(value => ['journal_slugs', value]));
      for (let i = 0; i < entries.length; i += 100) {
        const data = new FormData(); data.set('csrf_token', csrf);
        entries.slice(i, i + 100).forEach(([key, value]) => data.append(key, value));
        await api('/conta/importar-favoritos', data);
      }
      // Remove the old browser copy only after the server saved every batch.
      if (entries.length) try {localStorage.removeItem('savedArticles'); localStorage.removeItem('savedJournalArticles');} catch {}
      return entries.length;
    })().finally(() => {importRequest = null;});
    return importRequest;
  };
  const refresh = async () => {
    const state = await sessionState();
    if (state.authenticated && slug) values = await api('/conta/revistas/' + encodeURIComponent(slug));
    else values = {saved: false, following: false};
    render(); return state;
  };
  const finishLogin = async result => {
    csrf = result.csrf;
    if(result.redirect_to && /^\/(?:premium\/aderir\/\d+|submissoes\/confirmacao)(?:\?|$)/.test(result.redirect_to)){location.assign(result.redirect_to);return;}
    try {await importLegacy();} catch {status.textContent = window.sdsText("A conta está activa. Os favoritos antigos serão importados na próxima visita.");}
    await refresh();
    const callback = pending; pending = null;
    if (dialog.open) dialog.close();
    if (callback) await callback();
    else if (location.pathname === '/conta/biblioteca' || location.pathname === '/conta/notificacoes') location.reload();
  };
  const acceptGoogle = async response => {
    if (googleBusy) return;
    googleBusy = true; googleStatus.textContent = window.sdsText("A validar a conta...");
    try {await finishLogin(await post('/conta/google/entrar', {credential: response.credential})); googleStatus.textContent = '';}
    catch (error) {googleStatus.textContent = error.message; googleRequest = null;}
    finally {googleBusy = false;}
  };
  const loadGoogle = () => {
    if (window.google?.accounts?.id) return Promise.resolve(window.google.accounts.id);
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client'; script.async = true;
      const timeout = setTimeout(() => {script.remove(); reject(new Error(window.sdsText("Google indisponível. Pode continuar a ler ou usar a sua conta existente.")));}, 10000);
      script.onload = () => {clearTimeout(timeout); if (window.google?.accounts?.id) resolve(window.google.accounts.id); else reject(new Error(window.sdsText("Google indisponível.")));};
      script.onerror = () => {clearTimeout(timeout); script.remove(); reject(new Error(window.sdsText("Google indisponível. Pode continuar a ler ou usar a sua conta existente.")));};
      document.head.append(script);
    });
  };
  const googleButton = document.getElementById('reader-google-button');
  let googleWidth = 0;
  const renderGoogleButton = () => {
    const gis = window.google?.accounts?.id;
    const width = Math.min(400, googleButton.clientWidth);
    if (!gis || !dialog.open || !width || width === googleWidth) return;
    googleWidth = width;
    googleButton.replaceChildren();
    gis.renderButton(googleButton, {type: 'standard', theme: 'outline', size: 'large', text: 'signin_with',
      locale: document.documentElement.lang === 'en' ? 'en' : 'pt-PT', width});
  };
  if (googleArea?.dataset.clientId && 'ResizeObserver' in window) {
    new ResizeObserver(() => { if (googleWidth) renderGoogleButton(); }).observe(googleButton);
  }
  const prepareGoogle = () => {
    if (!googleArea?.dataset.clientId) return Promise.resolve(null);
    if (!googleRequest) googleRequest = (async () => {
      await sessionState();
      const challenge = await post('/conta/google/preparar');
      const gis = await loadGoogle();
      gis.initialize({client_id: googleArea.dataset.clientId, nonce: challenge.nonce,
        callback: acceptGoogle, auto_select: false, button_auto_select: false,
        use_fedcm_for_button: true, cancel_on_tap_outside: true});
      googleWidth = 0;
      renderGoogleButton();
      return gis;
    })().catch(error => {googleRequest = null; throw error;});
    return googleRequest;
  };
  const open = async (button, callback = null) => {
    opener = button; pending = callback; setMode('login');
    googleStatus.textContent = '';
    dialog.showModal();
    dialog.querySelector('.reader-content').scrollTop = 0;
    window.google?.accounts?.id?.cancel();
    try {
      const state = await sessionState();
      document.getElementById('reader-password-panel').hidden = state.authenticated;
      const panel = document.getElementById('reader-account-panel'); panel.hidden = !state.authenticated;
      document.getElementById('reader-account-name').textContent = window.sdsText("Olá, ") + state.name;
      panel.querySelector('[name="csrf_token"]').value = csrf;
      if (!state.authenticated && dialog.open) {
        form.elements.email.focus({preventScroll:true});
        googleRequest = null;
        try {await prepareGoogle();}
        catch (error) {googleButton.replaceChildren(); googleStatus.textContent = error.message;}
      }
    } catch (error) {status.textContent = error.message;}
  };
  dialog.querySelectorAll('[data-reader-mode]').forEach(button => button.addEventListener('click', () => setMode(button.dataset.readerMode)));
  dialog.querySelector('[data-reader-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {form.elements.password.value = ''; setPasswordVisible(false); pending = null; window.google?.accounts?.id?.cancel(); opener?.focus();});
  document.querySelectorAll('[data-reader-open]').forEach(button => button.addEventListener('click', () => open(button)));
  form.addEventListener('submit', async event => {
    event.preventDefault(); const submit = document.getElementById('reader-submit'); submit.disabled = true;
    status.textContent = window.sdsText("A processar..."); dialog.querySelectorAll('[data-reader-mode]').forEach(button => {button.disabled = true;});
    try {
      if (!csrf) await sessionState();
      const data = new FormData(form); data.set('csrf_token', csrf); const submittedMode = mode;
      const result = await api('/conta/' + (submittedMode === 'register' ? 'criar-conta' : 'entrar'), data);
      form.elements.password.value = '';
      if (submittedMode === 'register') {setMode('login'); status.textContent = result.message; return;}
      await finishLogin(result);
    } catch (error) {status.textContent = error.message;}
    finally {submit.disabled = false; dialog.querySelectorAll('[data-reader-mode]').forEach(button => {button.disabled = false;});}
  });
  const withAccount = async (button, action) => {
    button.disabled = true;
    try {const state = await refresh(); const apply = action(state.authenticated);
      const complete = async () => {
        button.disabled = true;
        try {await apply();}
        catch (error) {report(error.message); button.title = error.message;}
        finally {button.disabled = false;}
      };
      if (!state.authenticated) await open(button, complete); else await complete();}
    catch (error) {report(error.message); button.title = error.message;}
    finally {button.disabled = false;}
  };
  document.querySelectorAll('.bookmark').forEach(button => button.addEventListener('click', () => withAccount(button, signedIn => {
    const id = String(button.dataset.id); const enabled = signedIn ? !articleIds.has(id) : true;
    return async () => {
    const result = await post('/conta/artigos/' + encodeURIComponent(id), {enabled});
    if (result.saved) articleIds.add(id); else articleIds.delete(id); render();
    button.title = result.saved ? window.sdsText("Artigo guardado na sua conta.") : window.sdsText("Artigo removido dos favoritos.");
    report(button.title);
    };
  })));
  for (const [button, key] of [[save, 'saved'], [alert, 'following']]) button?.addEventListener('click', () => withAccount(button, signedIn => {
    const enabled = signedIn ? !values[key] : true;
    return async () => {
    values = await post('/conta/revistas/' + encodeURIComponent(slug), {action: key, enabled}); render();
    report(key === 'saved' ? (values.saved ? window.sdsText("Artigo guardado na sua conta. Consulte Os meus favoritos.") : window.sdsText("Artigo removido dos favoritos."))
      : (values.following ? window.sdsText("Notificações activadas. Consulte a página Notificações para ver actualizações deste artigo.") : window.sdsText("Notificações desactivadas.")));
    if (key === 'following') await sessionState();
    };
  }));
  document.querySelectorAll('[data-reader-remove-article], [data-reader-remove-journal], [data-reader-unfollow]').forEach(button => {
    button.addEventListener('click', () => withAccount(button, () => async () => {
      const article = button.dataset.readerRemoveArticle;
      const journal = button.dataset.readerRemoveJournal || button.dataset.readerUnfollow;
      if (article) {
        await post('/conta/artigos/' + encodeURIComponent(article), {enabled: false});
        articleIds.delete(String(article));
      } else await post('/conta/revistas/' + encodeURIComponent(journal), {
        action: button.hasAttribute('data-reader-unfollow') ? 'following' : 'saved', enabled: false
      });
      button.closest('li').remove();
      const empty = document.querySelector('[data-reader-library-empty]');
      if (empty) empty.hidden = !!document.querySelector('[data-reader-library] li');
      report(article || button.hasAttribute('data-reader-remove-journal') ? window.sdsText("Artigo removido dos favoritos.") : window.sdsText("Notificações desactivadas."));
      await sessionState();
      if (button.hasAttribute('data-reader-unfollow')) {
        document.querySelectorAll('[data-reader-notice-slug]').forEach(el => {if (el.dataset.readerNoticeSlug === journal) el.remove();});
        document.dispatchEvent(new Event('notice-inbox-change'));
      }
    }));
  });
  // A page restored by browser history may contain account state from before logout.
  document.querySelectorAll('[data-reader-mark-read]').forEach(button => {
    button.addEventListener('click', () => withAccount(button, () => async () => {
      const result = await post('/conta/revistas/' + encodeURIComponent(button.dataset.readerMarkRead), {action: 'read', enabled: true, revision: button.dataset.readerRevision});
      if (result.unread) {location.reload(); return;}
      button.closest('li').querySelector('[data-reader-notification-status]').textContent = window.sdsText("Sem novas actualizações. Está a acompanhar este artigo.");
      button.remove();
      await sessionState(); report(window.sdsText("Actualização marcada como vista."));
      document.dispatchEvent(new Event('notice-inbox-change'));
    }));
  });
  const syncNotifications = async () => {
    if (document.hidden || !authenticated) return;
    const previous = document.querySelector('[data-reader-notification-count]')?.textContent;
    try {
      await refresh();
      if (location.pathname === '/conta/notificacoes' && previous !== document.querySelector('[data-reader-notification-count]')?.textContent) location.reload();
    } catch { /* The next visit or foreground refresh will retry. */ }
  };
  setInterval(syncNotifications, 60000);
  document.addEventListener('visibilitychange', () => {if (!document.hidden) syncNotifications();});
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    if (/^\/conta\/(biblioteca|notificacoes)$/.test(location.pathname)) location.reload();
    else refresh().catch(() => {});
  });
  refresh().then(async state => {
    if (state.authenticated) {
      try {
        const imported = await importLegacy();
        if (imported) {
          if (location.pathname === '/conta/biblioteca' && !readLegacy('savedArticles').length && !readLegacy('savedJournalArticles').length) location.reload();
          else await refresh();
        }
      } catch {report(window.sdsText("Os favoritos antigos serão importados na próxima visita."));}
      return;
    }
    if (!googleArea?.dataset.clientId || state.google_prompt_suppressed || /^\/(admin|submissoes|conta)(\/|$)/.test(location.pathname)) return;
    // At most one automatic attempt per tab. Closing/ignoring never opens our modal.
    let attempted = false; try {attempted = sessionStorage.getItem('googleOneTapAttempted') === '1';} catch {attempted = true;}
    if (attempted) return;
    setTimeout(async () => {
      if (dialog.open) return;
      try {
        const gis = await prepareGoogle();
        if (gis && !dialog.open && !authenticated) {
          try {sessionStorage.setItem('googleOneTapAttempted', '1');} catch {return;}
          gis.prompt();
        }
      } catch { /* Reading and the visible Entrar button remain available. */ }
    }, 2500);
  }).catch(() => { /* Account service outages never hide public content. */ });
})();


