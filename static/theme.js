/* Dark/light theme switch shared by the dashboard pages.
   The initial data-theme attribute is set by an inline script in <head> so the
   page never flashes the wrong theme; this file only handles toggling. */
(function () {
    var KEY = 'cps-theme';
    var root = document.documentElement;

    function apply(theme) {
        root.setAttribute('data-theme', theme);
        document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
            var dark = theme !== 'light';
            btn.setAttribute('aria-pressed', String(!dark));
            btn.title = dark ? 'Ganti ke tema terang' : 'Ganti ke tema gelap';
            var label = btn.querySelector('[data-theme-label]');
            if (label) label.textContent = dark ? 'Light' : 'Dark';
        });
    }

    document.addEventListener('click', function (e) {
        var btn = e.target.closest('[data-theme-toggle]');
        if (!btn) return;
        var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        try { localStorage.setItem(KEY, next); } catch (err) { /* storage disabled */ }
        apply(next);
    });

    apply(root.getAttribute('data-theme') || 'dark');
})();
