"""Array contracts for native clustering."""

import numpy as np
import pytest
from FlowCyPy.classification import DBSCAN, KMeans


@pytest.fixture
def features():
    """Two separated clusters in a non-contiguous two-column view."""
    random = np.random.default_rng(42)
    observations = random.normal(0, 0.03, (120, 4))
    observations[60:] += 3
    return observations[:, ::2]


@pytest.mark.parametrize("algorithm", [KMeans(number_of_clusters=2), DBSCAN(epsilon=0.25, minimum_samples=5)])
def test_cluster_labels(algorithm, features):
    """Check recovery independent of label numbering and array layout."""
    labels = algorithm.fit_predict(features=features)
    assert labels.shape == (120,)
    assert labels.dtype.kind == "i"
    assert np.unique(labels[:60]).size == np.unique(labels[60:]).size == 1
    assert labels[0] != labels[-1]
    assert np.all(labels >= 0)
    np.testing.assert_array_equal(labels, algorithm.fit_predict(features=features.copy()))


def test_seeded_kmeans(features):
    """The same seed replays a fit, including cluster numbering."""
    algorithm = KMeans(number_of_clusters=4)
    for seed in (2, 17):
        labels = algorithm.fit_predict(features=features, seed=seed)
        assert np.unique(labels).size == 4
        np.testing.assert_array_equal(labels, algorithm.fit_predict(features=features, seed=seed))


def test_dbscan_noise(features):
    """A distant observation has the noise label."""
    algorithm = DBSCAN(epsilon=0.25, minimum_samples=5)
    labels = algorithm.fit_predict(features=np.vstack([features, [50, -20]]))
    assert np.flatnonzero(labels == -1).tolist() == [120]


@pytest.mark.parametrize("algorithm", [KMeans(number_of_clusters=1), DBSCAN(epsilon=0.5, minimum_samples=2)])
@pytest.mark.parametrize("values", [[], [[np.inf]], [[np.nan]], [1, 2], np.empty((0, 2)), np.empty((2, 0)), np.ones((1, 2, 3))])
def test_invalid_features(algorithm, values):
    """Reject malformed input before entering a native solver."""
    with pytest.raises(ValueError):
        algorithm.fit_predict(features=values)


@pytest.mark.parametrize("count", [0, 4])
def test_cluster_count(count):
    """Cluster count must fit the number of rows."""
    with pytest.raises(ValueError):
        KMeans(number_of_clusters=count).fit_predict(features=[[1], [2], [3]])
