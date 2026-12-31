(() => {
  const showcase = document.querySelector('.showcase');
  if (!showcase || !window.ResizeObserver || !window.IntersectionObserver) return;

  const fan = showcase.querySelector('.fan');
  fan.tabIndex = 0;
  fan.setAttribute('role', 'group');
  fan.setAttribute('aria-label', 'Example tweets. Use the arrow keys to browse and Space to pause or play.');
  fan.setAttribute('aria-keyshortcuts', 'ArrowLeft ArrowRight Space');
  const originals = [...fan.children];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const wrap = (n, length) => ((n % length) + length) % length;
  let cards = originals.slice();
  let position = 2; // Start with the dog in the middle.
  let stride, height, radius, edge;
  let frame, lastTime, lastScroll, boost = 0;
  let visible = false, paused = reduce.matches, hovering = false;
  let drag = null, target = null, resumeAt = 0;

  showcase.classList.add('is-moving');

  // Each card follows the same arc. Recycle it only after it clears the viewport.
  function paint() {
    const half = cards.length / 2;
    cards.forEach((card, i) => {
      const x = (wrap(i - position + half, cards.length) - half) * stride;
      if (Math.abs(x) > edge) {
        card.style.transform = 'translate3d(-150vw,0,0)';
        return;
      }
      const t = x / radius;
      const y = t * t * height * .215;
      card.style.transform = `translate3d(${x}px,${y}px,0) rotate(${t * 9}deg)`;
    });
  }

  function measure() {
    const width = originals[0].offsetWidth;
    if (!width) return;
    height = originals[0].offsetHeight;
    stride = width + Math.max(width * .11, height * .075);
    radius = Math.max(showcase.clientWidth * .41, stride * 1.55);
    edge = showcase.clientWidth / 2 + width * .85;
    // Extra copies are decorative. Assistive technology gets each post once.
    const sets = Math.ceil(2 * edge / (stride * originals.length));
    while (cards.length < sets * originals.length) {
      for (const sample of originals) {
        const copy = sample.cloneNode(true);
        copy.setAttribute('aria-hidden', 'true');
        fan.append(copy);
        cards.push(copy);
      }
    }
    paint();
  }

  function tick(now) {
    frame = null;
    const elapsed = Math.min(50, Math.max(0, now - lastTime));
    lastTime = now;
    const distance = Math.min(95, Math.abs(window.scrollY - lastScroll));
    lastScroll = window.scrollY;
    if (target !== null) {
      position += (target - position) * (1 - Math.exp(-elapsed / 95));
      if (Math.abs(target - position) < .001) {
        position = target;
        target = null;
      }
    } else if (now >= resumeAt) {
      // A scroll gives the fan a small push, then it coasts back to cruising speed.
      boost = Math.min(.65, boost + distance / 1450);
      const decay = Math.exp(-elapsed / 340);
      position += elapsed / 5400 + boost * (1 - decay);
      boost *= decay;
    }
    paint();
    if (target !== null || (!paused && !hovering)) frame = requestAnimationFrame(tick);
  }

  function schedule() {
    const moving = target !== null || (!paused && !hovering);
    if (!visible || document.hidden || drag || !moving) {
      cancelAnimationFrame(frame);
      frame = null;
      boost = 0;
    } else if (!frame) {
      lastTime = performance.now();
      lastScroll = window.scrollY;
      frame = requestAnimationFrame(tick);
    }
  }

  function setPaused(value) {
    paused = value;
    target = null;
    resumeAt = 0;
    schedule();
  }

  function settle(at) {
    boost = 0;
    resumeAt = performance.now() + 2400;
    if (reduce.matches) {
      position = at;
      paint();
    } else {
      target = at;
    }
    schedule();
  }

  fan.addEventListener('keydown', event => {
    if (event.key === ' ') {
      event.preventDefault();
      setPaused(!paused);
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      const current = target ?? position;
      setPaused(true);
      settle(event.key === 'ArrowLeft' ? Math.ceil(current) - 1 : Math.floor(current) + 1);
    }
  });

  fan.addEventListener('pointerup', event => {
    if (event.pointerType !== 'mouse' && event.pointerId === drag?.id &&
        Math.abs(event.clientX - drag.start) < 5) setPaused(!paused);
  });
  fan.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    target = null;
    drag = { id: event.pointerId, start: event.clientX, origin: position, time: event.timeStamp };
    fan.setPointerCapture(event.pointerId);
    fan.classList.add('is-dragging');
    schedule();
  });
  fan.addEventListener('pointermove', event => {
    if (event.pointerId === drag?.id) {
      position = drag.origin + (drag.start - event.clientX) / stride;
      paint();
    } else if (event.pointerType === 'mouse') {
      hovering = !!event.target.closest('.sample');
      schedule();
    }
  });
  fan.addEventListener('lostpointercapture', event => {
    if (drag?.id !== event.pointerId) return;
    const delta = position - drag.origin;
    const velocity = delta / Math.max(80, event.timeStamp - drag.time);
    drag = null;
    fan.classList.remove('is-dragging');
    if (Math.abs(delta) > .025) {
      settle(Math.round(position + Math.max(-1.5, Math.min(1.5, velocity * 130))));
    } else {
      schedule();
    }
  });
  fan.addEventListener('pointerleave', () => {
    hovering = false;
    schedule();
  });
  reduce.addEventListener('change', () => setPaused(reduce.matches));
  document.addEventListener('visibilitychange', schedule);
  let firstAppearance = true;
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible && firstAppearance && !reduce.matches && fan.animate) {
      firstAppearance = false;
      fan.animate({ opacity: [0,1,1], translate: ['0 48px','0 -3px','0 0'] },
        { duration: 730, easing: 'cubic-bezier(.24,.72,.32,1)' });
    }
    schedule();
  });
  observer.observe(showcase);
  const resize = new ResizeObserver(measure);
  resize.observe(showcase);
  resize.observe(originals[0]);
  measure();
  setPaused(paused);
})();
