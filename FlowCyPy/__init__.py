from ._version import __version__

debug_mode = False


_LAZY_EXPORTS = {
    "interfere": (".fields", "interfere"),
    "Benchmark": (".benchmark", "Benchmark"),
    "validate_numerics": (".validation", "validate_numerics"),
    "StageCache": (".pipeline", "StageCache"),
    "Pipeline": (".pipeline", "Pipeline"),
    "JointDistribution": (".joint", "JointDistribution"),
    "NoiseModel": (".noise", "NoiseModel"),
    "fluidics": (".", "fluidics"),
    "classification": (".", "classification"),
    "electronics": (".", "electronics"),
    "optics": (".", "optics"),
    "samples": (".", "samples"),
    "systems": (".", "systems"),
    "Sample": (".samples", "Sample"),
    "Result": (".results", "Result"),
    "Study": (".experiment", "Study"),
    "Experiment": (".experiment", "Experiment"),
    "Channel": (".instrument", "Channel"),
    "FlowCytometer": (".flow_cytometer", "FlowCytometer"),
    "EventCollection": (".event_collection", "EventCollection"),
    "Fluidics": (".fluidics", "Fluidics"),
    "distributions": (".fluidics", "distributions"),
    "populations": (".fluidics", "populations"),
    "Optics": ("._acquisition", "Optics"),
    "Electronics": ("._acquisition", "Electronics"),
    "circuits": (".electronics", "circuits"),
    "source": (".optics", "source"),
    "DigitalProcessing": (".digital_processing", "DigitalProcessing"),
    "discriminator": (".digital_processing", "discriminator"),
    "peak_locator": (".digital_processing", "peak_locator"),
    "ureg": (".units", "ureg"),
    "DetectionAnalyzer": (".analysis", "DetectionAnalyzer"),
}


def __getattr__(name: str):
    """Load the requested public object on first access."""
    try:
        module_name, attribute_name = _LAZY_EXPORTS[name]
    except KeyError as error:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from error

    from importlib import import_module

    value = import_module("." + name, __name__) if module_name == "." else getattr(import_module(module_name, __name__), attribute_name)
    globals()[name] = value
    return value

# Preserve the established public export order.
__all__ = [  # noqa: RUF022
    "__version__",
    "FlowCytometer",
    "EventCollection",
    "Fluidics",
    "distributions",
    "populations",
    "Optics",
    "Electronics",
    "circuits",
    "source",
    "DigitalProcessing",
    "discriminator",
    "peak_locator",
    "ureg",
    "debug_mode",
    "DetectionAnalyzer",
    "Sample",
    "Channel",
    "Experiment",
    "Result",
    "Study",
    "samples",
    "systems",
    "fluidics",
    "optics",
    "electronics",
    "NoiseModel",
    "JointDistribution",
    "Pipeline",
    "StageCache",
    "Benchmark",
    "validate_numerics",
    "interfere",
    "classification",
]
