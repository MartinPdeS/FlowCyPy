"""NumPy event blocks and lazy compatibility with the original acquisition tables."""

from dataclasses import dataclass, field
from functools import cached_property
from types import SimpleNamespace
import numpy as np


class Block:
    """One event-aligned set of quantity columns consumed by the scattering bindings."""

    def __init__(self, *, population=None, columns, scatterer_type=None):
        self.columns = columns
        self.population = population
        if population is None:
            if scatterer_type not in {"SpherePopulation", "CoreShellPopulation"}:
                raise ValueError("A response grid needs a scatterer type.")
            self.name = "grid"
            self.scatterer_type = scatterer_type
            self.sampling_method = None
            self.metadata = {}
            return
        self.name = population.name
        self.sampling_method = population.sampling_method
        self.scatterer_type = type(population).__name__
        self.metadata = {"Name": self.name, "PopulationType": self.scatterer_type, "NumberOfEvents": len(self), "SamplingMethod": type(self.sampling_method).__name__, "Concentration": population.concentration}

    def __len__(self):
        return len(next(iter(self.columns.values()))) if self.columns else 0

    @property
    def empty(self):
        return not len(self)

    @property
    def dataframe(self):
        return self

    def __contains__(self, name):
        return name in self.columns

    def __getitem__(self, name):
        return self.columns[name]

    def get_quantity(self, name):
        return self.columns[name]

    def set_column(self, *, column_name, values):
        if len(values) != len(self):
            raise ValueError("Column length mismatch.")
        self.columns[column_name] = values

    def copy(self):
        """Duplicate column bindings without copying immutable samples."""
        return Block(population=self.population, columns=self.columns.copy(), scatterer_type=self.scatterer_type)


@dataclass(kw_only=True)
class ArrayRecord:
    """Temporal traces and event columns. Materialize indexed tables on explicit request."""

    run_time: object
    event_collection: tuple
    optics: object
    electronics: object
    digital_processing: object = None
    signal: object = field(default_factory=lambda: SimpleNamespace(analog=None, current=None, digital=None, triggered=None))
    peak_data: object = None

    @property
    def detector_names(self):
        return [item.name for item in self.optics.detectors]

    @property
    def number_of_scatterers(self):
        return sum(map(len, self.event_collection))

    @property
    def number_of_triggers(self):
        data = self.signal.triggered if self.signal.triggered is not None else self.signal.digital
        return None if data is None else len(np.unique(data["segment_id"]))

    @cached_property
    def tables(self):
        """Return a RunRecord for plotting, ground truth and file adapters."""
        from .run_record import RunRecord
        from .event_collection import EventCollection
        from .fluidics import PopulationEvents
        from .sub_frames.events import EventDataFrame
        from .sub_frames.acquisition import AcquisitionDataFrame
        from .sub_frames.triggered import TriggerDataFrame
        from .sub_frames.peaks import PeakDataFrame

        blocks = []
        for item in self.event_collection:
            frame = EventDataFrame(index=range(len(item)))
            for name, value in item.columns.items():
                if value.ndim == 1:
                    frame.set_column(column_name=name, values=value)
            blocks.append(PopulationEvents(dataframe=frame, population=item.population, sampling_method=item.sampling_method, name=item.name, scatterer_type=item.scatterer_type, metadata=item.metadata))
        collection = EventCollection(events_list=blocks)
        record = RunRecord(run_time=self.run_time, event_collection=collection, optics=self.optics, electronics=self.electronics, digital_processing=self.digital_processing)
        if self.signal.analog is not None:
            record.signal.analog = AcquisitionDataFrame._construct_from_signal_dict(self.signal.analog)
        if self.signal.digital is not None:
            record.signal.digital = TriggerDataFrame._construct_from_flat_dict(self.signal.digital)
        if self.peak_data is not None:
            record.peaks = PeakDataFrame._construct_from_dict(self.peak_data)
        record.signal.current = self.signal.current
        record.signal.triggered = self.signal.triggered
        return record


def peak_matrices(*, data, channels):
    """Align locator dictionaries into (segment, rank) rows without pandas."""
    rows = {}
    metrics = {}
    for segment, measurements in data.items():
        for channel, values in measurements.items():
            for rank, index in enumerate(values.get("Index", ())):
                if index >= 0:
                    row = rows.setdefault((segment, rank), {})
                    row[channel] = {key: vector[rank] for key, vector in values.items()}
                    metrics.update(dict.fromkeys(values))
    keys = np.asarray(sorted(rows), dtype=int).reshape(-1, 2)
    matrices = {metric: np.full((len(keys), len(channels)), np.nan) for metric in metrics}
    for i, key in enumerate(keys):
        for name, values in rows[tuple(key)].items():
            for metric, value in values.items():
                matrices[metric][i, channels.index(name)] = value
    for matrix in matrices.values():
        matrix.flags.writeable = False
    return keys, matrices
