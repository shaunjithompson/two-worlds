// Follow page: copy buttons. data-copy holds the text, or "#id" of the element whose text to copy.
document.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const v = b.dataset.copy;
  const t = v.startsWith('#') ? document.querySelector(v).textContent.trim() : v;
  const label = b.dataset.label || (b.dataset.label = b.textContent);
  try { await navigator.clipboard.writeText(t); b.textContent = 'Copied'; }
  catch { b.textContent = 'Press ⌘C / Ctrl+C'; const r = document.createRange(); if (v.startsWith('#')) { r.selectNodeContents(document.querySelector(v)); getSelection().removeAllRanges(); getSelection().addRange(r); } }
  const s = document.getElementById('copy-status'); if (s) s.textContent = b.textContent;
  setTimeout(() => { b.textContent = label; }, 2000);
});
