/**
 * api.js — helper fetch avec JWT pour Sentio
 * Utilisation : api('/auth/me')  ou  api('/api/stats/kpis')
 */

async function api(endpoint, options = {}) {
    const token = localStorage.getItem('sentio_token');
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (token) headers['Authorization'] = 'Bearer ' + token;

    const res = await fetch(endpoint, { ...options, headers });

    if (res.status === 401) {
        // Tenter un refresh
        const refreshed = await tryRefresh();
        if (refreshed) return api(endpoint, options);
        logout();
        throw new Error('Session expirée');
    }

    if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error || `Erreur ${res.status}`);
    }

    return res.json();
}

async function tryRefresh() {
    const refresh = localStorage.getItem('sentio_refresh');
    if (!refresh) return false;
    try {
        const res = await fetch('/auth/refresh', {
            method: 'POST',
            headers: { 'Authorization': 'Bearer ' + refresh, 'Content-Type': 'application/json' }
        });
        if (!res.ok) return false;
        const data = await res.json();
        localStorage.setItem('sentio_token', data.access_token);
        return true;
    } catch { return false; }
}

function logout() {
    localStorage.removeItem('sentio_token');
    localStorage.removeItem('sentio_refresh');
    // Efface aussi le cookie JWT côté serveur, puis retour au login
    fetch('/auth/logout', { method: 'POST' })
        .finally(() => { window.location.href = '/login'; });
}
