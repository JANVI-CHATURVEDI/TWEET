(() => {
  function insertComposerText(field, value, start = field.selectionStart) {
    const selectionLength = field.selectionEnd - start;
    if (field.value.length + value.length - selectionLength > field.maxLength) return;
    field.setRangeText(value, start, field.selectionEnd, 'end');
    field.focus();
    field.dispatchEvent(new Event('input'));
  }

  function photoSelectionError(files) {
    const supported = new Set(['image/jpeg', 'image/png', 'image/gif', 'image/webp']);
    const invalid = files.some(file => file.size > 5 * 1024 * 1024 ||
      (file.type ? !supported.has(file.type) : !/\.(?:jpe?g|png|gif|webp)$/i.test(file.name)));
    return files.length > 4 || invalid ? 'Choose up to four JPG, PNG, GIF or WebP images, 5 MB each.' : '';
  }

  function setPhotoSelection(input, files) {
    const selection = new DataTransfer();
    for (const file of files) selection.items.add(file);
    input.files = selection.files;
    input.dispatchEvent(new Event('change'));
  }

  function renderPhotoPreviews(container, files, input) {
    container.replaceChildren();
    for (const file of files) {
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Remove ' + file.name);
      const preview = new Image();
      preview.className = 'thumbnail';
      preview.alt = '';
      const url = URL.createObjectURL(file);
      preview.onload = preview.onerror = () => URL.revokeObjectURL(url);
      preview.src = url;
      remove.append(preview, '×');
      remove.onclick = () => setPhotoSelection(input, files.filter(other => other !== file));
      container.append(remove);
    }
  }

  function initializeQuickComposer(form) {
    const field = form.elements.text;
    const counter = form.querySelector('output');
    const error = form.querySelector('[role=alert]');
    const submit = form.querySelector('[type=submit]');
    const photoInput = form.elements.photo;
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
      insertComposerText(field, emoji);
    };
    form.querySelector('[data-photo]').onclick = () => photoInput.click();
    photoInput.onchange = () => {
      const selected = Array.from(photoInput.files);
      const message = photoSelectionError(selected);
      error.textContent = message;
      if (message) photoInput.value = '';
      preview.hidden = Boolean(message) || !selected.length;
      renderPhotoPreviews(preview.querySelector('.tools'), message ? [] : selected, photoInput);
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

  function initializeFullComposer(form) {
    const field = form.elements.text;
    const status = one('#draft-status');
    const key = 'tweet-draft:' + form.dataset.autosave + location.search;
    if (form.dataset.autosave) {
      try {
        const saved = sessionStorage.getItem(key);
        if (saved && !field.value) field.value = saved;
        field.dispatchEvent(new Event('input'));
        field.addEventListener('input', () => {
          try { sessionStorage.setItem(key, field.value); } catch {}
          showBriefStatus(status, 'Text autosaved in this tab');
        });
      } catch {}
    }
    for (const button of form.querySelectorAll('[data-emoji]')) {
      button.onclick = () => insertComposerText(field, button.textContent);
    }
    const thread = one('#thread');
    if (thread) thread.onclick = () => {
      const part = document.createElement('textarea');
      part.name = 'thread';
      part.maxLength = 280;
      part.placeholder = 'Continue your thread…';
      part.setAttribute('aria-label', 'Thread continuation');
      thread.before(part);
      part.focus();
      if (form.querySelectorAll('[name=thread]').length >= 8) thread.hidden = true;
    };
    const suggestions = one('#suggestions');
    field.addEventListener('input', debounce(async () => {
      const links = one('#links');
      links.replaceChildren();
      const match = field.value.match(/https?:\/\/[^\s]+/i);
      if (match) {
        try {
          const link = document.createElement('a');
          const url = new URL(match[0]);
          link.href = url.href;
          link.rel = 'noopener noreferrer';
          link.target = '_blank';
          link.textContent = url.hostname + ' · ' + url.pathname;
          link.className = 'quote';
          links.append(link);
        } catch {}
      }
      const end = field.selectionStart;
      const token = field.value.slice(0, end).match(/[@#][\w.+-]+$/)?.[0];
      suggestions.hidden = true;
      if (!token) return;
      try {
        const result = await json('/tweet/suggest/?q=' + encodeURIComponent(token));
        if (end !== field.selectionStart || !field.value.slice(0, end).endsWith(token)) return;
        suggestions.replaceChildren();
        for (const item of result.items.filter(value => value.startsWith(token[0]))) {
          const button = document.createElement('button');
          button.type = 'button';
          button.className = 'pill';
          button.textContent = item;
          button.onclick = () => insertComposerText(field, item + ' ', end - token.length);
          suggestions.append(button);
        }
        suggestions.hidden = false;
      } catch {}
    }, 250));
    const photoInput = form.elements.photo;
    const previews = one('#previews');
    form.ondragover = event => {
      if (!event.dataTransfer.types.includes('Files')) return;
      event.preventDefault();
      form.classList.add('drag');
    };
    form.ondragleave = () => form.classList.remove('drag');
    form.ondrop = event => {
      form.classList.remove('drag');
      if (!event.dataTransfer.files.length) return;
      event.preventDefault();
      setPhotoSelection(photoInput, event.dataTransfer.files);
    };
    photoInput.onchange = () => {
      const selected = Array.from(photoInput.files);
      const message = photoSelectionError(selected);
      photoInput.setCustomValidity(message);
      renderPhotoPreviews(previews, message ? [] : selected, photoInput);
      if (message) photoInput.reportValidity();
    };
    const feedback = form.querySelector('[data-compose-error]');
    form.onsubmit = event => {
      event.preventDefault();
      const button = event.submitter;
      if (!button || button.disabled) return;
      feedback.hidden = true;
      feedback.textContent = '';
      const progress = form.querySelector('progress');
      const request = new XMLHttpRequest();
      request.open('POST', button.getAttribute('formaction') || form.action);
      request.setRequestHeader('X-Tweet', '1');
      request.upload.onprogress = e => { if (e.lengthComputable) progress.value = e.loaded / e.total * 100; };
      request.onloadend = () => {
        button.disabled = false;
        progress.hidden = true;
        if (request.status === 200 && request.responseURL &&
            ['/tweet/', '/tweet/drafts/'].includes(new URL(request.responseURL).pathname)) {
          try { sessionStorage.removeItem(key); } catch {}
          location.assign(request.responseURL);
        } else {
          const result = new DOMParser().parseFromString(request.responseText, 'text/html');
          const validation = result.querySelector('.errorlist')?.textContent.trim();
          feedback.textContent = validation || (request.status ? 'Unable to save. Check your input and try again.' :
            'Check your connection and try again.');
          feedback.hidden = false;
          feedback.focus();
        }
      };
      progress.hidden = false;
      request.send(new FormData(form, button));
      button.disabled = true;
    };
  }

  document.addEventListener('DOMContentLoaded', () => {
    const quickForm = document.querySelector('#quick-post');
    const fullForm = document.querySelector('.compose');
    if (quickForm) initializeQuickComposer(quickForm);
    if (fullForm) initializeFullComposer(fullForm);
  });
})();
