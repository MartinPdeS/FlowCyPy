import logging
from dataclasses import dataclass, field
from typing import Any
import plotly.graph_objects as go
import numpy as np
from TypedUnit import Frequency, Time
from .plotting.signals import timeline
from .sub_frames.events import EventDataFrame
from .units import ureg
from FlowCyPy.digital_processing import DigitalProcessing
from FlowCyPy.event_collection import EventCollection
from FlowCyPy.sub_frames.acquisition import AcquisitionDataFrame
from FlowCyPy.sub_frames.peaks import PeakDataFrame
from FlowCyPy.sub_frames.triggered import TriggerDataFrame

logger = logging.getLogger(__name__)


@dataclass
class SignalRecord:
    """
    Container grouping the signal representations associated with one run.

    Parameters
    ----------
    analog : Any, optional
        Analog signal representation for the acquisition. This is typically an
        ``AcquisitionDataFrame`` or another structured signal container.
    digital : Any, optional
        Digital triggered signal representation for the acquisition. This is
        typically a ``TriggerDataFrame`` or another structured signal container.
    """

    analog: Any = None
    digital: Any = None
    current: Any = None
    triggered: Any = None


@dataclass
class RunRecord:
    """
    Container storing the outputs and context of one flow cytometry run.

    This class is the main result object returned by the simulation pipeline.
    It stores both the acquisition context and all available downstream data,
    including analog signals, digital triggered segments, and peak features.

    The object is intentionally self descriptive. In particular, it can store
    the optical and electronic settings used during acquisition so the run
    may later be processed further without requiring the caller to pass that
    configuration again.

    Parameters
    ----------
    run_time : Time
        Acquisition duration.
    event_collection : EventCollection
        Structured event collection used for the run.
    optics : Any, optional
        Source and detector channels used during acquisition.
    electronics : Any, optional
        Amplifier, analog filters and digitizer used during acquisition.
    digital_processing : Any, optional
        Signal processing configuration used during downstream processing.
    signal : SignalRecord, optional
        Container holding analog and digital signal objects.
    peaks : Any, optional
        Peak level data extracted from triggered digital segments.
    discriminator : Any, optional
        Discriminator object used for triggering.
    """

    run_time: Time
    event_collection: EventCollection
    optics: Any = None
    electronics: Any = None
    digital_processing: Any = None
    signal: SignalRecord = field(default_factory=SignalRecord)
    peaks: Any = None

    _filtered_analog: AcquisitionDataFrame | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def process(self, *, digital_processing: DigitalProcessing, until="peaks") -> "RunRecord":
        """Process this acquisition using the supplied trigger and peak settings.

        Parameters
        ----------
        digital_processing : DigitalProcessing
            Discriminator and optional peak locator to apply.

        Returns
        -------
        RunRecord
            New result with independent digital segments and peak features.
            The analog circuits are applied on the first call. Subsequent calls
            reuse that filtered waveform and the original particle events.
        """
        if until not in {"triggering", "digitization", "peaks"}:
            raise ValueError("Expected triggering, digitization or peaks.")
        if self.electronics is None:
            raise ValueError("Processing requires the acquisition's electronics.")
        if self.signal is None or self.signal.analog is None:
            raise ValueError("Processing requires analog signal data.")
        if self._filtered_analog is None:
            if self.electronics.analog_processing:
                filtered = self.electronics.apply_analog_processing(
                    analog_dict=self.signal.analog.raw_data
                )
                self._filtered_analog = AcquisitionDataFrame._construct_from_signal_dict(filtered)
            else:
                self._filtered_analog = self.signal.analog
        return self._process_filtered(
            analog=self._filtered_analog, digital_processing=digital_processing, until=until
        )

    def _process_filtered(
        self, *, analog: AcquisitionDataFrame, digital_processing: DigitalProcessing, until="peaks"
    ) -> "RunRecord":
        """Trigger, digitize and locate peaks on an already filtered waveform."""
        # Plotting can rescale dataframe columns. Give each result its own units
        # and column bindings while sharing the underlying samples.
        analog_view = analog.copy(deep=False)
        run_record = RunRecord(
            run_time=self.run_time,
            event_collection=self.event_collection,
            optics=self.optics,
            electronics=self.electronics,
            digital_processing=digital_processing,
            signal=SignalRecord(analog=analog_view),
        )
        run_record._filtered_analog = analog
        triggered_analog_dict = (
            digital_processing.discriminator.run_with_dict(analog.raw_data)
            if digital_processing.discriminator is not None
            else None
        )

        if triggered_analog_dict is None:
            return run_record

        if until == "triggering":
            run_record.signal.triggered = triggered_analog_dict
            return run_record

        if len(triggered_analog_dict["segment_id"]) == 0:
            logger.debug(
                "No triggers detected. Returning analog signal without digital processing."
            )
            return run_record

        triggered_digital_dict = self.electronics.digitizer.digitize_data_dict(
            triggered_analog_dict
        )

        run_record.signal.digital = TriggerDataFrame._construct_from_flat_dict(
            triggered_digital_dict,
        )

        if until == "peaks" and digital_processing.peak_locator is not None:
            peaks_dict = digital_processing.peak_locator.run(triggered_digital_dict)

            run_record.peaks = PeakDataFrame._construct_from_dict(peaks_dict)

        return run_record

    @property
    def detector_names(self):
        """
        Return the list of detector names associated with this run.

        Returns
        -------
        list[str]
            List of detector names.
        """
        if self.optics is None:
            return []
        return [detector.name for detector in self.optics.detectors]

    @property
    def number_of_scatterers(self) -> int:
        """
        Return the total number of simulated scatterers across all populations.

        Returns
        -------
        int
            Total number of event rows across the event collection.
        """
        return int(np.sum(len(events) for events in self.event_collection))

    @property
    def number_of_triggers(self) -> int | None:
        """
        Return the number of triggered segments detected during the run.

        Returns
        -------
        int or None
            Number of unique triggered segments if digital data are available,
            otherwise ``None``.
        """
        if self.signal.triggered is not None:
            return len(np.unique(self.signal.triggered["segment_id"]))
        if self.signal.digital is None:
            return None
        return len(self.signal.digital.groupby("SegmentID"))

    @property
    def capture_ratio(self) -> float | None:
        """
        Return the ratio of detected triggers to simulated scatterers.

        Returns
        -------
        float or None
            Capture ratio if trigger data are available and at least one
            scatterer exists, otherwise ``None``.
        """
        if self.number_of_triggers is None:
            return None

        if self.number_of_scatterers == 0:
            return None

        return self.number_of_triggers / self.number_of_scatterers

    def _valid_peaks(self):
        """Exclude unused peak slots, including custom native padding values."""
        locator = getattr(self.digital_processing, "peak_locator", None)
        padding = getattr(locator, "padding_value", -1)
        padded = (self.peaks == padding).all(axis=1)
        if padding >= 0 and padded.any():
            raise ValueError(
                "Nonnegative padding is ambiguous. Use a negative peak locator padding_value."
            )
        return self.peaks.loc[~padded & (self.peaks["Index"] >= 0)]

    def analog_peaks(
        self, *, detector: str, half_window: Time, minimum_separation: Time, waveform=None
    ) -> EventDataFrame:
        """Measure local analog maxima around isolated simulated arrivals.

        Parameters
        ----------
        detector : str
            Analog detector channel.
        half_window : Quantity
            Positive time on either side of the known arrival to search.
        minimum_separation : Quantity
            Required gap to both neighbors across all populations and to the
            acquisition boundaries. Must be at least the half-window.
        waveform : Quantity, optional
            Filtered voltage samples on the same time grid, shape (n_samples,).
            By default use the record's analog channel.

        Returns
        -------
        EventDataFrame
            Selected arrivals in time order, with Height in the waveform units
            and Delay in seconds from arrival to the first maximum. Windows
            without a sample are omitted. No trigger or baseline subtraction
            is applied, so these measurements cannot estimate trigger recall.
        """
        radius = half_window.m_as("s")
        gap = minimum_separation.m_as("s")
        if not np.isfinite(radius) or not np.isfinite(gap) or not 0 < radius <= gap:
            raise ValueError("Require 0 < half_window <= minimum_separation, both finite.")
        analog = self.signal.analog
        if analog is None:
            raise ValueError("An analog acquisition is required.")
        time = analog["Time"].m_as("s")
        channel = analog[detector]
        if waveform is not None:
            channel = waveform.to(channel.units)
        if channel.shape != time.shape:
            raise ValueError("The waveform must match the acquisition time grid.")

        events = self.event_collection.get_concatenated_dataframe()
        arrivals = events["Time"].m_as("s") if len(events) else np.empty(0)
        order = np.argsort(arrivals)
        arrivals = arrivals[order]
        gaps = np.diff(arrivals, prepend=0, append=self.run_time.m_as("s"))
        selected = np.flatnonzero(np.minimum(gaps[:-1], gaps[1:]) > gap)
        centers = arrivals[selected]
        starts = np.searchsorted(time, centers - radius)
        stops = np.searchsorted(time, centers + radius, side="right")
        valid = stops > starts
        indices = np.array(
            [
                start + np.argmax(channel.magnitude[start:stop])
                for start, stop in zip(starts[valid], stops[valid], strict=True)
            ],
            dtype=int,
        )
        peaks = events.iloc[order[selected[valid]]].copy()
        peaks.set_column("Height", channel[indices])
        peaks.set_column("Delay", time[indices] - centers[valid], unit=ureg.second)
        return peaks

    def locate_peaks(self, *, peak_locator):
        """Apply a new peak locator without repeating triggering or digitization.

        Parameters
        ----------
        peak_locator : BasePeakLocator
            Algorithm to run on the existing digital windows.

        Returns
        -------
        RunRecord
            New peak results sharing the original acquisition and digital samples.
        """
        digital = self.signal.digital
        if digital is None:
            raise ValueError("Peak location requires digital segments.")
        data = {name: digital[name].to_numpy() for name in digital.detector_names}
        data["segment_id"] = digital.index.to_numpy()
        data["Time"] = digital["Time"].to_numpy() * digital.get_units("Time")
        processing = DigitalProcessing(
            discriminator=self.digital_processing.discriminator,
            peak_locator=peak_locator,
        )
        result = RunRecord(
            run_time=self.run_time,
            event_collection=self.event_collection,
            optics=self.optics,
            electronics=self.electronics,
            digital_processing=processing,
            signal=self.signal,
            peaks=PeakDataFrame._construct_from_dict(peak_locator.run(data)),
        )
        result._filtered_analog = self._filtered_analog
        return result

    def match_ground_truth(self, *, detector: str, tolerance: Time):
        """Compare arrivals and peaks one-to-one within trigger windows.

        Parameters
        ----------
        detector : str
            Name of the channel to score.
        tolerance : pint.Quantity
            Maximum absolute timing difference, including any electronics delay.

        Returns
        -------
        GroundTruth
            Arrival and peak tables, including unmatched rows.
        """
        from .ground_truth import match_ground_truth

        return match_ground_truth(record=self, detector=detector, tolerance=tolerance)

    def export_fcs(self, *, path, cytometer=None, version="3.1", preserve_dtype=False):
        """Write one FCS row per segment and peak rank using FCSBridge.

        Parameters
        ----------
        path : path-like
            Output file. Heights are digitizer counts, indices are local samples.
        cytometer : str, optional
            Instrument name, required for FCS 3.2.
        version : str
            FCS revision. Default exports use float32 channel values.
        preserve_dtype : bool
            Request lossless storage of the numeric table from FCSBridge.
        """
        from .io import write_fcs

        if self.peaks is None or self.peaks.empty:
            raise ValueError("No peaks to export.")
        valid = self._valid_peaks()
        if valid.empty:
            raise ValueError("No peaks to export.")
        if set(valid.index.get_level_values("Detector")) != set(
            self.peaks.index.get_level_values("Detector")
        ):
            raise ValueError("FCS requires complete peak ranks across detectors.")
        data = valid.get_flattened_dataframe()
        if data.isna().any().any():
            raise ValueError("FCS requires complete peak ranks across detectors.")
        write_fcs(
            path=path,
            data=data,
            cytometer=cytometer,
            version=version,
            preserve_dtype=preserve_dtype,
        )

    def annotate_detected_events(self):
        """Return simulated events annotated with trigger detection status.

        Detection is determined by matching each event arrival time to a
        digital trigger segment. The method preserves all simulated events,
        including events that were not detected. This is trigger capture, not
        peak-localization success.
        """
        from .analysis import DetectionAnalyzer

        return DetectionAnalyzer().annotate(self)

    def detection_statistics(self, population_name: str) -> dict[str, Any]:
        """Compute trigger-detection statistics for one population.

        Parameters
        ----------
        population_name : str
            Population label to analyze, for example ``"EVs"``.

        Returns
        -------
        dict[str, Any]
            Population name, simulated event count, detected event count, and
            detection efficiency. The result also reports how many detected
            events participated in a multi-event trigger segment and which
            other populations were present. The efficiency is relative to
            events that survived the simulated SEC cutoff.

        Notes
        -----
        The computation is ``DetectedEvents / SimulatedEvents``. An event is
        detected when its arrival time lies inclusively between the first and
        last sample of a digital trigger segment.
        """
        from .analysis import DetectionAnalyzer

        return DetectionAnalyzer.population_statistics(
            events=self.annotate_detected_events(), population_name=population_name
        )

    def coincidence_statistics(self) -> dict[str, Any]:
        """Count trigger segments by the number of assigned simulated arrivals.

        Returns
        -------
        dict[str, Any]
            TotalTriggerSegments counts all digital segments. EmptySegments,
            SingleEventSegments, and CoincidentSegments count segments with
            zero, one, and at least two assigned arrivals, respectively.
            TriggerSegments counts occupied segments and is the denominator
            of CoincidenceRate. PopulationCombinations records which
            populations share coincident segments.
        """
        from .analysis import DetectionAnalyzer

        return DetectionAnalyzer().coincidence_statistics(self)

    @property
    def scatterer_rate(self):
        """
        Return the rate of simulated scatterers over the acquisition interval.

        Returns
        -------
        pint.Quantity
            Scatterer rate in particles per second.
        """
        return self.number_of_scatterers / self.run_time.to("second")

    @property
    def trigger_rate(self) -> Frequency | None:
        """
        Return the trigger rate over the acquisition interval.

        Returns
        -------
        pint.Quantity or None
            Trigger rate in events per second if trigger data are available,
            otherwise ``None``.
        """
        if self.number_of_triggers is None:
            return None

        return self.number_of_triggers / self.run_time.to("second")

    def plot_analog(
        self,
        figure_size=None,
        save_as=None,
        title=None,
        xlim=None,
        ylim=None,
        include_scatterer=True,
        *,
        detectors=None,
        show_arrivals=None,
        show_threshold=True,
    ) -> go.Figure:
        """Show analog signals on a shared time axis.

        Parameters
        ----------
        detectors : sequence of str, optional
            Detector names in display order. Defaults to all detectors.
        show_arrivals : bool, optional
            Include arrival times. Overrides include_scatterer when provided.
        show_threshold : bool, optional
            Show resolved trigger voltages on analog traces only.
        xlim, ylim : tuple of float, optional
            Limits in the compact units printed on the axes.
        figure_size : tuple of float, optional
            Width and height in hundreds of pixels.
        title, save_as : str, optional
            Figure title and optional output path.

        Returns
        -------
        plotly.graph_objects.Figure
            Detector traces with synchronized horizontal zoom.
        """
        return timeline(
            record=self,
            digital=False,
            detectors=detectors,
            show_arrivals=include_scatterer if show_arrivals is None else show_arrivals,
            show_threshold=show_threshold,
            title=title,
            figure_size=figure_size,
            save_as=save_as,
            xlim=xlim,
            ylim=ylim,
        )

    def plot_digital(
        self,
        figure_size=None,
        save_as=None,
        title=None,
        xlim=None,
        ylim=None,
        include_scatterer=True,
        *,
        detectors=None,
        show_arrivals=None,
    ) -> go.Figure:
        """Show digital signals on a shared time axis.

        Parameters
        ----------
        detectors : sequence of str, optional
            Detector names in display order. Defaults to all detectors.
        show_arrivals : bool, optional
            Include arrival times. Overrides include_scatterer when provided.
        xlim, ylim : tuple of float, optional
            Limits in the compact units printed on the axes.
        figure_size : tuple of float, optional
            Width and height in hundreds of pixels.
        title, save_as : str, optional
            Figure title and optional output path.

        Returns
        -------
        plotly.graph_objects.Figure
            Detector traces with synchronized horizontal zoom.
        """
        return timeline(
            record=self,
            digital=True,
            detectors=detectors,
            show_arrivals=include_scatterer if show_arrivals is None else show_arrivals,
            title=title,
            figure_size=figure_size,
            save_as=save_as,
            xlim=xlim,
            ylim=ylim,
        )

    def plot_peaks(
        self,
        x: str | tuple[str, str] | None = None,
        y: str | tuple[str, str] | None = None,
        z: str | tuple[str, str] | None = None,
        **kwargs,
    ) -> go.Figure:
        """Plot peak features using the run peak dataframe.

        Parameters
        ----------
        x, y, z : str or tuple[str, str], optional
            A detector name selects its detected height. To select another
            feature, pass ``(detector_name, feature_name)``.
            The provided axis combination selects a 1D histogram, 2D plot, or
            3D plot.
        **kwargs
            Additional keyword arguments forwarded to the underlying peak plot
            helper. For a scatter plot, pass ``labels`` indexed by segment
            and peak rank to group points, or ``panel`` to draw in a subplot.
            Use ``color="Population"`` with an explicit matching tolerance
            to annotate simulated arrivals, or pass ``marginals=False`` to hide counts.
            Ranks are detector-local and do not imply a time match in a
            multi-peak window.

        Returns
        -------
        plotly.graph_objects.Figure
            Generated figure.

        Raises
        ------
        ValueError
            If no peak dataframe is available or the requested axis combination
            is invalid.
        """
        if self.peaks is None:
            raise ValueError("No peak dataframe is available in this run record.")

        if x is None or (z is not None and y is None):
            raise ValueError(
                "Provide x for a histogram, x and y for scatter, or all three coordinates."
            )
        color = kwargs.get("color")
        if isinstance(color, str) and color == "Population":
            if "labels" in kwargs:
                raise ValueError("Supply either explicit labels or color='Population'.")
            tolerance = kwargs.pop("tolerance", None)
            if tolerance is None:
                raise ValueError("Provide a timing tolerance to match simulated populations.")
            detector = x if isinstance(x, str) else x[0]
            truth = self.match_ground_truth(detector=detector, tolerance=tolerance)
            kwargs.pop("color")
            kwargs["labels"] = truth.population_labels()
        return self.peaks.plot(x=x, y=y, z=z, **kwargs)

    def __repr__(self) -> str:
        """
        Return a concise summary string for the run record.

        Returns
        -------
        str
            Human readable summary of the run.
        """
        return (
            f"RunRecord(run_time={self.run_time}, "
            f"number_of_scatterers={self.number_of_scatterers}, "
            f"number_of_triggers={self.number_of_triggers}, "
            f"scatterer_rate={self.scatterer_rate}, "
            f"trigger_rate={self.trigger_rate})"
        )
