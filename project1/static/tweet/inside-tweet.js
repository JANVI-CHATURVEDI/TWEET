(() => {
  const section = document.getElementById('features');
  const picker = section.querySelector('.feature-picker');
  const tabs = [...picker.querySelectorAll('button')];
  const panels = tabs.map(tab => document.getElementById(tab.getAttribute('aria-controls')));
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');

  function animate(element, frames, duration = 440) {
    if (!reduce.matches && element.animate) {
      element.animate(frames, {duration, easing: 'cubic-bezier(.2,.8,.25,1)'});
    }
  }

  function arrive(panel) {
    animate(panel.querySelector('.scene-copy'), {opacity: [0,1], translate: ['0 12px','0 0']});
    animate(panel.querySelector('.scene-art'), {
      opacity: [0,1,1], transform: ['translateY(18px) rotate(-6deg) scale(.9)','rotate(1deg) scale(1.015)','none']
    }, 580);
  }

  let selected = 0;
  function activate(index) {
    panels.forEach((panel, i) => {
      panel.hidden = i !== index;
      tabs[i].tabIndex = i === index ? 0 : -1;
      tabs[i].setAttribute('aria-selected', String(i === index));
    });
    if (index !== selected) arrive(panels[index]);
    selected = index;
  }

  picker.setAttribute('role', 'tablist');
  tabs.forEach((tab, index) => {
    tab.id = panels[index].id + '-tab';
    tab.setAttribute('role', 'tab');
    panels[index].setAttribute('role', 'tabpanel');
    panels[index].setAttribute('aria-labelledby', tab.id);
    tab.addEventListener('click', () => activate(index));
  });
  picker.addEventListener('keydown', event => {
    const next = {ArrowRight: selected + 1, ArrowLeft: selected - 1, Home: 0, End: tabs.length - 1}[event.key];
    if (next === undefined) return;
    event.preventDefault();
    activate((next + tabs.length) % tabs.length);
    tabs[selected].focus();
  });
  activate(0);
  picker.hidden = false;
  section.querySelectorAll('.scene [hidden]:is(button,input)').forEach(control => control.hidden = false);

  const slider = section.querySelector('.light-table input');
  function compare() {
    slider.parentElement.style.setProperty('--split', slider.value + '%');
    slider.setAttribute('aria-valuetext', slider.value + '% dawn, ' + (100 - slider.value) + '% dusk');
  }
  compare();
  slider.addEventListener('input', compare);

  const react = section.querySelector('.relate-demo');
  react.addEventListener('click', () => {
    const liked = react.getAttribute('aria-pressed') !== 'true';
    react.setAttribute('aria-pressed', String(liked));
    react.querySelector('span').textContent = liked ? 'You relate' : 'I relate';
    animate(react.querySelector('svg'), {scale: [1,1.55,1]}, 330);
  });

  const series = section.querySelector('.series-print');
  const chapters = [
    ['palms', series.querySelector('p').textContent, 'Palm trees in the Los Angeles sunset'],
    ['coast', 'Day 12 · The sun sets later in Italy.', 'Italian village by the sea'],
    ['pup', 'Day 30 · My new sunset buddy.', 'Puppy wearing sunglasses']
  ];
  let chapter = 0;
  series.querySelector('button').addEventListener('click', () => {
    chapter = (chapter + 1) % chapters.length;
    const [image, text, alt] = chapters[chapter];
    const photo = series.querySelector('.series-photo');
    photo.className = 'series-photo snapshot ' + image;
    photo.setAttribute('aria-label', alt);
    series.querySelector('p').textContent = text;
    series.querySelector('button').firstChild.textContent = chapter === chapters.length - 1 ? 'Start over ' : 'Next update ';
    animate(photo, {opacity: [.25,1], translate: ['8px 0','0 0']}, 300);
  });

  function swapPreview(selector, front, back, returnLabel) {
    const card = section.querySelector(selector);
    const first = card.querySelector(front);
    const second = card.querySelector(back);
    const button = card.querySelector('button');
    const label = button.textContent;
    button.addEventListener('click', () => {
      first.hidden = second.hidden;
      second.hidden = !first.hidden;
      button.textContent = first.hidden ? returnLabel : label;
      animate(first.hidden ? second : first, {opacity: [.1,1], translate: ['0 6px','0 0']}, 300);
    });
  }
  swapPreview('.studio-print', 'img', 'pre', 'View artwork');
  swapPreview('.prompt-print', 'div', '.pair-preview', 'Today’s spark');
  swapPreview('.mood-print', '.board-preview', '.chat-preview', 'See shared board');

  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      arrive(panels[selected]);
    }, {threshold: .18});
    observer.observe(section);
  }

  const hero = document.querySelector('.hero');
  const portraits = hero.querySelectorAll('.orb');
  function drift(x, y) {
    portraits.forEach((orb, i) => {
      const depth = i % 3 ? -10 : 15;
      orb.style.transform = 'translate(' + x * depth + 'px,' + y * depth + 'px)';
    });
  }
  hero.addEventListener('pointermove', event => {
    if (event.pointerType !== 'mouse' || reduce.matches) return;
    const box = hero.getBoundingClientRect();
    drift(event.clientX / box.width - .5, (event.clientY - box.top) / box.height - .5);
  });
  hero.addEventListener('pointerleave', () => drift(0,0));
})();
