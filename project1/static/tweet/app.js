const one = selector => document.querySelector(selector);
const csrf = one('[name=csrfmiddlewaretoken]')?.value;

function toast(text) {
  const output = document.createElement('div');
  output.className = 'toast';
  output.setAttribute('role', 'status');
  output.textContent = text;
  document.body.append(output);
  dismissNotice(output);
}

async function json(url, options) {
  const response = await fetch(url, options);
  if (!response.ok || response.redirected) throw new Error('Request failed');
  return response.json();
}

document.addEventListener('submit', async event => {
  const form = event.target;
  const action = form.dataset.react;
  if (!action) return;
  event.preventDefault();
  const button = form.querySelector('button');
  if (button.disabled) return;
  button.disabled = true;
  try {
    const data = await json(form.action, {method: 'POST', body: new FormData(form), headers: {'X-Tweet': '1'}});
    button.setAttribute('aria-pressed', String(data.active));
    form.elements.enabled.value = data.active ? '0' : '1';
    const count = button.querySelector('span');
    if (count) count.textContent = action === 'like' ? data.hearts : data.shares;
    if (action === 'bookmark') {
      toast(data.active ? 'Saved to bookmarks' : 'Removed from bookmarks');
      if (!data.active && location.pathname === '/tweet/bookmarks/') location.reload();
    }
  } catch {
    toast('Could not save. Check your connection and try again.');
  } finally {
    button.disabled = false;
  }
});

document.addEventListener('click', async event => {
  const {share, copy} = event.target.closest('button')?.dataset || {};
  if (share || copy) {
    const menu = event.target.closest('.options');
    if (menu) {
      menu.open = false;
      menu.querySelector('summary').focus({preventScroll: true});
    }
    const url = new URL(share || copy, location.origin).href;
    try {
      if (share && navigator.share) await navigator.share({url});
      else {
        await navigator.clipboard.writeText(url);
        toast('Link copied');
      }
    } catch (error) {
      if (error.name !== 'AbortError') toast('Unable to share the link.');
    }
  }
  if (event.target.matches('img.media')) {
    event.preventDefault();
    const photos = [...(event.target.closest('.media-grid')?.querySelectorAll('img.media') || [event.target])];
    let index = photos.indexOf(event.target);
    const modal = document.createElement('dialog');
    modal.className = 'gallery';
    modal.setAttribute('aria-label', 'Photo viewer');
    const close = document.createElement('button');
    close.textContent = 'Close';
    const enlarged = event.target.cloneNode();
    enlarged.classList.remove('media');
    for (const attribute of ['role', 'tabindex', 'aria-label']) enlarged.removeAttribute(attribute);
    const controls = document.createElement('div');
    controls.className = 'gallery-tools';
    if (photos.length > 1) {
      const count = document.createElement('output');
      function show(step) {
        index = (index + step + photos.length) % photos.length;
        enlarged.src = photos[index].src;
        enlarged.alt = photos[index].alt;
        count.textContent = (index + 1) + ' / ' + photos.length;
      }
      function arrow(step, label) {
        const button = document.createElement('button');
        button.textContent = step === 1 ? '→' : '←';
        button.setAttribute('aria-label', label);
        button.onclick = () => show(step);
        return button;
      }
      controls.append(arrow(-1, 'Previous photo'), count, arrow(1, 'Next photo'));
      show(0);
      modal.onkeydown = e => {
        if (e.key === 'ArrowLeft') show(-1);
        if (e.key === 'ArrowRight') show(1);
      };
      let start;
      enlarged.onpointerdown = e => {
        if (!e.isPrimary) return;
        start = e.clientX;
        enlarged.setPointerCapture(e.pointerId);
      };
      enlarged.onpointerup = e => {
        if (e.isPrimary && Math.abs(e.clientX - start) > 40) show(e.clientX < start ? 1 : -1);
      };
      enlarged.draggable = false;
    }
    controls.append(close);
    modal.append(enlarged, controls);
    modal.onclick = e => { if (e.target === modal || e.target === close) modal.close(); };
    modal.onclose = () => modal.remove();
    document.body.append(modal);
    modal.showModal();
  }
});

for (const photo of document.querySelectorAll('img.media:not(a img)')) {
  photo.tabIndex = 0;
  photo.setAttribute('role', 'button');
  photo.setAttribute('aria-label', 'View photo: ' + photo.alt);
  photo.addEventListener('keydown', event => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      photo.click();
    }
  });
}

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

function hint(field) {
  const output = document.createElement('small');
  output.role = 'status';
  field.after(output);
  return output;
}

const signup = one('#name-feedback') && one('input[name=username]');
if (signup) {
  const output = one('#name-feedback') || hint(signup);
  signup.addEventListener('input', () => { output.textContent = ''; });
  signup.addEventListener('input', debounce(async () => {
    const name = signup.value.trim();
    if (!name) return output.textContent = '';
    try {
      const result = await json('/tweet/available/?name=' + encodeURIComponent(name));
      if (signup.value.trim() === name) {
        output.dataset.available = result.available;
        output.textContent = result.available ? 'Available' : result.taken ? 'Already taken' : 'Invalid handle';
      }
    } catch { if (signup.value.trim() === name) output.textContent = ''; }
  }, 350));
}
for (const password of document.querySelectorAll('.panel input[type=password]')) {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'link';
  toggle.textContent = 'Show password';
  toggle.onclick = () => {
    password.type = password.type === 'text' ? 'password' : 'text';
    toggle.textContent = password.type === 'text' ? 'Hide password' : 'Show password';
  };
  password.after(toggle);
  if (password.name === 'password1') {
    const output = hint(password);
    password.oninput = () => {
      const length = password.value.length;
      output.textContent = length < 8 ? 'Too short' : length < 14 ? 'Try a longer passphrase' : 'Good length';
    };
  }
}

// Put actions above a low post when the bottom navigation would cover them.
document.addEventListener('toggle', event => {
  const menu = event.target;
  if (!menu.matches('.options[open]')) return;
  const trigger = menu.querySelector('summary').getBoundingClientRect();
  const bottom = document.querySelector('.dock')?.getBoundingClientRect().top || innerHeight;
  const below = bottom - trigger.bottom;
  const above = trigger.top - (document.querySelector('.topbar')?.offsetHeight || 0);
  menu.classList.toggle('above', below < menu.querySelector('div').offsetHeight + 8 && above > below);
}, true);

for (const [index, input] of document.querySelectorAll('input[type=search]').entries()) {
  const list = document.createElement('div');
  list.className = 'search-results';
  list.id = 'matches-' + index;
  list.role = 'listbox';
  list.setAttribute('aria-label', 'Search suggestions');
  list.hidden = true;
  input.after(list);
  input.autocomplete = 'off';
  input.role = 'combobox';
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-controls', list.id);
  input.setAttribute('aria-expanded', 'false');
  let active = -1;
  let revision = 0;
  function close() {
    revision++;
    active = -1;
    list.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  function choose(option) {
    input.value = option.getAttribute('aria-label');
    close();
    input.focus({preventScroll: true});
  }
  const lookup = debounce(async (term, request) => {
    if (request !== revision) return;
    try {
      const result = await json('/tweet/suggest/?q=' + encodeURIComponent(term));
      if (request !== revision || input.value !== term || !result.items.length) return;
      list.replaceChildren(...result.items.map((value, i) => {
        const option = document.createElement('div');
        option.id = list.id + '-' + i;
        option.role = 'option';
        option.setAttribute('aria-selected', 'false');
        option.setAttribute('aria-label', value);
        option.dataset.kind = value[0];
        option.textContent = value.slice(1);
        option.onclick = () => choose(option);
        return option;
      }));
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    } catch {}
  }, 250);
  input.addEventListener('input', () => {
    close();
    if (input.value.trim()) lookup(input.value, revision);
  });
  input.addEventListener('click', () => {
    if (list.hidden && input.value.trim()) lookup(input.value, revision);
  });
  list.addEventListener('mousedown', event => event.preventDefault());
  input.addEventListener('blur', close);
  input.addEventListener('keydown', event => {
    if (event.isComposing) return;
    if (event.key === 'Escape') {
      if (!list.hidden) event.preventDefault();
      close();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!input.value.trim()) return;
      event.preventDefault();
      if (list.hidden) return lookup(input.value, revision);
      const n = list.children.length;
      if (active >= 0) list.children[active].setAttribute('aria-selected', 'false');
      active = event.key === 'ArrowDown' ? (active + 1) % n : (active <= 0 ? n - 1 : active - 1);
      const item = list.children[active];
      item.setAttribute('aria-selected', 'true');
      input.setAttribute('aria-activedescendant', item.id);
      item.scrollIntoView({block: 'nearest'});
    } else if (event.key === 'Enter' && active >= 0) {
      event.preventDefault();
      choose(list.children[active]);
    }
  });
}

function composer(form) {
  const field = form.elements.text;
  const status = one('#draft-status');
  const key = 'tweet-draft:' + form.dataset.autosave + location.search;
  if (form.dataset.autosave) {
    try {
      const saved = sessionStorage.getItem(key);
      if (saved && !field.value) field.value = saved;
      field.dispatchEvent(new Event('input'));
      field.addEventListener('input', () => {
        sessionStorage.setItem(key, field.value);
        showBriefStatus(status, 'Text autosaved in this tab');
      });
    } catch {}
  }
  function insert(value, start = field.selectionStart) {
    if (field.value.length + value.length - (field.selectionEnd - start) > field.maxLength) return;
    field.setRangeText(value, start, field.selectionEnd, 'end');
    field.focus();
    field.dispatchEvent(new Event('input'));
  }
  for (const button of form.querySelectorAll('[data-emoji]')) button.onclick = () => insert(button.textContent);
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
      if (end !== field.selectionStart) return;
      suggestions.replaceChildren();
      for (const item of result.items.filter(value => value.startsWith(token[0]))) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'pill';
        button.textContent = item;
        button.onclick = () => insert(item + ' ', end - token.length);
        suggestions.append(button);
      }
      suggestions.hidden = false;
    } catch {}
  }, 250));
  const files = one('#files');
  const previews = one('#previews');
  function selectFiles(items) {
    const data = new DataTransfer();
    for (const file of items) data.items.add(file);
    files.files = data.files;
    files.dispatchEvent(new Event('change'));
  }
  form.ondragover = event => { event.preventDefault(); form.classList.add('drag'); };
  form.ondragleave = () => form.classList.remove('drag');
  form.ondrop = event => {
    event.preventDefault();
    form.classList.remove('drag');
    selectFiles(event.dataTransfer.files);
  };
  files.onchange = () => {
    previews.replaceChildren();
    const selected = [...files.files];
    const invalid = selected.length > 4 || selected.some(file => file.size > 5242880 || !file.type.startsWith('image/'));
    files.setCustomValidity(invalid ? 'Choose up to four images of 5 MB each.' : '');
    if (invalid) return files.reportValidity();
    for (const file of selected) {
      const button = document.createElement('button');
      button.type = 'button';
      const image = new Image();
      image.alt = 'Remove ' + file.name;
      image.className = 'thumbnail';
      image.onload = image.onerror = () => URL.revokeObjectURL(image.src);
      image.src = URL.createObjectURL(file);
      button.append(image, '×');
      button.onclick = () => selectFiles(selected.filter(other => other !== file));
      previews.append(button);
    }
  };
  form.onsubmit = event => {
    event.preventDefault();
    const button = event.submitter;
    if (!button || button.disabled) return;
    const progress = form.querySelector('progress');
    const request = new XMLHttpRequest();
    request.open('POST', button.getAttribute('formaction') || form.action);
    request.setRequestHeader('X-Tweet', '1');
    request.upload.onprogress = e => { if (e.lengthComputable) progress.value = e.loaded / e.total * 100; };
    request.onloadend = () => {
      button.disabled = false;
      progress.hidden = true;
      if (request.status === 200 && ['/tweet/', '/tweet/drafts/'].includes(new URL(request.responseURL).pathname)) {
        try { sessionStorage.removeItem(key); } catch {}
        location.assign(request.responseURL);
      } else {
        const result = new DOMParser().parseFromString(request.responseText, 'text/html');
        toast(result.querySelector('.errorlist')?.textContent || 'Unable to save. Check your input and retry.');
      }
    };
    progress.hidden = false;
    request.send(new FormData(form, button));
    button.disabled = true;
  };
}
if (one('.compose')) composer(one('.compose'));

async function refresh() {
  if (document.hidden) return;
  try {
    const badge = one('[data-unread]');
    const data = await json('/tweet/activity/');
    badge.hidden = !data.alerts && !data.messages;
    badge.textContent = data.alerts + data.messages;
    const group = one('#group-log');
    if (group && !group.querySelector(':focus')) {
      const response = await fetch(location.href, {headers: {'X-Tweet':'1'}});
      if (response.ok && !response.redirected) {
        const html = await response.text();
        if (response.headers.get('X-Group-Log') === '1' && !group.querySelector(':focus')) {
          const nearBottom = document.documentElement.scrollHeight - scrollY - innerHeight < 110;
          const count = group.childElementCount;
          group.innerHTML = html;
          if (nearBottom && group.childElementCount > count) group.lastElementChild?.scrollIntoView({block:'nearest'});
        }
      } else if (response.status === 404 || response.redirected) location.reload();
    }
    const chat = one('#conversation');
    if (chat && !chat.querySelector(':focus')) {
      const response = await fetch(location.href, {headers: {'X-Tweet':'1'}});
      if (response.ok && !response.redirected) chat.innerHTML = await response.text();
    }
  } catch {}
}
if (one('[data-unread]')) {
  refresh();
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  let retrySeconds = 2;
  function connect() {
    const socket = new WebSocket(protocol + '//' + location.host + '/ws/activity/');
    socket.onmessage = debounce(refresh, 200);
    socket.onopen = () => { retrySeconds = 2; };
    socket.onclose = () => {
      setTimeout(connect, retrySeconds * 1000);
      retrySeconds = Math.min(retrySeconds * 2, 60);
    };
  }
  if ('WebSocket' in window) connect();
  setInterval(refresh, one('#conversation') ? 5000 : 30000);
  document.addEventListener('visibilitychange', refresh);
  const room = one('[data-room]');
  if (room?.dataset.room) {
    let last = 0;
    room.oninput = () => {
      if (Date.now() - last < 2000) return;
      last = Date.now();
      fetch('/tweet/messages/' + room.dataset.room + '/typing/', {
        method: 'POST', headers: {'X-CSRFToken': csrf}
      }).catch(() => {});
    };
  }
}
