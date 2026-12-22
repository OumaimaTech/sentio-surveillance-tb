from .auth import auth_bp
from .stats import stats_bp
from .anomalies import anomalies_bp
from .predictions import predictions_bp
from .map import map_bp

__all__ = ["auth_bp", "stats_bp", "anomalies_bp", "predictions_bp", "map_bp"]
