// Both the Space and the standalone viewer can run with storage blocked.
(() => {
  const root = document.documentElement;
  const apply = (value) => {
    root.dataset.theme = value === 'light' ? 'light' : 'dark';
    const label = document.getElementById('themeLabel');
    if (label) label.textContent = root.dataset.theme === 'dark' ? 'Dark' : 'Light';
  };
  let theme;
  try { theme = localStorage.getItem('smc-theme'); } catch {}
  apply(theme);
  addEventListener('storage', e => { if (e.key === 'smc-theme') apply(e.newValue); });
  addEventListener('DOMContentLoaded', () => {
    apply(root.dataset.theme);
    document.getElementById('theme')?.addEventListener('click', () => {
      apply(root.dataset.theme === 'dark' ? 'light' : 'dark');
      try { localStorage.setItem('smc-theme', root.dataset.theme); } catch {}
      const frame = document.getElementById('replay');
      if (frame?.contentDocument) frame.contentDocument.documentElement.dataset.theme = root.dataset.theme;
    });
  });
})();
