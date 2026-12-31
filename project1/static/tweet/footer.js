(() => {
  const footer = document.querySelector('.play-footer');
  if (!footer || !Element.prototype.animate) return;

  const stage = footer.querySelector('.play-stage');
  const bird = stage.querySelector('.play-bird');
  const wing = bird.querySelector('.bird-wing');
  const eyes = bird.querySelector('.bird-eyes');
  const letters = stage.querySelectorAll('.play-word > :is(use,path)');
  const stickers = [...stage.querySelectorAll('.decal')];
  const shuffle = footer.querySelector('.shuffle');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const colors = ['#ffe45d', '#ff97bf', '#77ffc8', '#bdabff', '#fffdf4'];
  shuffle.hidden = footer.querySelector('.play-hint').hidden = false;

  function animate(node, frames, duration, delay = 0) {
    if (reduced.matches) return;
    node.getAnimations().forEach(motion => motion.cancel());
    node.animate(frames, { duration, delay, easing: 'ease-in-out' });
  }

  function burst(origin) {
    if (reduced.matches || stage.querySelectorAll('.play-confetti').length > 32) return;
    const box = stage.getBoundingClientRect();
    const target = origin.getBoundingClientRect();
    const distance = Math.min(box.width * .21, 235);
    for (let i = 0; i < 16; i++) {
      const bit = document.createElement('i');
      bit.className = 'play-confetti';
      bit.style.background = colors[i % colors.length];
      bit.style.borderRadius = i % 3 ? '15%' : '50%';
      bit.style.left = target.left - box.left + target.width / 2 + 'px';
      bit.style.top = target.top - box.top + target.height / 2 + 'px';
      stage.append(bit);
      const dx = Math.cos(i * Math.PI / 8) * distance * (.5 + Math.random() * .5);
      const dy = -distance * (.25 + Math.random() * .65);
      const flight = bit.animate([
        { transform: 'scale(.3)' },
        { transform: `translate(${dx * .7}px,${dy}px) rotate(180deg)`, offset: .42, opacity: 1 },
        { transform: `translate(${dx}px,${distance * .5}px) rotate(410deg)`, opacity: 0 }
      ], { duration: 560 + Math.random() * 400, easing: 'ease-out' });
      flight.onfinish = flight.oncancel = () => bit.remove();
    }
  }

  function wave() {
    animate(wing, { rotate: ['0deg', '32deg', '-5deg', '34deg', '0deg'] }, 720);
  }
  function bounce(letter, delay = 0) {
    animate(letter, { translate: ['0 0', '0 -16px', '0 3px', '0 0'] }, 450, delay);
  }
  letters.forEach(letter => letter.addEventListener('pointerenter', () => bounce(letter)));
  bird.addEventListener('pointerenter', wave);
  bird.addEventListener('click', () => {
    if (reduced.matches) return bird.classList.toggle('wink');
    wave();
    burst(bird);
    animate(bird, { transform: ['none', 'scale(1.1,.82)', 'translateY(-40%) rotate(12deg)',
      'translateY(-31%) rotate(-9deg)', 'scale(1.08,.9)', 'none'] }, 740);
    letters.forEach((letter, i) => bounce(letter, 460 + Math.abs(i - 2) * 75));
  });

  footer.addEventListener('pointermove', event => {
    if (reduced.matches || event.pointerType === 'touch') return;
    const box = bird.getBoundingClientRect();
    const x = event.clientX - box.left - box.width * .65;
    const y = event.clientY - box.top - box.height * .36;
    const scale = 1 / Math.max(90, Math.hypot(x, y));
    eyes.setAttribute('transform', `translate(${x * scale * 6 - 3} ${y * scale * 9 - 3})`);
  });
  footer.addEventListener('pointerleave', () => eyes.removeAttribute('transform'));

  // Simulate a short throw with friction and rebounds, then store percentage
  // positions so the composition survives window and orientation changes.
  let active = null;
  const throws = new Map();
  function stop(piece) {
    cancelAnimationFrame(throws.get(piece));
    throws.delete(piece);
  }
  function place(piece, x, y) {
    const w = stage.clientWidth;
    const h = stage.clientHeight;
    const rx = piece.offsetWidth * .52;
    const ry = piece.offsetHeight * .52;
    const left = clamp(x, rx, w - rx);
    const top = clamp(y, ry, h - ry);
    piece.style.left = left / w * 100 + '%';
    piece.style.top = top / h * 100 + '%';
    return { left, top };
  }
  function toss(piece, vx, vy) {
    stop(piece);
    if (reduced.matches) return;
    let x = piece.offsetLeft;
    let y = piece.offsetTop;
    let last = performance.now();
    function frame(now) {
      const dt = clamp(now - last, 1, 32);
      last = now;
      x += vx * dt;
      y += vy * dt;
      const { left, top } = place(piece, x, y);
      if (x !== left) vx *= -.58;
      if (y !== top) vy *= -.58;
      x = left;
      y = top;
      const friction = Math.exp(-dt / 235);
      vx *= friction;
      vy *= friction;
      if (Math.hypot(vx, vy) > .02) throws.set(piece, requestAnimationFrame(frame));
      else throws.delete(piece);
    }
    throws.set(piece, requestAnimationFrame(frame));
  }

  for (const piece of stickers) {
    let dragged = false;
    piece.addEventListener('pointerdown', event => {
      if (active || event.button !== 0) return;
      stop(piece);
      piece.getAnimations().forEach(motion => motion.cancel());
      piece.setPointerCapture(event.pointerId);
      stickers.forEach(other => other.style.zIndex = other === piece ? 3 : 1);
      dragged = false;
      active = { id: event.pointerId, x: event.clientX, y: event.clientY, left: piece.offsetLeft,
        top: piece.offsetTop, lastX: event.clientX, lastY: event.clientY, time: event.timeStamp, vx: 0, vy: 0 };
    });
    piece.addEventListener('pointermove', event => {
      if (event.pointerId !== active?.id || !piece.hasPointerCapture(event.pointerId)) return;
      const dx = event.clientX - active.x;
      const dy = event.clientY - active.y;
      if (!dragged && Math.hypot(dx, dy) < 5) return;
      dragged = true;
      const dt = Math.max(8, event.timeStamp - active.time);
      active.vx = clamp((event.clientX - active.lastX) / dt, -2.8, 2.8);
      active.vy = clamp((event.clientY - active.lastY) / dt, -2.8, 2.8);
      active.lastX = event.clientX;
      active.lastY = event.clientY;
      active.time = event.timeStamp;
      place(piece, active.left + dx, active.top + dy);
    });
    piece.addEventListener('lostpointercapture', event => {
      if (event.pointerId !== active?.id) return;
      if (dragged && event.timeStamp - active.time < 90) toss(piece, active.vx, active.vy);
      active = null;
    });
    piece.addEventListener('click', event => {
      if (dragged && event.detail) return;
      if (reduced.matches) return piece.classList.toggle('flipped');
      burst(piece);
      animate(piece, { transform: ['none', 'translateY(-50%) rotate(165deg)', 'rotate(360deg)'] }, 620);
    });
  }

  let round = 0;
  shuffle.addEventListener('click', () => {
    if (active) return;
    round = (round + 1) % stickers.length;
    const slots = [[.16,.30], [.34,.78], [.67,.35], [.87,.74]];
    stickers.forEach((piece, i) => {
      stop(piece);
      const before = piece.getBoundingClientRect();
      piece.getAnimations().forEach(motion => motion.cancel());
      const [x,y] = slots[(round + i) % slots.length];
      place(piece, x * stage.clientWidth, y * stage.clientHeight);
      const after = piece.getBoundingClientRect();
      const dx = before.left - after.left;
      const dy = before.top - after.top;
      animate(piece, [
        { transform: `translate(${dx}px,${dy}px)` },
        { transform: `translate(${dx * .45}px,${dy * .5 - after.height}px) rotate(195deg)` },
        { transform: 'rotate(360deg)' }
      ], 640 + i * 60);
    });
    wave();
  });
  reduced.addEventListener('change', () => {
    for (const piece of stickers) stop(piece);
    eyes.removeAttribute('transform');
    if (reduced.matches) stage.getAnimations({ subtree: true }).forEach(animation => animation.cancel());
  });
  if ('IntersectionObserver' in window) {
    const reveal = new IntersectionObserver(entries => {
      if (!entries[0].isIntersecting) return;
      reveal.disconnect();
      wave();
      letters.forEach((letter, i) => bounce(letter, 85 * i));
      animate(footer.querySelector('.play-top'), {
        opacity: [0,1], translate: ['0 24px','0 0']
      }, 460);
      stickers.forEach((piece, i) => animate(piece, { transform: [
        'translateY(-85%) rotate(-24deg) scale(.1)', 'scale(1.06)', 'translateY(-12%)', 'none'
      ] }, 640, 75 * i));
    }, { threshold: .15 });
    reveal.observe(stage);
  }
  footer.querySelector('.play-up').addEventListener('click', event => {
    event.preventDefault();
    document.querySelector('.site-header .brand').focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: reduced.matches ? 'instant' : 'smooth' });
  });
})();
