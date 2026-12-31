// Feed shortcuts preserve native form submission and server-side validation.
function quickComposer(form) {
  const field = form.elements.text;
  const counter = form.querySelector('output');
  const error = form.querySelector('[role=alert]');
  const submit = form.querySelector('[type=submit]');
  const file = form.elements.photo;
  const preview = form.querySelector('#quick-photos');
  const buttons = form.querySelectorAll('[aria-controls]');
  const poll = form.querySelector('#quick-poll');
  const update = () => {
    const left = field.maxLength - field.value.length;
    counter.hidden = left > 40;
    counter.textContent = left;
    field.setCustomValidity(field.value && !field.value.trim() ? 'Write a post first.' : '');
    if (!CSS.supports('field-sizing:content')) {
      field.style.height = 'auto';
      field.style.height = field.scrollHeight + 'px';
    }
  };
  field.addEventListener('input', update);
  field.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      form.requestSubmit();
    }
  });
  for (const toggle of buttons) {
    const panel = document.getElementById(toggle.getAttribute('aria-controls'));
    toggle.onclick = () => {
      panel.hidden = !panel.hidden;
      toggle.setAttribute('aria-expanded', !panel.hidden);
      for (const input of panel.querySelectorAll('input')) {
        input.disabled = panel.hidden;
        input.required = !panel.hidden;
      }
      if (panel.id === 'quick-schedule') submit.textContent = panel.hidden ? 'Post' : 'Schedule';
      if (!panel.hidden) panel.querySelector('input')?.focus();
      error.textContent = '';
    };
  }
  form.querySelector('#quick-emoji').onclick = event => {
    if (!event.target.matches('button')) return;
    const emoji = event.target.textContent;
    if (field.value.length - field.selectionEnd + field.selectionStart + emoji.length > field.maxLength) return;
    field.setRangeText(emoji, field.selectionStart, field.selectionEnd, 'end');
    field.focus();
    update();
  };
  form.querySelector('[data-photo]').onclick = () => file.click();
  file.onchange = () => {
    const files = Array.from(file.files);
    error.textContent = '';
    preview.querySelector('.tools').replaceChildren();
    if (files.length > 4 || files.some(f => f.size > 5242880 || !/^image\/(png|gif|webp|jpeg)$/.test(f.type))) {
      file.value = '';
      preview.hidden = true;
      error.textContent = 'Choose up to 4 JPG, PNG, GIF or WebP images, 5 MB each.';
      return;
    }
    preview.hidden = !files.length;
    for (const photo of files) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.title = 'Remove ' + photo.name;
      remove.setAttribute('aria-label', remove.title);
      const image = new Image();
      image.alt = photo.name;
      image.onload = image.onerror = () => URL.revokeObjectURL(image.src);
      image.src = URL.createObjectURL(photo);
      remove.append(image);
      remove.onclick = () => {
        const data = new DataTransfer();
        files.filter(f => f !== photo).forEach(f => data.items.add(f));
        file.files = data.files;
        file.onchange();
      };
      preview.querySelector('.tools').append(remove);
    }
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (submit.disabled) return;
    error.textContent = '';
    const data = new FormData(form);
    const choices = data.getAll('choice').map(v => v.trim());
    if (!poll.hidden && (!choices.every(Boolean) || choices[0].toLowerCase() === choices[1].toLowerCase())) {
      error.textContent = 'Enter two different poll options.';
      return;
    }
    submit.disabled = true;
    form.setAttribute('aria-busy','true');
    try {
      const response = await fetch(form.action, {method: 'POST', body: data, headers: {'X-Tweet':'1'}});
      const path = new URL(response.url).pathname;
      if (response.redirected && response.ok && ['/tweet/','/tweet/drafts/'].includes(path)) {
        form.reset();
        location.assign(response.url);
        return;
      }
      const result = new DOMParser().parseFromString(await response.text(), 'text/html');
      error.textContent = result.querySelector('.errorlist')?.textContent ||
        (response.redirected ? 'Sign in again to post.' : 'Unable to post. Please try again.');
    } catch {
      error.textContent = 'Check your connection and try again.';
    } finally {
      submit.disabled = false;
      form.removeAttribute('aria-busy');
    }
  };
  update();
}
if (one('#quick-post')) quickComposer(one('#quick-post'));
document.addEventListener('keydown', event => {
  if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey ||
      event.target.matches('textarea,input,select,[contenteditable]')) return;
  const search = Array.from(document.querySelectorAll('.search input')).find(input => input.offsetWidth);
  if (search) {
    event.preventDefault();
    search.focus();
  }
});
function shortTimes() {
  for (const time of document.querySelectorAll('.timestamp time')) {
    const minutes = (Date.now() - Date.parse(time.dateTime)) / 60000;
    if (!time.dataset.date) time.dataset.date = time.textContent;
    if (minutes >= 1440) time.textContent = time.dataset.date;
    else time.textContent = minutes < 1 ? 'now' :
      minutes < 60 ? Math.floor(minutes) + 'm' : Math.floor(minutes / 60) + 'h';
  }
}
shortTimes();
setInterval(shortTimes, 60000);
