"""Binary scoring models using NumPy's compiled linear algebra."""

from dataclasses import dataclass
import numpy as np


class _BinaryModel:
    """Binary estimators with training-only standardization and reusable fitted parameters."""

    def fit(self, *, features, labels, positive_label=None):
        """Learn from a finite (observations, features) matrix and return self.

        The last sorted label is positive unless specified. Thresholds
        operate on original measurements. Other models standardize columns.
        """
        training = np.asarray(features, dtype=float)
        labels = np.asarray(labels)
        if labels.ndim != 1 or training.ndim != 2 or not training.shape[1] or len(training) != len(labels):
            raise ValueError("Expected a feature matrix aligned with a label vector.")
        if not np.isfinite(training).all():
            raise ValueError("Features must be finite.")
        classes = np.unique(labels)
        if len(classes) != 2 or (positive_label is not None and positive_label not in classes):
            raise ValueError("Expected two classes including the positive label.")
        if positive_label is None:
            positive_label = classes[-1]
        positive = labels == positive_label
        if isinstance(self, Threshold):
            mean = np.zeros(training.shape[1])
            scale = np.ones(training.shape[1])
        else:
            if min(positive.sum(), (~positive).sum()) < 2:
                raise ValueError("Provide at least two training rows per class.")
            if not np.isfinite(self.regularization) or self.regularization <= 0:
                raise ValueError("Regularization must be finite and positive.")
            mean = training.mean(axis=0)
            scale = training.std(axis=0)
            scale[scale == 0] = 1
        parameters = self._fit(training=(training - mean) / scale, positive=positive)
        self._state = (mean, scale, parameters, positive_label, classes[classes != positive_label][0])
        return self

    def decision_function(self, *, features):
        """Return one signed score per observation using the fitted parameters."""
        if not hasattr(self, "_state"):
            raise RuntimeError("Fit the classifier first.")
        mean, scale, parameters, _, _ = self._state
        matrix = np.asarray(features, dtype=float)
        if matrix.ndim != 2 or matrix.shape[1] != len(mean) or not np.isfinite(matrix).all():
            raise ValueError("Expected finite rows with the same columns as training.")
        return self._decision(features=(matrix - mean) / scale, parameters=parameters)

    def predict(self, *, features, threshold=0.0):
        """Return original class names with scores at or above the cutoff marked positive."""
        if not np.isfinite(threshold):
            raise ValueError("Expected a finite cutoff.")
        scores = self.decision_function(features=features)
        return np.where(scores >= threshold, self._state[3], self._state[4])

    def fit_predict(self, *, features, labels, positive_label=None, threshold=0.0):
        """Return in-sample predictions for inspection only."""
        self.fit(features=features, labels=labels, positive_label=positive_label)
        return self.predict(features=features, threshold=threshold)


@dataclass(kw_only=True)
class Threshold(_BinaryModel):
    """Rank events by one column, preserving its numerical scale.

    Parameters
    ----------
    column : int
        Zero-based feature index.
    higher_is_positive : bool
        If false, negate readings so higher scores always favor the target.
    """

    column: int = 0
    higher_is_positive: bool = True

    def _fit(self, *, training, positive):
        """Return one signed reading per evaluation row. No fitting is needed."""
        if not isinstance(self.column, (int, np.integer)) or not 0 <= self.column < training.shape[1]:
            raise ValueError("Invalid threshold column.")
        return self.column, 1 if self.higher_is_positive else -1

    def _decision(self, *, features, parameters):
        column, sign = parameters
        return features[:, column] * sign


@dataclass(kw_only=True)
class LinearDiscriminant(_BinaryModel):
    """Gaussian log likelihood ratio with equal priors and pooled covariance.

    Parameters
    ----------
    regularization : float
        Positive diagonal variance added after training standardization.
    """

    regularization: float = 1e-6

    def _fit(self, *, training, positive):
        """Return log likelihood ratios for standardized evaluation rows."""
        negative_mean = training[~positive].mean(axis=0)
        positive_mean = training[positive].mean(axis=0)
        residual = training - np.where(positive[:, None], positive_mean, negative_mean)
        covariance = residual.T @ residual / (len(training) - 2)
        covariance += self.regularization * np.eye(training.shape[1])
        weights = np.linalg.solve(covariance, positive_mean - negative_mean)
        return (negative_mean + positive_mean) / 2, weights

    def _decision(self, *, features, parameters):
        center, weights = parameters
        return (features - center) @ weights


@dataclass(kw_only=True)
class QuadraticDiscriminant(_BinaryModel):
    """Gaussian log likelihood ratio with equal priors and separate covariances.

    Parameters
    ----------
    regularization : float
        Positive diagonal variance added after training standardization.
    """

    regularization: float = 1e-6

    def _fit(self, *, training, positive):
        """Return log likelihood ratios for standardized evaluation rows."""
        parameters = []
        for mask, sign in ((positive, 1), (~positive, -1)):
            group = training[mask]
            mean = group.mean(axis=0)
            residual = group - mean
            covariance = residual.T @ residual / (len(group) - 1)
            covariance += self.regularization * np.eye(training.shape[1])
            factor = np.linalg.cholesky(covariance)
            parameters.append((sign, mean, factor))
        return parameters

    def _decision(self, *, features, parameters):
        scores = np.zeros(len(features))
        for sign, mean, factor in parameters:
            whitened = np.linalg.solve(factor, (features - mean).T)
            scores -= sign * (np.sum(whitened**2, axis=0) / 2 + np.log(factor.diagonal()).sum())
        return scores


@dataclass(kw_only=True)
class LogisticRegression(_BinaryModel):
    """Binary log odds fitted by damped Newton iterations.

    Parameters
    ----------
    regularization : float
        Positive L2 penalty on standardized slopes in the summed loss.
        The intercept is unpenalized. Scores reflect the training class mix.
    """

    regularization: float = 1e-3

    def _fit(self, *, training, positive):
        """Return log odds for standardized evaluation rows."""
        design = np.column_stack((np.ones(len(training)), training))
        coefficients = np.zeros(design.shape[1])
        penalty = np.eye(design.shape[1]) * self.regularization
        penalty[0, 0] = 0
        labels = positive.astype(float)
        for _ in range(100):
            logits = design @ coefficients
            probabilities = np.exp(-np.logaddexp(0, -logits))
            gradient = design.T @ (probabilities - labels) + penalty @ coefficients
            curvature = probabilities * (1 - probabilities)
            hessian = design.T @ (curvature[:, None] * design) + penalty
            step = np.linalg.solve(hessian, gradient)
            decrement = gradient @ step
            if decrement < 1e-12 * len(training):
                return coefficients
            loss = np.logaddexp(0, np.where(positive, -logits, logits)).sum() + coefficients @ penalty @ coefficients / 2
            scale = 1.0
            for _ in range(40):
                candidate = coefficients - scale * step
                updated = design @ candidate
                new_loss = np.logaddexp(0, np.where(positive, -updated, updated)).sum() + candidate @ penalty @ candidate / 2
                if new_loss <= loss - 1e-4 * scale * decrement:
                    coefficients = candidate
                    break
                scale *= 0.5
            else:
                raise RuntimeError("Logistic regression line search failed.")
        raise RuntimeError("Logistic regression failed to converge.")

    def _decision(self, *, features, parameters):
        return parameters[0] + features @ parameters[1:]
