(function () {
  try {
    var theme = localStorage.getItem('lp-theme') === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = theme;
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute('content', theme === 'light' ? '#f6f6f3' : '#121210');
    }
  } catch (_err) {
    document.documentElement.dataset.theme = 'dark';
  }
})();
