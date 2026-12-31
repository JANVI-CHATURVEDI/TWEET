// Keep the normal grid as the fallback. Compare reuses the two loaded images.
for (const grid of document.querySelectorAll('.media-grid')) {
  const photos = grid.querySelectorAll('img.media');
  if (photos.length !== 2) continue;
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'compare-toggle';
  toggle.textContent = 'Compare photos';
  toggle.setAttribute('aria-pressed', 'false');
  const slider = document.createElement('input');
  slider.type = 'range';
  slider.setAttribute('aria-label', 'Reveal the first photo');
  slider.value = '50';
  const handle = document.createElement('span');
  handle.className = 'compare-line';
  handle.setAttribute('aria-hidden', 'true');
  slider.oninput = () => grid.style.setProperty('--split', slider.value + '%');
  toggle.onclick = () => {
    const enabled = grid.classList.toggle('comparing');
    toggle.setAttribute('aria-pressed', String(enabled));
    toggle.textContent = enabled ? 'Back to grid' : 'Compare photos';
    for (const photo of photos) photo.inert = enabled;
    if (enabled) {
      grid.append(slider, handle);
      slider.focus({preventScroll: true});
    } else {
      slider.remove();
      handle.remove();
    }
  };
  grid.after(toggle);
}
