"""One-to-one comparisons of simulated arrivals and measured detector peaks."""

from dataclasses import dataclass, field
import numpy as np
import pandas as pd
import plotly.express as px
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching
from .analysis import DetectionAnalyzer
from .plotting.layout import style


@dataclass(frozen=True, kw_only=True)
class GroundTruth:
    """Arrival and peak tables for a single detector.

    Parameters
    ----------
    events : pandas.DataFrame
        One row per arrival. Detected denotes capture, Matched denotes resolution.
    peaks : pandas.DataFrame
        One row per valid peak with optional EventID and signed TimingError in seconds.
        WindowArrivals counts arrivals within each segment, including its
        boundaries. Candidates counts only those within the timing tolerance.
    """

    events: pd.DataFrame
    peaks: pd.DataFrame
    _peak_frame: pd.DataFrame | None = field(default=None,repr=False,compare=False)

    def population_labels(self) -> pd.Series:
        """Label matched peaks in single-arrival trigger windows.

        Returns
        -------
        pandas.Series
            One population name per valid peak, indexed by SegmentID and
            PeakID. Unmatched peaks and windows containing multiple arrivals
            have missing labels. Only the matched detector is evaluated.
        """
        return self.peaks["Population"].where(self.peaks["WindowArrivals"] == 1)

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

        Returns
        -------
        pandas.DataFrame
            Arrivals and Matched are counts. Capture and Recall are fractions
            of arrivals inside trigger windows and matched to peaks, respectively.
        """
        # Use the stored magnitudes so pandas retains the event index during binning.
        groups = pd.DataFrame(self.events)[by]
        if bins is not None:
            groups = pd.cut(groups, bins, include_lowest=True)
        return self.events.groupby(groups, observed=True).agg(
            Arrivals=("Matched", "size"),
            Capture=("Detected", "mean"),
            Recall=("Matched", "mean"),
            Matched=("Matched", "sum"),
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

    def plot_peaks(self, *, x, y, color="Population", **options):
        """Plot detector heights with matched single-arrival properties.

        Parameters
        ----------
        x, y : str or tuple
            Detector names or detector and feature pairs.
        color : str
            Matched event column, such as Population or Diameter. Ambiguous
            or unmatched windows remain unassigned.
        **options
            Additional options for RunRecord.plot_peaks.

        Returns
        -------
        plotly.graph_objects.Figure
            Peak scatter with matched categories or continuous event values.
        """
        if self._peak_frame is None:
            raise ValueError("Match ground truth on a run record before plotting paired peaks.")
        values = (
            self.peaks["EventID"]
            .map(pd.DataFrame(self.events)[color])
            .where(self.peaks["WindowArrivals"] == 1)
        )
        if pd.api.types.is_numeric_dtype(values):
            unit = self.events.attrs.get("units", {}).get(color)
            title = f"{color} [{unit:~P}]" if unit is not None else color
            return self._peak_frame.plot(x=x, y=y, color=values, color_title=title, **options)
        return self._peak_frame.plot(x=x, y=y, labels=values, **options)

    def plot_detection_efficiency(self, *, by="Population", bins=None):
        """Plot capture and recall by event column using optional stored-unit bin edges."""
        data = self.efficiency(by=by, bins=bins)
        data.index = data.index.astype(str)
        return style(
            figure=px.bar(
                data,
                y=["Capture", "Recall"],
                barmode="group",
                range_y=[0, 1],
                labels={"value": "Fraction", "variable": "Metric"},
            )
        )

    def plot_timing_error(self):
        """Plot signed peak timing errors in seconds."""
        return style(
            figure=px.histogram(
                x=self.peaks["TimingError"].dropna().to_numpy(), labels={"x": "Timing error (s)"}
            )
        )

    def plot_confusion_matrix(self, *, predictions):
        """Plot population counts using predictions indexed by segment and peak."""
        return style(
            figure=px.imshow(
                self.confusion_matrix(predictions=predictions),
                text_auto=True,
                color_continuous_scale="Blues",
            )
        )

    def plot_coincidence_matrix(self):
        """Plot unordered arrival pairs sharing a trigger, mirrored across the diagonal."""
        counts = pd.crosstab(self.events["TriggerID"], self.events["Population"])
        pairs = counts.T @ counts
        for population in counts:
            pairs.loc[population, population] = (
                pairs.loc[population, population] - counts[population].sum()
            ) // 2
        return style(figure=px.imshow(pairs, text_auto=True, color_continuous_scale="Blues"))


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
    window_arrivals = np.empty(len(peaks), dtype=int)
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
        # An arrival can belong to multiple overlapping windows, while
        # TriggerID records only its first window.
        window_arrivals = np.searchsorted(arrivals, bounds["max"], side="right") - np.searchsorted(
            arrivals, bounds["min"]
        )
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
    peaks["WindowArrivals"] = window_arrivals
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
    return GroundTruth(events=events, peaks=peaks,_peak_frame=record.peaks)
