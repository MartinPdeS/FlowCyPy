"""Array-based alignment of digitizer windows, peaks and simulated arrivals."""

from dataclasses import dataclass
import numpy as np
from ._utils import _match


def match_samples(*, event_times, times, segments, peak_segments, indices, limit):
    """Match segment-local indices to arrivals using seconds throughout.

    Minimize total absolute timing error among assignments of maximum
    cardinality. Windows include both end samples. Repeated and interleaved
    segment identifiers preserve their original sample order.
    """
    if not np.isfinite(limit) or limit < 0:
        raise ValueError("Tolerance must be finite and nonnegative.")
    times = np.asarray(times, dtype=float)
    segments = np.asarray(segments)
    if times.shape != segments.shape or times.ndim != 1:
        raise ValueError("Expected one segment identifier per time sample.")
    if not np.isfinite(indices).all() or (indices != np.floor(indices)).any():
        raise ValueError("Peak indices must be finite integers.")
    sample_order = np.argsort(segments, kind="stable")
    ids, first, lengths = np.unique(segments[sample_order], return_index=True, return_counts=True)
    windows = np.searchsorted(ids, peak_segments)
    if (windows >= len(ids)).any() or (ids[windows] != peak_segments).any() or (indices < 0).any() or (indices >= lengths[windows]).any():
        raise ValueError("Peak index outside valid digital samples.")
    ordered = times[sample_order]
    peak_times = ordered[first[windows] + indices.astype(int)]
    if not np.isfinite(peak_times).all():
        raise ValueError("Peak index outside valid digital samples.")
    starts = np.fmin.reduceat(ordered, first)
    stops = np.fmax.reduceat(ordered, first)
    usable = np.isfinite(starts) & np.isfinite(stops)
    chronological = np.argsort(starts[usable])
    lower = starts[usable][chronological]
    upper = np.maximum.accumulate(stops[usable][chronological])
    position = np.searchsorted(lower, event_times, side="right") - 1
    captured = np.zeros(len(event_times), dtype=bool)
    inside = position >= 0
    captured[inside] = event_times[inside] <= upper[position[inside]]
    order = np.argsort(event_times, kind="stable")
    arrivals = event_times[order]
    start, stop = starts[windows], stops[windows]
    window_arrivals = np.searchsorted(arrivals, stop, side="right") - np.searchsorted(arrivals, start)
    left = np.searchsorted(arrivals, np.maximum(peak_times - limit, start))
    right = np.searchsorted(arrivals, np.minimum(peak_times + limit, stop), side="right")
    counts = right - left
    rows = np.repeat(np.arange(len(indices)), counts)
    offsets = np.r_[0, counts.cumsum()]
    candidates = order[np.arange(len(rows)) + np.repeat(left - offsets[:-1], counts)]
    errors = np.abs(peak_times[rows] - event_times[candidates])
    assignments = np.full(len(indices), -1, dtype=int)
    if len(candidates):
        assignments = np.asarray(_match(offsets, candidates, errors / (errors.max() or 1), len(event_times)), dtype=int)
        assignments[(assignments < 0) | (assignments >= len(event_times))] = -1
    return PeakMatches(event_ids=assignments, times=peak_times, captured=captured, window_arrivals=window_arrivals, peak_candidates=counts, event_candidates=np.bincount(candidates, minlength=len(event_times)))


@dataclass(frozen=True, kw_only=True)
class PeakMatches:
    """Detector assignments with -1 for unmatched peaks and times in seconds."""

    event_ids: np.ndarray
    times: np.ndarray
    captured: np.ndarray
    window_arrivals: np.ndarray
    peak_candidates: np.ndarray
    event_candidates: np.ndarray

    def summary(self):
        """Return arrival, peak and ambiguity counts and event-level recall and precision."""
        matched = int(np.count_nonzero(self.event_ids >= 0))
        arrivals = len(self.captured)
        peaks = len(self.event_ids)
        return dict(
            Arrivals=arrivals,
            Captured=int(self.captured.sum()),
            Matched=matched,
            Missed=arrivals - matched,
            FalsePeaks=peaks - matched,
            MergeCandidates=int((self.peak_candidates > 1).sum()),
            SplitCandidates=int((self.event_candidates > 1).sum()),
            Recall=matched / arrivals if arrivals else np.nan,
            Precision=matched / peaks if peaks else np.nan,
        )


@dataclass(frozen=True, kw_only=True)
class MatchedEvents:
    """One detector's matches with row positions in the full peak matrix."""

    result: object
    detector: str
    tolerance: object
    rows: np.ndarray
    matches: PeakMatches

    @property
    def keys(self):
        """Return (segment, rank) pairs for peaks in this detector."""
        if self.result.peaks is None:
            return np.empty((0, 2), dtype=int)
        return self.result.peaks.keys[self.rows]

    def summary(self):
        """Return counts and fractions, with NaN for undefined ratios."""
        return self.matches.summary()

    def population_labels(self):
        """Return one label per matrix row, with None for missing or ambiguous observations."""
        labels = np.full(len(self.result.peaks.keys) if self.result.peaks is not None else 0, None, dtype=object)
        assigned = (self.matches.event_ids >= 0) & (self.matches.window_arrivals == 1)
        labels[self.rows[assigned]] = self.result.events.population[self.matches.event_ids[assigned]]
        return labels

    def plot_peaks(self, *, x, y, color="Population", **options):
        """Plot paired peak features colored by population or a numeric event property."""
        if color == "Population":
            return self.result.plot.peaks(x=x, y=y, labels=self.population_labels(), **options)
        values = np.full(len(self.result.peaks.keys), np.nan)
        assigned = (self.matches.event_ids >= 0) & (self.matches.window_arrivals == 1)
        columns = [block[color] for block in self.result.record.event_collection if len(block)]
        unit = columns[0].units
        magnitudes = np.concatenate([column.m_as(unit) for column in columns])
        values[self.rows[assigned]] = magnitudes[self.matches.event_ids[assigned]]
        return self.result.plot.peaks(x=x, y=y, color=values, color_title=f"{color} [{unit:~P}]", **options)

    @property
    def tables(self):
        """Request the optional tabular analysis with indexed events and peaks."""
        return self.result.tables.match_ground_truth(detector=self.detector, tolerance=self.tolerance)
