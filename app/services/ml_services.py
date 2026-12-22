"""
ml_services.py — Services ML pour Sentio TB Tanger
Anomalie  : Isolation Forest, Z-score, CUSUM
Prédiction: Prophet, SARIMA, XGBoost
"""

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy import text


# ── Requêtes SQL ───────────────────────────────────────────────────────────────

_SQL_MENSUEL = """
    SELECT t.annee, t.mois, t.nom_mois, COUNT(f.id_cas) AS nb_cas
    FROM fait_cas_tb f
    JOIN dim_temps t ON f.id_temps = t.id_temps
    GROUP BY t.annee, t.mois, t.nom_mois
    ORDER BY t.annee, t.mois
"""

_SQL_HEBDO = """
    SELECT t.annee, t.semaine, COUNT(f.id_cas) AS nb_cas
    FROM fait_cas_tb f
    JOIN dim_temps t ON f.id_temps = t.id_temps
    GROUP BY t.annee, t.semaine
    ORDER BY t.annee, t.semaine
"""

_SQL_COMMUNE = """
    SELECT l.commune, COUNT(f.id_cas) AS nb_cas
    FROM fait_cas_tb f
    JOIN dim_lieu l ON f.id_lieu = l.id_lieu
    GROUP BY l.commune
    ORDER BY nb_cas DESC
"""


# ── Chargement des données ─────────────────────────────────────────────────────

def _serie_mensuelle(engine, annees=None, site_maladie=None) -> pd.DataFrame:
    """
    Charge la série mensuelle de cas TB.
    Filtres optionnels : annees (liste), site_maladie (str partiel).
    """
    conds, params = [], {}

    if annees:
        safe = [int(a) for a in annees if str(a).strip().isdigit()]
        if safe:
            clause = ",".join(str(a) for a in safe)
            conds.append(f"t.annee IN ({clause})")

    if site_maladie:
        conds.append("m.site_maladie ILIKE :site_maladie")
        params["site_maladie"] = f"%{site_maladie}%"

    where = ("WHERE " + " AND ".join(conds)) if conds else ""

    sql = f"""
        SELECT t.annee, t.mois, t.nom_mois, COUNT(f.id_cas) AS nb_cas
        FROM fait_cas_tb f
        JOIN dim_temps   t ON f.id_temps   = t.id_temps
        JOIN dim_maladie m ON f.id_maladie = m.id_maladie
        {where}
        GROUP BY t.annee, t.mois, t.nom_mois
        ORDER BY t.annee, t.mois
    """
    df = pd.read_sql(text(sql), engine, params=params or None)

    if df.empty:
        raise ValueError(
            f"Aucune donnée disponible"
            f"{' pour les années ' + str(annees) if annees else ''}"
            f"{' et site TB ' + site_maladie if site_maladie else ''}."
        )

    df["date"] = pd.to_datetime(
        df[["annee", "mois"]].rename(columns={"annee": "year", "mois": "month"}).assign(day=1)
    )
    return df.set_index("date").sort_index()


# ── Niveau de criticité des anomalies ────────────────────────────────────────
def _alert_level(score_or_z, methode: str) -> str:
    """
    Retourne le niveau de criticité : rouge / orange / vert.
    """
    if methode == "isolation-forest":
        # Score < 0 = anomalie ; plus négatif = plus critique
        if score_or_z < -0.15:  return "rouge"
        if score_or_z < -0.05:  return "orange"
        return "vert"
    elif methode == "zscore":
        if score_or_z >= 3.5:   return "rouge"
        if score_or_z >= 2.5:   return "orange"
        return "vert"
    elif methode == "cusum":
        if score_or_z >= 8.0:   return "rouge"
        if score_or_z >= 5.0:   return "orange"
        return "vert"
    return "vert"


def _serie_hebdomadaire(engine) -> pd.DataFrame:
    return pd.read_sql(text(_SQL_HEBDO), engine)


# ── Détection d'anomalies ──────────────────────────────────────────────────────

class DetecteurAnomalies:
    """Trois méthodes de détection d'anomalies sur la série mensuelle de cas TB."""

    def __init__(self, engine):
        self.engine = engine

    # ── Isolation Forest ──────────────────────────────────────────────────────

    def isolation_forest(self, contamination: float = 0.05,
                         annees=None, site_maladie=None) -> dict:
        from sklearn.ensemble import IsolationForest

        df = _serie_mensuelle(self.engine, annees, site_maladie)
        X  = df[["nb_cas"]].values

        model = IsolationForest(contamination=contamination, random_state=42)
        df = df.copy()
        df["anomalie"] = model.fit_predict(X)
        df["score"]    = model.decision_function(X)

        # Calcul du niveau de criticité
        df["niveau_criticite"] = df["score"].apply(
            lambda s: _alert_level(s, "isolation-forest"))

        anomalies = df[df["anomalie"] == -1].reset_index()
        serie     = df[["nb_cas", "anomalie", "score", "niveau_criticite"]].reset_index()

        anom_records = []
        for _, r in anomalies.iterrows():
            anom_records.append({
                "date":            str(r["date"])[:7],
                "nb_cas":          int(r["nb_cas"]),
                "score":           round(float(r["score"]), 4),
                "niveau_criticite": r["niveau_criticite"],
            })

        return {
            "methode":          "Isolation Forest",
            "contamination":    contamination,
            "site_maladie":     site_maladie,
            "nb_anomalies":     int(len(anomalies)),
            "anomalies":        anom_records,
            "serie":            _to_records(serie),
        }

    # ── Z-score ───────────────────────────────────────────────────────────────

    def zscore(self, seuil: float = 2.5, annees=None, site_maladie=None) -> dict:
        df = _serie_mensuelle(self.engine, annees, site_maladie).copy()
        df["zscore"]  = np.abs(stats.zscore(df["nb_cas"]))
        df["anomalie"] = df["zscore"] > seuil
        df["niveau_criticite"] = df["zscore"].apply(
            lambda z: _alert_level(z, "zscore"))

        anomalies = df[df["anomalie"]].reset_index()
        serie     = df[["nb_cas", "zscore", "anomalie", "niveau_criticite"]].reset_index()

        anom_records = []
        for _, r in anomalies.iterrows():
            anom_records.append({
                "date":            str(r["date"])[:7],
                "nb_cas":          int(r["nb_cas"]),
                "zscore":          round(float(r["zscore"]), 4),
                "niveau_criticite": r["niveau_criticite"],
            })

        return {
            "methode":       "Z-score",
            "seuil":         seuil,
            "site_maladie":  site_maladie,
            "nb_anomalies":  int(len(anomalies)),
            "anomalies":     anom_records,
            "serie":         _to_records(serie),
        }

    # ── CUSUM ─────────────────────────────────────────────────────────────────

    def cusum(self, k: float = 0.5, h: float = 5.0,
              annees=None, site_maladie=None) -> dict:
        """CUSUM bilatéral normalisé avec calcul de criticité."""
        df     = _serie_mensuelle(self.engine, annees, site_maladie).copy()
        valeurs = df["nb_cas"].values.astype(float)
        mu     = valeurs.mean()
        sigma  = valeurs.std() or 1.0

        n, c_pos, c_neg = len(valeurs), np.zeros(len(valeurs)), np.zeros(len(valeurs))
        for i in range(1, n):
            xi       = (valeurs[i] - mu) / sigma
            c_pos[i] = max(0.0, c_pos[i - 1] + xi - k)
            c_neg[i] = max(0.0, c_neg[i - 1] - xi - k)

        df["cusum_pos"] = c_pos
        df["cusum_neg"] = c_neg
        df["anomalie"]  = (c_pos > h) | (c_neg > h)
        df["niveau_criticite"] = df["cusum_pos"].apply(
            lambda v: _alert_level(v, "cusum"))

        anomalies = df[df["anomalie"]].reset_index()
        serie     = df[["nb_cas", "cusum_pos", "cusum_neg",
                        "anomalie", "niveau_criticite"]].reset_index()

        anom_records = []
        for _, r in anomalies.iterrows():
            anom_records.append({
                "date":            str(r["date"])[:7],
                "nb_cas":          int(r["nb_cas"]),
                "cusum_pos":       round(float(r["cusum_pos"]), 4),
                "cusum_neg":       round(float(r["cusum_neg"]), 4),
                "niveau_criticite": r["niveau_criticite"],
            })

        return {
            "methode":      "CUSUM",
            "k":            k,
            "h":            h,
            "site_maladie": site_maladie,
            "nb_anomalies": int(len(anomalies)),
            "anomalies":    anom_records,
            "serie":        _to_records(serie),
        }

    # ── Rapport combiné ───────────────────────────────────────────────────────

    def rapport_complet(self, contamination=0.05, seuil_z=2.5, k=0.5, h=5.0,
                        annees=None, site_maladie=None) -> dict:
        """Consensus : dates signalées par ≥ 2 méthodes sur les 3."""
        res_if    = self.isolation_forest(contamination, annees, site_maladie)
        res_z     = self.zscore(seuil_z, annees, site_maladie)
        res_cusum = self.cusum(k, h, annees, site_maladie)

        dates_if = {str(r["date"]) for r in res_if["anomalies"]}
        dates_z = {str(r["date"]) for r in res_z["anomalies"]}
        dates_cusum = {str(r["date"]) for r in res_cusum["anomalies"]}

        toutes = dates_if | dates_z | dates_cusum
        consensus = sorted(
            d for d in toutes
            if sum([d in dates_if, d in dates_z, d in dates_cusum]) >= 2
        )

        return {
            "isolation_forest": res_if,
            "zscore": res_z,
            "cusum": res_cusum,
            "anomalies_consensus": consensus,
            "nb_consensus": len(consensus),
        }


# ── Prédiction ────────────────────────────────────────────────────────────────

class PredicteurTB:
    """Trois modèles de prévision de la série mensuelle de cas TB."""

    def __init__(self, engine):
        self.engine = engine

    # ── Prophet ───────────────────────────────────────────────────────────────

    def prophet(self, horizon_mois: int = 6, annees=None) -> dict:
        from prophet import Prophet

        df = _serie_mensuelle(self.engine, annees)
        if len(df) < 6:
            raise ValueError(f"Données insuffisantes ({len(df)} mois). Sélectionnez au moins 2 années.")
        prophet_df = (
            df[["nb_cas"]].reset_index()
            .rename(columns={"date": "ds", "nb_cas": "y"})
        )

        def _build():
            return Prophet(
                seasonality_mode="additive",
                yearly_seasonality=True,
                weekly_seasonality=False,
                daily_seasonality=False,
                changepoint_prior_scale=0.05,
            )

        # ── Validation hors-échantillon (backtest) : on retient les N derniers mois ──
        test_metrics = {}
        n_test = N_BACKTEST if len(prophet_df) >= N_BACKTEST + 6 else 0
        if n_test:
            train_bt = prophet_df.iloc[:-n_test]
            test_bt  = prophet_df.iloc[-n_test:]
            m_bt = _build()
            m_bt.fit(train_bt)
            fc_bt   = m_bt.predict(m_bt.make_future_dataframe(periods=n_test, freq="MS"))
            yhat_bt = fc_bt.iloc[-n_test:]["yhat"].values
            test_metrics = _metrics_test(test_bt["y"].values, yhat_bt)

        # ── Modèle final entraîné sur TOUTES les données (ajustement + prévision) ──
        model = _build()
        model.fit(prophet_df)

        futur = model.make_future_dataframe(periods=horizon_mois, freq="MS")
        prev  = model.predict(futur)

        in_mask  = prev["ds"].isin(prophet_df["ds"])
        in_s     = prev[in_mask].copy().reset_index(drop=True)
        out_s    = prev[~in_mask][["ds", "yhat", "yhat_lower", "yhat_upper"]].copy()

        y_true = prophet_df["y"].values
        y_pred = in_s["yhat"].values

        rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
        mae  = float(np.mean(np.abs(y_true - y_pred)))
        mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1))) * 100)
        ss_res = np.sum((y_true - y_pred) ** 2)
        ss_tot = np.sum((y_true - y_true.mean()) ** 2)
        r2   = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0

        historique = [
            {
                "ds":       str(row["ds"])[:7],
                "y_reel":   float(prophet_df.loc[i, "y"]),
                "yhat":     float(row["yhat"]),
                "residual": float(prophet_df.loc[i, "y"] - row["yhat"]),
            }
            for i, (_, row) in enumerate(in_s.iterrows())
        ]

        composantes = {
            "trend":  [{"ds": str(r["ds"])[:7], "v": round(float(r["trend"]), 2)} for _, r in prev.iterrows()],
            "yearly": [{"ds": str(r["ds"])[:7], "v": round(float(r["yearly"]), 2)} for _, r in prev.iterrows()] if "yearly" in prev.columns else [],
        }

        return {
            "methode":     "Prophet",
            "horizon_mois": horizon_mois,
            "rmse": round(rmse, 2),
            "mae":  round(mae, 2),
            "mape": round(mape, 1),
            "r2":   round(r2, 3),
            "n_test": n_test,
            **test_metrics,
            "historique":  historique,
            "previsions":  _to_records(out_s),
            "composantes": composantes,
        }

    # ── SARIMA ────────────────────────────────────────────────────────────────

    def sarima(self, horizon_mois: int = 6, annees=None) -> dict:
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        df    = _serie_mensuelle(self.engine, annees)
        if len(df) < 15:
            raise ValueError(f"Données insuffisantes pour SARIMA ({len(df)} mois). Minimum 15 mois requis.")
        serie = df["nb_cas"].astype(float)
        dates = df.index

        # ── Validation hors-échantillon (backtest) — on garde ≥ 15 mois pour entraîner ──
        test_metrics = {}
        n_test = N_BACKTEST if len(serie) - N_BACKTEST >= 15 else 0
        if n_test:
            train_bt = serie.iloc[:-n_test]
            test_bt  = serie.iloc[-n_test:]
            res_bt   = SARIMAX(train_bt, order=(1, 1, 1),
                               seasonal_order=(1, 1, 1, 12)).fit(disp=False)
            fc_bt    = res_bt.get_forecast(steps=n_test).predicted_mean.values
            test_metrics = _metrics_test(test_bt.values, fc_bt)

        # ── Modèle final entraîné sur TOUTES les données (ajustement + prévision) ──
        model = SARIMAX(serie, order=(1, 1, 1), seasonal_order=(1, 1, 1, 12))
        res   = model.fit(disp=False)

        prev    = res.get_forecast(steps=horizon_mois)
        prev_df = prev.summary_frame(alpha=0.05).reset_index()
        prev_df = prev_df.rename(columns={
            "index":          "date",
            "mean":           "nb_cas_prevu",
            "mean_ci_lower":  "ic_bas",
            "mean_ci_upper":  "ic_haut",
        })

        fitted    = res.fittedvalues
        y_true    = serie.values
        y_pred    = fitted.values
        residuals = y_true - y_pred

        rmse = float(np.sqrt(np.mean(residuals ** 2)))
        mae  = float(np.mean(np.abs(residuals)))
        mape = float(np.mean(np.abs(residuals / np.maximum(y_true, 1))) * 100)
        ss_res = float(np.sum(residuals ** 2))
        ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
        r2   = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0

        historique = [
            {
                "ds":       str(d)[:7],
                "y_reel":   float(y),
                "yhat":     float(yh),
                "residual": float(r),
            }
            for d, y, yh, r in zip(dates, y_true, y_pred, residuals)
        ]

        return {
            "methode":      "SARIMA(1,1,1)(1,1,1)[12]",
            "horizon_mois": horizon_mois,
            "aic":  round(float(res.aic), 2),
            "bic":  round(float(res.bic), 2),
            "rmse": round(rmse, 2),
            "mae":  round(mae,  2),
            "mape": round(mape, 1),
            "r2":   round(r2,   3),
            "n_test": n_test,
            **test_metrics,
            "historique": historique,
            "previsions": _to_records(prev_df[["date", "nb_cas_prevu", "ic_bas", "ic_haut"]]),
        }

    # ── XGBoost ───────────────────────────────────────────────────────────────

    def xgboost(self, horizon_mois: int = 6, n_lags: int = 3, annees=None) -> dict:
        from xgboost import XGBRegressor

        df    = _serie_mensuelle(self.engine, annees)
        if len(df) < n_lags + 4:
            raise ValueError(f"Données insuffisantes pour XGBoost ({len(df)} mois, n_lags={n_lags}).")
        serie = df["nb_cas"].values.astype(float)
        dates = df.index

        X, y = _construire_features_lag(serie, n_lags)
        dates_pred = dates[n_lags:]

        def _build():
            return XGBRegressor(n_estimators=100, learning_rate=0.1, random_state=42)

        # ── Modèle final sur TOUTES les données (ajustement + importance + prévision) ──
        model = _build()
        model.fit(X, y)
        y_pred_all = model.predict(X)
        residuals  = y - y_pred_all

        m_in = _metrics(y, y_pred_all)                       # ajustement (in-sample)
        rmse, mae, mape, r2 = m_in["rmse"], m_in["mae"], m_in["mape"], m_in["r2"]

        feature_names = [f"Lag {i+1}" for i in range(n_lags)]
        importances   = model.feature_importances_.tolist()

        # ── Validation hors-échantillon (backtest récursif sur les N derniers mois) ──
        test_metrics, preds_bt = {}, []
        n_test = N_BACKTEST if len(serie) - N_BACKTEST >= n_lags + 4 else 0
        if n_test:
            serie_tr = serie[:-n_test]
            X_tr, y_tr = _construire_features_lag(serie_tr, n_lags)
            m_bt = _build()
            m_bt.fit(X_tr, y_tr)
            buf = list(serie_tr[-n_lags:])
            for _ in range(n_test):
                p = float(m_bt.predict(np.array(buf[-n_lags:]).reshape(1, -1))[0])
                preds_bt.append(p)
                buf.append(p)
            test_metrics = _metrics_test(serie[-n_test:], preds_bt)

        # Historique : les N derniers mois = "test" (prédiction hors-échantillon),
        # le reste = "train" (ajustement in-sample).
        split_idx = len(y) - n_test
        historique = []
        for i, (d, yr, yp, r) in enumerate(zip(dates_pred, y, y_pred_all, residuals)):
            is_test  = n_test and i >= split_idx
            yhat_used = preds_bt[i - split_idx] if is_test else float(yp)
            historique.append({
                "ds":       str(d)[:7],
                "y_reel":   float(yr),
                "yhat":     float(yhat_used),
                "residual": float(yr - yhat_used),
                "split":    "test" if is_test else "train",
            })

        hist = list(serie[-n_lags:])
        previsions_val = []
        for _ in range(horizon_mois):
            pred = float(model.predict(np.array(hist[-n_lags:]).reshape(1, -1))[0])
            previsions_val.append(max(0, round(pred)))
            hist.append(pred)

        dates_futures = pd.date_range(
            start=df.index[-1] + pd.DateOffset(months=1),
            periods=horizon_mois,
            freq="MS",
        )

        return {
            "methode":      "XGBoost",
            "n_lags":       n_lags,
            "horizon_mois": horizon_mois,
            "rmse":         round(rmse, 2),
            "mae":          round(mae,  2),
            "mape":         round(mape, 1),
            "r2":           round(r2,   3),
            "n_test":       n_test,
            **test_metrics,
            "feature_importance": [
                {"feature": fn, "importance": round(float(imp), 4)}
                for fn, imp in sorted(zip(feature_names, importances), key=lambda x: -x[1])
            ],
            "historique": historique,
            "previsions": [
                {"date": str(d.date()), "nb_cas_prevu": v}
                for d, v in zip(dates_futures, previsions_val)
            ],
        }

    # ── Comparaison ───────────────────────────────────────────────────────────

    def comparer_modeles(self, horizon_mois: int = 6) -> dict:
        """Lance les 3 modèles et retourne un résumé comparatif."""
        resultats = {}
        for nom, methode in [
            ("prophet", self.prophet),
            ("sarima", self.sarima),
            ("xgboost", self.xgboost),
        ]:
            try:
                resultats[nom] = methode(horizon_mois)
            except Exception as e:
                resultats[nom] = {"methode": nom, "erreur": str(e)}

        return resultats


# ── Utilitaires internes ───────────────────────────────────────────────────────

# Fenêtre de validation hors-échantillon (backtest) : les N derniers mois
# sont mis de côté, le modèle est entraîné sur le reste puis testé dessus.
N_BACKTEST = 6


def _metrics(y_true, y_pred) -> dict:
    """Calcule RMSE / MAE / MAPE / R² entre valeurs réelles et prédites."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    err    = y_true - y_pred
    rmse   = float(np.sqrt(np.mean(err ** 2)))
    mae    = float(np.mean(np.abs(err)))
    mape   = float(np.mean(np.abs(err / np.maximum(y_true, 1))) * 100)
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    r2     = float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0
    return {"rmse": round(rmse, 2), "mae": round(mae, 2),
            "mape": round(mape, 1), "r2": round(r2, 3)}


def _metrics_test(y_true, y_pred) -> dict:
    """Mêmes métriques mais suffixées '_test' (validation hors-échantillon)."""
    m = _metrics(y_true, y_pred)
    return {f"{k}_test": v for k, v in m.items()}


def _construire_features_lag(serie: np.ndarray, n_lags: int):
    X, y = [], []
    for i in range(n_lags, len(serie)):
        X.append(serie[i - n_lags: i])
        y.append(serie[i])
    return np.array(X), np.array(y)


def _to_records(df: pd.DataFrame) -> list:
    """Convertit un DataFrame en liste de dicts JSON-sérialisables."""
    out = df.copy()
    for col in out.select_dtypes(include=["datetime64", "datetimetz"]).columns:
        out[col] = out[col].astype(str)
    for col in out.select_dtypes(include=["bool"]).columns:
        out[col] = out[col].astype(int)
    return out.to_dict("records")


# ── Cache des résultats (modèles entraînés une seule fois au démarrage) ────────
#
# Plutôt que de réentraîner les modèles à chaque clic dans l'interface, on les
# entraîne UNE fois au lancement de l'application (voir prechauffer_modeles) et
# on garde les résultats ici, en mémoire. Les pages affichent alors directement
# le contenu du cache : plus rapide et plus stable, même avec beaucoup de cas.
_CACHE_RESULTATS = {}


def prechauffer_modeles(engine, horizon_mois: int = 12, seuil_z: float = 1.5):
    """
    Entraîne tous les modèles une seule fois et met les résultats en cache.

    Appelée au démarrage de l'application. Chaque modèle est protégé par un
    try/except : si l'un échoue (ex. données insuffisantes), les autres restent
    disponibles et l'application démarre quand même.
    """
    det  = DetecteurAnomalies(engine)
    pred = PredicteurTB(engine)

    resultats = {}

    # Détection des mois inhabituels (rapide) — rapport combiné des 3 méthodes.
    try:
        resultats["anomalies"] = det.rapport_complet(seuil_z=seuil_z)
    except Exception as e:
        resultats["anomalies"] = {"erreur": str(e)}

    # Prévisions (lentes à entraîner) — c'est surtout ça qu'on évite de refaire.
    for nom, fonction in [
        ("sarima",  lambda: pred.sarima(horizon_mois)),
        ("prophet", lambda: pred.prophet(horizon_mois)),
        ("xgboost", lambda: pred.xgboost(horizon_mois)),
    ]:
        try:
            resultats[nom] = fonction()
        except Exception as e:
            resultats[nom] = {"erreur": str(e)}

    _CACHE_RESULTATS.clear()
    _CACHE_RESULTATS.update(resultats)
    return _CACHE_RESULTATS


def resultat_cache(cle: str):
    """Renvoie le résultat déjà entraîné pour une clé donnée, ou None si absent."""
    return _CACHE_RESULTATS.get(cle)


def vider_cache_modeles():
    """Vide le cache pour forcer un réentraînement (à appeler après un ETL)."""
    _CACHE_RESULTATS.clear()
