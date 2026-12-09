(() => {
  const field = document.querySelector('[data-doi-field]');
  if (!field) return;

  const form = field.closest('form');
  const button = field.querySelector('[data-doi-suggest]');
  const result = field.querySelector('[data-doi-result]');
  const suggestion = field.querySelector('[data-doi-suggestion]');
  const status = field.querySelector('[data-doi-status]');

  button.hidden = false;
  button.addEventListener('click', () => {
    const value = name => form.elements.namedItem(name)?.value.trim() || '';
    const stem = value('slug') || value('article_title') || value('title');
    const start = field.dataset.doiPrefix + '/' + field.dataset.doiKind + '.';
    const suffix = stem.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+/, '')
      .slice(0, 180 - start.length).replace(/-+$/, '');

    if (!suffix) {
      result.hidden = true;
      suggestion.value = '';
      status.textContent = 'Introduza primeiro um título ou um identificador de rota.';
      return;
    }

    status.textContent = '';
    suggestion.value = start + suffix;
    result.hidden = false;
    suggestion.focus();
    suggestion.select();
  });
})();
