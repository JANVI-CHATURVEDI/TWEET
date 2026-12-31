function dismissNotice(element) {
  setTimeout(() => element.remove(), 1000);
}

function showBriefStatus(container, text) {
  const message = document.createElement('span');
  message.textContent = text;
  container.replaceChildren(message);
  dismissNotice(message);
}

document.querySelectorAll('.flashes').forEach(dismissNotice);

for (const image of document.querySelectorAll('img.avatar[data-initial]')) {
  function showInitial() {
    const fallback = document.createElement('span');
    fallback.className = image.className;
    fallback.classList.add('initials');
    fallback.setAttribute('aria-hidden', 'true');
    fallback.textContent = image.dataset.initial;
    image.replaceWith(fallback);
  }
  image.addEventListener('error', showInitial, {once: true});
  if (image.complete && !image.naturalWidth) showInitial();
}

// Two-state adaptation of 21st's Theme Toggle by serayudigital.
const root = document.documentElement;
const themeButton = document.querySelector(".theme-switch");

function displayTheme(dark) {
  root.dataset.theme = dark ? "dark" : "light";
  themeButton.setAttribute("aria-pressed", String(dark));
  themeButton.title = dark ? "Switch to light mode" : "Switch to dark mode";
}

displayTheme(root.dataset.theme === "dark");
themeButton.addEventListener("click", () => {
  displayTheme(root.dataset.theme !== "dark");
  try {
    localStorage.setItem("tweet-theme", root.dataset.theme);
  } catch {}
});
window.addEventListener("storage", event => {
  if (event.key === "tweet-theme") displayTheme(event.newValue === "dark");
});

const menuButton = document.querySelector(".menu-switch");
const nav = document.querySelector("#navigation");
function toggleMenu(open) {
  menuButton.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
}

if (menuButton && nav) {
  const compact = matchMedia("(max-width: 440px)");
  const controls = themeButton.parentElement;
  const appearance = document.createElement("div");
  appearance.className = "menu-appearance";
  appearance.textContent = "Appearance";

  function placeTheme() {
    if (compact.matches) {
      nav.prepend(appearance);
      appearance.append(themeButton);
    } else {
      controls.prepend(themeButton);
      appearance.remove();
    }
  }
  placeTheme();
  compact.addEventListener("change", placeTheme);
  menuButton.addEventListener("click", event => {
    const open = !nav.classList.contains("open");
    toggleMenu(open);
    if (open && !event.detail) nav.querySelector("a,button")?.focus({preventScroll: true});
  });
}
document.addEventListener("click", event => {
  if (menuButton && !menuButton.contains(event.target) && !themeButton.contains(event.target)) toggleMenu(false);
  for (const menu of document.querySelectorAll(".options[open]")) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});
document.addEventListener("keydown", event => {
  if (event.key !== "Escape") return;
  if (nav?.classList.contains("open")) {
    toggleMenu(false);
    menuButton.focus();
  }
  for (const menu of document.querySelectorAll(".options[open]")) {
    menu.open = false;
    menu.querySelector("summary").focus();
  }
});

for (const upload of document.querySelectorAll(".upload")) {
  const input = upload.querySelector('input[type="file"]');
  const preview = upload.querySelector("img");
  const original = preview.getAttribute("src");
  let temporary;
  input.addEventListener("change", () => {
    if (temporary) URL.revokeObjectURL(temporary);
    temporary = input.files.length ? URL.createObjectURL(input.files[0]) : null;
    preview.hidden = !temporary && !original;
    if (!preview.hidden) preview.src = temporary || original;
  });
}

const counter = document.querySelector("[data-counter]");
if (counter) {
  const field = document.getElementById(counter.dataset.counter);
  const update = () => counter.textContent = field.value.length + " / " + field.maxLength;
  field.addEventListener("input", update);
  update();
}
