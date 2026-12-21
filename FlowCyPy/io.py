"""Read and write list-mode FCS data with FCSBridge."""

try:
    from FCSBridge import FCSDataset, read_fcs, write_fcs
except ModuleNotFoundError as error:
    if error.name != "FCSBridge":
        raise
    raise ModuleNotFoundError("Install FlowCyPy[fcs] for FCS file support.") from error

__all__ = ["FCSDataset", "read_fcs", "write_fcs"]
