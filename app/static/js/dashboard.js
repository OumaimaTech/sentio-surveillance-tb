const NAVY = '#1A3C6E', TEAL = '#329D9C', GREEN = '#2ECC71';
const PALETTE = [NAVY, TEAL, GREEN, '#f39c12', '#e74c3c', '#9b59b6', '#1abc9c', '#e67e22'];

// ── Filtre unique global (année + plage de dates) ─────────────────────────────
let anneeActive = null;
let dateDebutActive = null, dateFinActive = null;

let chartMensuelInst = null, chartGenreInst = null, chartAgeInst = null;
let chartMaladieInst = null, chartCommuneInst = null, chartAntecedentsInst = null;
let chartPyramideInst = null;

function majBadge() {
    let label;
    if (dateDebutActive || dateFinActive) {
        label = dateDebutActive && dateFinActive ? `${dateDebutActive} → ${dateFinActive}`
              : dateDebutActive ? `Depuis ${dateDebutActive}`
              : `Jusqu'au ${dateFinActive}`;
    } else {
        label = anneeActive ? `Année ${anneeActive}` : 'Toutes années';
    }
    document.getElementById('annee-label-badge').textContent = label;
}

// Sélection d'une année (réinitialise la plage de dates)
function setAnnee(annee, btn) {
    anneeActive     = annee;
    dateDebutActive = null;
    dateFinActive   = null;
    document.getElementById('f-date-debut').value = '';
    document.getElementById('f-date-fin').value   = '';
    document.querySelectorAll('.annee-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    majBadge();
    reloadAll();
}

// Application d'une plage de dates (réinitialise l'année active)
function appliquerDates() {
    const debut = document.getElementById('f-date-debut').value;
    const fin   = document.getElementById('f-date-fin').value;
    if (!debut && !fin) return;

    dateDebutActive = debut || null;
    dateFinActive   = fin   || null;
    anneeActive     = null;
    document.querySelectorAll('.annee-btn').forEach(b => b.classList.remove('active'));
    majBadge();
    reloadAll();
}

// Réinitialisation complète du filtre unique
function resetFiltres() {
    anneeActive = null; dateDebutActive = null; dateFinActive = null;
    document.getElementById('f-date-debut').value = '';
    document.getElementById('f-date-fin').value   = '';
    document.querySelectorAll('.annee-btn').forEach((b, i) => {
        b.classList.toggle('active', i === 0);
    });
    majBadge();
    reloadAll();
}

function qs(annee) {
    return annee ? `?annee=${annee}` : '';
}

// Filtre unifié (année OU plage de dates) — utilisé par TOUS les graphiques,
// pour qu'ils changent exactement comme les KPI quand le filtre change.
function qsFiltre(extra) {
    const p = new URLSearchParams();
    if (anneeActive)     p.set('annee',      anneeActive);
    if (dateDebutActive) p.set('date_debut', dateDebutActive);
    if (dateFinActive)   p.set('date_fin',   dateFinActive);
    if (extra) for (const k in extra) p.set(k, extra[k]);
    return p.toString() ? '?' + p.toString() : '';
}

function destroyChart(inst) {
    if (inst) { try { inst.destroy(); } catch(e) {} }
    return null;
}

function reloadAll() {
    loadKpis();
    loadMensuel();
    loadPyramide();
    loadGenre();
    loadAge();
    loadMaladie();
    loadCommune();
    loadAntecedents();
}

// ── KPIs globaux ──────────────────────────────────────────────────────────────
function qsKpi() {
    const p = new URLSearchParams();
    if (anneeActive)     p.set('annee',      anneeActive);
    if (dateDebutActive) p.set('date_debut', dateDebutActive);
    if (dateFinActive)   p.set('date_fin',   dateFinActive);
    return p.toString() ? '?' + p.toString() : '';
}

async function loadKpis() {
    const grid = document.getElementById('kpi-grid');
    try {
        const [d, inc, comp] = await Promise.all([
            api('/api/stats/kpis' + qsKpi()),
            api('/api/stats/incidence' + qs(anneeActive)),
            api('/api/stats/comparaison-annuelle'),
        ]);
        const label = anneeActive      ? `Année ${anneeActive}`
                    : dateDebutActive  ? document.getElementById('annee-label-badge').textContent
                    : '2023 – 2025';
        const pctFem  = d.pct_masculin != null ? (100 - d.pct_masculin).toFixed(1) : null;

        // Tendance d'évolution des cas (variation % vs année précédente)
        let trendHtml = '';
        try {
            let v = null;
            if (Array.isArray(comp) && comp.length) {
                const row = anneeActive
                    ? comp.find(c => String(c.annee) === String(anneeActive))
                    : comp[comp.length - 1];          // dernière année connue si "Toutes"
                v = row ? row.variation_pct : null;
            }
            if (v != null) {
                const cls   = v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
                const arrow = v > 0 ? '▲' : v < 0 ? '▼' : '▬';
                trendHtml = `<span class="kpi-trend ${cls}" title="Variation du nombre de cas vs année précédente">${arrow} ${Math.abs(v)}%</span>`;
            }
        } catch(e) {}

        grid.innerHTML = `
            <div class="kpi-card navy">
                <div class="kpi-icon"><i class="fa-solid fa-file-medical"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${(d.total_cas||0).toLocaleString('fr-FR')}${trendHtml}</div>
                    <div class="kpi-label">Total cas TB · ${label}</div>
                </div>
            </div>
            <div class="kpi-card teal">
                <div class="kpi-icon"><i class="fa-solid fa-map-location-dot"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${d.nb_communes||0}</div>
                    <div class="kpi-label">Communes / zones touchées</div>
                </div>
            </div>
            <div class="kpi-card green">
                <div class="kpi-icon"><i class="fa-solid fa-hospital"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${d.nb_centres||0}</div>
                    <div class="kpi-label">Centres de santé</div>
                </div>
            </div>
            <div class="kpi-card navy">
                <div class="kpi-icon"><i class="fa-solid fa-mars"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${d.pct_masculin != null ? d.pct_masculin+'%' : '—'}</div>
                    <div class="kpi-label">% Masculin</div>
                </div>
            </div>
            <div class="kpi-card teal">
                <div class="kpi-icon"><i class="fa-solid fa-venus"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${pctFem != null ? pctFem+'%' : '—'}</div>
                    <div class="kpi-label">% Féminin</div>
                </div>
            </div>
            <div class="kpi-card teal" title="Cas pour 100 000 habitants — Population : ${inc?.source_population || 'à renseigner'}">
                <div class="kpi-icon"><i class="fa-solid fa-virus-covid"></i></div>
                <div class="kpi-info">
                    <div class="kpi-value">${inc?.taux_global_100k != null ? inc.taux_global_100k : '—'}${trendHtml}</div>
                    <div class="kpi-label">Incidence /100 000 hab.${inc?.annualise ? ' · moy./an' : ''}</div>
                </div>
            </div>
        `;
    } catch(e) {
        grid.innerHTML = `<div class="empty-state"><i class="fa-solid fa-circle-exclamation"></i><p>${e.message}</p></div>`;
    }
}

// ── Graphiques ────────────────────────────────────────────────────────────────
async function loadMensuel() {
    try {
        chartMensuelInst = destroyChart(chartMensuelInst);
        const rows = await api('/api/stats/mensuel' + qsFiltre());
        if (!rows.length) return;

        // Labels = 12 mois fixes (Jan → Déc)
        const MOIS = ['Jan','Fév','Mar','Avr','Mai','Jun','Jul','Aoû','Sep','Oct','Nov','Déc'];
        const annees = [...new Set(rows.map(r => r.annee))].sort();

        // Moyenne mobile centrée sur 3 mois (lissage de la courbe épidémique)
        const movingAvg = arr => arr.map((_, idx) => {
            const a = Math.max(0, idx - 1), b = Math.min(arr.length - 1, idx + 1);
            const seg = arr.slice(a, b + 1);
            return Math.round((seg.reduce((s, v) => s + v, 0) / seg.length) * 10) / 10;
        });

        const datasets = [];
        annees.forEach((ann, i) => {
            // 12 valeurs — 0 si le mois n'a pas de données
            const data = Array(12).fill(0);
            rows.filter(r => r.annee === ann).forEach(r => {
                data[r.mois - 1] = r.nb_cas;
            });
            const color = [NAVY, TEAL, GREEN][i % 3];
            datasets.push({
                label: String(ann),
                data,
                borderColor:     color,
                backgroundColor: color + '22',
                borderWidth: 2.5, tension: 0.4, fill: true,
                pointRadius: 4, pointHoverRadius: 7,
            });
            // Courbe lissée seulement si une seule année est affichée (lisibilité)
            if (annees.length === 1) {
                datasets.push({
                    label: 'Moyenne mobile (3 mois)',
                    data: movingAvg(data),
                    borderColor: '#e74c3c',
                    borderWidth: 2, borderDash: [6, 4], tension: 0.4,
                    fill: false, pointRadius: 0, pointHoverRadius: 0,
                });
            }
        });

        chartMensuelInst = new Chart(document.getElementById('chart-mensuel'), {
            type: 'line',
            data: { labels: MOIS, datasets },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Montserrat', size: 11 } } },
                    tooltip: {
                        callbacks: {
                            title: ctx => MOIS[ctx[0].dataIndex],
                            label: ctx => ` ${ctx.dataset.label} : ${ctx.parsed.y} cas`
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(0,0,0,0.04)' },
                        ticks: { font: { family: 'Montserrat', size: 11 } }
                    },
                    y: {
                        beginAtZero: true,
                        grid: { color: 'rgba(0,0,0,0.04)' },
                        ticks: { font: { family: 'Montserrat', size: 11 } }
                    }
                }
            }
        });
    } catch(e) { console.error('mensuel:', e); }
}

async function loadGenre() {
    try {
        chartGenreInst = destroyChart(chartGenreInst);
        const rows = await api('/api/stats/genre' + qsFiltre());
        if (!rows.length) return;
        const total = rows.reduce((s, r) => s + r.nb_cas, 0);
        const pct = v => total ? ((v / total) * 100).toFixed(1) + '%' : '0%';
        chartGenreInst = new Chart(document.getElementById('chart-genre'), {
            type: 'doughnut',
            data: { labels: rows.map(r=>r.genre), datasets:[{ data:rows.map(r=>r.nb_cas), backgroundColor:[NAVY,TEAL], borderWidth:0 }] },
            options: {
                responsive:true, maintainAspectRatio:false,
                plugins:{
                    legend:{
                        position:'bottom',
                        labels:{
                            font:{family:'Montserrat',size:11},
                            generateLabels: (chart) => chart.data.labels.map((label, i) => ({
                                text: `${label} — ${pct(chart.data.datasets[0].data[i])}`,
                                fillStyle: chart.data.datasets[0].backgroundColor[i],
                                strokeStyle: chart.data.datasets[0].backgroundColor[i],
                                index: i,
                            })),
                        },
                    },
                    tooltip:{
                        callbacks:{
                            label: (ctx) => `${ctx.label} : ${ctx.raw} cas (${pct(ctx.raw)})`,
                        },
                    },
                },
            },
        });
    } catch(e) {}
}

async function loadAge() {
    try {
        chartAgeInst = destroyChart(chartAgeInst);
        const rows = await api('/api/stats/age' + qsFiltre());
        if (!rows.length) return;
        chartAgeInst = new Chart(document.getElementById('chart-age'), {
            type: 'bar',
            data: { labels:rows.map(r=>r.tranche_age), datasets:[{ label:'Cas', data:rows.map(r=>r.nb_cas), backgroundColor:TEAL+'cc', borderRadius:6 }] },
            options: { responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{grid:{display:false},ticks:{font:{family:'Montserrat',size:11}}}, y:{beginAtZero:true,grid:{color:'rgba(0,0,0,0.04)'},ticks:{font:{family:'Montserrat',size:11}}} } }
        });
    } catch(e) {}
}

async function loadMaladie() {
    try {
        chartMaladieInst = destroyChart(chartMaladieInst);
        const rows = await api('/api/stats/maladie' + qsFiltre());
        if (!rows.length) return;
        const total = rows.reduce((s, r) => s + r.nb_cas, 0);
        const pct = v => total ? ((v / total) * 100).toFixed(1) + '%' : '0%';
        chartMaladieInst = new Chart(document.getElementById('chart-maladie'), {
            type: 'pie',
            data: { labels:rows.map(r=>r.site_maladie), datasets:[{ data:rows.map(r=>r.nb_cas), backgroundColor:[NAVY,TEAL,GREEN,'#f39c12'], borderWidth:0 }] },
            options: {
                responsive:true, maintainAspectRatio:false,
                plugins:{
                    legend:{
                        position:'bottom',
                        labels:{
                            font:{family:'Montserrat',size:10},
                            generateLabels: (chart) => chart.data.labels.map((label, i) => ({
                                text: `${label} — ${pct(chart.data.datasets[0].data[i])}`,
                                fillStyle: chart.data.datasets[0].backgroundColor[i],
                                strokeStyle: chart.data.datasets[0].backgroundColor[i],
                                index: i,
                            })),
                        },
                    },
                    tooltip:{
                        callbacks:{
                            label: (ctx) => `${ctx.label} : ${ctx.raw} cas (${pct(ctx.raw)})`,
                        },
                    },
                },
            }
        });
    } catch(e) {}
}

async function loadCommune() {
    try {
        chartCommuneInst = destroyChart(chartCommuneInst);
        const rows = await api('/api/stats/commune' + qsFiltre({ limit: 10 }));
        if (!rows.length) return;
        chartCommuneInst = new Chart(document.getElementById('chart-commune'), {
            type: 'bar',
            data: { labels:rows.map(r=>r.commune), datasets:[{ label:'Cas TB', data:rows.map(r=>r.nb_cas), backgroundColor:rows.map((_,i)=>i===0?NAVY:TEAL+'bb'), borderRadius:6 }] },
            options: { responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{grid:{display:false},ticks:{font:{family:'Montserrat',size:11},maxRotation:30}}, y:{beginAtZero:true,grid:{color:'rgba(0,0,0,0.04)'},ticks:{font:{family:'Montserrat',size:11}}} } }
        });
    } catch(e) {}
}

async function loadAntecedents() {
    try {
        chartAntecedentsInst = destroyChart(chartAntecedentsInst);
        const rows = await api('/api/stats/antecedents' + qsFiltre());
        if (!rows.length) return;
        chartAntecedentsInst = new Chart(document.getElementById('chart-antecedents'), {
            type: 'bar',
            data: { labels:rows.map(r=>r.type_antecedent), datasets:[{ label:'Cas', data:rows.map(r=>r.nb_cas), backgroundColor:PALETTE.slice(0,rows.length).map(c=>c+'cc'), borderRadius:6 }] },
            options: { indexAxis:'y', responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{ x:{beginAtZero:true,grid:{color:'rgba(0,0,0,0.04)'},ticks:{font:{family:'Montserrat',size:10}}}, y:{grid:{display:false},ticks:{font:{family:'Montserrat',size:10}}} } }
        });
    } catch(e) {}
}

// ── Pyramide des âges (sexe × tranche) ────────────────────────────────────────
async function loadPyramide() {
    try {
        chartPyramideInst = destroyChart(chartPyramideInst);
        const rows = await api('/api/stats/pyramide' + qsFiltre());
        if (!rows.length) return;
        const labels = rows.map(r => r.tranche_age);
        chartPyramideInst = new Chart(document.getElementById('chart-pyramide'), {
            type: 'bar',
            data: {
                labels,
                datasets: [
                    { label: 'Masculin', data: rows.map(r => -r.masculin), backgroundColor: NAVY + 'cc', borderRadius: 4 },
                    { label: 'Féminin',  data: rows.map(r =>  r.feminin),  backgroundColor: TEAL + 'cc', borderRadius: 4 },
                ]
            },
            options: {
                indexAxis: 'y', responsive: true, maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Montserrat', size: 11 } } },
                    tooltip: { callbacks: { label: ctx => ` ${ctx.dataset.label} : ${Math.abs(ctx.parsed.x)} cas` } }
                },
                scales: {
                    x: {
                        stacked: true, grid: { color: 'rgba(0,0,0,0.04)' },
                        ticks: { font: { family: 'Montserrat', size: 11 }, callback: v => Math.abs(v) }
                    },
                    y: { stacked: true, grid: { display: false }, ticks: { font: { family: 'Montserrat', size: 11 } } }
                }
            }
        });
    } catch(e) { console.error('pyramide:', e); }
}


// ── Bandeau d'alertes épidémiologiques (communes au-dessus du seuil) ──────────
async function loadAlertesBandeau() {
    try {
        const d = await api('/api/stats/alertes');
        const el = document.getElementById('bandeau-alertes');
        if (!el) return;
        if (!d.nb_alertes) { el.style.display = 'none'; return; }

        const top = (d.alertes || []).slice(0, 4).map(a => `
            <div class="alerte-item ${a.niveau}">
                <span class="alerte-dot ${a.niveau}"></span>
                <span class="alerte-label">${a.commune}</span>
                <span class="alerte-meta">${a.cas_derniere_semaine} cas cette semaine · seuil ${a.seuil_alerte}</span>
                <span class="alerte-badge ${a.niveau}">${a.niveau === 'critique' ? 'Critique' : 'Vigilance'}</span>
            </div>`).join('');

        el.innerHTML = `
            <div style="background:#fff;border-radius:12px;padding:14px 18px;box-shadow:var(--shadow);
                 border-left:4px solid #e74c3c;">
                <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;flex-wrap:wrap;">
                    <i class="fa-solid fa-triangle-exclamation" style="color:#e74c3c;"></i>
                    <strong style="font-size:13px;color:var(--text-dark);">Alertes épidémiologiques actives</strong>
                    <span style="font-size:11px;color:var(--text-mid);">
                        ${d.nb_critique} critique(s) · ${d.nb_vigilance} en vigilance
                    </span>
                    <a href="/anomalies" style="margin-left:auto;font-size:11px;font-weight:700;color:var(--teal);text-decoration:none;">
                        Tout voir <i class="fa-solid fa-arrow-right" style="font-size:9px;"></i>
                    </a>
                </div>
                ${top}
            </div>`;
        el.style.display = 'block';
    } catch(e) { /* silencieux : le bandeau reste masqué */ }
}

// ── Init ──────────────────────────────────────────────────────────────────────
loadAlertesBandeau();
loadKpis();
loadMensuel();
loadPyramide();
loadGenre();
loadAge();
loadMaladie();
loadCommune();
loadAntecedents();