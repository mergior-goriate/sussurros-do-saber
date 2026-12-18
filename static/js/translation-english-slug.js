(() => {
  const slugField = document.querySelector('#translationEnglishSlug');
  if (!slugField) return;

  const titleField = document.querySelector(
    '.translation-editor textarea[name="title"], .translation-editor textarea[name="article_title"]'
  );
  if (!titleField) return;

  const slugify = (value) => value.normalize('NFKD')
    .replace(/[\\u0300-\\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 260);

  let manuallyEdited = false;
  slugField.addEventListener('input', () => { manuallyEdited = true; });
  titleField.addEventListener('input', () => {
    if (!manuallyEdited) slugField.value = slugify(titleField.value);
  });
})();
