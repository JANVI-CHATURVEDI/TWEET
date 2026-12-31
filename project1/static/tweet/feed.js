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
