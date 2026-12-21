"""Load acquisition components only when requested by a processing workflow."""

from importlib import import_module

__all__ = ["DigitalProcessing", "discriminator", "peak_locator"]


def __getattr__(name):
    """Keep array clustering independent of the waveform and table stack."""
    if name not in __all__:
        raise AttributeError(name)
    value = getattr(import_module(".pipeline", __name__), name)
    globals()[name] = value
    return value
