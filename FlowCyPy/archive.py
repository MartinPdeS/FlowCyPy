"""Versioned configuration and numerical result archives using an explicit type registry."""

from collections.abc import Mapping
from dataclasses import fields
from importlib.metadata import version
import json
from types import SimpleNamespace
import warnings
import numpy as np
from .arrays import ArrayRecord, Block
from .electronics import Photodiode, Amplifier, Digitizer
from .fluidics import CellGeometry, FlowSettings
from .instrument import Channel, Configuration
from .joint import JointDistribution
from .noise import NoiseModel, NoiseReport
from .optics import GaussianBeam, Aperture, SingleModeFiber
from .samples import Sample
from .samples._sphere import SpherePreset, _recipes
from .units import ureg

_TYPES = {cls.__name__: cls for cls in (GaussianBeam, Aperture, SingleModeFiber, Photodiode, Channel, Configuration, JointDistribution, NoiseModel, NoiseReport, CellGeometry, FlowSettings, SpherePreset, Amplifier, Digitizer)}
_NATIVE = {Amplifier: ("gain", "bandwidth", "voltage_noise_density", "current_noise_density", "filter_order"), Digitizer: ("sampling_rate", "bandwidth", "bit_depth", "min_voltage", "max_voltage", "use_auto_range", "output_signed_codes", "channel_range_mode")}


def versions():
    """Return numerical package versions for provenance."""
    return {name: version(name) for name in ("FlowCyPy", "PyMieSim", "TypedUnit", "numpy")}


def encode(value, *, arrays=None):
    """Encode only explicitly supported values, moving binary data into optional NPZ storage."""
    if isinstance(value, ureg.Quantity):
        return {"quantity": str(value.units), "value": encode(value.magnitude, arrays=arrays)}
    if isinstance(value, np.ndarray):
        if value.dtype.hasobject:
            raise TypeError("Object arrays cannot be saved.")
        if arrays is None:
            return {"values": value.tolist()}
        key = f"a{len(arrays)}"
        arrays[key] = value
        return {"array": key}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Mapping):
        return {"items": [[encode(k, arrays=arrays), encode(v, arrays=arrays)] for k, v in value.items()]}
    if isinstance(value, (tuple, list)):
        return [encode(item, arrays=arrays) for item in value]
    if value is None or isinstance(value, (float, int, str, bool)):
        return value
    cls = type(value)
    if cls not in _TYPES.values():
        raise TypeError(f"Cannot serialize {cls.__name__}. Use declarative components or save the measurements separately.")
    names = _NATIVE[cls] if cls in _NATIVE else [f.name for f in fields(value)]
    return {"type": cls.__name__, "parameters": {key: encode(getattr(value, key), arrays=arrays) for key in names}}


def decode(value, *, arrays=None):
    """Decode data without importing arbitrary modules or executing pickled objects."""
    if isinstance(value, list):
        return tuple(decode(item, arrays=arrays) for item in value)
    if not isinstance(value, dict):
        return value
    if "quantity" in value:
        return ureg.Quantity(decode(value["value"], arrays=arrays), value["quantity"])
    if "array" in value and arrays is not None:
        return arrays[value["array"]]
    if "items" in value:
        return {decode(k, arrays=arrays): decode(v, arrays=arrays) for k, v in value["items"]}
    if "values" in value:
        return np.asarray(value["values"])
    if value.get("type") not in _TYPES:
        raise ValueError("Unknown configuration type.")
    return _TYPES[value["type"]](**{k: decode(v, arrays=arrays) for k, v in value["parameters"].items()})


def specification(experiment):
    """Capture a reconstructible component specification including effective input units."""
    instrument = experiment.cytometer
    populations = []
    for pop in experiment.sample.populations:
        if pop not in _recipes:
            raise TypeError("Saving requires explicit, unlabeled SpherePreset populations.")
        preset, options = _recipes[pop]
        populations.append(encode(dict(preset=preset, name=pop.name, concentration=pop.concentration, **options)))
    if instrument.configuration is None and not hasattr(instrument, "_preset_settings"):
        raise TypeError("Saving requires component construction or the FACSCanto preset.")
    return dict(
        schema="FlowCyPy.experiment/1",
        versions=versions(),
        configuration=encode(instrument.configuration),
        preset=encode(getattr(instrument, "_preset_settings", None)),
        background=encode(instrument.background_power),
        populations=populations,
        medium=encode(experiment.sample.medium_refractive_index),
        joint=encode(experiment.sample.joint),
        settings=encode(experiment.settings),
    )


def restore(document):
    """Build fresh independent samplers and instrumentation from a supported schema."""
    from .experiment import Experiment
    from .flow_cytometer import FlowCytometer

    if document.get("schema") != "FlowCyPy.experiment/1":
        raise ValueError("Unsupported experiment schema.")
    if document["versions"] != versions():
        warnings.warn("Recorded numerical versions differ from this environment.", RuntimeWarning, stacklevel=2)
    populations = []
    for entry in document["populations"]:
        options = decode(entry)
        preset = options.pop("preset")
        if not isinstance(preset, SpherePreset):
            raise ValueError("Expected a sphere preset.")
        populations.append(preset(**options))
    sample = Sample(populations=populations, medium_refractive_index=decode(document["medium"]), joint=decode(document["joint"]))
    if document["configuration"] is None:
        from .systems import FACSCanto

        instrument = FACSCanto(**decode(document["preset"]))
    else:
        config = decode(document["configuration"])
        instrument = FlowCytometer(**vars(config), background_power=decode(document["background"]))
    return Experiment(cytometer=instrument, sample=sample, settings=decode(document["settings"]))


def dump_result(result, *, file):
    """Save independent arrays and metadata. No Python objects are pickled."""
    record = result.record
    if not isinstance(record, ArrayRecord):
        raise ValueError("Use the explicit array pipeline for replayable numerical archives.")
    arrays = {}
    payload = encode(
        dict(
            columns=[b.columns for b in record.event_collection],
            names=[b.name for b in record.event_collection],
            channels=record.detector_names,
            duration=record.run_time,
            signal=vars(record.signal),
            peaks=record.peak_data,
            stage=result.stage,
            seed=result.seed,
            model=result.model,
            noise=result.noise,
            timings=result.timings,
        ),
        arrays=arrays,
    )
    document = dict(schema="FlowCyPy.result/1", experiment=result.provenance, payload=payload, versions=versions())
    np.savez_compressed(file, metadata=json.dumps(document, allow_nan=False), **arrays)


def load_result(file):
    """Restore arrays without re-running a numerical solver."""
    from .results import Result

    with np.load(file, allow_pickle=False) as archive:
        document = json.loads(str(archive["metadata"]))
        if document.get("schema") != "FlowCyPy.result/1":
            raise ValueError("Unsupported result schema.")
        payload = decode(document["payload"], arrays=archive)
    provenance = document["experiment"]
    names = payload.pop("names")
    channels = payload.pop("channels")
    if provenance is not None:
        experiment = restore(provenance)
        optics = experiment.cytometer.optics
        electronics = experiment.cytometer.electronics
        processing = experiment.cytometer.digital_processing
        populations = experiment.sample.populations
    else:
        optics = SimpleNamespace(detectors=[SimpleNamespace(name=name) for name in channels])
        electronics = None
        processing = None
        populations = [SimpleNamespace(name=name, concentration=None, sampling_method=None) for name in names]
    blocks = tuple(Block(population=pop, columns=columns) for pop, columns in zip(populations, payload.pop("columns"), strict=True))
    record = ArrayRecord(run_time=payload.pop("duration"), event_collection=blocks, optics=optics, electronics=electronics, digital_processing=processing, signal=SimpleNamespace(**payload.pop("signal")), peak_data=payload.pop("peaks"))
    return Result(record=record, provenance=provenance, **payload)
