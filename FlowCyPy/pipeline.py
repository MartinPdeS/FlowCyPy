"""Independent explicit-particle stages, with bounded dependency-aware reuse."""

from collections import OrderedDict, Counter
from hashlib import blake2b
from time import perf_counter
import numpy as np
from .arrays import Block, ArrayRecord
from .fields import modal_field
from .noise import NoiseModel
from FlowCyPy.electronics import Amplifier
from FlowCyPy.optics import ScatteringModel
from .results import Result
from .units import ureg


class StageCache:
    """Bounded process-local LRU of read-only stage columns, keyed by numerical inputs."""

    def __init__(self, *, capacity=64):
        if not isinstance(capacity, int) or capacity < 1:
            raise ValueError("Expected positive cache capacity.")
        self.capacity = capacity
        self.entries = OrderedDict()
        self.hits = Counter()
        self.misses = Counter()

    def clear(self):
        """Discard cached stages and counters."""
        self.entries.clear()
        self.hits.clear()
        self.misses.clear()

    def get(self, *, stage, key):
        """Return cached columns, or None on a miss."""
        entry = (stage, key)
        if entry not in self.entries:
            self.misses[stage] += 1
            return None
        self.hits[stage] += 1
        self.entries.move_to_end(entry)
        return self.entries[entry]

    def put(self, *, stage, key, columns):
        """Copy the columns so changing a returned result cannot poison a later run."""
        self.entries[stage, key] = tuple({name: value.copy() for name, value in group.items()} for group in columns)
        if len(self.entries) > self.capacity:
            self.entries.popitem(last=False)


class _IlluminatedSource:
    """Supply the already evaluated incident amplitudes to PyMieSim."""

    def __init__(self, *, beam, block):
        self.wavelength = beam.wavelength
        self.polarization = beam.polarization
        self.amplitude = block["IncidentField"]

    def get_amplitude_signal(self, *, x, y, z):
        """Return the input field on this block's trajectory."""
        return self.amplitude


class Pipeline:
    """Explicit, single-beam scatter pipeline. Inputs to a stage remain reusable."""

    dependencies = {
        "sampling": (),
        "fluidics": ("sampling",),
        "illumination": ("fluidics",),
        "scattering": ("illumination",),
        "collection": ("illumination",),
        "photodetection": ("collection",),
        "amplification": ("photodetection",),
        "triggering": ("amplification",),
        "digitization": ("triggering",),
        "peaks": ("digitization",),
    }

    def __init__(self, *, experiment, duration, seed=None, cache=None, noise=None, complex_fields=False):
        self.experiment = experiment
        self.instrument = experiment.cytometer
        self.instrument._validate_run_time(duration)
        self.duration = duration
        self.seed = seed
        self.cache = cache
        self.noise = noise
        self.complex_fields = complex_fields
        self.optics = self.instrument.optics
        self.electronics = self.instrument.electronics
        self.source = self.optics.source
        self.cell = self.instrument.fluidics.flow_cell
        self.timings = {}
        self.report = None
        if self.source._has_multiple_lasers or any(list(item.signals) != ["scatter"] or item.optical_filter is not None for item in self.optics.detectors):
            raise ValueError("The array pipeline requires unfiltered, single-wavelength scatter.")
        from .fluidics.populations import ExplicitModel

        if any(not isinstance(p.sampling_method, ExplicitModel) or p.labels for p in experiment.sample.populations):
            raise ValueError("The array pipeline requires explicit populations without fluorescence.")

    def sample(self):
        """Sample material and size columns at the specified effective concentration."""
        blocks = []
        sample = self.experiment.sample
        volume = self.cell.sample.volume_flow * self.duration
        for index, population in enumerate(sample.populations):
            count = int(np.rint((volume * population.get_effective_concentration()).m_as("particle")))
            if count < 0 or count > np.iinfo(np.int32).max:
                raise ValueError("Invalid event count.")
            columns = sample._draw_population(index=index, count=count, seed=self.seed)
            blocks.append(Block(population=population, columns=columns))
        return tuple(blocks)

    def transport(self, *, particles):
        """Sample positions, speeds and arrival times on a fresh set of column bindings."""
        if self.seed is not None:
            self.cell.seed(int(self.seed))
        blocks = tuple(item.copy() for item in particles)
        for block in blocks:
            if len(block):
                x, y, speed = self.cell.sample_transverse_profile(n_samples=len(block))
                block.columns.update(x=x, y=y, Velocity=speed, Time=self.cell.sample_arrival_times(n_events=len(block), run_time=self.duration))
        return blocks

    def illuminate(self, *, events, offset_y=0 * ureg.m):
        """Evaluate local peak incident fields in V/m at closest approach, with an optional lateral beam displacement."""
        blocks = tuple(item.copy() for item in events)
        for block in blocks:
            if len(block):
                block.columns["IncidentField"] = self.source.get_amplitude_signal(x=block["x"], y=block["y"] - offset_y, z=np.zeros(len(block)) * ureg.m)
        return blocks

    def scatter(self, *, illuminated):
        """Compute intrinsic scattering cross sections independently of power collection."""
        blocks = tuple(item.copy() for item in illuminated)
        for block in blocks:
            if len(block):
                beam = _IlluminatedSource(beam=self.source, block=block)
                model = ScatteringModel(source=beam, detector=self.optics.detectors[0])
                block.columns["Csca"] = model.cross_section(frame=block)
        return blocks

    def collect(self, *, illuminated):
        """Collect one detector at a time. Reuse unchanged channel responses across studies."""
        blocks = tuple(item.copy() for item in illuminated)
        if self.cache is not None:
            digest = blake2b(digest_size=24)
            for block in blocks:
                digest.update(repr((block.scatterer_type, len(block))).encode())
                for name, value in sorted(block.columns.items()):
                    array = np.ascontiguousarray(value.magnitude)
                    digest.update(repr((name, str(value.units), array.dtype.str, array.shape)).encode())
                    digest.update(array.tobytes())
        for detector in self.optics.detectors:
            name = detector.name
            modal = hasattr(detector, "mode_number") and self.complex_fields
            columns = [name] + ([name + ".field"] if modal else [])
            if self.cache is not None:
                key = (
                    digest.digest(),
                    self.source.wavelength.m_as("m"),
                    self.source.polarization.m_as("rad"),
                    detector.phi_angle.m_as("rad"),
                    detector.gamma_angle.m_as("rad"),
                    detector.numerical_aperture,
                    detector.cache_numerical_aperture,
                    detector.sampling,
                    getattr(detector, "mode_number", None),
                    getattr(detector, "rotation", 0 * ureg.degree).m_as("rad"),
                    modal,
                    name,
                )
                cached = self.cache.get(stage="collection", key=key)
                if cached is not None:
                    for block, values in zip(blocks, cached, strict=True):
                        block.columns.update({k: v.copy() for k, v in values.items()})
                    continue
            for block in blocks:
                if len(block):
                    beam = _IlluminatedSource(beam=self.source, block=block)
                    model = ScatteringModel(source=beam, detector=detector)
                    model.run([block])
            if modal:
                for block in blocks:
                    if len(block):
                        amplitudes = modal_field(block=block, source=self.source, detector=detector)
                        if not np.allclose(np.sum(abs(amplitudes.magnitude) ** 2, axis=1), block[name].m_as("W"), rtol=2e-6, atol=1e-40):
                            raise ArithmeticError("Modal fields disagree with the sequential power solver.")
                        block.columns[name + ".field"] = amplitudes
            if self.cache is not None:
                self.cache.put(stage="collection", key=key, columns=[{k: b[k] for k in columns} if len(b) else {} for b in blocks])
        return blocks

    def measure(self, *, collected, temporal=False):
        """Return a NoiseReport for isolated peak estimates or sampled traces."""
        if temporal:
            traces = self.optics.initialize_optical_signal_dict(time=self.electronics.digitizer.get_time_series(run_time=self.duration), background_power=self.instrument.background_power)
            self.instrument._add_explicit_model_signals(event_collection=collected, signal_dict=traces, optics=self.optics)
            watts = np.column_stack([traces[d.name].m_as("W") for d in self.optics.detectors])
        else:
            watts = np.column_stack([np.concatenate([b[d.name].m_as("W") for b in collected if len(b)] or [np.empty(0)]) for d in self.optics.detectors])
            watts += self.instrument.background_power.m_as("W")
        report = (self.noise or NoiseModel()).measure(power=watts * ureg.W, optics=self.optics, electronics=self.electronics, seed=self.seed, temporal=temporal)
        return report

    def run(self, *, until, model, response_table=None):
        """Execute only required stages. Return timings and event-aligned arrays."""
        from .experiment import STAGES

        if until not in STAGES or model not in ("optical", "statistical", "temporal"):
            raise ValueError("Unknown stage or model.")
        if (model == "statistical" and until != "collection") or (model == "optical" and until not in STAGES[:5]):
            raise ValueError("Incompatible model and stage.")
        self.timings = {}
        self.report = None
        previous = perf_counter()
        key = None
        if self.cache is not None and self.seed is not None and self.instrument.configuration is not None:
            from .archive import specification, encode
            import json

            try:
                spec = specification(self.experiment)
                key = json.dumps([spec["populations"], spec["medium"], spec["joint"], encode(self.instrument.configuration.fluidics), float(self.duration.m_as("s")), int(self.seed)], sort_keys=True)
            except TypeError:
                pass
        cached = self.cache.get(stage="sampling", key=key) if key else None
        if cached is None:
            blocks = self.sample()
            if key:
                self.cache.put(stage="sampling", key=key, columns=[b.columns for b in blocks])
        else:
            blocks = tuple(Block(population=p, columns={k: v.copy() for k, v in c.items()}) for p, c in zip(self.experiment.sample.populations, cached, strict=True))
        self.timings["sampling"] = perf_counter() - previous
        for name, operation, argument in (("fluidics", self.transport, "particles"), ("illumination", self.illuminate, "events"), ("collection", self.collect, "illuminated")):
            if until in self.timings:
                break
            previous = perf_counter()
            if until == "scattering" and name == "collection":
                blocks = self.scatter(illuminated=blocks)
                self.timings["scattering"] = perf_counter() - previous
                break
            if key and name == "illumination":
                key = (key, self.source.waist_y.m_as("m"), self.source.waist_z.m_as("m"), self.source.wavelength.m_as("m"), self.source.optical_power.m_as("W"))
            cacheable = key and name != "collection"
            cached = self.cache.get(stage=name, key=key) if cacheable else None
            if cached is None:
                if name == "collection" and response_table is not None:
                    if self.complex_fields:
                        raise ValueError("A power response table cannot provide complex fields.")
                    blocks = tuple(item.copy() for item in blocks)
                    response_table.apply(event_collection=blocks, optics=self.optics)
                else:
                    blocks = operation(**{argument: blocks})
                if cacheable:
                    self.cache.put(stage=name, key=key, columns=[b.columns for b in blocks])
            else:
                blocks = tuple(Block(population=p, columns={k: v.copy() for k, v in c.items()}) for p, c in zip(self.experiment.sample.populations, cached, strict=True))
            self.timings[name] = perf_counter() - previous
        record = ArrayRecord(run_time=self.duration, event_collection=blocks, optics=self.optics, electronics=self.electronics, digital_processing=self.instrument.digital_processing)
        if model == "statistical":
            previous = perf_counter()
            self.report = self.measure(collected=blocks)
            self.timings["statistical"] = perf_counter() - previous
        elif until not in self.timings:
            self.readout(record=record, until=until)
        from .archive import specification

        try:
            provenance = None if response_table is not None else specification(self.experiment.configured(duration=self.duration, seed=self.seed, model=model, until=until, noise=self.noise, complex_fields=self.complex_fields))
        except TypeError:
            provenance = None
        return Result(record=record, stage=until, seed=self.seed, model=model, noise=self.report, timings=self.timings, provenance=provenance)

    def readout(self, *, record, until):
        """Run sampled electronics and stop at the specified downstream stage."""
        start = perf_counter()
        if self.noise is None:
            traces = self.instrument.compute_analog(run_time=self.duration, event_collection=record.event_collection, optics=self.optics, electronics=self.electronics, random_generator=np.random.default_rng(self.seed) if self.seed is not None else None, current_only=until == "photodetection")
        else:
            self.report = self.measure(collected=record.event_collection, temporal=True)
            traces = {"Time": self.electronics.digitizer.get_time_series(run_time=self.duration)}
            amp = self.electronics.amplifier
            if not self.noise.amplifier_noise:
                amp = Amplifier(gain=amp.gain, bandwidth=amp.bandwidth, filter_order=amp.filter_order)
            seeds = np.random.default_rng(self.seed).spawn(len(record.detector_names))
            for i, name in enumerate(record.detector_names):
                current = self.report.measured[:, i] * ureg.A
                traces[name] = current if until == "photodetection" else amp.amplify(signal=current, sampling_rate=self.electronics.digitizer.sampling_rate, seed=int(seeds[i].integers(2**32)))
        if until == "photodetection":
            record.signal.current = traces
            self.timings[until] = perf_counter() - start
            return
        self.timings["amplification"] = perf_counter() - start
        record.signal.analog = traces
        if until == "amplification":
            return
        processing = record.digital_processing
        if processing is None or processing.discriminator is None:
            return
        start = perf_counter()
        filtered = self.electronics.apply_analog_processing(analog_dict=traces) if self.electronics.analog_processing else traces
        record.signal.analog = filtered
        windows = processing.discriminator.run_with_dict(filtered)
        self.timings["triggering"] = perf_counter() - start
        if until == "triggering":
            record.signal.triggered = windows
            return
        if windows is None or not len(windows["segment_id"]):
            return
        start = perf_counter()
        digital = self.electronics.digitizer.digitize_data_dict(windows)
        record.signal.digital = digital
        self.timings["digitization"] = perf_counter() - start
        if until == "peaks" and processing.peak_locator is not None:
            start = perf_counter()
            record.peak_data = processing.peak_locator.run(digital)
            self.timings["peaks"] = perf_counter() - start
