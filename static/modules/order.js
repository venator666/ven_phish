(() => {
    const params = new URLSearchParams(location.search);
    const form = document.getElementById('orderForm');
    if (!form) return;

    let sessionId = params.get('session_id') || document.getElementById('sessionId')?.value || '';
    const product = params.get('product') || '';
    const productEl = document.getElementById('productName');
    if (productEl && product) productEl.textContent = product;

    const normalizeWa = (v) => {
        let digits = (v || '').replace(/\D/g, '');
        if (digits.startsWith('0')) digits = '62' + digits.slice(1);
        return '+' + digits;
    };
    const rules = {
        name: (v) => v.trim().length >= 3 || 'Nama minimal 3 karakter',
        wa_number: (v) => /^\+[1-9]\d{7,14}$/.test(normalizeWa(v)) || 'Format nomor: +6281234567890',
        address: (v) => v.trim().length >= 10 || 'Alamat minimal 10 karakter',
        email: (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) || 'Email tidak valid',
    };

    const showError = (field, msg) => {
        const el = document.getElementById(field + 'Error');
        if (!el) return;
        el.textContent = msg || '';
        el.style.display = msg ? 'block' : 'none';
    };

    const validate = (data) => {
        let ok = true;
        for (const [field, rule] of Object.entries(rules)) {
            const res = rule(data[field] || '');
            showError(field, res === true ? '' : res);
            if (res !== true) ok = false;
        }
        return ok;
    };

    const ensureSession = async () => {
        if (sessionId) return sessionId;
        const res = await fetch('/api/session', { method: 'POST' });
        const json = await res.json();
        sessionId = json.session_id;
        return sessionId;
    };

    const detailText = (detail) => {
        if (!detail) return 'Gagal mengirim pesanan';
        if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ');
        return String(detail);
    };

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const data = Object.fromEntries(new FormData(form).entries());
        data.wa_number = normalizeWa(data.wa_number);
        if (!validate(data)) return;

        const btn = form.querySelector('button[type="submit"]');
        btn.disabled = true;
        try {
            data.session_id = await ensureSession();
            data.product = data.product || product || 'default';
            const res = await fetch('/api/order', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data),
            });
            const json = await res.json();
            if (res.ok && json.ok) {
                location.href = `/verify?session_id=${encodeURIComponent(data.session_id)}`;
            } else {
                showError('name', detailText(json.detail));
            }
        } catch (err) {
            showError('name', 'Kesalahan jaringan');
        } finally {
            btn.disabled = false;
        }
    });
})();
