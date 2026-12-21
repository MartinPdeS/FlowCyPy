"""Array-based binary classification regression tests."""

import numpy as np
import pytest
from FlowCyPy.classification import ClassificationProblem, classifiers


@pytest.fixture
def problem():
    """Evaluate equal-sized samples at one target per thousand negatives."""
    return ClassificationProblem(positive_population="target", negative_population="other", abundance={"target": 1, "other": 1000})


def test_projected_matrix(problem):
    """Match both empirical counts and an independently calculated rare-class precision."""
    labels = ["target"] * 10 + ["other"] * 1000
    scores = [2] * 9 + [0, 2] + [0] * 999
    result = problem.from_scores(labels=labels, scores=scores)
    np.testing.assert_array_equal(result.confusion_matrix(threshold=2), [[999, 1], [1, 9]])
    np.testing.assert_allclose(result.confusion_matrix(threshold=2, expected_events=1001000), [[999000, 1000], [100, 900]])
    thresholds, precision, recall = result.precision_recall_curve()
    np.testing.assert_array_equal(thresholds, [2, 0])
    np.testing.assert_allclose(precision, [9 / 19, 1 / 1001])
    np.testing.assert_allclose(recall, [0.9, 1])
    assert result.metrics(threshold=2)["specificity"] == pytest.approx(0.999)
    assert np.isnan(result.metrics(threshold=3)["precision"])
    assert result.select_threshold(minimum_precision=0.4) == 2
    with pytest.raises(ValueError, match="not reached"):
        result.select_threshold(minimum_precision=0.95)


@pytest.mark.parametrize("model", [classifiers.Threshold(), classifiers.LinearDiscriminant(), classifiers.QuadraticDiscriminant(), classifiers.LogisticRegression()])
def test_separated_populations(problem, model):
    """Check independent synthetic acquisitions and a redundant constant channel."""
    generator = np.random.default_rng(22)
    labels = np.tile(["target", "other"], 500)
    centers = np.where(labels == "target", 2, -2)
    training = np.column_stack((generator.normal(centers, 0.5), np.ones(len(labels))))
    testing = np.column_stack((generator.normal(centers, 0.5), np.ones(len(labels))))
    result = problem.evaluate(classifier=model, training_features=training, training_labels=labels, features=testing[::-1], labels=labels[::-1])
    assert np.mean((result.scores >= 0) == result.positive) > 0.99
    assert np.isfinite(result.scores).all()


@pytest.mark.parametrize("model", [classifiers.LinearDiscriminant(), classifiers.QuadraticDiscriminant()])
def test_gaussian_log_ratio(problem, model):
    """Two unit sample variances and means ±2 give log ratio 4x without ridge."""
    result = problem.evaluate(
        classifier=model,
        training_features=np.array([-3, -2, -1, 1, 2, 3])[:, None],
        training_labels=["other"] * 3 + ["target"] * 3,
        features=[[0], [10]],
        labels=["other", "target"],
    )
    np.testing.assert_allclose(result.scores, [0, 40 / (1 + 14 / 3 * model.regularization)], atol=1e-12)


def test_logistic_intercept(problem):
    """Constant observations leave only the empirical log odds."""
    result = problem.evaluate(
        classifier=classifiers.LogisticRegression(),
        training_features=np.ones((8, 2)),
        training_labels=["other"] * 6 + ["target"] * 2,
        features=[[1, 1], [1, 1]],
        labels=["other", "target"],
    )
    np.testing.assert_allclose(result.scores, np.log(1 / 3), atol=1e-5)


@pytest.mark.parametrize("labels,scores", [(["other"], [0]), (["other", "unknown"], [0, 1]), (["target", "other"], [1]), (["target", "other"], [0, np.nan])])
def test_invalid_scores(problem, labels, scores):
    """Reject missing populations and invalid predictions."""
    with pytest.raises(ValueError):
        problem.from_scores(labels=labels, scores=scores)


def test_independent_acquisitions(problem):
    """Validate grouped holdout, detector ranking, and finite-sample uncertainty."""
    from FlowCyPy.classification import Dataset

    rng = np.random.default_rng(42)
    labels = np.tile(["target", "other"], 50)
    datasets = []
    for _ in range(3):
        features = np.column_stack(((labels == "target") * 8 + rng.normal(0, 0.1, 100), rng.normal(size=100)))
        datasets.append(Dataset(features=features, labels=labels, feature_names=("signal", "noise")))
    training, validation, testing = datasets
    classifier = classifiers.LinearDiscriminant()
    subsets = problem.compare_channels(classifier=classifier, training=training, validation=validation)
    assert subsets[("signal",)].average_precision > subsets[("noise",)].average_precision
    groups = np.repeat(np.arange(5), 20)
    folds = problem.grouped_validation(classifier=classifier, dataset=training, groups=groups)
    assert len(folds) == 5 and all(fold.average_precision == pytest.approx(1) for fold in folds.values())
    threshold, scores = problem.validate_threshold(classifier=classifier, training=training, validation=validation, testing=testing, minimum_precision=0.8)
    assert scores.plot.abundance_sensitivity(threshold=threshold).data
    bounds = scores.confidence_intervals(threshold=threshold)
    assert bounds["precision"][0] < 0.1
    assert scores.bootstrap(threshold=threshold, repetitions=12, groups=groups)["precision"].shape == (12,)
    with pytest.raises(ValueError):
        problem.validate_threshold(classifier=classifier, training=training, validation=validation, testing=validation, minimum_precision=0.8)
