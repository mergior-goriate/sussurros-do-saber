/* Native details remain operable without JavaScript. Enhance single-panel navigation. */
(() => {
  const nav = document.querySelector('[data-premium-workspace-nav]');
  if (!nav) return;
  const groups = Array.from(nav.querySelectorAll('details'));
  groups.forEach(group => {
    group.addEventListener('toggle', () => {
      if (group.open) groups.forEach(other => { if (other !== group) other.open = false; });
    });
  });
  document.addEventListener('pointerdown', event => {
    if (!nav.contains(event.target)) groups.forEach(group => { group.open = false; });
  });
  nav.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const group = groups.find(item => item.open && item.contains(document.activeElement));
    if (group) {
      event.preventDefault();
      group.open = false;
      group.querySelector('summary').focus();
    }
  });
})();
