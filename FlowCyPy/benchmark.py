"""Timing and memory measurements for reproducible simulation workloads."""

from dataclasses import dataclass
from time import perf_counter
import tracemalloc
import numpy as np


@dataclass(frozen=True, kw_only=True)
class Benchmark:
    """Profile a configured experiment. Run in an isolated process for meaningful memory measurements."""

    experiment: object

    def run(self, *, duration, model="optical", repetitions=3, warmup=1, seed=42, cache=None, memory=False):
        """Measure elapsed seconds per run at a fixed seed.

        Memory tracking is opt-in. It measures peak Python-traced allocation
        during a separate replay, excluding preexisting cache contents and
        native allocations invisible to tracemalloc.
        """
        if not isinstance(repetitions, int) or repetitions < 1 or not isinstance(warmup, int) or warmup < 0:
            raise ValueError("Expected positive repetitions and nonnegative warmup.")
        if memory and tracemalloc.is_tracing():
            raise RuntimeError("Memory measurement requires exclusive access to tracemalloc.")
        options = dict(duration=duration, model=model, seed=seed, cache=cache)
        for _ in range(warmup):
            self.experiment.run(**options)
        elapsed = []
        timings = []
        for _ in range(repetitions):
            start = perf_counter()
            result = self.experiment.run(**options)
            elapsed.append(perf_counter() - start)
            timings.append(dict(result.timings or {}))
            count = result.record.number_of_scatterers
            channels = len(result.record.detector_names)
            del result
        peak = None
        if memory:
            tracemalloc.start()
            try:
                self.experiment.run(**options)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        return BenchmarkResult(seconds=np.asarray(elapsed), stages={name: np.array([row[name] for row in timings]) for name in timings[0]}, events=count, channels=channels, peak_bytes=peak)


@dataclass(frozen=True, kw_only=True)
class BenchmarkResult:
    """Wall and stage times in seconds, workload size and optional traced peak bytes."""

    seconds: np.ndarray
    stages: dict
    events: int
    channels: int
    peak_bytes: int | None

    @property
    def events_per_second(self):
        """Return throughput based on median wall time including setup."""
        return self.events / np.median(self.seconds)

    def plot(self):
        """Return a Plotly figure of median stage and total wall times."""
        import plotly.graph_objects as go

        values = {**self.stages, "Total": self.seconds}
        return go.Figure(go.Bar(x=list(values), y=[np.median(series) * 1000 for series in values.values()])).update_yaxes(title="Median elapsed time (ms)")
