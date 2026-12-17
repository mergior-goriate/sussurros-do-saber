document.addEventListener('click', (event) => {
  const confirmButton = event.target.closest('[data-confirm]');
  if (confirmButton && !window.confirm(confirmButton.dataset.confirm)) {
    event.preventDefault();
    event.stopImmediatePropagation();
    return;
  }
  if (event.target.closest('[data-print-recovery]')) {
    window.print();
  }
});


// Only presentation is stored; the server continues to determine visible links.
(() => {
  const toggle = document.querySelector('[data-sidebar-toggle]');
  if (!toggle) return;
  const key = 'sussurros.admin.sidebar.collapsed';
  function apply(collapsed) {
    document.body.classList.toggle('admin-sidebar-collapsed', collapsed);
    toggle.setAttribute('aria-expanded', String(!collapsed));
    const label = collapsed ? 'Expandir barra lateral' : 'Recolher barra lateral';
    toggle.setAttribute('aria-label', label);
    toggle.title = label;
  }
  try { apply(localStorage.getItem(key) === 'true'); } catch (_) { apply(false); }
  toggle.addEventListener('click', () => {
    const collapsed = !document.body.classList.contains('admin-sidebar-collapsed');
    apply(collapsed);
    try { localStorage.setItem(key, String(collapsed)); } catch (_) { /* Storage may be disabled. */ }
  });
  window.addEventListener('storage', event => {
    if (event.key === key) apply(event.newValue === 'true');
  });
})();

// Theme is a local presentation preference; authorization remains server-side.
(() => {
  const button = document.querySelector('[data-admin-theme-toggle]');
  if (!button) return;
  const key = 'sussurros.admin.theme';
  const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  let stored = null;
  try { stored = localStorage.getItem(key); } catch (_) { /* Private browsing. */ }
  let dark = stored === 'dark' || (stored !== 'light' && systemDark);
  function apply() {
    document.body.classList.toggle('admin-dark', dark);
    button.setAttribute('aria-pressed', String(dark));
    button.title = dark ? 'Activar tema claro' : 'Activar tema escuro';
  }
  apply();
  button.addEventListener('click', () => {
    dark = !dark;
    apply();
    try { localStorage.setItem(key, dark ? 'dark' : 'light'); } catch (_) { /* Optional. */ }
  });
  window.addEventListener('storage', event => {
    if (event.key === key) {
      dark = event.newValue === 'dark' || (event.newValue !== 'light' && systemDark);
      apply();
    }
  });
})();

// The menu is the source of truth for both location and section search.
(() => {
  const nav = document.querySelector('#admin-sidebar nav');
  if (!nav) return;
  const links = [...nav.querySelectorAll('a')];
  const path = location.pathname.replace(/\/$/, '').replace(/^\/admin\/fluxo-artigos\b/, '/admin/artigos');
  function markActive() {
    nav.querySelector('[aria-current]')?.removeAttribute('aria-current');
    const active = links.filter(link => {
      const target = link.pathname.replace(/\/$/, '');
      return target && (!link.hash || link.hash === location.hash) &&
        (path === target || (target !== '/admin' && path.startsWith(target + '/')));
    }).sort((a, b) => (b.pathname + b.hash).length - (a.pathname + a.hash).length)[0];
    if (!active) return;
    active.setAttribute('aria-current', 'page');
    // Scroll only the navigation container, never the document or an editor.
    const box = active.getBoundingClientRect(), bounds = nav.getBoundingClientRect();
    if (box.bottom > bounds.bottom || box.top < bounds.top) nav.scrollTop += box.top - bounds.top - 48;
    if (box.right > bounds.right || box.left < bounds.left) nav.scrollLeft += box.left - bounds.left - 8;
  }
  markActive();
  window.addEventListener('hashchange', markActive);

  const open = document.querySelector('[data-menu-search]');
  const dialog = document.querySelector('#menu-dialog');
  if (!open || !dialog?.showModal) return;
  const field = dialog.querySelector('input');
  const results = dialog.querySelector('.menu-results');
  const empty = dialog.querySelector('[data-menu-empty]');
  const key = value => value.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim();
  function render() {
    const query = key(field.value);
    results.replaceChildren();
    for (const link of links) {
      if (!key(link.title).includes(query)) continue;
      const option = link.cloneNode(false);
      option.append(link.querySelector('svg').cloneNode(true), link.title);
      results.append(option);
    }
    empty.hidden = results.childElementCount !== 0;
    results.scrollTop = 0;
  }
  function show() {
    field.value = '';
    render();
    dialog.showModal();
    field.focus();
  }
  open.hidden = false;
  if (navigator.platform?.includes('Mac')) open.querySelector('kbd').textContent = '⌘ K';
  open.addEventListener('click', show);
  document.addEventListener('keydown', event => {
    if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k' ||
        event.defaultPrevented || document.querySelector('dialog[open]') ||
        event.target.closest('input,textarea,select,[contenteditable]')) return;
    event.preventDefault();
    show();
  });
  field.addEventListener('input', render);
  dialog.addEventListener('keydown', event => {
    if (event.isComposing) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      dialog.close();
      return;
    }
    if (event.key === 'Enter' && event.target === field) results.firstElementChild?.click();
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    const next = event.key === 'ArrowDown';
    if (event.target === field) (next ? results.firstElementChild : results.lastElementChild)?.focus();
    else if (results.contains(event.target)) (next ? event.target.nextElementSibling || field : event.target.previousElementSibling || field).focus();
  });
  dialog.querySelector('[data-menu-close]').addEventListener('click', () => dialog.close());
  results.addEventListener('click', event => { if (event.target.closest('a')) dialog.close(); });
  dialog.addEventListener('close', () => results.replaceChildren());
})();

document.querySelectorAll('.recent-thumb img').forEach(image => {
  if (image.complete && !image.naturalWidth) image.remove();
  else image.addEventListener('error', () => image.remove(), {once:true});
});
