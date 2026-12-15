from typing import Any
import plotly.graph_objects as go
import numpy as np
import pandas as pd
import pint_pandas
from TypedUnit import Quantity
from FlowCyPy.plotting import distribution
from .peak_metrics import PeakMetricsMixin


class PeakDataFrame(PeakMetricsMixin, pd.DataFrame):
    """
    DataFrame subclass storing detector peak metrics indexed by detector and segment.

    The row index is a three-level ``MultiIndex`` with the levels
    ``("Detector", "SegmentID", "PeakID")``. Columns store peak features such
    as ``Index``, ``Height``, ``Width``, or ``Area``.
    """

    @property
    def _constructor(self) -> type:
        """Ensure operations return instances of PeakDataFrame."""
        return self.__class__

    def __init__(self, dataframe: pd.DataFrame, **kwargs):
        """Initialize a peak dataframe wrapper.

        Parameters
        ----------
        dataframe : pd.DataFrame
            Dataframe containing peak metrics indexed by detector, segment, and
            peak identifier.
        **kwargs
            Additional keyword arguments forwarded to ``pandas.DataFrame``.
        """
        super().__init__(dataframe, **kwargs)

    @classmethod
    def _construct_from_dict(
        cls,
        peak_dictionary: dict[int, dict[str, dict[str, list[float]]]],
    ) -> "PeakDataFrame":
        """
        Construct a PeakDataFrame from the nested dictionary returned by the C++
        peak locator.

        The expected input structure is

            {
                segment_id: {
                    channel_name: {
                        "Index":  [...],
                        "Height": [...],
                        "Width":  [...],   # optional
                        "Area":   [...],   # optional
                    },
                    ...
                },
                ...
            }

        The resulting dataframe uses a three level row MultiIndex:

            ("Detector", "SegmentID", "PeakID")

        and stores the peak metrics in the dataframe columns.

        Parameters
        ----------
        peak_dictionary : dict[int, dict[str, dict[str, list[float]]]]
            Nested dictionary of peak metrics indexed by segment id, then channel
            name, then metric name.

        Returns
        -------
        PeakDataFrame
            Peak dataframe with MultiIndex rows and metric columns.

        Raises
        ------
        TypeError
            If the nested structure is malformed.
        ValueError
            If metric vectors of a given channel do not all have the same length.
        """
        if peak_dictionary is None:
            raise TypeError("peak_dictionary must not be None.")

        if not isinstance(peak_dictionary, dict):
            raise TypeError(
                f"peak_dictionary must be a dict, received {type(peak_dictionary).__name__!r}."
            )

        preferred_metric_order = ["Index", "Height", "Width", "Area"]

        row_tuples: list[tuple[str, int, int]] = []
        row_records: list[dict[str, float]] = []
        discovered_metric_names: list[str] = []

        for segment_id, segment_dictionary in peak_dictionary.items():
            if not isinstance(segment_dictionary, dict):
                raise TypeError(
                    f"Each segment entry must be a dict. Segment {segment_id!r} "
                    f"contains {type(segment_dictionary).__name__!r}."
                )

            for channel_name, metric_dictionary in segment_dictionary.items():
                if not isinstance(metric_dictionary, dict):
                    raise TypeError(
                        f"Each channel entry must be a dict. Segment {segment_id!r}, "
                        f"channel {channel_name!r} contains "
                        f"{type(metric_dictionary).__name__!r}."
                    )

                if len(metric_dictionary) == 0:
                    continue

                metric_lengths = {}
                for metric_name, metric_values in metric_dictionary.items():
                    if not isinstance(metric_values, (list, tuple, np.ndarray)):
                        raise TypeError(
                            f"Metric {metric_name!r} for segment {segment_id!r}, "
                            f"channel {channel_name!r} must be array-like."
                        )

                    metric_lengths[metric_name] = len(metric_values)

                    if metric_name not in discovered_metric_names:
                        discovered_metric_names.append(metric_name)

                unique_lengths = set(metric_lengths.values())
                if len(unique_lengths) != 1:
                    raise ValueError(
                        f"All metric vectors must have the same length for "
                        f"segment {segment_id!r}, channel {channel_name!r}. "
                        f"Received lengths: {metric_lengths}."
                    )

                peak_count = unique_lengths.pop()

                for peak_id in range(peak_count):
                    row_tuples.append(
                        (str(channel_name), int(segment_id), int(peak_id))
                    )

                    row_records.append(
                        {
                            metric_name: float(metric_values[peak_id])
                            for metric_name, metric_values in metric_dictionary.items()
                        }
                    )

        ordered_metric_names = [
            metric_name
            for metric_name in preferred_metric_order
            if metric_name in discovered_metric_names
        ] + [
            metric_name
            for metric_name in discovered_metric_names
            if metric_name not in preferred_metric_order
        ]

        if len(row_tuples) == 0:
            empty_index = pd.MultiIndex.from_tuples(
                [],
                names=["Detector", "SegmentID", "PeakID"],
            )
            empty_dataframe = pd.DataFrame(
                columns=ordered_metric_names, index=empty_index
            )
            return cls(empty_dataframe)

        multi_index = pd.MultiIndex.from_tuples(
            row_tuples,
            names=["Detector", "SegmentID", "PeakID"],
        )

        dataframe = pd.DataFrame(row_records, index=multi_index)

        if ordered_metric_names:
            dataframe = dataframe.reindex(columns=ordered_metric_names)

        dataframe = dataframe.sort_index()

        return cls(dataframe)

    def plot(self, *, x, y=None, z=None, **options) -> go.Figure:
        """Plot an aligned projection of peak measurements.

        Parameters
        ----------
        x, y, z : str or tuple of str
            Detector names select height in ADC counts. Pass a detector and
            feature pair to select an alternative metric.
        **options
            Additional options for the selected projection.

        Returns
        -------
        plotly.graph_objects.Figure
            A histogram, joint plot or 3D scatter.
        """
        if x is None or (z is not None and y is None):
            raise ValueError("Specify coordinates starting with x and without gaps.")
        coordinates = []
        for axis, key in zip("xyz", (x, y, z)):
            if key is None:
                break
            if isinstance(key, str):
                options.setdefault(axis + "label", f"{key} height (ADC counts)")
                key = (key, "Height")
            coordinates.append(key)
        return self._projection(coordinates=coordinates, **options)

    def _get_axis_label(
        self,
        axis_key: tuple[str, str],
        unit: Any = None,
    ) -> str:
        """Build a display label for a detector-feature axis."""
        detector_name, feature_name = axis_key
        base_label = f"{detector_name} | {feature_name}"

        if unit is None:
            return base_label

        return f"{base_label} [{unit:~P}]"

    def _projection(self, *, coordinates, clip_data=None, labels=None, **options):
        """Align valid detector ranks by window before rendering the projection."""
        if labels is not None and (
            not isinstance(labels, pd.Series) or list(labels.index.names) != ["SegmentID", "PeakID"]
        ):
            raise ValueError("Pass a Series indexed by SegmentID and PeakID.")
        columns = {}
        for axis, key in zip("xyz", coordinates):
            detector, feature = key
            peaks = self.xs(detector, level="Detector")
            if "Index" in peaks:
                peaks = peaks.loc[peaks["Index"] >= 0]
            if peaks.empty:
                raise ValueError(f"No valid peaks for {detector}.")
            values = self.clip_data(signal=peaks[feature], clip_value=clip_data)
            unit = None
            if hasattr(values, "pint") and len(values):
                unit = values.max().to_compact().units
                values = values.pint.to(unit).pint.magnitude
            columns[axis] = values
            options.setdefault(axis + "label", self._get_axis_label(key, unit))
        data = pd.concat(columns, join="inner", axis=1).sort_index()
        return distribution(data=data, axes=list(columns), labels=labels, **options)

    def plot_hist(self, x: tuple[str, str], **options) -> go.Figure:
        """Return a Plotly histogram of one (detector, feature) pair."""
        return self._projection(coordinates=[x], **options)

    def plot_2d(self, x: tuple[str, str], y: tuple[str, str], **options) -> go.Figure:
        """Plot paired detector features with optional marginal histograms.

        Parameters
        ----------
        x, y : tuple of str
            Detector and peak metric. Peaks must share SegmentID and PeakID.
        **options
            Plotly distribution options, including labels indexed by both IDs,
            marginal_nbins, xscale, yscale, clip_data and panel.

        Returns
        -------
        plotly.graph_objects.Figure
            The plotted pairs and optional marginal histograms.
        """
        return self._projection(coordinates=[x, y], **options)

    def plot_3d(
        self, x: tuple[str, str], y: tuple[str, str], z: tuple[str, str], **options
    ) -> go.Figure:
        """Return a Plotly 3D scatter of aligned detector features."""
        return self._projection(coordinates=[x,y,z],**options)

    def clip_data(
        self, signal: pint_pandas.PintArray, clip_value: str | Quantity = None
    ) -> pint_pandas.PintArray:
        """
        Remove values above a threshold from a peak metric series.

        If ``clip_value`` is a string ending with ``%``, it is interpreted as a
        top-tail percentage to discard. If it is a quantity, values above that
        absolute threshold are removed. If it is ``None``, the input is returned
        unchanged.

        Parameters
        ----------
        signal : pint_pandas.PintArray
            Series-like pint array to filter.
        clip_value : str or Quantity, optional
            Clipping threshold expressed either as a percentage string or an
            absolute quantity.

        Returns
        -------
        pint_pandas.PintArray
            Filtered signal containing only values at or below the threshold.
        """
        if clip_value is None:
            return signal

        if isinstance(clip_value, str) and clip_value.endswith("%"):
            percentile = 100 - float(clip_value.rstrip("%"))
            array = getattr(signal, "array", signal)
            clip_value = np.percentile(getattr(array, "quantity", array), percentile)

        return signal[signal <= clip_value]

    def get_flattened_dataframe(self):
        """Return a flat event-wise dataframe with detector-feature columns.

        Returns
        -------
        pd.DataFrame
            Flattened dataframe where columns are named as
            ``"{detector}-{metric_suffix}"``.

        Notes
        -----
        This representation is convenient for exporting peak tables to tools
        that do not handle multi-indexed columns well.
        """

        df = self.copy().unstack("Detector")

        # Move detector first, metric second
        df.columns = df.columns.swaplevel(0, 1)

        # Sort columns if desired
        df = df.sort_index(axis=1)

        # Rename metrics to short suffixes
        metric_map = {
            "Index": "I",
            "Height": "H",
            "Area": "A",
            "Width": "W",
        }

        # Flatten MultiIndex columns
        df.columns = [
            f"{detector}-{metric_map.get(metric, metric)}" for detector, metric in df.columns
        ]

        # Optional: bring SegmentID / PeakID back as normal columns
        df = df.reset_index()

        return df
