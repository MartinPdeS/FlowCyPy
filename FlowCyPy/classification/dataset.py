"""Aligned arrays for evaluation across independent acquisitions."""

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True, kw_only=True)
class Dataset:
    """Numeric observations and labels in row order.

    Parameters
    ----------
    features : ndarray
        Matrix of shape (observations, features).
    labels : ndarray
        One population name per observation.
    feature_names : tuple
        Column identities including channel and metric in measurement order.
    keys : ndarray, optional
        Source row identifiers, e.g. segment and peak indices.
    """

    features: np.ndarray
    labels: np.ndarray
    feature_names: tuple
    keys: np.ndarray | None = None

    def __post_init__(self):
        features = np.asarray(self.features, dtype=float)
        labels = np.asarray(self.labels)
        if labels.ndim != 1 or features.shape != (len(labels), len(self.feature_names)) or not self.feature_names:
            raise ValueError("Expected aligned labels and named feature columns.")
        if len(set(self.feature_names)) != len(self.feature_names) or not np.isfinite(features).all():
            raise ValueError("Expected distinct features and finite observations.")
        if self.keys is not None and len(self.keys) != len(labels):
            raise ValueError("Keys must align with observations.")
        object.__setattr__(self, "features", features)
        object.__setattr__(self, "labels", labels)
        object.__setattr__(self, "feature_names", tuple(self.feature_names))
