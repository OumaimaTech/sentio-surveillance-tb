/* map_d3.js — Sentio · Carte PAR COMMUNE (Voronoï) de la TB — Tanger-Assilah
   Chaque centre/commune, posé à sa vraie coordonnée géocodée, possède sa
   cellule de Voronoï = sa zone de proximité. La COULEUR = nombre de cas de la
   commune. Mosaïque clippée à l'enveloppe des centres ; bordures de zones
   administratives en référence légère.                                       */
'use strict';

const NAVY = '#1A3C6E', TEAL = '#329D9C', GREEN = '#2ECC71';
const CDTMR = { lat: 35.7759, lon: -5.8099 };
const OUTLINE_URL = '/static/geo/tanger_assilah_outline.geojson';
const ZONES_URL   = '/static/geo/tanger_assilah_zones.geojson';

let anneeMapActive = null;
let showCentres    = true;      // overlay des points de centres par-dessus la mosaïque
let _outline       = null;
let _zones         = null;
let _lastData      = null;      // { communes, centres, stats }

// Boîte géographique généreuse de Tanger-Assilah. On NE filtre PAS avec le
// polygone outline.geojson : il est imprécis et exclut même le centre-ville.
function dansRegion(lon, lat) {
    return lat >= 35.25 && lat <= 35.98 && lon >= -6.25 && lon <= -5.35;
}

// ── Échelle de couleur (nombre de cas de la commune) ──────────────────────────
// Palette séquentielle chaude, racine carrée pour atténuer l'asymétrie.
function makeColor(maxCas) {
    return d3.scaleSequentialSqrt(d3.interpolateYlOrRd).domain([0, maxCas || 1]);
}

function setAnneeMap(annee, btn) {
    anneeMapActive = annee;
    document.querySelectorAll('.annee-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    loadMap();
}
function toggleCentres(cb) { showCentres = cb.checked; if (_lastData) drawMap(_lastData); }

// ── Tooltip unique ──────────────────────────────────────────────────────────────
function getTooltip() {
    let tt = document.getElementById('d3-tooltip');
    if (!tt) {
        tt = document.createElement('div');
        tt.id = 'd3-tooltip';
        tt.style.cssText = `position:fixed;pointer-events:none;z-index:99999;display:none;
            background:#0f1b24;border:1px solid #25404f;border-radius:10px;overflow:hidden;
            box-shadow:0 8px 30px rgba(0,0,0,.5);font-family:Montserrat,sans-serif;min-width:220px;max-width:300px;`;
        document.body.appendChild(tt);
    }
    return tt;
}
function showTip(html, evt) { const tt = getTooltip(); tt.innerHTML = html; tt.style.display = 'block'; moveTip(evt); }
function moveTip(evt) {
    const tt = getTooltip();
    let x = evt.clientX + 16, y = evt.clientY + 16;
    const r = tt.getBoundingClientRect();
    if (x + r.width  > window.innerWidth)  x = evt.clientX - r.width  - 16;
    if (y + r.height > window.innerHeight) y = evt.clientY - r.height - 16;
    tt.style.left = x + 'px'; tt.style.top = y + 'px';
}
function hideTip() { getTooltip().style.display = 'none'; }

function row(k, v, color) {
    return `<div style="display:flex;justify-content:space-between;gap:14px;padding:2px 0;border-bottom:1px solid #1c2c36;">
        <span style="color:#7e95a6;">${k}</span>
        <span style="font-weight:700;color:${color || '#fff'}">${v}</span></div>`;
}

function centreTip(c) {
    const total = c.nb_cas;
    const extraPur = Math.max(0, c.nb_extra_pulmonaire - c.nb_mixte);
    return `
      <div style="background:${TEAL};padding:9px 13px;color:#06121a;font-weight:700;font-size:13px;">
        <i class="fa-solid fa-house-medical"></i> ${c.nom_centre}</div>
      <div style="padding:10px 13px;font-size:12px;color:#cfe3ee;">
        ${row('Type de centre', c.type_centre, '#fff')}
        ${row('Total cas', total.toLocaleString('fr-FR'), '#fff')}
        ${row('Pulmonaire', c.nb_pulmonaire, NAVY)}
        ${row('Extra-pulmonaire', extraPur, TEAL)}
        ${row('Pulmonaire et extra (mixte)', c.nb_mixte, GREEN)}
        ${row('Distance CDTMR', c.distance_cdtmr_km + ' km', '#ffd60a')}
      </div>`;
}

// ── Accessibilité moyenne vers le CDTMR ───────────────────────────────────────
function accessibilite(items) {
    let sumCas = 0, sumPond = 0, sumDist = 0, n = 0;
    items.forEach(c => {
        if (c.distance_cdtmr_km == null) return;
        sumDist += c.distance_cdtmr_km; n++;
        sumPond += c.distance_cdtmr_km * c.nb_cas; sumCas += c.nb_cas;
    });
    return { ponderee: sumCas ? sumPond / sumCas : 0, simple: n ? sumDist / n : 0 };
}

// ── Chargement ────────────────────────────────────────────────────────────────
async function loadMap() {
    const kpis = document.getElementById('kpi-map');
    kpis.innerHTML = '<div class="loading"><div class="spinner"></div></div>';
    try {
        if (!_outline) _outline = await fetch(OUTLINE_URL).then(r => r.json());
        if (!_zones)   _zones   = await fetch(ZONES_URL).then(r => r.json());
        const qs = anneeMapActive ? `?annee=${anneeMapActive}` : '';
        const [communes, centres, stats] = await Promise.all([
            api('/api/map/communes'    + qs),
            api('/api/map/centres-geo' + qs),
            api('/api/map/stats'       + qs),
        ]);
        _lastData = { communes, centres, stats };
        renderKPIs(_lastData);
        drawMap(_lastData);
        renderTable(centres);
    } catch (e) {
        kpis.innerHTML = `<div class="empty-state"><i class="fa-solid fa-circle-exclamation"></i><p>${e.message}</p></div>`;
    }
}

function renderKPIs({ centres, stats }) {
    const totalCas = parseInt(stats.total_cas || 0);
    const aff = (centres || []).filter(c =>
        c.latitude != null && c.longitude != null && dansRegion(c.longitude, c.latitude));
    const acc = accessibilite(aff.length ? aff : centres);
    document.getElementById('kpi-map').innerHTML = `
        <div class="kpi-card navy">
            <div class="kpi-icon"><i class="fa-solid fa-file-medical"></i></div>
            <div class="kpi-info"><div class="kpi-value">${totalCas.toLocaleString('fr-FR')}</div><div class="kpi-label">Total cas</div></div>
        </div>
        <div class="kpi-card teal">
            <div class="kpi-icon"><i class="fa-solid fa-map-location-dot"></i></div>
            <div class="kpi-info"><div class="kpi-value">${stats.nb_communes}</div><div class="kpi-label">Communes</div></div>
        </div>
        <div class="kpi-card green">
            <div class="kpi-icon"><i class="fa-solid fa-house-medical"></i></div>
            <div class="kpi-info"><div class="kpi-value">${aff.length}</div><div class="kpi-label">Centres géolocalisés</div></div>
        </div>
        <div class="kpi-card navy">
            <div class="kpi-icon"><i class="fa-solid fa-route"></i></div>
            <div class="kpi-info">
                <div class="kpi-value">${acc.ponderee.toFixed(1)} <span style="font-size:13px;">km</span></div>
                <div class="kpi-label">Accessibilité moy. CDTMR (pondérée cas)</div>
            </div>
        </div>
        <div class="kpi-card teal">
            <div class="kpi-icon"><i class="fa-solid fa-ruler-horizontal"></i></div>
            <div class="kpi-info">
                <div class="kpi-value">${acc.simple.toFixed(1)} <span style="font-size:13px;">km</span></div>
                <div class="kpi-label">Distance moy. des centres au CDTMR</div>
            </div>
        </div>`;
}

// ── Rendu carte ────────────────────────────────────────────────────────────────
function drawMap({ centres }) {
    const container = document.getElementById('map-container');
    container.innerHTML = '';
    container.style.background = '#ffffff';   // fond blanc
    container.style.position   = 'relative';

    const W = container.clientWidth || 800;
    const H = container.clientHeight || 520;

    const svg = d3.select(container).append('svg')
        .attr('width', W).attr('height', H)
        .attr('viewBox', `0 0 ${W} ${H}`).style('display', 'block');
    const g = svg.append('g');

    // Liste brute des centres dans la boîte régionale (lon/lat)
    const raw = (centres || []).filter(c =>
        c.latitude != null && c.longitude != null && dansRegion(c.longitude, c.latitude));

    // Cadrage : contour + TOUS les centres + CDTMR → rien ne sort du cadre
    const fitGeo = {
        type: 'GeometryCollection',
        geometries: [
            _outline.features[0].geometry,
            { type: 'MultiPoint', coordinates: raw.map(c => [c.longitude, c.latitude]) },
            { type: 'Point', coordinates: [CDTMR.lon, CDTMR.lat] },
        ],
    };
    const projection = d3.geoMercator().fitExtent([[18, 18], [W - 18, H - 18]], fitGeo);
    const path = d3.geoPath(projection);

    // ── Fond : zones en référence légère (pas de remplissage trompeur) ──
    g.append('g').selectAll('path.zone')
        .data(_zones.features).join('path')
        .attr('class', 'zone').attr('d', path)
        .attr('fill', '#f1f6f9').attr('fill-opacity', 1)
        .attr('stroke', '#cdd9e0').attr('stroke-width', 0.8);

    // ── Points projetés + écartement des centres co-localisés ──
    // Les centres au même point sont écartés pour que
    // chacun obtienne sa propre cellule de Voronoï.
    const pts = raw.map(c => { const p = projection([c.longitude, c.latitude]); return { ...c, x: p[0], y: p[1] }; });
    d3.group(pts, d => `${Math.round(d.x / 4)},${Math.round(d.y / 4)}`).forEach(arr => {
        if (arr.length > 1) {
            const rr = 6 + arr.length * 0.9;
            arr.forEach((d, k) => { const a = 2 * Math.PI * k / arr.length; d.x += Math.cos(a) * rr; d.y += Math.sin(a) * rr; });
        }
    });

    const maxCas = d3.max(pts, d => d.nb_cas) || 1;
    const color  = makeColor(maxCas);

    // ── Mosaïque de Voronoï : 1 cellule = zone de proximité d'une commune/centre ──
    // Clip à l'enveloppe (hull) des centres, légèrement dilatée → silhouette régionale.
    const clipId = 'voronoi-hull';
    const hull = d3.polygonHull(pts.map(d => [d.x, d.y]));
    if (hull) {
        const cx = d3.mean(hull, p => p[0]), cy = d3.mean(hull, p => p[1]);
        const grown = hull.map(([x, y]) => [cx + (x - cx) * 1.12, cy + (y - cy) * 1.12]);
        svg.append('defs').append('clipPath').attr('id', clipId)
            .append('path').attr('d', 'M' + grown.map(p => p.join(',')).join('L') + 'Z');
    }

    const voronoi = d3.Delaunay.from(pts, d => d.x, d => d.y).voronoi([0, 0, W, H]);
    const cellLayer = g.append('g');
    if (hull) cellLayer.attr('clip-path', `url(#${clipId})`);
    cellLayer.selectAll('path.cell').data(pts).join('path')
        .attr('class', 'cell')
        .attr('d', (d, i) => voronoi.renderCell(i))
        .attr('fill', d => color(d.nb_cas))
        .attr('fill-opacity', 0.88)
        .attr('stroke', '#fff').attr('stroke-width', 1)
        .style('cursor', 'pointer')
        .on('mouseover', function (e, c) { showTip(centreTip(c), e); d3.select(this).attr('stroke', NAVY).attr('stroke-width', 2.2).raise(); })
        .on('mousemove', moveTip)
        .on('mouseout', function () { hideTip(); d3.select(this).attr('stroke', '#fff').attr('stroke-width', 1); });

    // ── Bordures des zones administratives (référence légère, par-dessus) ──
    g.append('g').attr('clip-path', hull ? `url(#${clipId})` : null)
        .selectAll('path.zedge').data(_zones.features).join('path')
        .attr('class', 'zedge').attr('d', path)
        .attr('fill', 'none').attr('stroke', '#1a2e3b').attr('stroke-opacity', 0.16).attr('stroke-width', 1)
        .style('pointer-events', 'none');

    // ── Repère ponctuel de chaque centre (par-dessus sa cellule) ──
    if (showCentres) {
        g.append('g').selectAll('circle.dot').data(pts).join('circle')
            .attr('class', 'dot')
            .attr('cx', d => d.x).attr('cy', d => d.y).attr('r', 2.4)
            .attr('fill', '#06121a').attr('stroke', '#fff').attr('stroke-width', 0.9)
            .style('pointer-events', 'none');
    }

    // ── CDTMR : cercles d'accessibilité (2/5/10 km) ──
    const cd  = projection([CDTMR.lon, CDTMR.lat]);
    const cdN = projection([CDTMR.lon, CDTMR.lat + 1 / 110.574]);
    const pxPerKm = Math.hypot(cdN[0] - cd[0], cdN[1] - cd[1]);
    const ringLayer = g.append('g').style('pointer-events', 'none');
    [2, 5, 10].forEach(km => {
        ringLayer.append('circle')
            .attr('cx', cd[0]).attr('cy', cd[1]).attr('r', km * pxPerKm)
            .attr('fill', 'none').attr('stroke', '#c0392b')
            .attr('stroke-opacity', 0.5).attr('stroke-width', 1).attr('stroke-dasharray', '4 4');
        ringLayer.append('text')
            .attr('x', cd[0]).attr('y', cd[1] - km * pxPerKm + 11)
            .attr('text-anchor', 'middle').attr('font-size', 9)
            .attr('font-weight', 700).attr('fill', '#b03a2e').text(km + ' km');
    });
    const cdtmrMark = g.append('g').attr('transform', `translate(${cd[0]},${cd[1]})`).style('cursor', 'pointer');
    cdtmrMark.append('circle').attr('r', 6).attr('fill', 'none').attr('stroke', '#c0392b').attr('stroke-width', 2);
    cdtmrMark.append('circle').attr('r', 1.8).attr('fill', '#c0392b');
    cdtmrMark.on('mouseover', (e) => showTip(`
        <div style="background:#e74c3c;padding:9px 13px;color:#fff;font-weight:700;font-size:13px;">CDTMR Tanger</div>
        <div style="padding:10px 13px;font-size:11px;color:#cfe3ee;">
          Centre de Diagnostic et de Traitement des Maladies Respiratoires<br>
          <span style="color:#ffd60a;">Cercles = 2 / 5 / 10 km d'accessibilité</span></div>`, e))
        .on('mousemove', moveTip).on('mouseout', hideTip);

    // ── Zoom / pan ──
    svg.call(d3.zoom().scaleExtent([1, 10]).on('zoom', (e) => g.attr('transform', e.transform)));

    drawLegend(container, color, maxCas);
}

// ── Légende : gradient de couleur (cas par commune) ───────────────────────────
function drawLegend(container, color, maxCas) {
    const old = container.querySelector('.d3-legend');
    if (old) old.remove();
    const div = document.createElement('div');
    div.className = 'd3-legend';
    div.style.cssText = `position:absolute;right:14px;bottom:14px;background:rgba(255,255,255,.96);
        border:1px solid #e0e7ec;border-radius:12px;padding:12px 14px;font-size:11px;color:#1a2e3b;
        font-family:Montserrat,sans-serif;min-width:170px;box-shadow:0 6px 20px rgba(26,60,110,.18);`;

    // barre de gradient (0 → max)
    const steps = 24;
    const stops = Array.from({ length: steps }, (_, i) =>
        `${color(maxCas * i / (steps - 1))} ${Math.round(i / (steps - 1) * 100)}%`).join(',');

    div.innerHTML = `
        <div style="font-weight:700;color:${NAVY};margin-bottom:8px;">Cas par commune (zone de proximité)</div>
        <div style="height:12px;border-radius:6px;background:linear-gradient(90deg,${stops});
             border:1px solid rgba(0,0,0,.1);"></div>
        <div style="display:flex;justify-content:space-between;margin-top:4px;font-size:10px;color:#6b8294;">
            <span>0</span><span>${Math.round(maxCas).toLocaleString('fr-FR')} cas</span></div>
        <hr style="border:none;border-top:1px solid #eef2f5;margin:9px 0;">
        <div style="display:flex;align-items:center;gap:8px;margin:3px 0;">
            <span style="width:11px;height:11px;border-radius:50%;background:${NAVY};border:1.5px solid #fff;box-shadow:0 0 0 1px ${NAVY};display:inline-block;"></span>Centre de santé (survol)</div>
        <div style="display:flex;align-items:center;gap:8px;margin:3px 0;">
            <span style="width:13px;height:13px;border-radius:50%;border:2px solid #c0392b;display:inline-block;"></span>CDTMR + cercles km</div>
        <div style="font-size:9px;color:#9fb3c8;margin-top:6px;">Cellule = commune/centre · molette = zoom</div>`;
    container.appendChild(div);
}

// ── Tableau : foyers par commune / centre (classés par nb de cas) ─────────────
function renderTable(centres) {
    const tbody = document.getElementById('table-map');
    const label = document.getElementById('map-total-label');
    const rows = [...(centres || [])].sort((a, b) => b.nb_cas - a.nb_cas);
    if (label) label.textContent = `${rows.length} communes / centres`;

    tbody.innerHTML = rows.map((c, i) => {
        const extraPur = Math.max(0, c.nb_extra_pulmonaire - c.nb_mixte);
        return `
        <tr>
            <td style="color:var(--text-light);font-weight:600;">${i + 1}</td>
            <td><strong>${c.nom_centre}</strong></td>
            <td>${c.type_centre}</td>
            <td><strong style="color:var(--navy)">${c.nb_cas.toLocaleString('fr-FR')}</strong></td>
            <td style="color:${NAVY}">${c.nb_pulmonaire}</td>
            <td style="color:${TEAL}">${extraPur}</td>
            <td style="color:${GREEN}">${c.nb_mixte}</td>
            <td><span style="background:rgba(26,60,110,.1);padding:3px 8px;border-radius:6px;font-size:11px;font-weight:700;color:var(--navy);">${c.distance_cdtmr_km} km</span></td>
        </tr>`;
    }).join('') ||
        '<tr><td colspan="8" style="text-align:center;color:var(--text-light);padding:20px;">Aucune donnée</td></tr>';
}

// Télécharge le détail par centre en PDF (généré côté serveur, ReportLab)
async function exportCentresPDF(btn) {
    const token = localStorage.getItem('sentio_token');
    const qs = anneeMapActive ? `?annee=${anneeMapActive}` : '';
    const old = btn ? btn.innerHTML : '';
    if (btn) { btn.disabled = true; btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Génération…'; }
    try {
        const res = await fetch('/api/map/centres/export/pdf' + qs, {
            headers: { 'Authorization': 'Bearer ' + token },
        });
        if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.error || 'Export échoué'); }
        const blob = await res.blob();
        const url  = URL.createObjectURL(blob);
        const a    = document.createElement('a');
        a.href = url;
        a.download = `detail_centres_TB${anneeMapActive ? '_' + anneeMapActive : ''}.pdf`;
        document.body.appendChild(a); a.click(); a.remove();
        URL.revokeObjectURL(url);
    } catch (e) {
        alert('Erreur export PDF : ' + e.message);
    } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = old; }
    }
}

window.addEventListener('resize', () => { if (_lastData) drawMap(_lastData); });
loadMap();
