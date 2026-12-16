(() => {
  const all = document.querySelector('[data-video-import-all]');
  if (!all) return;
  const form = all.form;
  const search = document.querySelector('[data-video-search]');
  const input = search.querySelector('input');
  const counter = form.querySelector('[data-video-counter]');
  const outside = counter.querySelector('[data-video-hidden]');
  const clear = form.querySelector('[data-video-clear]');
  const submit = form.querySelector('button[type="submit"]');
  const [allLabel, resultsLabel] = all.labels[0].querySelectorAll('span');
  const normalize = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const entries = Array.from(form.querySelectorAll('input[name="articles"]'), box => ({
    box, row: box.closest('li'), title: normalize(box.labels[0].querySelector('strong').textContent)
  }));

  function update() {
    const query = normalize(input.value.trim());
    let selected = 0, visible = 0, marked = 0;
    for (const {row, box, title} of entries) {
      row.hidden = !title.includes(query);
      if (box.checked) selected++;
      if (!row.hidden) {
        visible++;
        if (box.checked) marked++;
      }
    }
    allLabel.hidden = !!query;
    resultsLabel.hidden = !query;
    all.disabled = !visible;
    all.checked = visible > 0 && marked === visible;
    all.indeterminate = marked > 0 && marked < visible;
    form.querySelector('[data-video-no-match]').hidden = visible > 0;
    counter.querySelector('strong').textContent = selected;
    outside.hidden = selected === marked;
    outside.querySelector('b').textContent = selected - marked;
    clear.hidden = !selected;
    submit.disabled = !selected;
  }

  form.addEventListener('change', event => {
    if (event.target === all) {
      for (const {box, row} of entries) if (!row.hidden) box.checked = all.checked;
    }
    update();
  });
  clear.addEventListener('click', () => {
    for (const {box} of entries) box.checked = false;
    update();
    input.focus();
  });
  input.addEventListener('input', update);
  window.addEventListener('pageshow', update);
  search.hidden = all.labels[0].hidden = counter.hidden = false;
  update();
})();
