for (const button of document.querySelectorAll('.show-secret')) {
  const input = document.getElementById(button.getAttribute('aria-controls'));
  button.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    button.setAttribute('aria-pressed', String(show));
    button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
  });
}

const setup = document.querySelector('#google-preview');
if (setup) setup.onclick = () => {
  const note = document.querySelector('#google-help');
  note.hidden = !note.hidden;
  setup.setAttribute('aria-expanded', String(!note.hidden));
};

const photoPicker = document.querySelector('.avatar-picker');
if (photoPicker) {
  const input = photoPicker.querySelector('input');
  const photo = photoPicker.querySelector('img');
  const remove = photoPicker.querySelector('.remove-photo');
  const error = document.querySelector('.picker-error');
  const label = photoPicker.querySelector('b');
  let previous;
  function reset(message = '') {
    input.value = '';
    if (previous) URL.revokeObjectURL(previous);
    previous = null;
    photo.removeAttribute('src');
    photo.hidden = remove.hidden = true;
    label.textContent = 'Add a profile photo';
    error.textContent = message;
  }
  remove.addEventListener('click', () => {
    reset();
    input.focus();
  });
  input.addEventListener('change', () => {
    const file = input.files[0];
    if (!file) return reset();
    if (file.size > 5242880) return reset('Choose a photo up to 5 MB.');
    if (!/^image\/(jpeg|png|webp|gif)$/.test(file.type)) return reset('Use a JPG, PNG, WebP or GIF.');
    if (previous) URL.revokeObjectURL(previous);
    previous = URL.createObjectURL(file);
    photo.onload = () => {
      if (photo.naturalWidth * photo.naturalHeight > 20000000) return reset('Use a photo up to 20 megapixels.');
      error.textContent = '';
      photo.hidden = remove.hidden = false;
      label.textContent = 'Change photo';
    };
    photo.onerror = () => reset('This image could not be read.');
    photo.src = previous;
  });
}
