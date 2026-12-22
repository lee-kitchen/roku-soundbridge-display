// Loaded in <head> so the page is drawn in the right colours from the start. Choices are kept in this browser.
(() => {
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const stored = k => { try { return localStorage.getItem(k) || ''; } catch { return ''; } };
  const store = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private browsing */ } };
  let theme = stored('theme');
  let logos = stored('logos');
  const apply = () => {
    root.dataset.theme = theme || (system.matches ? 'dark' : 'light');
    root.classList.toggle('duo', logos !== 'full');     // two-tone unless switched off
  };
  apply();
  system.addEventListener('change', apply);
  addEventListener('DOMContentLoaded', () => {
    const pick = document.getElementById('theme');
    const duo = document.getElementById('duo');
    pick.value = theme;
    duo.checked = logos !== 'full';
    pick.onchange = () => { theme = pick.value; store('theme', theme); apply(); };
    duo.onchange = () => { logos = duo.checked ? 'duo' : 'full'; store('logos', logos); apply(); };
  });
})();
