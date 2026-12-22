/* chart-theme.js — adapte Chart.js au thème clair / sombre (texte des axes,
   légendes, grille). Chargé APRÈS chart.umd.min.js et AVANT le JS de la page,
   pour que les nouveaux graphiques héritent des bons défauts.                  */
(function () {
    if (typeof Chart === 'undefined') return;

    function isDark() { return document.documentElement.getAttribute('data-theme') === 'dark'; }
    function palette() {
        return isDark()
            ? { text: '#c2d2de', grid: 'rgba(255,255,255,0.09)' }
            : { text: '#4a6070', grid: 'rgba(26,60,110,0.07)' };
    }

    function applyDefaults() {
        var p = palette();
        Chart.defaults.color = p.text;            // ticks + légendes (si non surchargés)
        Chart.defaults.borderColor = p.grid;      // grille par défaut
        if (Chart.defaults.font) {
            Chart.defaults.font.family = "'Montserrat', sans-serif";
            Chart.defaults.font.size = 11;
            Chart.defaults.font.weight = '500';
        }

        // ── Polish global (rendu plus pro, sans toucher aux pages) ──
        // Infobulles : fond sombre, coins arrondis, pastille de couleur.
        var tt = Chart.defaults.plugins.tooltip;
        tt.backgroundColor = 'rgba(26,60,110,0.94)';
        tt.titleColor = '#ffffff';
        tt.bodyColor = '#eaf1f8';
        tt.padding = 10;
        tt.cornerRadius = 8;
        tt.boxPadding = 6;
        tt.usePointStyle = true;
        tt.titleFont = { family: "'Montserrat', sans-serif", weight: '700', size: 12 };
        tt.bodyFont = { family: "'Montserrat', sans-serif", size: 11 };

        // Légendes : pastilles rondes, plus d'air.
        var lg = Chart.defaults.plugins.legend.labels;
        lg.usePointStyle = true;
        lg.pointStyle = 'circle';
        lg.boxWidth = 8;
        lg.boxHeight = 8;
        lg.padding = 16;

        // Éléments : courbes lissées, points discrets, barres arrondies.
        Chart.defaults.elements.line.tension = 0.35;
        Chart.defaults.elements.line.borderWidth = 2.5;
        Chart.defaults.elements.point.radius = 3;
        Chart.defaults.elements.point.hoverRadius = 6;
        Chart.defaults.elements.point.hitRadius = 8;
        Chart.defaults.elements.bar.borderRadius = 6;
        Chart.defaults.elements.arc.borderWidth = 0;
    }
    applyDefaults();

    // Met à jour tous les graphiques déjà rendus (sur la page courante)
    function refresh() {
        applyDefaults();
        var p = palette();
        document.querySelectorAll('canvas').forEach(function (cv) {
            var c = (Chart.getChart && Chart.getChart(cv)) || null;
            if (!c || !c.options) return;
            var o = c.options;
            // Légende
            if (o.plugins && o.plugins.legend) {
                o.plugins.legend.labels = o.plugins.legend.labels || {};
                o.plugins.legend.labels.color = p.text;
            }
            // Axes : couleur des graduations + grille
            var sc = o.scales || {};
            Object.keys(sc).forEach(function (ax) {
                var s = sc[ax]; if (!s) return;
                s.ticks = s.ticks || {}; s.ticks.color = p.text;
                if (s.grid && s.grid.display !== false) s.grid.color = p.grid;
            });
            try { c.update('none'); } catch (e) { }
        });
    }
    window.refreshChartsTheme = refresh;

    // Rattrape les graphiques créés en asynchrone (chargement initial)
    [700, 1600, 3000].forEach(function (ms) { setTimeout(refresh, ms); });
})();
