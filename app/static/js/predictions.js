/* predictions.js — Sentio (version simplifiée, langage médecin)
   Une seule prévision affichée, sans terminologie statistique. */
'use strict';

const C = { navy:'#1A3C6E', teal:'#329D9C', green:'#2ECC71', orange:'#e67e22', red:'#e74c3c', gray:'#8fa3b1' };

/* ── Instances Chart actives ────────────────────────────────────────────── */
const _ch = {};
function mkChart(id, cfg) {
    if (_ch[id]) { _ch[id].destroy(); delete _ch[id]; }
    const el = document.getElementById(id);
    if (!el) return null;
    _ch[id] = new Chart(el, cfg);
    return _ch[id];
}

/* ── Options Chart communes ─────────────────────────────────────────────── */
function opts(extra) {
    const base = {
        responsive:true, maintainAspectRatio:false,
        plugins:{ legend:{ position:'top', labels:{ font:{ family:'Montserrat', size:11 }, boxWidth:12, padding:14 } },
                  tooltip:{ mode:'index', intersect:false } },
        scales:{
            x:{ grid:{ color:'rgba(0,0,0,.04)' }, ticks:{ font:{ family:'Montserrat', size:10 }, maxRotation:45 } },
            y:{ beginAtZero:true, grid:{ color:'rgba(0,0,0,.04)' }, ticks:{ font:{ family:'Montserrat', size:10 } } }
        }
    };
    return Object.assign({}, base, extra || {});
}

/* ── Lecture de la config ────────────────────────────────────────────────── */
// La prévision porte sur 12 mois (horizon fixe, plus de sélecteur).
const HORIZON_MOIS = 12;
function getHorizon() { return HORIZON_MOIS; }
// Le modèle s'entraîne toujours sur l'ensemble des données disponibles.
const ANNEES = [2023, 2024, 2025];

function toggleOne(el, grpId) {
    document.querySelectorAll('#'+grpId+' .toggle-pill').forEach(p => p.classList.remove('active'));
    el.classList.add('active');
}

/* ── Téléchargement export ────────────────────────────────────────────────── */
async function exportPred(format) {
    const hor = getHorizon();
    const qs  = new URLSearchParams({ modele:'sarima', horizon:hor, annees:ANNEES.join(','), n_lags:3 }).toString();
    const token = localStorage.getItem('sentio_token');
    try {
        const res = await fetch(`/api/predictions/export/${format}?${qs}`, {
            headers: { 'Authorization': 'Bearer ' + token }
        });
        if (!res.ok) { const e = await res.json().catch(()=>({})); throw new Error(e.error || `HTTP ${res.status}`); }
        const blob = await res.blob();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = `prevision_TB_${hor}mois_${new Date().toISOString().split('T')[0]}.${format==='pdf'?'pdf':'xlsx'}`;
        document.body.appendChild(a); a.click();
        document.body.removeChild(a); URL.revokeObjectURL(a.href);
    } catch(e) { alert('Erreur export : ' + e.message); }
}

function exportBtns() {
    return `<div style="display:flex;gap:8px;margin-top:18px;padding-top:14px;border-top:1px solid var(--border);align-items:center;">
        <button onclick="exportPred('excel')"
            style="display:inline-flex;align-items:center;gap:7px;padding:9px 18px;background:#27ae60;
                   color:#fff;border:none;border-radius:9px;font-size:12px;font-weight:700;
                   font-family:'Montserrat',sans-serif;cursor:pointer;">
            <i class="fa-solid fa-file-excel"></i> Export Excel
        </button>
        <button onclick="exportPred('pdf')"
            style="display:inline-flex;align-items:center;gap:7px;padding:9px 18px;background:#e74c3c;
                   color:#fff;border:none;border-radius:9px;font-size:12px;font-weight:700;
                   font-family:'Montserrat',sans-serif;cursor:pointer;">
            <i class="fa-solid fa-file-pdf"></i> Export PDF
        </button>
        <span style="font-size:11px;color:var(--text-light);margin-left:4px;">
            Télécharger le détail mois par mois
        </span>
    </div>`;
}

/* ── État de la zone résultat ───────────────────────────────────────────── */
function setState(state) {
    const el = document.getElementById('state-sarima');
    if (!el) return;
    const map = {
        loading:{ cls:'state-loading', icon:'fa-spinner fa-spin', txt:'Calcul…' },
        ok:     { cls:'state-ok',      icon:'fa-check-circle',    txt:'Terminé' },
        error:  { cls:'state-error',   icon:'fa-circle-exclamation', txt:'Erreur' },
        idle:   { cls:'state-idle',    icon:'fa-circle',          txt:'En attente' },
    };
    const s = map[state] || map.idle;
    el.className = 'model-state-chip '+s.cls;
    el.innerHTML = `<i class="fa-solid ${s.icon}"></i> ${s.txt}`;
}

function setBody(html) {
    const el = document.getElementById('body-sarima');
    if (el) el.innerHTML = html;
}

function showLoading() {
    setState('loading');
    setBody(`<div style="display:flex;align-items:center;gap:12px;padding:28px;
        color:var(--text-mid);font-size:13px;font-weight:600;">
        <div class="spinner"></div> Calcul de la prévision en cours…
    </div>`);
}

function showError(msg) {
    setState('error');
    setBody(`<div class="error-card">
        <i class="fa-solid fa-triangle-exclamation"></i>
        <div>
            <strong>Impossible de calculer la prévision</strong><br>
            ${msg}<br>
            <span style="font-size:11px;color:var(--text-light);margin-top:4px;display:block;">
                Réessayez dans un instant.
            </span>
        </div>
    </div>`);
}

/* ── Lecture clinique (langage médecin) ──────────────────────────────────── */
function _normPrev(d) {
    return (d.previsions || []).map(r => ({
        mois: String(r.date ?? r.ds ?? '').substring(0, 7),
        val:  Math.round(+(r.nb_cas_prevu ?? r.yhat ?? 0)),
        bas:  (r.ic_bas ?? r.yhat_lower) != null ? Math.round(+(r.ic_bas ?? r.yhat_lower)) : null,
        haut: (r.ic_haut ?? r.yhat_upper) != null ? Math.round(+(r.ic_haut ?? r.yhat_upper)) : null,
    }));
}

function interpClinique(d) {
    const prev = _normPrev(d);
    if (!prev.length) return '';
    const hist = d.historique || [];
    const dernier   = hist.length ? Math.round(hist[hist.length - 1].y_reel) : null;
    const moisDern  = hist.length ? hist[hist.length - 1].ds : '';

    // Fiabilité — basée sur l'erreur de validation si dispo, sinon l'ajustement.
    const useTest = d.n_test && d.mape_test != null;
    const mapeRef = useTest ? d.mape_test : d.mape;
    // R² ≤ 0 (historique ou validation) : le modèle ne fait pas mieux qu'une moyenne.
    const sansApport = [d.r2, d.r2_test].some(v => v != null && v <= 0);
    let tier, col, conseil;
    if (sansApport) {
        tier = 'Fiabilité limitée'; col = C.red;
        conseil = `marge d'erreur d'environ ${Math.round(mapeRef)}%, mais le modèle ne fait pas mieux qu'une simple moyenne des cas : à interpréter avec prudence`;
    } else if (mapeRef <= 10) {
        tier = 'Prévision fiable'; col = C.green;
        conseil = `marge d'erreur d'environ ${Math.round(mapeRef)}% — exploitable pour planifier les ressources`;
    } else if (mapeRef <= 20) {
        tier = 'Prévision indicative'; col = C.orange;
        conseil = `marge d'erreur d'environ ${Math.round(mapeRef)}% — utile comme tendance, à confirmer sur le terrain`;
    } else {
        tier = 'Fiabilité limitée'; col = C.red;
        conseil = `marge d'erreur d'environ ${Math.round(mapeRef)}% — à interpréter avec prudence`;
    }

    const pic    = prev.reduce((a, b) => b.val > a.val ? b : a, prev[0]);
    const picIC  = (pic.bas != null && pic.haut != null)
        ? `entre ${pic.bas} et ${pic.haut} cas selon l'incertitude` : '';
    const dPic   = dernier != null ? pic.val - dernier : null;
    const pctPic = (dernier != null && dernier > 0) ? Math.round((pic.val - dernier) / dernier * 100) : null;

    const moyPrev = Math.round(prev.reduce((s, r) => s + r.val, 0) / prev.length);
    let tendTxt, tendCol;
    if (dernier == null)             { tendTxt = '—';          tendCol = C.gray;   }
    else if (moyPrev > dernier * 1.1){ tendTxt = 'à la hausse'; tendCol = C.red;    }
    else if (moyPrev < dernier * 0.9){ tendTxt = 'à la baisse'; tendCol = C.green;  }
    else                             { tendTxt = 'stable';      tendCol = C.navy;   }

    let action;
    if (sansApport) {
        action = `<div class="cli-action cli-info"><i class="fa-solid fa-circle-info"></i>
            <span>Ne pas fonder de décision sur cette seule prévision : se référer aux cas observés et à l'avis des équipes de terrain.</span></div>`;
    } else if (pctPic != null && pctPic >= 20) {
        action = `<div class="cli-action cli-alert"><i class="fa-solid fa-triangle-exclamation"></i>
            <span>Hausse marquée attendue (<strong>+${pctPic}%</strong> au pic de <strong>${pic.mois}</strong>) :
            anticiper le renforcement du dépistage et des capacités d'accueil dès maintenant.</span></div>`;
    } else if (tendTxt === 'à la baisse') {
        action = `<div class="cli-action cli-ok"><i class="fa-solid fa-circle-check"></i>
            <span>Tendance à la baisse sur les ${prev.length} prochains mois : situation à surveiller, sans tension prévue.</span></div>`;
    } else {
        action = `<div class="cli-action cli-info"><i class="fa-solid fa-circle-info"></i>
            <span>Charge globalement stable attendue (~<strong>${moyPrev} cas/mois</strong>) : maintenir le dispositif actuel.</span></div>`;
    }

    return `<div class="clinical-box">
        <div class="cli-head">
            <span class="cli-dot" style="background:${col}"></span>
            <span class="cli-title"><i class="fa-solid fa-stethoscope" style="margin-right:5px;"></i>Lecture clinique</span>
            <span class="cli-tier" style="color:${col}">${tier}</span>
            <span class="cli-conseil">— ${conseil}</span>
        </div>
        <div class="cli-grid">
            <div class="cli-item">
                <div class="cli-lbl">Pic attendu</div>
                <div class="cli-val">${pic.val} cas <span class="cli-mois">en ${pic.mois}</span></div>
                <div class="cli-detail">
                    ${dPic != null ? `${dPic >= 0 ? '+' : ''}${dPic} cas vs ${moisDern} (${dernier})` : ''}
                    ${picIC ? `<br>${picIC}` : ''}
                </div>
            </div>
            <div class="cli-item">
                <div class="cli-lbl">Tendance · ${prev.length} mois</div>
                <div class="cli-val" style="color:${tendCol}">${tendTxt}</div>
                <div class="cli-detail">moyenne ~${moyPrev} cas/mois${dernier != null ? ` (dernier connu : ${dernier})` : ''}</div>
            </div>
            <div class="cli-item">
                <div class="cli-lbl">Total estimé</div>
                <div class="cli-val">${prev.reduce((s, r) => s + r.val, 0)} cas</div>
                <div class="cli-detail">cumul sur la période prévue</div>
            </div>
        </div>
        ${action}
    </div>`;
}

/* ── Rendu de la prévision ──────────────────────────────────────────────── */
function renderSarima(d) {
    setState('ok');
    const hist = d.historique || [];
    const prev = d.previsions || [];
    const labH = hist.map(r => r.ds);
    const labP = prev.map(r => String(r.date).substring(0, 7));
    const allL = [...labH, ...labP];

    setBody(`
        ${interpClinique(d)}

        <div class="chart-card" style="box-shadow:none;border:1px solid var(--border);padding:16px;margin-bottom:14px;">
            <div style="font-size:12px;font-weight:700;color:var(--navy);margin-bottom:4px;">
                <i class="fa-solid fa-chart-area" style="color:var(--teal);margin-right:6px;"></i>
                Cas observés et cas prévus
            </div>
            <div class="chart-hint">La courbe bleue montre les cas réellement enregistrés. La courbe orange est la prévision ;
                la zone claire autour indique la fourchette d'incertitude (valeurs basse et haute possibles).</div>
            <div class="chart-lg"><canvas id="s-main"></canvas></div>
        </div>

        <div style="overflow:auto;max-height:300px;">
            <table style="width:100%;border-collapse:collapse;font-size:12px;">
                <thead><tr>
                    <th style="background:var(--teal);color:#fff;padding:8px 12px;font-size:10px;text-align:left;">Mois</th>
                    <th style="background:var(--teal);color:#fff;padding:8px 12px;font-size:10px;text-align:left;">Cas prévus</th>
                    <th style="background:var(--teal);color:#fff;padding:8px 12px;font-size:10px;text-align:left;">Fourchette basse</th>
                    <th style="background:var(--teal);color:#fff;padding:8px 12px;font-size:10px;text-align:left;">Fourchette haute</th>
                </tr></thead>
                <tbody id="s-tbl"></tbody>
            </table>
        </div>`);

    mkChart('s-main', { type:'line', data:{ labels:allL, datasets:[
        { label:'Cas observés', data:[...hist.map(r=>r.y_reel),...prev.map(()=>null)],
          borderColor:C.navy, borderWidth:2.5, tension:.3, pointRadius:3, fill:false },
        { label:'Cas prévus', data:[...hist.map(()=>null),...prev.map(r=>r.nb_cas_prevu)],
          borderColor:C.orange, borderWidth:2.5, tension:.4, pointRadius:5, fill:false },
        { label:'Fourchette haute', data:[...hist.map(()=>null),...prev.map(r=>r.ic_haut)],
          borderColor:C.orange+'44', backgroundColor:C.orange+'18', borderWidth:1, pointRadius:0, fill:'-1' },
        { label:'Fourchette basse', data:[...hist.map(()=>null),...prev.map(r=>r.ic_bas)],
          borderColor:C.orange+'44', borderWidth:1, pointRadius:0, fill:false },
    ]}, options:opts() });

    document.getElementById('s-tbl').innerHTML = prev.map((r,i) => {
        const v = Math.round(r.nb_cas_prevu);
        const bg = i%2===0?'':'background:#f8fdfc;';
        return `<tr style="${bg}">
            <td style="padding:7px 12px;">${String(r.date).substring(0,7)}</td>
            <td style="padding:7px 12px;font-weight:700;color:${v>70?C.red:v>50?C.orange:C.teal}">${v}</td>
            <td style="padding:7px 12px;color:var(--text-mid)">${Math.round(r.ic_bas)}</td>
            <td style="padding:7px 12px;color:var(--text-mid)">${Math.round(r.ic_haut)}</td>
        </tr>`;
    }).join('');

    document.getElementById('body-sarima').insertAdjacentHTML('beforeend', exportBtns());
}

/* ── Point d'entrée ─────────────────────────────────────────────────────── */
async function lancerPredictions() {
    const horizon = getHorizon();
    // Le bouton de lancement a été retiré : la prévision s'affiche automatiquement.
    // On garde une garde au cas où un bouton existerait encore.
    const btn = document.getElementById('btn-lancer');
    if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Calcul…'; }
    showLoading();

    const qs = `horizon=${horizon}&annees=${ANNEES.join(',')}`;
    try {
        const token = localStorage.getItem('sentio_token');
        const ctrl  = new AbortController();
        const timer = setTimeout(() => ctrl.abort(), 150000);
        const res = await fetch('/api/predictions/sarima?' + qs, {
            headers:{ 'Authorization':'Bearer '+token, 'Content-Type':'application/json' },
            signal: ctrl.signal,
        });
        clearTimeout(timer);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const d = await res.json();
        if (d.erreur) showError(d.erreur);
        else renderSarima(d);
    } catch(e) {
        showError(e.name==='AbortError' ? 'Délai dépassé — réessayez.' : e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = '<i class="fa-solid fa-play"></i> Calculer la prévision'; }
    }
}

// ── Affichage automatique au chargement de la page ────────────────────────────
document.addEventListener('DOMContentLoaded', lancerPredictions);
