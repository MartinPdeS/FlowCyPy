"""Compose a reusable sample and instrument and run paired parameter studies."""

from copy import copy
from dataclasses import dataclass, field, fields, is_dataclass, replace
from types import MappingProxyType
from pathlib import Path
import json
from itertools import product, islice
import numpy as np
from .digital_processing import DigitalProcessing
from .fluidics import Fluidics, ScattererCollection
from .flow_cytometer import FlowCytometer
from .results import Result
from .pipeline import Pipeline, StageCache
from .samples import Sample

STAGES = ("sampling", "fluidics", "illumination", "scattering", "collection", "photodetection", "amplification", "triggering", "digitization", "peaks")


@dataclass(frozen=True, kw_only=True)
class Experiment:
    """Bind an instrument and a sample without adding populations to the instrument.

    Parameters
    ----------
    cytometer : FlowCytometer
        A configured preset or custom instrument.
    sample : Sample
        Populations for this experiment. Takes precedence over populations on the instrument.
    """

    cytometer: FlowCytometer
    sample: Sample

    settings: dict = field(default_factory=dict)

    def __post_init__(self):
        if not set(self.settings).issubset({"duration", "seed", "until", "model", "noise", "complex_fields"}):
            raise ValueError("Invalid default run settings.")
        object.__setattr__(self, "settings", MappingProxyType(dict(self.settings)))

    def replace(self, *, sample=None, **parameters):
        """Return a new experiment with a sample or dotted component paths replaced."""
        instrument = self.cytometer
        if parameters:
            config = instrument.configuration
            for key, value in parameters.items():
                config = _vary(component=config, path=key.split("."), value=value)
            instrument = FlowCytometer(background_power=instrument.background_power, **vars(config))
        return replace(self, cytometer=instrument, sample=self.sample if sample is None else sample)

    def configured(self, **settings):
        """Return a new experiment with serializable default run options."""
        return replace(self, settings={**self.settings, **settings})

    def validate(self):
        """Check labels, channels and optical model assumptions."""
        if self.cytometer.optics is None:
            raise ValueError("Expected configured optics.")
        names = [d.name for d in self.cytometer.optics.detectors]
        if not names or len(set(names)) != len(names):
            raise ValueError("Expected unique channels.")
        self.cytometer._validate_background_power()
        if "duration" in self.settings:
            self.cytometer._validate_run_time(self.settings["duration"])
        return self

    def summary(self):
        """Describe the configured instrument, sample and default run options."""
        return self.cytometer.summary() + "\nPopulations: " + ", ".join(p.name for p in self.sample.populations) + "\nSettings: " + str(dict(self.settings))

    def save(self, path):
        """Write a versioned JSON configuration, rejecting unsupported native objects."""
        from .archive import specification

        payload = json.dumps(specification(self), indent=2, allow_nan=False)
        Path(path).write_text(payload, encoding="utf-8")

    @classmethod
    def load(cls, path):
        """Rebuild an experiment with fresh native components from JSON."""
        from .archive import restore

        return restore(json.loads(Path(path).read_text(encoding="utf-8"))).validate()

    def run(self, *, duration=None, seed=None, until=None, response_table=None, model=None, cache=None, noise=None, complex_fields=None):
        """Simulate through one physical stage.

        Parameters
        ----------
        duration : time quantity
            Duration of the acquisition.
        seed : int, optional
            Nonnegative random seed. Set it to replay a run.
        until : str
            Sampling, fluidics, scattering, collection, photodetection,
            amplification, triggering, digitization or peaks, in lowercase.
        response_table : OpticalResponseTable, optional
            Cached optical powers for supported configurations.

        Returns
        -------
        Result
            Available quantities and the underlying run record. Noise traces
            and triggered windows are retained only at their requested stage.
        """
        self.validate()
        duration = self.settings.get("duration") if duration is None else duration
        seed = self.settings.get("seed") if seed is None else seed
        until = self.settings.get("until") if until is None else until
        model = self.settings.get("model") if model is None else model
        noise = self.settings.get("noise") if noise is None else noise
        complex_fields = self.settings.get("complex_fields", False) if complex_fields is None else complex_fields
        if duration is None:
            raise ValueError("Supply duration or configure it on the experiment.")
        if model not in (None, "optical", "statistical", "temporal"):
            raise ValueError("Unknown simulation model.")
        if until is None:
            until = "collection" if model in ("optical", "statistical") else "peaks"
        if model == "statistical" and until != "collection":
            raise ValueError("Statistical mode reports isolated peaks at collection.")
        if model == "optical" and until not in STAGES[:5]:
            raise ValueError("Optical mode ends at collection.")
        if until not in STAGES:
            raise ValueError(f"Unknown stage {until!r}. Choose from {STAGES}.")
        from .fluidics.populations import ExplicitModel

        if isinstance(seed, np.random.Generator):
            seed = int(seed.integers(2**32))
        if seed is None:
            seed = int(np.random.SeedSequence().generate_state(1)[0])
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0):
            raise ValueError("Seed must be a nonnegative integer.")
        optics = self.cytometer.optics
        supported = optics is not None and not optics.source._has_multiple_lasers and all(list(item.signals) == ["scatter"] and item.optical_filter is None for item in optics.detectors) and all(isinstance(p.sampling_method, ExplicitModel) and not p.labels for p in self.sample.populations)
        if supported:
            runner = Pipeline(experiment=self, duration=duration, seed=seed, cache=cache, noise=noise, complex_fields=complex_fields)
            return runner.run(until=until, response_table=response_table, model=model or ("optical" if until in STAGES[:5] else "temporal"))
        if model == "statistical" or self.sample.joint or complex_fields or noise is not None or cache is not None or until == "illumination":
            raise ValueError("Requested options require explicit single-laser scatter.")
        instrument = copy(self.cytometer)
        collection = ScattererCollection(populations=list(self.sample.populations))
        instrument.fluidics = Fluidics(flow_cell=self.cytometer.fluidics.flow_cell, scatterer_collection=collection)
        downstream = until in ("triggering", "digitization", "peaks")
        record = instrument.acquire(
            run_time=duration,
            random_state=seed,
            response_table=response_table,
            until="amplification" if downstream else until,
            medium_refractive_index=self.sample.medium_refractive_index,
        )
        if downstream:
            processing = instrument.digital_processing or DigitalProcessing()
            record = record.process(digital_processing=processing, until=until)
        return Result(record=record, stage=until, seed=seed, model=model or ("optical" if until in STAGES[:5] else "temporal"))


def _vary(*, component, path, value):
    """Replace a dataclass field recursively, including numeric channel indices."""
    name, *rest = path
    if isinstance(component, tuple):
        if not name.isdecimal() or int(name) >= len(component):
            raise ValueError(f"Invalid component index {name!r}.")
        items = list(component)
        index = int(name)
        items[index] = _vary(component=items[index], path=rest, value=value) if rest else value
        return tuple(items)
    if not is_dataclass(component):
        from .archive import encode, decode, _NATIVE

        if type(component) in _NATIVE and name in _NATIVE[type(component)] and not rest:
            document = encode(component)
            document["parameters"][name] = encode(value)
            return decode(document)
    if not is_dataclass(component) or name not in {item.name for item in fields(component)}:
        raise ValueError(f"Unknown component parameter {name!r}.")
    target = getattr(component, name)
    if rest and target is None and name in ("amplifier", "digitizer"):
        _, _, electronics, _ = component.build()
        target = getattr(electronics, name)
    updated = _vary(component=target, path=rest, value=value) if rest else value
    return replace(component, **{name: updated})


@dataclass(frozen=True, kw_only=True)
class Trial:
    """A study result with its parameter values, repetition index and seed."""

    parameters: dict
    repetition: int
    result: Result


class Study:
    """Cartesian sweeps over component configurations with paired random seeds."""

    def __init__(self, *, experiment: Experiment):
        self.experiment = experiment
        self.axes = {}
        self.cache = StageCache()

    def sweep(self, *, parameter, values):
        """Register a path such as illumination.power or channels.0.collection.numerical_aperture."""
        values = tuple(values)
        if not values or parameter in self.axes:
            raise ValueError("Supply a new parameter with at least one value.")
        configuration = self.experiment.cytometer.configuration
        if configuration is None:
            raise ValueError("Sweeps require a component-built instrument.")
        _vary(component=configuration, path=parameter.split("."), value=values[0])
        self.axes[parameter] = values
        return self

    def iterate(self, *, duration, seed=42, until=None, repetitions=1, mode="cartesian", workers=1, checkpoint=None, model=None, noise=None, complex_fields=None):
        """Yield paired trials in stable order, optionally restoring exact completed checkpoints.

        Parameters
        ----------
        mode : str
            Cartesian product, sequential aligned values or a seeded random
            sample of registered values with replacement ("monte_carlo").
        workers : int
            Number of isolated worker processes. Use a guarded main script for multiprocessing.
        checkpoint : path, optional
            Directory for versioned per-run NPZ files. Requires replayable inputs.
        """
        from concurrent.futures import ProcessPoolExecutor
        from contextlib import nullcontext
        from multiprocessing import get_context
        from .archive import specification, load_result
        from io import BytesIO

        if not isinstance(repetitions, int) or repetitions < 1 or not isinstance(workers, int) or workers < 1:
            raise ValueError("Expected positive repetitions and workers.")
        seeds = np.random.SeedSequence(seed).generate_state(repetitions)
        if mode == "cartesian":
            combinations = product(*self.axes.values())
        elif mode == "sequential":
            if not self.axes or len({len(a) for a in self.axes.values()}) != 1:
                raise ValueError("Sequential sweeps require equally sized axes.")
            combinations = zip(*self.axes.values(), strict=True)
        elif mode == "monte_carlo":
            rng = np.random.default_rng(np.random.SeedSequence(seed).spawn(1)[0])
            combinations = (tuple(axis[rng.integers(len(axis))] for axis in self.axes.values()) for _ in range(repetitions))
        else:
            raise ValueError("Unknown study mode.")
        if checkpoint is not None:
            Path(checkpoint).mkdir(parents=True, exist_ok=True)
        jobs = ((values, i) for j, values in enumerate(combinations) for i in ([j] if mode == "monte_carlo" else range(repetitions)))
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) if workers > 1 else nullcontext() as pool:
            while batch := list(islice(jobs, workers)):
                pending = []
                for values, index in batch:
                    parameters = dict(zip(self.axes, values, strict=True))
                    trial = self.experiment.replace(**parameters)
                    stop = until or trial.settings.get("until")
                    selected_model = model or trial.settings.get("model") or ("temporal" if stop in STAGES[5:] else "optical")
                    options = dict(
                        duration=duration,
                        seed=int(seeds[index]),
                        until=stop or ("peaks" if selected_model == "temporal" else "collection"),
                        model=selected_model,
                        noise=noise or trial.settings.get("noise"),
                        complex_fields=trial.settings.get("complex_fields", False) if complex_fields is None else complex_fields,
                    )
                    configured = trial.configured(**options)
                    if pool is None and checkpoint is None:
                        data = configured.run(cache=self.cache)
                    else:
                        document = specification(configured)
                        data = pool.submit(_execute, document=document, checkpoint=checkpoint) if pool else _execute(document=document, checkpoint=checkpoint, cache=self.cache)
                    pending.append((parameters, index, data))
                for parameters, index, data in pending:
                    if pool:
                        data = data.result()
                    result = data if isinstance(data, Result) else load_result(BytesIO(data))
                    yield Trial(parameters=parameters, repetition=index, result=result)

    def run(self, **options):
        """Return trials with named coordinates and metric aggregation."""
        return StudyResults(self.iterate(**options))


def _execute(*, document, checkpoint, cache=None):
    """Run an isolated configuration and atomically publish a complete numerical archive."""
    from hashlib import sha256
    from io import BytesIO
    from tempfile import NamedTemporaryFile
    from .archive import restore, dump_result

    if checkpoint is not None:
        key = sha256(json.dumps(document, sort_keys=True, allow_nan=False).encode()).hexdigest()
        path = Path(checkpoint) / (key + ".npz")
        if path.exists():
            return path.read_bytes()
    result = restore(document).run(cache=cache)
    buffer = BytesIO()
    dump_result(result, file=buffer)
    if checkpoint is not None:
        with NamedTemporaryFile(dir=checkpoint, delete=False) as temporary:
            temporary.write(buffer.getbuffer())
        Path(temporary.name).replace(path)
    return buffer.getvalue()


class StudyResults(list):
    """Ordered trials with scalar objectives evaluated on the same simulated events."""

    @property
    def coordinates(self):
        """Return each parameter value, in trial order, retaining units."""
        return {key: tuple(trial.parameters[key] for trial in self) for key in self[0].parameters} if self else {}

    def metrics(self, *, objective):
        """Evaluate a numeric scalar per trial. Convert physical quantities explicitly."""
        values = np.asarray([float(objective(trial.result)) for trial in self])
        if not np.isfinite(values).all():
            raise ValueError("Study metrics must be finite.")
        return values

    def summarize(self, *, objective):
        """Mean, standard deviation and repetition count for each unique parameter combination."""
        groups = {}
        for trial, value in zip(self, self.metrics(objective=objective), strict=True):
            groups.setdefault(tuple(trial.parameters.items()), []).append(value)
        return [(dict(key), float(np.mean(values)), float(np.std(values, ddof=1)) if len(values) > 1 else np.nan, len(values)) for key, values in groups.items()]

    def best(self, *, objective, maximize=True):
        """Return the configuration and aggregate metric with the best mean over repetitions."""
        return (max if maximize else min)(self.summarize(objective=objective), key=lambda row: row[1])

    def sensitivity(self, *, objective):
        """Return marginal variance of conditional means divided by total variance for balanced factorial designs."""
        values = self.metrics(objective=objective)
        variance = np.var(values)
        effects = {}
        for name, axis in self.coordinates.items():
            levels = {}
            for level, value in zip(axis, values, strict=True):
                levels.setdefault(level, []).append(value)
            means = [np.mean(levels[level]) for level in axis]
            effects[name] = float(np.var(means) / variance) if variance else np.nan
        return effects

    def heatmap(self, *, x, y, objective):
        """Plot cell means over repeats and any other axes, leaving missing cells blank."""
        import plotly.graph_objects as go

        axes = self.coordinates
        horizontal = list(dict.fromkeys(axes[x]))
        vertical = list(dict.fromkeys(axes[y]))
        cells = [[[] for _ in horizontal] for _ in vertical]
        for trial, value in zip(self, self.metrics(objective=objective), strict=True):
            cells[vertical.index(trial.parameters[y])][horizontal.index(trial.parameters[x])].append(value)
        values = [[np.mean(cell) if cell else np.nan for cell in row] for row in cells]
        return go.Figure(go.Heatmap(x=list(map(str, horizontal)), y=list(map(str, vertical)), z=values)).update_layout(xaxis_title=x, yaxis_title=y)
