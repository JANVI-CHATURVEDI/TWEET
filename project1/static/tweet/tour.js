(() => {
  const tour = document.querySelector('.tour');
  if (!tour) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  function move(node, frames, duration) {
    if (!reduce.matches && node.animate) node.animate(frames, { duration, easing: 'ease-out' });
  }

  // With scripting disabled the face of each card still links to a real destination.
  for (const card of tour.querySelectorAll('.tour-step')) {
    const front = card.querySelector('.step-front');
    const back = card.querySelector('.step-back');
    const link = front.querySelector('.flip-step');
    const open = document.createElement('button');
    open.type = 'button';
    for (const attr of ['class', 'aria-label', 'aria-controls']) open.setAttribute(attr, link.getAttribute(attr));
    open.append(...link.childNodes);
    link.replaceWith(open);
    const close = tour.querySelector('#close-demo').content.firstElementChild.cloneNode(true);
    back.append(close);

    function flip(show, keyboard = true) {
      front.hidden = show;
      back.hidden = !show;
      card.classList.toggle('is-open', show);
      const target = show ? (keyboard ? back.querySelector('button,textarea') : close) : open;
      target.focus({ preventScroll: true });
      move(card, { transform: [`perspective(900px) rotateY(${show ? -65 : 65}deg)`, 'perspective(900px) rotateY(4deg)', 'none'] }, 370);
    }
    front.addEventListener('click', event => flip(true, !event.detail));
    close.addEventListener('click', () => flip(false));
    back.addEventListener('keydown', event => {
      if (event.key === 'Escape') flip(false);
    });
  }

  const topics = tour.querySelectorAll('.topic-choices button');
  const examples = tour.querySelectorAll('.topic-preview p');
  const explore = tour.querySelector('#topic-demo .demo-link');
  topics.forEach((button, index) => button.addEventListener('click', () => {
    topics.forEach((item, i) => {
      item.setAttribute('aria-pressed', String(i === index));
      examples[i].hidden = i !== index;
    });
    const topic = button.textContent;
    explore.setAttribute('href', explore.pathname + '?' + new URLSearchParams({ q: topic }));
    explore.firstChild.textContent = 'Explore ' + topic + ' ';
    move(examples[index], { opacity: [.3,1], translate: ['0 6px','0 0'] }, 230);
  }));

  const draft = tour.querySelector('#sample-draft');
  const copy = tour.querySelector('.copy-draft');
  const status = tour.querySelector('.copy-result');
  draft.addEventListener('input', () => {
    tour.querySelector('.draft-info output').value = draft.value.length + ' / 280';
    copy.disabled = !draft.value.trim();
    status.textContent = '';
  });
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(draft.value);
      showBriefStatus(status, 'Draft copied!');
    } catch {
      draft.select();
      showBriefStatus(status, 'Use Copy to save the selected text.');
    }
  });

  const like = tour.querySelector('.reaction-sample button');
  like.addEventListener('click', () => {
    const liked = like.getAttribute('aria-pressed') !== 'true';
    like.setAttribute('aria-pressed', String(liked));
    like.querySelector('span').textContent = liked ? '28' : '27';
    move(like.querySelector('.icon'), { transform: ['scale(.7)', 'scale(1.65) rotate(-15deg)', 'scale(1)'] }, 380);
  });

  const guide = document.querySelector('.faq-guide');
  const guideBird = guide.querySelector('.play-bird');
  const questions = [...document.querySelectorAll('.answer-list details')];
  const labels = ['?', '@', '', '✎', '…', '#'];
  const shades = ['#ffe45d', '#ffbbd4', '#71f4ad', '#d7c8ff', '#ffc7a8', '#87dbff'];
  function respond(index) {
    guide.style.setProperty('--bubble', shades[index]);
    guide.querySelector('text').textContent = labels[index];
    guide.querySelector('.bubble-eye').toggleAttribute('hidden', index !== 2);
    move(guide.querySelector('.ask-bubble'), { scale: [.55,1.15,1] }, 380);
    move(guide.querySelector('.bird-wing'), { rotate: ['0deg', '35deg', '-6deg', '24deg', '0deg'] }, 580);
  }
  questions.forEach((item, index) => {
    item.addEventListener('toggle', () => {
      if (!item.open) return;
      for (const other of questions) if (other !== item) other.open = false;
      respond(index);
      move(item.querySelector('p'), { translate: ['0 -7px','0 0'], opacity: [0,1] }, 260);
    });
  });
  guideBird.addEventListener('click', () => {
    const next = (questions.findIndex(item => item.open) + 1) % questions.length;
    questions[next].open = true;
    questions[next].querySelector('summary').focus();
  });
  guideBird.addEventListener('pointerenter', () => {
    move(guideBird, { rotate: ['0deg', '-9deg', '4deg', '0deg'] }, 390);
  });

  // Reveal only when entering the viewport. Content stays readable without JS
  // and never gets hidden again when someone scrolls back or follows a link.
  if (reduce.matches || !window.IntersectionObserver || !Element.prototype.animate) return;
  const stacked = matchMedia('(max-width: 780px)');
  const entrances = new Set();
  function reveal(node, frames, duration, delay = 0) {
    const motion = node.animate(frames, {
      duration, delay, fill: 'backwards', easing: 'cubic-bezier(.2,.8,.25,1)'
    });
    entrances.add(motion);
    motion.onfinish = motion.oncancel = () => entrances.delete(motion);
  }
  const observer = new IntersectionObserver(entries => {
    let cards = 0, answers = 0;
    for (const { target: item, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      observer.unobserve(item);
      if (item.matches('.tour-step')) {
        const delay = cards++ * 95 + (stacked.matches ? 70 : 0);
        if (stacked.matches) {
          // Use the position in the list, even when a single card enters at a time.
          const side = item.matches(':nth-child(even)') ? 1 : -1;
          reveal(item, {
            opacity: [0, 1, 1],
            translate: [`${side * 72}% 14px`, `${side * -5}px 0`, '0 0'],
            rotate: [`${side * 5}deg`, '0deg', '0deg'],
            offset: [0, .8, 1]
          }, 680, delay);
        } else {
          reveal(item, { opacity: [0, 1], translate: ['0 24px', '0 0'] }, 510, delay);
        }
        const circle = item.querySelector('.step-number path');
        reveal(circle, { strokeDasharray: ['1','1'], strokeDashoffset: [1,0] }, 460, delay + 140);
        const eyes = item.querySelector('.look-around');
        const pencil = item.querySelector('.pencil-line');
        const heart = item.querySelector('.floating-heart');
        if (eyes) reveal(eyes, { translate: ['-16px 0', '3px 0', '0 0'] }, 720, delay + 230);
        if (pencil) reveal(pencil, { strokeDasharray: ['1','1'], strokeDashoffset: [1,0] }, 650, delay + 250);
        if (heart) reveal(heart, { scale: [.1, 1.16, 1] }, 520, delay + 260);
      } else if (item.matches('details')) {
        reveal(item, { opacity: [0,1], translate: ['30px 14px','0 0'] }, 530, answers++ * 75);
      } else if (item === guide) {
        reveal(guideBird, { translate: ['-36% 18%', '2% -6%', '0 0'], opacity: [0,1,1] }, 750);
        reveal(item.querySelector('.ask-bubble'), { scale: [.1,1.14,1] }, 530, 350);
        reveal(item.querySelector('.guide-trail'), { clipPath: ['inset(0 100% 0 0)', 'inset(0 0 0 0)'] }, 580);
      } else {
        reveal(item, { opacity: [0,1], translate: ['0 32px','0 0'] }, 570);
        reveal(item.querySelector('em'), { clipPath: ['inset(-25% 105% -40% -10%)','inset(-25% -15% -40% -10%)'] }, 660, 120);
        const line = item.querySelector('path');
        if (line) {
          const length = line.getTotalLength();
          reveal(line, { strokeDasharray: [length,length], strokeDashoffset: [length,0] }, 620, 480);
        }
      }
    }
  });
  document.querySelectorAll('#tour-title,.tour-step,#faq-title,.faq-guide,.answer-list details')
    .forEach(item => observer.observe(item));
  reduce.addEventListener('change', () => {
    if (!reduce.matches) return;
    observer.disconnect();
    entrances.forEach(motion => motion.cancel());
  });
})();
