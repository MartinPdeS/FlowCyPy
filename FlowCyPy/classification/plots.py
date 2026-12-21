"""Lazy Plotly projections of binary evaluation results."""

from dataclasses import dataclass
import plotly.graph_objects as go
import numpy as np


@dataclass(frozen=True, kw_only=True)
class EvaluationPlots:
    """Visualize observed or prevalence-weighted performance."""

    result: object

    def confusion_matrix(self, *, threshold, expected_events=None):
        """Return a heatmap with actual populations in rows and predictions in columns."""
        counts = self.result.confusion_matrix(threshold=threshold, expected_events=expected_events)
        labels = list(self.result.class_names)
        trace = go.Heatmap(z=counts, x=labels, y=labels, texttemplate="%{z:.5g}", colorscale="Blues", showscale=False)
        figure = go.Figure(trace)
        figure.update_layout(title="Observed counts" if expected_events is None else "Expected counts", xaxis_title="Prediction", yaxis_title="Actual")
        return figure.update_yaxes(autorange="reversed")

    def precision_recall(self):
        """Return the abundance-adjusted precision and recall at each distinct score."""
        cutoffs, precision, recall = self.result.precision_recall_curve()
        trace = go.Scatter(x=recall, y=precision, customdata=cutoffs, mode="lines+markers", hovertemplate="Recall %{x:.3f}<br>Precision %{y:.3f}<br>Cutoff %{customdata:.4g}<extra></extra>")
        return go.Figure(trace).update_layout(xaxis_title="Recall", yaxis_title="Precision")

    def threshold_metrics(self):
        """Return projected precision and recall against the threshold."""
        thresholds, precision, recall = self.result.precision_recall_curve()
        figure = go.Figure()
        for name, metric in (("Precision", precision), ("Recall", recall)):
            figure.add_scatter(x=thresholds, y=metric, name=name, mode="lines")
        return figure.update_layout(xaxis_title="Threshold", yaxis_title="Fraction")

    def score_distribution(self):
        """Compare class-conditional distributions on the same score axis."""
        figure = go.Figure()
        for label, mask in zip(self.result.class_names, (~self.result.positive, self.result.positive), strict=True):
            figure.add_histogram(x=self.result.scores[mask], name=label, histnorm="probability", opacity=0.6, bingroup="score")
        return figure.update_layout(barmode="overlay", xaxis_title="Score", yaxis_title="Fraction")

    def calibration(self, *, probabilities, bins=10):
        """Compare binned predicted probabilities to weighted observed fractions."""
        x, y = self.result.calibration(probabilities=probabilities, bins=bins)
        figure = go.Figure(go.Scatter(x=x, y=y, name="Observed"))
        figure.add_scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect calibration")
        return figure.update_layout(xaxis_title="Predicted probability", yaxis_title="Observed fraction")

    def uncertainty(self, *, threshold, confidence=0.95):
        """Plot approximate intervals at the selected operating point."""
        values = self.result.metrics(threshold=threshold)
        intervals = self.result.confidence_intervals(threshold=threshold, confidence=confidence)
        figure = go.Figure()
        for name, (lower, upper) in intervals.items():
            figure.add_scatter(x=[lower, upper], y=[name, name], mode="lines", showlegend=False)
            figure.add_scatter(x=[values[name]], y=[name], mode="markers", showlegend=False)
        return figure.update_xaxes(range=[0, 1])

    def feature_importance(self, *, importance):
        """Plot permutation importance measured on independent evaluation data."""
        return go.Figure(go.Bar(x=list(map(str, importance)), y=list(importance.values()))).update_yaxes(title="Decrease in average precision")

    def decision_boundary(self, *, classifier, features, threshold=0.0):
        """Plot a fitted two-feature classifier's level set and aligned scores."""
        matrix = np.asarray(features, dtype=float)
        if matrix.shape != (len(self.result.scores), 2) or not np.allclose(classifier.decision_function(features=matrix), self.result.scores):
            raise ValueError("Supply the fitted classifier and its two original evaluation columns.")
        x, y = [np.linspace(column.min(), column.max(), 128) for column in matrix.T]
        grid = np.stack(np.meshgrid(x, y), axis=-1)
        scores = classifier.decision_function(features=grid.reshape(-1, 2))
        figure = go.Figure(go.Contour(x=x, y=y, z=scores.reshape(128, 128), contours=dict(start=threshold, end=threshold, size=1, coloring="lines"), showscale=False))
        return figure.add_scattergl(x=matrix[:, 0], y=matrix[:, 1], mode="markers", marker_color=self.result.positive.astype(int), marker_opacity=0.5)

    def abundance_sensitivity(self, *, threshold):
        """Plot projected precision for a range of positive fractions at fixed class rates."""
        metrics = self.result.metrics(threshold=threshold)
        fraction = np.geomspace(1e-6, 0.99, 200)
        detected = fraction * metrics["recall"]
        predicted = detected + (1 - fraction) * (1 - metrics["specificity"])
        precision = np.divide(detected, predicted, out=np.full_like(detected, np.nan), where=predicted > 0)
        figure = go.Figure(go.Scatter(x=fraction, y=precision, mode="lines"))
        figure.add_vline(x=self.result.prevalence, line_dash="dot")
        return figure.update_xaxes(type="log", title="Positive fraction").update_yaxes(title="Projected precision", range=[0, 1])
