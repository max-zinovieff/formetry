(() => {
  const storageKey = 'formetry-theme';
  const root = document.documentElement;
  let preference = 'system';

  try {
    const saved = localStorage.getItem(storageKey);
    if (saved === 'dark' || saved === 'light') preference = saved;
  } catch {
    // System appearance still works when storage is unavailable.
  }

  function applyTheme() {
    if (preference === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', preference);
  }

  // This script runs in the document head, before styles are loaded.
  applyTheme();

  document.addEventListener('DOMContentLoaded', () => {
    const selector = document.querySelector('#theme-select');
    if (!selector) return;
    selector.value = preference;
    selector.closest('.appearance').hidden = false;
    selector.addEventListener('change', () => {
      preference = selector.value;
      applyTheme();
      try {
        if (preference === 'system') localStorage.removeItem(storageKey);
        else localStorage.setItem(storageKey, preference);
      } catch {
        // Keep the selected appearance for this page.
      }
    });
  });
})();
