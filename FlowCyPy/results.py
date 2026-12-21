"""Stage-aware access to recorded observations without duplicating whole dataframes."""

import csv
from dataclasses import dataclass, field
from .arrays import ArrayRecord, peak_matrices
from functools import cached_property
from types import SimpleNamespace
import numpy as np
from .classification.dataset import Dataset
from .units import ureg
from .matching import MatchedEvents, match_samples


@dataclass(frozen=True, kw_only=True)
class EventArrays:
    """Particle and flow properties concatenated in population block order."""

    blocks: object

    @property
    def incident_field(self):
        """Return peak incident field amplitudes in V/m."""
        return self.column(name="IncidentField", unit="V/m")

    def column(self, *, name, unit):
        """Return one quantity vector in a common unit, preserving event order."""
        values = [block.get_quantity(name).m_as(unit) for block in self.blocks if not block.empty]
        return (np.concatenate(values) if values else np.empty(0)) * ureg.Unit(unit)

    @property
    def population(self):
        """Population labels aligned with the quantity vectors."""
        return np.asarray([block.name for block in self.blocks for _ in range(len(block))], dtype=str)

    @property
    def diameter(self):
        """Sphere diameter in meters."""
        return self.column(name="Diameter", unit="m")

    @property
    def refractive_index(self):
        """Sphere refractive index in RIU."""
        return self.column(name="RefractiveIndex", unit="RIU")

    @property
    def position(self):
        """Transverse x and y coordinates in meters, shape (events, 2)."""
        return np.column_stack([self.column(name=axis, unit="m").magnitude for axis in ("x", "y")]) * ureg.m

    @property
    def velocity(self):
        """Axial speed in meters per second."""
        return self.column(name="Velocity", unit="m/s")

    @property
    def time(self):
        """Explicit arrival times in seconds. Gamma populations have no individual arrivals."""
        return self.column(name="Time", unit="s")

    @property
    def cross_section(self):
        """Scattering cross section in square meters at the scattering stage."""
        return self.column(name="Csca", unit="m**2")


@dataclass(frozen=True, kw_only=True)
class OpticalResult:
    """Per-particle collected powers, before electronic noise."""

    events: EventArrays
    channels: tuple

    def __getitem__(self, channel):
        if channel not in self.channels:
            raise KeyError(channel)
        values = SimpleNamespace(power=self.events.column(name=channel, unit="W"))
        if any(isinstance(block.columns, dict) and channel + ".field" in block.columns for block in self.events.blocks if hasattr(block, "columns")):
            values.amplitude = self.events.column(name=channel + ".field", unit="W**0.5")
            values.phase = np.angle(values.amplitude.magnitude) * ureg.rad
        return values

    @property
    def power(self):
        """Collected powers with rows as events and columns as channels."""
        return self.dataset().features * ureg.W

    def dataset(self, *, channels=None):
        """Return a labeled matrix of optical powers in watts."""
        names = self.channels if channels is None else tuple(channels)
        if not names:
            raise ValueError("Select at least one channel.")
        matrix = np.column_stack([self[name].power.magnitude for name in names])
        return Dataset(features=matrix, labels=self.events.population, feature_names=names)


class PeakResult:
    """ADC peak measurements aligned by segment and peak rank. Missing measurements are NaN."""

    def __init__(self, *, record):
        self.record = record
        self.channels = tuple(record.detector_names)
        if isinstance(record, ArrayRecord):
            self._keys, self._arrays = peak_matrices(data=record.peak_data, channels=self.channels)
            return
        valid = record._valid_peaks()
        # The existing locator pads channels separately. Keep every observed
        # segment/rank pair, with explicit missing entries for absent peaks.
        pairs = valid.index.droplevel("Detector")
        index = pairs.unique().sort_values()
        rows = index.get_indexer(pairs)
        self._keys = index.to_frame(index=False).to_numpy(dtype=int)
        channel_index = {name: index for index, name in enumerate(self.channels)}
        columns = np.array([channel_index[name] for name in valid.index.get_level_values("Detector")], dtype=int)
        self._arrays = {}
        for metric in valid.columns:
            matrix = np.full((len(self.keys), len(self.channels)), np.nan)
            matrix[rows, columns] = valid[metric].to_numpy(dtype=float)
            matrix.flags.writeable = False
            self._arrays[metric] = matrix

    @cached_property
    def keys(self):
        """Return segment and peak identifiers in matrix row order."""
        self._keys.flags.writeable = False
        return self._keys

    def to_numpy(self, *, feature="height", channels=None):
        """Return a numeric (peaks, channels) matrix in the requested channel order."""
        channels = self.channels if channels is None else tuple(channels)
        if not channels or not set(channels).issubset(self.channels):
            raise ValueError("Expected known channel names.")
        matrix = self._arrays[feature.capitalize()]
        if channels == self.channels:
            return matrix
        return matrix[:, [self.channels.index(name) for name in channels]]

    @property
    def height(self):
        """Peak heights in digital counts, shape (peaks, channels)."""
        return self.to_numpy()

    @property
    def area(self):
        """Integrated peak areas when enabled by the locator."""
        return self.to_numpy(feature="area")

    @property
    def width(self):
        """Peak widths when enabled by the locator."""
        return self.to_numpy(feature="width")

    def __getitem__(self, name):
        if name not in self.channels:
            raise KeyError(name)
        return SimpleNamespace(**{metric.lower(): self.to_numpy(feature=metric, channels=[name])[:, 0] for metric in self._arrays})

    def to_dataframe(self):
        """Return an independent wide peak table indexed by segment and peak rank."""
        import pandas as pd

        values = {(metric, name): matrix[:, index] for metric, matrix in self._arrays.items() for index, name in enumerate(self.channels)}
        index = pd.MultiIndex.from_arrays(self.keys.T, names=["SegmentID", "PeakID"])
        return pd.DataFrame(values, index=index).rename_axis(columns=["Feature", "Detector"])

    def to_csv(self, *, path):
        """Export the wide peak table including row and column identifiers."""
        columns = [(metric, name) for metric in self._arrays for name in self.channels]
        with open(path, "w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(["Feature", "", *(metric for metric, _ in columns)])
            writer.writerow(["Detector", "", *(channel for _, channel in columns)])
            writer.writerow(["SegmentID", "PeakID", *([""] * len(columns))])
            for row, (segment, rank) in enumerate(self.keys):
                writer.writerow([segment, rank, *("" if np.isnan(value) else value for matrix in self._arrays.values() for value in matrix[row])])

    def to_fcs(self, *, path, **options):
        """Export the recorded acquisition peaks to FCS."""
        return getattr(self.record, "tables", self.record).export_fcs(path=path, **options)

    def dataset(self, *, truth, channels=None, features=("height",)):
        """Return complete, unambiguous single-arrival rows using explicit ground truth.

        Each channel must refer to the same segment and peak rank. Unmatched,
        multiple-arrival and incomplete measurements stay in the original tables.
        """
        if isinstance(truth, MatchedEvents):
            if truth.result.record is not self.record:
                raise ValueError("Use ground truth from this acquisition.")
            labels = truth.population_labels()
            labeled = np.fromiter((label is not None for label in labels), dtype=bool)
            keys = self.keys
        else:
            if truth._peak_frame is not getattr(self.record, "tables", self.record).peaks:
                raise ValueError("Use ground truth from this acquisition.")
            series = truth.population_labels().reindex([tuple(pair) for pair in self.keys])
            labels = series.to_numpy()
            labeled = series.notna().to_numpy()
            keys = self.keys
        channels = self.channels if channels is None else tuple(channels)
        features = tuple(features)
        if not features:
            raise ValueError("Select at least one feature.")
        matrix = np.column_stack([self.to_numpy(feature=feature, channels=channels) for feature in features])
        names = tuple((name, feature.lower()) for feature in features for name in channels)
        valid = labeled & np.isfinite(matrix).all(axis=1)
        return Dataset(features=matrix[valid], labels=labels[valid], feature_names=names, keys=keys[valid])


@dataclass(frozen=True, kw_only=True)
class Result:
    """Outputs of a single experiment, with table access through the tables property."""

    record: object
    stage: str
    seed: object = None
    model: str = "temporal"
    noise: object = None
    timings: dict = field(default_factory=dict)
    provenance: dict | None = None

    def save(self, path):
        """Save stage arrays to a compressed NPZ without pickled objects."""
        from .archive import dump_result
        from pathlib import Path
        from tempfile import NamedTemporaryFile

        target = Path(path)
        with NamedTemporaryFile(dir=target.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                dump_result(self, file=file)
                file.close()
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)

    @classmethod
    def load(cls, path):
        """Load a saved result without re-running the experiment."""
        from .archive import load_result

        return load_result(path)

    def summary(self):
        """Return the simulation level, final requested stage and event counts."""
        return f"{self.model} / {self.stage} · {self.record.number_of_scatterers} events · {len(self.record.detector_names)} channels"

    @property
    def statistics(self):
        """Return isolated-event readings in volts when using the statistical model."""
        if self.model != "statistical":
            return None
        return self.noise.measured * self.noise.gain * ureg.V

    def dataset(self, *, channels=None, truth=None):
        """Return event powers (W), isolated voltages (V) or matched temporal peak heights.

        Temporal acquisitions require an explicit ground-truth match to avoid
        assigning simulated event labels to missed or overlapping pulses.
        """
        if self.model == "statistical":
            names = tuple(self.record.detector_names)
            selected = names if channels is None else tuple(channels)
            return Dataset(features=self.statistics.m_as("V")[:, [names.index(name) for name in selected]], labels=self.events.population, feature_names=selected)
        if self.model == "optical" and self.optical is not None:
            return self.optical.dataset(channels=channels)
        if truth is None or self.peaks is None:
            raise ValueError("Provide matched peak truth or run through optical collection.")
        return self.peaks.dataset(truth=truth, channels=channels)

    @property
    def tables(self):
        """Materialize a compatible RunRecord only for table-based workflows."""
        return getattr(self.record, "tables", self.record)

    @cached_property
    def particles(self):
        """Return particle observations in population order."""
        return EventArrays(blocks=self.record.event_collection)

    @property
    def events(self):
        """Return event properties after fluidic position sampling."""
        return None if self.stage == "sampling" else self.particles

    @property
    def optical(self):
        """Return collected powers if the requested stage includes collection."""
        if self.stage in ("sampling", "fluidics", "illumination", "scattering"):
            return None
        return OpticalResult(events=self.events, channels=tuple(self.record.detector_names))

    @property
    def analog(self):
        """Per-channel analog voltages and time coordinates."""
        frame = self.record.signal.analog
        if frame is None:
            return None
        time = frame["Time"]
        return {name: SimpleNamespace(time=time, voltage=frame[name]) for name in self.record.detector_names}

    @property
    def current(self):
        """Time and photocurrent traces when stopped before amplification."""
        return self.record.signal.current

    @property
    def digital(self):
        """Digitized windows indexed by segment."""
        return self.record.signal.digital

    @property
    def triggers(self):
        """Window identifiers, or None when no windows are available."""
        if self.record.signal.triggered is not None:
            return np.unique(self.record.signal.triggered["segment_id"])
        if isinstance(self.digital, dict):
            return np.unique(self.digital["segment_id"])
        return None if self.digital is None else self.digital.index.unique().to_numpy()

    @cached_property
    def peaks(self):
        """Return aligned peak observations or None when no peaks were located."""
        if isinstance(self.record, ArrayRecord):
            return PeakResult(record=self.record) if self.record.peak_data else None
        return None if self.record.peaks is None or self.record.peaks.empty else PeakResult(record=self.record)

    def ground_truth(self, *, detector, tolerance):
        """Match simulated arrivals to measured peaks within a time tolerance."""
        if not isinstance(self.record, ArrayRecord):
            return self.tables.match_ground_truth(detector=detector, tolerance=tolerance)
        if detector not in self.record.detector_names:
            raise KeyError(detector)
        if self.stage != "peaks" or self.record.digital_processing is None or self.record.digital_processing.discriminator is None or self.record.digital_processing.peak_locator is None:
            raise ValueError("Run through peak location before matching arrivals.")
        indices = self.peaks[detector].index if self.peaks is not None and "Index" in self.peaks._arrays else np.empty(0)
        rows = np.flatnonzero(np.isfinite(indices))
        matches = match_samples(
            event_times=self.events.time.m_as("s"),
            times=self.digital["Time"].m_as("s") if self.digital is not None else np.empty(0),
            segments=self.digital["segment_id"] if self.digital is not None else np.empty(0, dtype=int),
            peak_segments=self.peaks.keys[rows, 0] if self.peaks is not None else np.empty(0, dtype=int),
            indices=indices[rows],
            limit=float(tolerance.m_as("s")),
        )
        return MatchedEvents(result=self, detector=detector, tolerance=tolerance, rows=rows, matches=matches)

    @property
    def plot(self):
        """Plot signals, digital windows, peak features or per-particle properties."""
        return ResultPlots(result=self)


@dataclass(frozen=True, kw_only=True)
class ResultPlots:
    """Load individual plot adapters only when requested."""

    result: Result

    def peaks(self, *, x, y=None, z=None, **options):
        """Plot aligned numeric peak features by channel and rank."""
        from .plotting.distributions import distribution

        if not isinstance(self.result.record, ArrayRecord):
            return self.result.tables.plot_peaks(x=x, y=y, z=z, **options)
        peaks = self.result.peaks
        if peaks is None or x is None or (z is not None and y is None):
            raise ValueError("Provide peaks and consecutive axes starting with x.")
        if isinstance(options.get("color"), str) and options["color"] == "Population":
            if "labels" in options or "tolerance" not in options:
                raise ValueError("Supply a timing tolerance and no explicit labels.")
            options.pop("color")
            options["labels"] = self.result.ground_truth(detector=x if isinstance(x, str) else x[0], tolerance=options.pop("tolerance")).population_labels()
        clip = options.pop("clip_data", None)
        data = {}
        for axis, key in zip("xyz", (x, y, z), strict=True):
            if key is None:
                break
            channel, feature = (key, "height") if isinstance(key, str) else key
            data[axis] = peaks.to_numpy(feature=feature, channels=[channel])[:, 0]
            if clip is not None:
                maximum = np.nanpercentile(data[axis], 100 - float(clip[:-1])) if isinstance(clip, str) and clip.endswith("%") else clip
                data[axis] = np.where(data[axis] <= maximum, data[axis], np.nan)
            options.setdefault(axis + "label", f"{channel} height (ADC counts)" if isinstance(key, str) else f"{channel} | {feature}")
        return distribution(data=data, axes=list(data), keys=peaks.keys, **options)

    def analog(self, *, include_scatterer=True, **options):
        """Plot analog voltages and optional simulated arrivals."""
        from .plotting.signals import timeline

        if options.get("show_arrivals") is None:
            options["show_arrivals"] = include_scatterer
        return timeline(record=self.result.record, digital=False, **options)

    def digital(self, *, include_scatterer=True, **options):
        """Plot digitized windows without connecting disjoint segments."""
        from .plotting.signals import timeline

        if options.get("show_arrivals") is None:
            options["show_arrivals"] = include_scatterer
        return timeline(record=self.result.record, digital=True, **options)

    def particles(self, *, x="Diameter", y=None, z=None, filter_population=None, hue="Population", scale_by_concentration=False, **options):
        """Plot event-aligned properties for selected populations in common units."""
        from .plotting.distributions import distribution
        from plotly.graph_objects import Figure

        if x is None or (z is not None and y is None):
            raise ValueError("Provide consecutive axes starting with x.")
        if not isinstance(self.result.record, ArrayRecord):
            return self.result.record.event_collection.plot(x=x, y=y, z=z, filter_population=filter_population, hue=hue, scale_by_concentration=scale_by_concentration, **options)
        blocks = [block for block in self.result.record.event_collection if len(block) and (filter_population is None or block.name in filter_population)]
        if not blocks:
            return Figure()
        axes = [name for name in (x, y, z) if name is not None]
        events = EventArrays(blocks=blocks)
        data = {}
        for axis, name in zip("xyz", axes):
            unit = blocks[0][name].units
            values = events.column(name=name, unit=unit)
            if values.ndim != 1 or np.iscomplexobj(values.magnitude):
                raise ValueError("Select scalar real event properties.")
            data[name] = values.magnitude
            options.setdefault(axis + "label", f"{name} [{unit:~P}]")
        if scale_by_concentration:
            options["weights"] = np.concatenate([np.full(len(block), block.metadata["Concentration"].m_as("particle/mL")) for block in blocks])
            options.setdefault("ylabel", "Weighted count (particles/mL)")
        labels = events.population if hue == "Population" else events.column(name=hue, unit=blocks[0][hue].units).magnitude if hue else None
        return distribution(data=data, axes=axes, labels=labels, **options)
