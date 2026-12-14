"""One-to-one comparisons of simulated arrivals and measured detector peaks."""

from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching
from .analysis import DetectionAnalyzer


@dataclass(frozen=True, kw_only=True)
class GroundTruth:
    """Arrival and peak tables for a single detector.

    Parameters
    ----------
    events : pandas.DataFrame
        One row per arrival. Detected denotes capture, Matched denotes resolution.
    peaks : pandas.DataFrame
        One row per valid peak with optional EventID and signed TimingError in seconds.
        Candidate counts describe timing ambiguity, not proof of physical merging.
    """

    events: pd.DataFrame
    peaks: pd.DataFrame

    def summary(self):
        """Return counts and fractions, with NaN for undefined ratios."""
        matched = int(self.events["Matched"].sum())
        return {
            "Arrivals": len(self.events),
            "Captured": int(self.events["Detected"].sum()),
            "Matched": matched,
            "Missed": len(self.events) - matched,
            "FalsePeaks": len(self.peaks) - matched,
            "MergeCandidates": int((self.peaks["Candidates"] > 1).sum()),
            "SplitCandidates": int((self.events["Candidates"] > 1).sum()),
            "Recall": matched / len(self.events) if len(self.events) else np.nan,
            "Precision": matched / len(self.peaks) if len(self.peaks) else np.nan,
        }

    def efficiency(self, *, by="Population", bins=None):
        """Return capture and resolution fractions by population or binned event column.

        Parameters
        ----------
        by : str
            Event column, e.g. Diameter or RefractiveIndex.
        bins : array-like, optional
            Bin edges in the stored column units.
        """
        groups = self.events[by]
        if bins is not None:
            groups = pd.cut(groups, bins, include_lowest=True)
        return self.events.groupby(groups, observed=True).agg(
            Arrivals=("Matched", "size"), Capture=("Detected", "mean"), Recall=("Matched", "mean")
        )

    def confusion_matrix(self, *, predictions):
        """Count classifications including missed events and unmatched peaks.

        Parameters
        ----------
        predictions : pandas.Series
            Predicted population names indexed by (SegmentID, PeakID).
        """
        labels = predictions.reindex(self.peaks.index)
        if labels.isna().any():
            raise ValueError("A predicted population is required for every peak.")
        missed = self.events.loc[~self.events["Matched"], "Population"]
        actual = self.peaks["Population"].fillna("<false peak>")
        return pd.crosstab(
            pd.concat([actual, missed], ignore_index=True),
            pd.concat([labels, pd.Series(["<missed>"] * len(missed))], ignore_index=True),
            rownames=["Population"],
            colnames=["Prediction"],
        )

    def amplitude_bias(self, *, expected_heights):
        """Return measured minus reference height for each matched arrival.

        Parameters
        ----------
        expected_heights : pandas.Series
            Independent reference in digital counts indexed like events.
            Optical power cannot be compared directly to digitized height.
        """
        matched = self.events.loc[self.events["Matched"], "Height"]
        reference = expected_heights.reindex(matched.index)
        if not np.isfinite(reference).all():
            raise ValueError("Supply finite reference heights for all matched arrivals.")
        return matched - reference

    def plot_detection_efficiency(self, *, by="Population", bins=None):
        """Plot capture and recall by event column using optional stored-unit bin edges."""
        return self.efficiency(by=by, bins=bins)[["Capture", "Recall"]].plot.bar(ylim=(0, 1))

    def plot_timing_error(self):
        """Plot signed peak timing errors in seconds."""
        return self.peaks["TimingError"].dropna().plot.hist(xlabel="Timing error (s)")

    def plot_confusion_matrix(self, *, predictions):
        """Plot population counts using predictions indexed by segment and peak."""
        import seaborn as sns

        return sns.heatmap(self.confusion_matrix(predictions=predictions), annot=True, fmt="d")

    def plot_coincidence_matrix(self):
        """Plot unordered arrival pairs sharing a trigger, mirrored across the diagonal."""
        import seaborn as sns

        counts = pd.crosstab(self.events["TriggerID"], self.events["Population"])
        pairs = counts.T @ counts
        for population in counts:
            pairs.loc[population, population] = (
                pairs.loc[population, population] - counts[population].sum()
            ) // 2
        return sns.heatmap(pairs, annot=True, fmt="d")


def match_ground_truth(*, record, detector, tolerance):
    """Maximize matches, then minimize total absolute timing error.

    Parameters
    ----------
    record : RunRecord
        Processed acquisition. Peaks use segment-local sample indices.
    detector : str
        Detector to evaluate.
    tolerance : pint.Quantity
        Inclusive nonnegative time error allowed within a peak's trigger window.

    Returns
    -------
    GroundTruth
        EventID is the row position in the annotated arrival table.
    """
    limit = float(tolerance.m_as("second"))
    if not np.isfinite(limit) or limit < 0:
        raise ValueError("Tolerance must be finite and nonnegative.")
    analyzer = DetectionAnalyzer()
    events = analyzer.annotate(record)
    digital = record.signal.digital
    if record.detector_names and detector not in record.detector_names:
        raise KeyError(detector)
    if (
        digital is None
        and record.opto_electronics is not None
        and (record.digital_processing is None or record.digital_processing.discriminator is None)
    ):
        raise ValueError("Process the acquisition with a discriminator first.")
    if digital is not None and record.peaks is None and len(digital):
        raise ValueError("Process the acquisition with a peak locator first.")
    if record.peaks is None or record.peaks.empty:
        peaks = pd.DataFrame(columns=["SegmentID", "PeakID", "Index", "Height"]).set_index(
            ["SegmentID", "PeakID"]
        )
        if digital is not None and detector not in digital:
            raise KeyError(detector)
    else:
        if detector not in record.peaks.index.get_level_values("Detector"):
            raise KeyError(detector)
        valid_peaks = record._valid_peaks()
        selected = valid_peaks.index.get_level_values("Detector") == detector
        peaks = pd.DataFrame(valid_peaks.loc[selected].droplevel("Detector")).copy()

    event_times = (
        analyzer._time_quantity(
            values=events["Time"], unit=events.attrs.get("units", {}).get("Time", "second")
        ).magnitude
        if len(events)
        else np.array([])
    )
    assignments = np.full(len(peaks), -1)
    peak_times = np.empty(len(peaks))
    candidates = rows = np.array([], dtype=int)
    if len(peaks):
        times = analyzer._time_quantity(
            values=digital["Time"], unit=digital.attrs.get("units", {}).get("Time", "second")
        ).magnitude
        samples = pd.Series(times, index=digital.index)
        segments = samples.groupby(level="SegmentID", observed=True, sort=False)
        bounds = segments.agg(["min", "max"]).loc[peaks.index.get_level_values("SegmentID")]
        indices = peaks["Index"].to_numpy()
        if not np.isfinite(indices).all() or (indices != np.floor(indices)).any():
            raise ValueError("Peak indices must be finite integers.")
        sample_keys = pd.MultiIndex.from_arrays([samples.index, segments.cumcount()])
        positions = sample_keys.get_indexer(pd.MultiIndex.from_arrays([bounds.index, indices]))
        if (positions < 0).any() or not np.isfinite(times[positions]).all():
            raise ValueError("Peak index outside valid digital samples.")
        peak_times = times[positions]
        order = np.argsort(event_times, kind="stable")
        arrivals = event_times[order]
        left = np.searchsorted(arrivals, np.maximum(peak_times - limit, bounds["min"]))
        right = np.searchsorted(arrivals, np.minimum(peak_times + limit, bounds["max"]), side="right")
        counts = right - left
        rows = np.repeat(np.arange(len(peaks)), counts)
        candidates = order[np.arange(len(rows)) + np.repeat(left - counts.cumsum() + counts, counts)]
        errors = np.abs(peak_times[rows] - event_times[candidates])
        # Each peak gets a private unmatched column. Its penalty exceeds the
        # combined normalized error of every possible real match.
        numbers = np.arange(len(peaks))
        costs = csr_matrix(
            (
                np.r_[1 + errors / (limit or 1), np.full(len(peaks), len(peaks) + 2.0)],
                (np.r_[rows, numbers], np.r_[candidates, len(events) + numbers]),
            ),
            shape=(len(peaks), len(events) + len(peaks)),
        )
        _, assignments = min_weight_full_bipartite_matching(costs)

    valid = (assignments >= 0) & (assignments < len(events))
    matched = assignments[valid]
    peaks["TimeSeconds"] = peak_times
    peaks["Candidates"] = np.bincount(rows, minlength=len(peaks))
    peaks["EventID"] = pd.array(np.where(valid, assignments, -1), dtype="Int64")
    peaks.loc[~valid, "EventID"] = pd.NA
    peaks["Population"] = pd.Series(index=peaks.index, dtype=object)
    peaks.loc[valid, "Population"] = events.loc[matched, "Population"].to_numpy()
    peaks["TimingError"] = np.nan
    peaks.loc[valid, "TimingError"] = peak_times[valid] - event_times[matched]
    events["Candidates"] = np.bincount(candidates, minlength=len(events))
    events["Matched"] = events.index.isin(matched)
    paired = peaks.reset_index().loc[valid].set_axis(matched)
    for name in ("Height", "TimingError", "SegmentID", "PeakID"):
        events[name] = paired[name].reindex(events.index)
    return GroundTruth(events=events, peaks=peaks)
