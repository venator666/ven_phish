// Runs on every mirrored page: guarantees one session per visit and exposes it.
(async () => {
    try {
        const res = await fetch('/api/session', { method: 'POST' });
        const json = await res.json();
        if (json && json.session_id) {
            window.CPS_SESSION_ID = json.session_id;
            document.querySelectorAll('a.cps-order-btn').forEach((a) => {
                try {
                    const url = new URL(a.href, location.origin);
                    url.searchParams.set('session_id', json.session_id);
                    a.href = url.pathname + url.search;
                } catch (e) { /* keep original href */ }
            });
        }
    } catch (e) {
        console.warn('boot session error', e);
    }
})();
