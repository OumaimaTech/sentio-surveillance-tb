/* anomalies.js — Sentio (version simplifiée, langage médecin)
   Repère les mois où le nombre de cas s'écarte nettement de la normale.
   Aucune terminologie statistique exposée à l'utilisateur. */

const NAVY = '#1A3C6E', TEAL = '#329D9C', RED = '#e74c3c', GREEN = '#2ECC71', ORANGE = '#f39c12';
let _charts = {};

// ── Utilitaires ───────────────────────────────────────────────────────────────
function mkChart(id, cfg) {
    if (_charts[id]) { _charts[id].destroy(); delete _charts[id]; }
    const el = document.getElementById(id);
    if (!el) return;
    _charts[id] = new Chart(el, cfg);
}

function baseOpts(extra) {
    return Object.assign({
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'top', labels: { font: { family: 'Montserrat', size: 11 }, boxWidth: 12, padding: 14 } } },
        scales: {
            x: { grid: { color: 'rgba(0,0,0,.04)' }, ticks: { font: { family: 'Montserrat', size: 10 }, maxRotation: 45 } },
            y: { beginAtZero: true, grid: { color: 'rgba(0,0,0,.04)' }, ticks: { font: { family: 'Montserrat', size: 11 } } },
        },
    }, extra || {});
}

function d2m(d) { return (d || '').substring(0, 7); }

// La sensibilité choisie par l'utilisateur se traduit en seuil de détection interne.
// Seuils calibrés pour surveillance TB (~36 mois, σ≈30 cas) : 1.5σ ≈ norme OMS.
const SENSIBILITE = { faible: 2.0, moyenne: 1.5, elevee: 1.2 };

function getReglages() {
    const annee = document.getElementById('sl-annee').value;
    const sens  = document.getElementById('sl-sensibilite').value || 'moyenne';
    return { annee, seuil_z: SENSIBILITE[sens] || 1.5 };
}

// ── Lancer l'analyse ──────────────────────────────────────────────────────────
async function lancerAnalyse() {
    const btn = document.getElementById('btn-lancer-anom');
    if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Analyse…'; }

    document.getElementById('resume-dates').innerHTML =
        `<div class="ml-loading" style="padding:10px 0;"><div class="ml-spinner"></div><span style="font-size:11px;">Analyse en cours…</span></div>`;
    document.getElementById('cnt-total').textContent = '…';
    document.getElementById('cnt-anom').textContent  = '…';
    document.getElementById('liste-anom').innerHTML  = '';

    const r = getReglages();
    try {
        const qs = new URLSearchParams({ seuil_z: r.seuil_z });
        if (r.annee) qs.set('annees', r.annee);
        const d = await api('/api/anomalies/rapport?' + qs.toString());
        render(d.zscore || {});
    } catch(e) {
        document.getElementById('resume-dates').innerHTML =
            `<div style="color:#e74c3c;font-size:12px;display:flex;align-items:center;gap:8px;">
             <i class="fa-solid fa-circle-exclamation"></i>${e.message}</div>`;
    } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fa-solid fa-magnifying-glass"></i> Analyser'; }
    }
}

// ── Rendu ───────────────────────────────────────────────────────────────────
function render(d) {
    const serie  = d.serie || [];
    const labels = serie.map(r => d2m(r.date));
    const vals   = serie.map(r => r.nb_cas);
    const anom   = serie.map(r => !!r.anomalie);
    const nbAnom = d.nb_anomalies ?? anom.filter(Boolean).length;

    // Moyenne « normale » pour exprimer l'écart en langage simple
    const moyenne = vals.length ? Math.round(vals.reduce((s, v) => s + v, 0) / vals.length) : 0;

    // Compteurs résumé
    document.getElementById('cnt-total').textContent = serie.length;
    document.getElementById('cnt-anom').textContent  = nbAnom;

    // Chips des mois repérés
    const moisAnom = serie.filter(r => r.anomalie);
    document.getElementById('resume-dates').innerHTML = moisAnom.length
        ? `<div style="display:flex;flex-wrap:wrap;gap:4px;">
            ${moisAnom.map(r => {
                const haut = r.nb_cas >= moyenne;
                const cls  = haut ? 'rouge' : 'orange';
                const ic   = haut ? 'fa-arrow-up' : 'fa-arrow-down';
                return `<span class="anomalie-chip ${cls}">
                    <i class="fa-solid ${ic}" style="font-size:9px;"></i>${d2m(r.date)}
                </span>`;
            }).join('')}
           </div>`
        : `<span class="anomalie-chip info">
               <i class="fa-solid fa-circle-check" style="font-size:9px;"></i>
               Aucun mois inhabituel sur la période
           </span>`;

    // Graphique : cas par mois, mois inhabituels en rouge + ligne « normale »
    mkChart('chart-serie', {
        type: 'bar',
        data: {
            labels,
            datasets: [
                { label: 'Cas enregistrés', data: vals,
                  backgroundColor: anom.map(a => a ? RED+'cc' : TEAL+'88'),
                  borderColor:     anom.map(a => a ? RED      : TEAL),
                  borderWidth: 1.5, borderRadius: 4 },
                { label: `Niveau habituel (~${moyenne} cas/mois)`, data: vals.map(() => moyenne),
                  type: 'line', borderColor: NAVY, borderWidth: 2, borderDash: [6, 3],
                  pointRadius: 0, tension: 0, fill: false },
            ],
        },
        options: baseOpts(),
    });

    // Liste des mois inhabituels
    document.getElementById('liste-anom').innerHTML = moisAnom.length
        ? moisAnom.map((r, i) => {
            const ecart = r.nb_cas - moyenne;
            const bg = i % 2 === 0 ? '' : 'background:#fdf5f5;';
            const txt = ecart >= 0
                ? `<span style="color:${RED};font-weight:700;">+${ecart} au-dessus de la normale</span>`
                : `<span style="color:${TEAL};font-weight:700;">${ecart} en dessous de la normale</span>`;
            return `<tr style="${bg}">
                <td style="padding:7px 12px;font-weight:600;">${d2m(r.date)}</td>
                <td style="padding:7px 12px;font-weight:700;color:${NAVY};">${r.nb_cas}</td>
                <td style="padding:7px 12px;">${txt}</td>
            </tr>`;
        }).join('')
        : `<tr><td colspan="3" style="text-align:center;color:var(--text-light);padding:18px;">
              Aucun mois inhabituel détecté avec ce réglage.</td></tr>`;
}

// ── Exports ─────────────────────────────────────────────────────────────────
async function _telechargerAnomalie(format) {
    const r = getReglages();
    const qs = new URLSearchParams({ methode: 'zscore', seuil_z: r.seuil_z });
    if (r.annee) qs.set('annees', r.annee);

    const url = `/api/anomalies/export/${format}?${qs.toString()}`;
    const token = localStorage.getItem('sentio_token');
    try {
        const res = await fetch(url, { headers: { 'Authorization': 'Bearer ' + token } });
        if (!res.ok) { const e = await res.json().catch(()=>({})); throw new Error(e.error||`Erreur ${res.status}`); }
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `mois_inhabituels_${new Date().toISOString().split('T')[0]}.${format==='pdf'?'pdf':'xlsx'}`;
        document.body.appendChild(a); a.click();
        document.body.removeChild(a); URL.revokeObjectURL(a.href);
    } catch(e) { alert('Erreur export : ' + e.message); }
}

function exportAnomaliesPdf()   { _telechargerAnomalie('pdf');   }
function exportAnomaliesExcel() { _telechargerAnomalie('excel'); }

// ── Auto-lancement au chargement ──────────────────────────────────────────────
lancerAnalyse();
