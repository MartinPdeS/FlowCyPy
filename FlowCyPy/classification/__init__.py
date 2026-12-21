"""NumPy-only binary classification and prevalence-adjusted evaluation."""

from dataclasses import dataclass
import numpy as np
from . import classifiers
from .classifiers import Threshold, LinearDiscriminant, QuadraticDiscriminant, LogisticRegression
from .dataset import Dataset

__all__ = ["ClassificationProblem", "ClassificationResult", "Dataset", "Threshold", "LinearDiscriminant", "QuadraticDiscriminant", "LogisticRegression", "KMeans", "DBSCAN", "classifiers"]


def __getattr__(name):
    """Load native clustering only on demand."""
    if name in ("KMeans", "DBSCAN"):
        from ..digital_processing.classifier import KmeansClassifier, DBScanClassifier

        return KmeansClassifier if name == "KMeans" else DBScanClassifier
    raise AttributeError(name)


@dataclass(frozen=True, kw_only=True)
class ClassificationResult:
    """Scores, binary truth and target fraction for one evaluation set.

    Parameters
    ----------
    scores : ndarray
        Finite scores of shape (n,), larger values favor the positive class.
    positive : ndarray
        Boolean truth of shape (n,) with both classes represented.
    prevalence : float
        Target fraction in the population being evaluated.
    """

    scores: np.ndarray
    positive: np.ndarray
    prevalence: float
    class_names: tuple = ("Negative", "Positive")

    @property
    def plot(self):
        """Return plotting methods without importing Plotly for numerical work."""
        from .plots import EvaluationPlots

        return EvaluationPlots(result=self)

    def __post_init__(self):
        if self.positive.ndim != 1 or self.positive.dtype != bool or not self.positive.any() or self.positive.all():
            raise ValueError("Both classes are required for evaluation.")
        if self.scores.shape != self.positive.shape or not np.isfinite(self.scores).all():
            raise ValueError("Expected one finite score per label.")
        if not 0 < self.prevalence < 1:
            raise ValueError("Prevalence must lie strictly between zero and one.")

    def confusion_matrix(self, *, threshold, expected_events=None):
        """Return counts in [[TN, FP], [FN, TP]] order.

        Parameters
        ----------
        threshold : float
            Scores at or above this value are positive.
        expected_events : int, optional
            Project each class row to its expected abundance in this many
            events. Omit for integer counts in the evaluation sample.
        """
        if not np.isfinite(threshold):
            raise ValueError("Expected a finite threshold.")
        predicted = self.scores >= threshold
        matrix = np.bincount(2 * self.positive + predicted, minlength=4).reshape(2, 2)
        if expected_events is None:
            return matrix
        if not isinstance(expected_events, (int, np.integer)) or expected_events <= 0:
            raise ValueError("expected_events must be a positive integer.")
        sizes = np.array([1 - self.prevalence, self.prevalence]) * expected_events
        return matrix / matrix.sum(axis=1, keepdims=True) * sizes[:, None]

    def metrics(self, *, threshold):
        """Return abundance-adjusted precision and conditional rates at a cutoff.

        Precision is undefined (NaN) when no event is selected.
        """
        (tn, fp), (fn, tp) = self.confusion_matrix(threshold=threshold, expected_events=1)
        return dict(
            precision=tp / (tp + fp) if tp + fp else np.nan,
            recall=tp / (tp + fn),
            specificity=tn / (tn + fp),
            false_positive_rate=fp / (tn + fp),
        )

    def precision_recall_curve(self):
        """Return descending thresholds, projected precision and recall arrays.

        Each distinct score contributes a single operating point including
        all tied events. No artificial all-negative endpoint is appended.
        """
        order = np.argsort(self.scores)[::-1]
        scores = self.scores[order]
        ends = np.flatnonzero(np.r_[scores[1:] != scores[:-1], True])
        true_positive = np.cumsum(self.positive[order])[ends]
        positives = true_positive[-1]
        recall = true_positive / positives
        false_rate = (ends + 1 - true_positive) / (len(order) - positives)
        selected_positive = self.prevalence * recall
        precision = selected_positive / (selected_positive + (1 - self.prevalence) * false_rate)
        return scores[ends], precision, recall

    @property
    def average_precision(self):
        """Return the prevalence-weighted step integral of precision over recall."""
        _, precision, recall = self.precision_recall_curve()
        return float(precision @ np.diff(recall, prepend=0.0))

    def confidence_intervals(self, *, threshold, confidence=0.95):
        """Wilson intervals for independent observations, with conservative projected precision bounds.

        The two class rates use Bonferroni-adjusted levels. These intervals
        are approximate and conditional on a fixed threshold and prevalence.
        """
        from statistics import NormalDist

        if not 0 < confidence < 1:
            raise ValueError("Confidence must lie between zero and one.")
        z = NormalDist().inv_cdf(1 - (1 - confidence) / 4)
        matrix = self.confusion_matrix(threshold=threshold)
        intervals = {}
        for name, (miss, hit) in zip(("false_positive_rate", "recall"), matrix, strict=True):
            count = miss + hit
            rate = hit / count
            denominator = 1 + z**2 / count
            center = (rate + z**2 / (2 * count)) / denominator
            radius = z * np.sqrt(rate * (1 - rate) / count + z**2 / (4 * count**2)) / denominator
            intervals[name] = (max(0.0, center - radius), min(1.0, center + radius))
        low, high = intervals["false_positive_rate"]
        intervals["specificity"] = (1 - high, 1 - low)
        tpr = np.array(intervals["recall"]) * self.prevalence
        fpr = np.array([high, low]) * (1 - self.prevalence)
        intervals["precision"] = tuple(tpr / (tpr + fpr))
        return intervals

    def bootstrap(self, *, threshold, repetitions=1000, seed=42, groups=None):
        """Return resampled metric arrays. Pass acquisition IDs to resample whole acquisitions."""
        if not isinstance(repetitions, int) or repetitions < 1:
            raise ValueError("Expected positive repetitions.")
        rng = np.random.default_rng(seed)
        metrics = {key: np.full(repetitions, np.nan) for key in self.metrics(threshold=threshold)}
        if groups is not None:
            groups = np.asarray(groups)
            if groups.shape != self.positive.shape:
                raise ValueError("Expected one group per score.")
            partitions = [np.flatnonzero(groups == key) for key in np.unique(groups)]
        else:
            partitions = [np.flatnonzero(self.positive), np.flatnonzero(~self.positive)]
        for i in range(repetitions):
            if groups is not None:
                rows = np.concatenate([partitions[j] for j in rng.integers(len(partitions), size=len(partitions))])
            else:
                rows = np.concatenate([rng.choice(part, len(part)) for part in partitions])
            truth = self.positive[rows]
            if truth.all() or not truth.any():
                continue
            resampled = ClassificationResult(positive=truth, scores=self.scores[rows], prevalence=self.prevalence)
            for name, value in resampled.metrics(threshold=threshold).items():
                metrics[name][i] = value
        return metrics

    def calibration(self, *, probabilities, bins=10):
        """Bin explicit probabilities and compare with abundance-weighted observed fractions."""
        p = np.asarray(probabilities, dtype=float)
        if p.shape != self.scores.shape or not np.all((0 <= p) & (p <= 1)) or not isinstance(bins, int) or bins < 1:
            raise ValueError("Provide one probability per event and a positive bin count.")
        weights = np.where(self.positive, self.prevalence / self.positive.sum(), (1 - self.prevalence) / (~self.positive).sum())
        index = np.minimum((p * bins).astype(int), bins - 1)
        mass = np.bincount(index, weights=weights, minlength=bins)
        present = mass > 0
        return tuple(np.bincount(index, weights=weights * values, minlength=bins)[present] / mass[present] for values in (p, self.positive))

    def select_threshold(self, *, minimum_precision):
        """Maximize recall at the requested precision on validation scores only."""
        if not 0 <= minimum_precision <= 1:
            raise ValueError("Precision must be between zero and one.")
        thresholds, precision, recall = self.precision_recall_curve()
        candidates = np.flatnonzero(precision >= minimum_precision)
        if not candidates.size:
            raise ValueError("Requested precision was not reached.")
        return float(thresholds[candidates[np.argmax(recall[candidates])]])


class ClassificationProblem:
    """Define two population labels and their relative abundance.

    Parameters
    ----------
    positive_population, negative_population : str
        Distinct class names.
    abundance : mapping, optional
        Positive relative counts keyed by class. Defaults to observed
        evaluation proportions. Reweighting assumes stable within-class
        score distributions and never changes the training samples.
    """

    def __init__(self, *, positive_population, negative_population, abundance=None):
        if positive_population == negative_population:
            raise ValueError("Population names must differ.")
        self.positive_population = positive_population
        self.negative_population = negative_population
        self.prevalence = None
        if abundance is not None:
            if set(abundance) != {positive_population, negative_population}:
                raise ValueError("Supply both population abundances.")
            counts = np.asarray([abundance[positive_population], abundance[negative_population]], dtype=float)
            if not np.isfinite(counts).all() or np.any(counts <= 0):
                raise ValueError("Abundances must be finite and positive.")
            self.prevalence = float(counts[0] / counts.sum())

    def _positive(self, *, labels):
        """Validate a vector of class names and return a target mask."""
        labels = np.asarray(labels)
        if labels.ndim != 1 or not labels.size or not np.isin(labels, [self.positive_population, self.negative_population]).all():
            raise ValueError("Expected a nonempty vector of known population labels.")
        return labels == self.positive_population

    def from_scores(self, *, labels, scores):
        """Evaluate aligned one-dimensional labels and external positive scores."""
        positive = self._positive(labels=labels)
        return ClassificationResult(
            scores=np.array(scores, dtype=float, copy=True),
            positive=positive,
            class_names=(self.negative_population, self.positive_population),
            prevalence=positive.mean() if self.prevalence is None else self.prevalence,
        )

    def evaluate(self, *, classifier, training=None, testing=None, training_features=None, training_labels=None, features=None, labels=None):
        """Fit on training rows and score an independent validation or test set.

        Parameters
        ----------
        classifier : classifiers model
            Binary scoring rule.
        training, testing : Dataset, optional
            Independent acquisitions with identical named feature columns.
        training_features, features : array_like
            Finite numeric arrays shaped (events, channels), same column
            order and units. Partition by acquisition before calling.
        training_labels, labels : array_like
            Aligned population names, one per event in each partition.

        Returns
        -------
        ClassificationResult
            Held-out scores. For threshold selection, use a validation set
            first and apply its cutoff unchanged on an independent test set.
        """
        if training is not None or testing is not None:
            if not isinstance(training, Dataset) or not isinstance(testing, Dataset) or any(value is not None for value in (training_features, training_labels, features, labels)):
                raise ValueError("Supply both datasets or four arrays.")
            if training.feature_names != testing.feature_names:
                raise ValueError("Training and test feature columns must agree in order.")
            training_features, training_labels = training.features, training.labels
            features, labels = testing.features, testing.labels
        if np.shares_memory(np.asarray(training_features), np.asarray(features)):
            raise ValueError("Use independent training and evaluation observations.")
        self._positive(labels=training_labels)
        classifier.fit(features=training_features, labels=training_labels, positive_label=self.positive_population)
        scores = classifier.decision_function(features=features)
        return self.from_scores(labels=labels, scores=scores)

    def compare(self, *, classifiers, training, testing):
        """Compare a mapping of named estimators using the same two independent acquisitions."""
        from copy import deepcopy

        return {name: self.evaluate(classifier=deepcopy(model), training=training, testing=testing) for name, model in classifiers.items()}

    def compare_channels(self, *, classifier, training, validation, maximum=None):
        """Evaluate detector subsets on validation data. Reserve a separate test acquisition."""
        from itertools import combinations
        from copy import deepcopy

        if training.feature_names != validation.feature_names or np.shares_memory(training.features, validation.features):
            raise ValueError("Use separate datasets with identical columns.")
        names = tuple(name[0] if isinstance(name, tuple) else name for name in training.feature_names)
        channels = tuple(dict.fromkeys(names))
        limit = len(channels) if maximum is None else maximum
        if not 1 <= limit <= len(channels):
            raise ValueError("Invalid subset size.")
        scores = {}
        for size in range(1, limit + 1):
            for subset in combinations(channels, size):
                mask = [channel in subset for channel in names]
                scores[subset] = self.evaluate(classifier=deepcopy(classifier), training_features=training.features[:, mask], features=validation.features[:, mask], training_labels=training.labels, labels=validation.labels)
        return scores

    def grouped_validation(self, *, classifier, dataset, groups):
        """Return leave-one-acquisition-out results keyed by held-out group."""
        from copy import deepcopy

        groups = np.asarray(groups)
        if groups.shape != dataset.labels.shape or len(np.unique(groups)) < 2:
            raise ValueError("Provide at least two groups and one ID per event.")
        results = {}
        for key in np.unique(groups):
            test = groups == key
            results[key] = self.evaluate(classifier=deepcopy(classifier), training_features=dataset.features[~test], training_labels=dataset.labels[~test], features=dataset.features[test], labels=dataset.labels[test])
        return results

    def validate_threshold(self, *, classifier, training, validation, testing, minimum_precision):
        """Select on validation scores, then evaluate the frozen model on separate test rows."""
        if testing.feature_names != training.feature_names or any(np.shares_memory(testing.features, d.features) for d in (training, validation)):
            raise ValueError("Reserve independent test features in the same column order.")
        selection = self.evaluate(classifier=classifier, training=training, testing=validation)
        threshold = selection.select_threshold(minimum_precision=minimum_precision)
        scores = classifier.decision_function(features=testing.features)
        return threshold, self.from_scores(labels=testing.labels, scores=scores)

    def permutation_importance(self, *, classifier, testing, repetitions=10, seed=42):
        """Estimate held-out loss in average precision after permuting each column of a fitted model."""
        rng = np.random.default_rng(seed)
        baseline = self.from_scores(labels=testing.labels, scores=classifier.decision_function(features=testing.features)).average_precision
        losses = np.empty((repetitions, len(testing.feature_names)))
        for j in range(len(testing.feature_names)):
            matrix = testing.features.copy()
            for i in range(repetitions):
                matrix[:, j] = rng.permutation(testing.features[:, j])
                scores = classifier.decision_function(features=matrix)
                losses[i, j] = baseline - self.from_scores(labels=testing.labels, scores=scores).average_precision
        return dict(zip(testing.feature_names, losses.mean(axis=0), strict=True))
