"""
pdf_charts.py — Graphiques professionnels et épurés pour les exports PDF Sentio.

Chaque fonction renvoie directement un objet Image ReportLab, DÉJÀ dimensionné
(largeur fixe, hauteur proportionnelle au contenu). On évite ainsi les images
« zoomées », les barres géantes quand il y a peu de catégories, et les grands
vides blancs dans le PDF.
"""

import io

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.platypus import Image as RLImage

# ── Palette moderne et sobre ──────────────────────────────────────────────────
INK   = "#2E3A46"
BLUE  = "#3D5A80"
SKY   = "#98C1D9"
CORAL = "#EE6C4D"
GRID  = "#ECF0F4"
MUTED = "#9AA7B2"
PALETTE = [BLUE, SKY, CORAL, "#6B9080", "#A98467", "#B5838D", "#7C9EB2", "#C9ADA7"]
NAVY, TEAL = BLUE, SKY   # compat anciens imports

# Largeur d'une image dans le PDF (points). ~ largeur utile d'une page A4.
IMG_W = 452

plt.rcParams.update({
    "font.family":      "DejaVu Sans",
    "font.size":        9,
    "axes.titlesize":   12,
    "axes.titleweight": "bold",
    "axes.titlecolor":  INK,
    "axes.labelcolor":  MUTED,
    "text.color":       INK,
    "xtick.color":      MUTED,
    "ytick.color":      MUTED,
    "figure.facecolor": "white",
    "axes.facecolor":   "white",
})


def _clean(ax, titre="", ylabel=""):
    for cote in ("top", "right", "left"):
        ax.spines[cote].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=1, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=8)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=8.5)
    if titre:
        ax.set_title(titre, pad=12, loc="left")


def _labels_x(ax, labels, n_max=8):
    n = len(labels)
    step = max(1, n // n_max)
    idx = list(range(0, n, step))
    ax.set_xticks(idx)
    ax.set_xticklabels([labels[i] for i in idx], rotation=0, fontsize=7.5)


def _image(fig, width=IMG_W, halign="LEFT"):
    """Rend la figure en PNG net et renvoie une Image ReportLab dimensionnée
    (hauteur proportionnelle à la figure → jamais d'image déformée/zoomée)."""
    fig.tight_layout()
    ratio = fig.get_figheight() / fig.get_figwidth()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    img = RLImage(buf, width=width, height=width * ratio)
    img.hAlign = halign
    return img


# ── Série mensuelle (courbe + points inhabituels) ─────────────────────────────
def chart_serie_anomalies(serie, dates_anomalies):
    mois = [str(r.get("date"))[:7] for r in serie]
    vals = [float(r.get("nb_cas", 0) or 0) for r in serie]
    moyenne = sum(vals) / len(vals) if vals else 0

    fig, ax = plt.subplots(figsize=(7.6, 3.0))
    x = list(range(len(vals)))
    ax.fill_between(x, vals, color=SKY, alpha=0.22, zorder=1)
    ax.plot(x, vals, color=BLUE, linewidth=1.8, zorder=3)
    ax.axhline(moyenne, color=MUTED, linestyle="--", linewidth=1, zorder=2)
    ax.text(len(vals) - 1, moyenne, f"  moy. ≈ {moyenne:.0f}", va="center",
            ha="left", fontsize=7.5, color=MUTED)

    idx_anom = [i for i, m in enumerate(mois) if m in dates_anomalies]
    if idx_anom:
        ax.scatter(idx_anom, [vals[i] for i in idx_anom], s=38, color=CORAL,
                   edgecolor="white", linewidth=1.1, zorder=5)

    _clean(ax, "Évolution mensuelle des cas de tuberculose", "Nombre de cas")
    _labels_x(ax, mois)
    ax.set_ylim(bottom=0)
    ax.margins(x=0.02)
    handles = [
        plt.Line2D([0], [0], color=BLUE, linewidth=1.8, label="Cas mensuels"),
        plt.Line2D([0], [0], marker="o", color="white", markerfacecolor=CORAL,
                   markeredgecolor="white", markersize=8, label="Mois inhabituel"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.16),
              frameon=False, fontsize=8.5, ncol=2, columnspacing=2.2)
    return _image(fig)


# ── Historique + prévision ────────────────────────────────────────────────────
def chart_prevision(historique, previsions):
    mh = [str(r.get("ds"))[:7] for r in historique]
    vh = [float(r.get("y_reel", 0) or 0) for r in historique]
    mp = [str(r.get("date") or r.get("ds"))[:7] for r in previsions]
    vp = [float(r.get("nb_cas_prevu", r.get("yhat", 0)) or 0) for r in previsions]
    lo = [r.get("ic_bas", r.get("yhat_lower")) for r in previsions]
    hi = [r.get("ic_haut", r.get("yhat_upper")) for r in previsions]
    a_bande = (len(lo) == len(vp) and all(x is not None for x in lo)
               and all(x is not None for x in hi))

    fig, ax = plt.subplots(figsize=(7.6, 3.0))
    x_h = list(range(len(vh)))
    ax.plot(x_h, vh, color=BLUE, linewidth=1.9, zorder=4)
    if vp:
        x_p = list(range(len(vh) - 1, len(vh) - 1 + len(vp) + 1))
        y_p = ([vh[-1]] + vp) if vh else vp
        if a_bande:
            xb = list(range(len(vh), len(vh) + len(vp)))
            ax.fill_between(xb, lo, hi, color=CORAL, alpha=0.13, linewidth=0, zorder=2)
        ax.plot(x_p, y_p, color=CORAL, linewidth=1.9, linestyle="--",
                marker="o", markersize=3.5, zorder=4)
        ax.axvline(len(vh) - 1, color=GRID, linewidth=1, zorder=1)

    _clean(ax, "Cas observés et prévision", "Nombre de cas")
    _labels_x(ax, mh + mp)
    ax.set_ylim(bottom=0)
    ax.margins(x=0.02)
    handles = [
        plt.Line2D([0], [0], color=BLUE, linewidth=1.9, label="Cas observés"),
        plt.Line2D([0], [0], color=CORAL, linewidth=1.9, linestyle="--", label="Cas prévus"),
    ]
    if a_bande:
        handles.append(plt.Line2D([0], [0], color=CORAL, alpha=0.3, linewidth=8,
                                  label="Fourchette d'incertitude"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.16),
              frameon=False, fontsize=8.5, ncol=3, columnspacing=2.0)
    return _image(fig)


# ── Donut (ex. répartition par genre) ─────────────────────────────────────────
def chart_camembert(paires, titre=""):
    labels = [str(p[0]) for p in paires]
    vals   = [float(p[1] or 0) for p in paires]
    total  = sum(vals) or 1

    fig, ax = plt.subplots(figsize=(5.4, 2.9))
    _txts, autotxts = ax.pie(
        vals, colors=PALETTE[:len(vals)], startangle=90, counterclock=False,
        autopct=lambda p: f"{p:.1f}%", pctdistance=0.80,
        wedgeprops={"width": 0.40, "edgecolor": "white", "linewidth": 2},
    )[1:]
    for t in autotxts:
        t.set_color("white"); t.set_fontsize(8.5); t.set_fontweight("bold")
    ax.text(0, 0, f"{int(total)}\ncas", ha="center", va="center",
            fontsize=11, fontweight="bold", color=INK)
    if titre:
        ax.set_title(titre, pad=8, loc="center", color=INK)
    ax.legend([f"{l} ({v/total*100:.1f}%)" for l, v in zip(labels, vals)],
              loc="center left", bbox_to_anchor=(0.98, 0.5), frameon=False, fontsize=8.5)
    return _image(fig, width=360, halign="CENTER")


# ── Barres horizontales (hauteur adaptée au nombre de barres) ─────────────────
def chart_barres_h(paires, titre="", couleur=None):
    couleur = couleur or SKY
    labels = [str(p[0]) for p in paires][::-1]
    vals   = [float(p[1] or 0) for p in paires][::-1]
    n = len(vals)

    # Hauteur de figure proportionnelle : ~0,42 po par barre (+ marge titre).
    hauteur = max(1.4, 0.42 * n + 0.8)
    fig, ax = plt.subplots(figsize=(7.6, hauteur))

    barres = ax.barh(range(n), vals, color=couleur, height=0.6, zorder=3)
    ax.set_yticks(range(n))
    ax.set_yticklabels(labels, fontsize=8, color=INK)
    vmax = max(vals) if vals else 1
    for b, v in zip(barres, vals):
        ax.text(b.get_width() + vmax * 0.012, b.get_y() + b.get_height() / 2,
                f"{int(v)}", va="center", ha="left", fontsize=8, color=INK)
    for cote in ("top", "right", "bottom"):
        ax.spines[cote].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.set_xticks([])
    ax.tick_params(length=0)
    ax.set_xlim(0, vmax * 1.15)
    ax.margins(y=0.04)
    if titre:
        ax.set_title(titre, pad=10, loc="left")
    return _image(fig)
