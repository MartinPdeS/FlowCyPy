import math
from functools import partial
import numpy as np
from TypedUnit import Power, Time, ureg, validate_units
from FlowCyPy.digital_processing import DigitalProcessing
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from FlowCyPy.event_collection import EventCollection
    from FlowCyPy.run_record import RunRecord
from FlowCyPy.fluidics import Fluidics, FlowSettings, populations
from FlowCyPy.instrument import Configuration
from FlowCyPy.optics import ScatteringModel
from FlowCyPy import Optics, Electronics
from FlowCyPy._acquisition import _next_noise_seed


class FlowCytometer:
    """
    High level orchestrator for the flow cytometry simulation pipeline.

    Parameters
    ----------
    fluidics : FlowSettings or Fluidics
        Independent operating settings or a fully assembled native subsystem.
    illumination, channels : GaussianBeam and sequence of Channel
        Required with FlowSettings. The first channel supplies the default trigger.
    processing : DigitalProcessing, optional
        Custom trigger and peak locator for component-built instruments.
    amplifier, digitizer, analog_processing : optional
        Common amplifier, digitizer and ordered analog circuits.
    background_power : pint.Quantity, optional
        Constant optical background added to every detector channel.
    optics : Optics, optional
        Illumination source and detector channels.
    electronics : Electronics, optional
        Amplifier, analog filters and digitizer.
    digital_processing : DigitalProcessing, optional
        Default processing applied by run().
    """

    @validate_units
    def __init__(
        self,
        fluidics: Fluidics | FlowSettings,
        background_power: Power | None = 0 * ureg.milliwatt,
        *,
        optics: Optics | None = None,
        electronics: Electronics | None = None,
        digital_processing: DigitalProcessing | None = None,
        illumination=None,
        channels=None,
        processing=None,
        amplifier=None,
        digitizer=None,
        analog_processing=(),
    ):
        self.configuration = None
        if isinstance(fluidics, FlowSettings):
            if optics is not None or electronics is not None or digital_processing is not None or illumination is None or channels is None:
                raise ValueError("Use FlowSettings with illumination, channels and optional processing.")
            self.configuration = Configuration(
                fluidics=fluidics, illumination=illumination, channels=tuple(channels), processing=processing,
                amplifier=amplifier, digitizer=digitizer, analog_processing=tuple(analog_processing),
            )
            fluidics, optics, electronics, digital_processing = self.configuration.build()
        elif any(item is not None for item in (illumination, channels, processing, amplifier, digitizer)) or analog_processing:
            raise ValueError("Component configuration requires FlowSettings.")
        self.optics = optics
        self.electronics = electronics
        self.digital_processing = digital_processing
        self.fluidics = fluidics
        self.background_power = 0 * ureg.watt if background_power is None else background_power
        if optics is not None:
            self._validate_background_power()

    def summary(self):
        """Return channel geometry, operating rates, illumination and readout settings."""
        cell=self.fluidics.flow_cell
        lines=["FlowCytometer", f"Cell {cell.width.to('um'):.6g~P} × {cell.height.to('um'):.6g~P}",
               f"Sample {cell.sample.volume_flow.to('uL/min'):.6g~P} · sheath {cell.sheath.volume_flow.to('mL/min'):.6g~P}"]
        optics=self.optics
        if optics is not None:
            lines.append(f"Beam {optics.source.wavelength.to('nm'):.6g~P} · {optics.source.optical_power.to('mW'):.6g~P}")
            for channel in optics.detectors:
                lines.append(f"{channel.name} · {getattr(channel,'mode_number','Aperture')} · NA {channel.numerical_aperture:g} · {channel.phi_angle.to('deg'):.6g~P}")
        if self.electronics is not None:
            lines.append(f"ADC {self.electronics.digitizer.bit_depth} bits · {self.electronics.digitizer.sampling_rate.to('MHz'):.6g~P}")
        return "\n".join(lines)

    def _validate_background_power(self) -> None:
        """Require a finite, non-negative optical background for configured instruments."""
        try:
            watts = float(self.background_power.to("watt").magnitude)
        except (AttributeError, TypeError, ValueError) as error:
            raise TypeError("background_power must be a scalar power quantity.") from error
        if not math.isfinite(watts) or watts < 0:
            raise ValueError("background_power must be finite and non-negative.")

    def _add_explicit_model_signals(
        self,
        event_collection: "EventCollection",
        signal_dict: dict,
        optics: Optics,
    ) -> dict:
        """
        Add explicit model detector signals to the optical power dictionary.

        Parameters
        ----------
        event_collection : EventCollection
            Population event blocks.
        signal_dict : dict
            Uniform sample times under "Time" and one optical power array per
            detector, all of shape (n_samples,). Detector powers are incremented
            in place.
        optics : Optics
            Illumination source and detector channels.

        Returns
        -------
        dict
            Separate optical traces for wavelength-dependent shot noise or
            delayed emission. Keys identify channel, wavelength in nm and,
            for delayed emission, lifetime in seconds.
        """
        sample_times = signal_dict["Time"]
        spectral_traces = {}
        if sample_times.size == 0:
            return spectral_traces

        if sample_times.size == 1:
            acquisition_window = sample_times[0]
        else:
            sample_interval = sample_times[1] - sample_times[0]
            acquisition_window = sample_times[-1] - sample_times[0] + sample_interval

        for events in event_collection:
            if events.empty or not isinstance(
                events.sampling_method, populations.ExplicitModel
            ):
                continue

            event_times = events.get_quantity("Time")
            velocities = events.get_quantity("Velocity")
            support_margin = 4 * optics.source.get_particle_width(velocities)

            # A pulse within four widths of an edge also contributes on the
            # opposite side of the periodic acquisition window.
            late_events = np.flatnonzero(
                event_times >= acquisition_window - support_margin
            )
            early_events = np.flatnonzero(event_times < support_margin)
            pulse_centers = np.concatenate(
                (
                    event_times[late_events] - acquisition_window,
                    event_times,
                    event_times[early_events] + acquisition_window,
                )
            )
            event_indices = np.concatenate(
                (late_events, np.arange(event_times.size), early_events)
            )
            generate_pulse = partial(
                optics.source.generate_pulses,
                velocities=velocities[event_indices],
                pulse_centers=pulse_centers,
                time_array=sample_times,
                base_level=0 * ureg.watt,
            )
            for detector in optics.detectors:
                name = detector.name
                components = events.metadata.get("FluorescencePower", {}).get(name)
                needs_spectral_trace = components is not None and (
                    optics.source.include_shot_noise
                    or optics.source._has_multiple_lasers
                    or any(len(dye) == 3 for dye in components[1])
                )
                if not needs_spectral_trace:
                    amplitude = events.get_quantity(name)
                    signal_dict[name] += generate_pulse(pulse_amplitudes=amplitude[event_indices])
                    continue

                scatter, dyes = components
                signal_dict[name] += generate_pulse(pulse_amplitudes=scatter[event_indices])
                for dye_amplitude, spectral_weights, *delay in dyes:
                    pulse = generate_pulse(pulse_amplitudes=dye_amplitude[event_indices])
                    for wavelength, weight in spectral_weights.items():
                        key = (name, wavelength, *delay)
                        if key in spectral_traces:
                            spectral_traces[key] += pulse * weight
                        else:
                            spectral_traces[key] = pulse * weight
        return spectral_traces

    def compute_analog(
        self,
        run_time: Time,
        event_collection: "EventCollection",
        optics: Optics,
        electronics: Electronics,
        *,
        random_generator: np.random.Generator | None = None,
        current_only: bool = False,
    ) -> dict:
        """
        Compute the full analog detector waveforms from an event collection.

        Parameters
        ----------
        run_time : Time
            Acquisition duration.
        event_collection : EventCollection
            Population event blocks with optical coupling already evaluated.
        optics : Optics
            Illumination source and detector channels.
        electronics : Electronics
            Amplifier, analog filters and digitizer.
        random_generator : numpy.random.Generator, optional
            Random stream for analog signal generation.
        current_only : bool, optional
            Stop at photocurrent in amperes before amplification.

        Returns
        -------
        dict
            Channel traces in volts, or amperes when current_only is true.
        """
        self._validate_run_time(run_time)
        power_signal_dict = optics.initialize_optical_signal_dict(
            time=electronics.digitizer.get_time_series(run_time=run_time),
            background_power=self.background_power,
        )

        spectral_traces = self._add_explicit_model_signals(
            event_collection=event_collection,
            signal_dict=power_signal_dict,
            optics=optics,
        )

        gamma_rng, noise_rng = (
            random_generator.spawn(2) if random_generator is not None else (None, None)
        )

        for events in event_collection:
            if not isinstance(events.sampling_method, populations.GammaModel):
                continue

            if events.empty:
                continue

            expected_number_of_particles = events.metadata["ExpectedNumberOfParticles"]

            if expected_number_of_particles == 0:
                continue

            if len(optics.detectors) == 0:
                raise ValueError("optics must contain at least one detector.")

            for detector in optics.detectors:
                reference_mean_amplitude = events.get_quantity(detector.name).mean()
                if reference_mean_amplitude > 0 * ureg.watt:
                    break
            else:
                # A population invisible to every channel still has an occupancy trace.
                reference_mean_amplitude = 1 * ureg.watt

            reference_power_trace = optics.source.get_gamma_trace(
                time_array=power_signal_dict["Time"],
                shape=expected_number_of_particles,
                scale=reference_mean_amplitude,
                mean_velocity=events.metadata["VelocityMean"],
                seed=_next_noise_seed(generator=gamma_rng),
            )

            particle_trace = reference_power_trace / reference_mean_amplitude

            events.metadata["ParticleTrace"] = particle_trace
            events.metadata["TimeTrace"] = power_signal_dict["Time"]

            for detector in optics.detectors:
                mean_amplitude = events.get_quantity(detector.name).mean()
                if optics.source._has_multiple_lasers:
                    for index, laser in enumerate(optics.source.lasers):
                        nm = laser.wavelength.m_as("nm")
                        line_mean = events.get_quantity(f"{detector.name}[{nm:g} nm]").mean()
                        key = (detector.name, nm, 0.0, index)
                        spectral_traces[key] = spectral_traces.get(key, 0 * ureg.watt) + particle_trace * line_mean
                else:
                    power_signal_dict[detector.name] += particle_trace * mean_amplitude

        return electronics.convert_optical_power_to_voltage(
            power_signal_dict, optics=optics, random_generator=noise_rng, emission=spectral_traces, current_only=current_only
        )

    def process_analog(
        self,
        run_time: Time,
        event_collection: "EventCollection",
        analog_dict: dict,
        digital_processing: DigitalProcessing,
        optics: Optics,
        electronics: Electronics,
    ) -> "RunRecord":
        """
        Process an existing analog acquisition through the downstream signal
        processing chain.

        Parameters
        ----------
        run_time : Time
            Acquisition duration.
        event_collection : EventCollection
            Event collection associated with the analog signals.
        analog_dict : dict
            Analog voltage signal dictionary.
        digital_processing : DigitalProcessing
            Signal processing configuration.
        optics : Optics
            Illumination source and detector channels.
        electronics : Electronics
            Amplifier, analog filters and digitizer.

        Returns
        -------
        RunRecord
            Run record containing the analog acquisition and all downstream
            results that could be computed.
        """
        from FlowCyPy.run_record import RunRecord
        from FlowCyPy.sub_frames.acquisition import AcquisitionDataFrame

        acquisition = RunRecord(
            run_time=run_time,
            event_collection=event_collection,
            optics=optics,
            electronics=electronics,
        )
        processed = electronics.apply_analog_processing(analog_dict=analog_dict)
        return acquisition._process_filtered(
            analog=AcquisitionDataFrame._construct_from_signal_dict(processed),
            digital_processing=digital_processing,
        )

    def acquire(
        self,
        run_time: Time,
        optics: Optics | None = None,
        electronics: Electronics | None = None,
        random_state: int | np.random.Generator | None = None,
        *,
        response_table=None,
        until="amplification",
        medium_refractive_index=None,
    ) -> "RunRecord":
        """
        Run the acquisition pipeline through the requested physical stage.

        Parameters
        ----------
        run_time : Time
            Acquisition duration.
        optics : Optics, optional
            Illumination source and detector channels.
        electronics : Electronics, optional
            Amplifier, analog filters and digitizer.

        until : str, optional
            Stop at sampling, fluidics, scattering, collection, photodetection or amplification.
        medium_refractive_index : float, optional
            Override the medium index on the generated event rows.
        response_table : OpticalResponseTable, optional
            Precomputed single-laser sphere response. Defaults to direct scattering.
        random_state : int or numpy.random.Generator, optional
            A non-negative integer repeats the events and noisy signals with the
            same build and OpenMP worker count. A generator advances each run.

        Returns
        -------
        RunRecord
            Run record containing the event collection, analog voltage
            waveforms, and the optical and electronic settings used to produce
            them.
        """
        self._validate_run_time(run_time)
        if until not in {"sampling","fluidics","scattering","collection","photodetection","amplification"}:
            raise ValueError("Unknown acquisition stage.")
        if self.optics is not None:
            self._validate_background_power()
            sample = self.fluidics.scatterer_collection.populations
            if not sample:
                raise ValueError("Add at least one population before acquisition.")
            names = [population.name for population in sample]
            if any(not name or not name.strip() for name in names):
                raise ValueError("Each population must have a non-empty name.")
            if len(set(names)) != len(names):
                raise ValueError("Population names must be unique.")
        if optics is None:
            optics = self.optics
        if optics is None:
            raise ValueError(
                "Set optics on the instrument or pass it to acquire or run."
            )
        if electronics is None:
            electronics = self.electronics
        if electronics is None:
            raise ValueError("Set electronics on the instrument or supply it for this run.")
        detectors = getattr(optics, "detectors", None)
        if not detectors:
            raise ValueError("optics must contain at least one detector.")

        names = [getattr(detector, "name", None) for detector in detectors]
        if any(not isinstance(name, str) or not name.strip() for name in names):
            raise ValueError("Each detector must have a non-empty name.")
        if len(names) != len(set(names)):
            raise ValueError("Detector names must be unique.")

        if isinstance(random_state, np.random.Generator):
            random_state = int(random_state.integers(0, np.iinfo(np.uint32).max))
        event_collection = self.fluidics.generate_event_collection(
            run_time=run_time,
            sampling_rate=electronics.digitizer.sampling_rate,
            random_state=random_state,
            properties_only=until == "sampling",
        )
        from FlowCyPy.run_record import RunRecord
        from FlowCyPy.sub_frames.acquisition import AcquisitionDataFrame

        run_record = RunRecord(
            run_time=run_time,
            event_collection=event_collection,
            optics=optics,
            electronics=electronics,
        )
        if medium_refractive_index is not None:
            for block in event_collection:
                if not block.empty:
                    block.set_quantity_column("MediumRefractiveIndex", np.full(len(block), medium_refractive_index) * ureg.RIU)
        if until in {"sampling", "fluidics"}:
            return run_record
        if until == "scattering":
            if optics.source._has_multiple_lasers:
                raise ValueError("Cross-section-only results require one wavelength.")
            model = ScatteringModel(source=optics.source, detector=detectors[0])
            for block in event_collection:
                if not block.empty:
                    block.set_quantity_column("Csca", model.cross_section(frame=block))
            return run_record

        if response_table is None:
            optics.add_coupling_to_dataframe(
                event_collection=event_collection,
                compute_cross_section=False,
            )
        else:
            response_table.apply(event_collection=event_collection, optics=optics)

        if until == "collection":
            return run_record

        processed_analog_dict = self.compute_analog(
            current_only=until == "photodetection",
            run_time=run_time,
            event_collection=event_collection,
            optics=optics,
            electronics=electronics,
            random_generator=(
                np.random.default_rng(random_state) if random_state is not None else None
            ),
        )

        if until == "photodetection":
            run_record.signal.current = processed_analog_dict
            return run_record

        run_record.signal.analog = AcquisitionDataFrame._construct_from_signal_dict(
            signal_dict=processed_analog_dict,
        )

        return run_record

    @staticmethod
    def _validate_run_time(run_time: Time) -> None:
        """Reject empty, negative, non-finite, or unitless run durations."""
        try:
            seconds = float(run_time.to("second").magnitude)
        except (AttributeError, TypeError, ValueError) as error:
            raise TypeError("run_time must be a time quantity.") from error

        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("run_time must be finite and strictly positive.")

    def run(
        self,
        run_time: Time,
        optics: Optics | None = None,
        electronics: Electronics | None = None,
        digital_processing: DigitalProcessing | None = None,
        random_state: int | np.random.Generator | None = None,
        *,
        response_table=None,
    ) -> "RunRecord":
        """
        Run the full simulation pipeline from event generation to peak extraction.

        Parameters
        ----------
        run_time : Time
            Acquisition duration.
        optics : Optics, optional
            Illumination source and detector channels.
        electronics : Electronics, optional
            Amplifier, analog filters and digitizer.
        digital_processing : DigitalProcessing, optional
            Override the configured processing for this run. If neither is supplied,
            use the default DigitalProcessing settings.

        response_table : OpticalResponseTable, optional
            Precomputed single-laser sphere response. Defaults to direct scattering.
        random_state : int or numpy.random.Generator, optional
            A non-negative integer repeats the events and noisy signals with the
            same build and OpenMP worker count. A generator advances each run.

        Returns
        -------
        RunRecord
            Full run record containing all available stages.
        """
        if digital_processing is None:
            digital_processing = self.digital_processing
        if digital_processing is None:
            digital_processing = DigitalProcessing()

        acquired_run_record = self.acquire(
            run_time=run_time,
            optics=optics,
            electronics=electronics,
            response_table=response_table,
            random_state=random_state,
        )

        return acquired_run_record.process(digital_processing=digital_processing)

    def stream(self, *, run_time, chunk_duration, random_state=None, response_table=None):
        """Yield independent acquisitions with bounded waveform memory.

        Parameters
        ----------
        run_time, chunk_duration : pint.Quantity
            Total and maximum batch duration. Each batch starts at local time zero.
        random_state : int or numpy.random.Generator, optional
            One advancing random stream for the sequence of acquisitions.
        response_table : OpticalResponseTable, optional
            Reuse a precomputed optical response.

        Yields
        ------
        RunRecord
            Independent periodic acquisition. Filters, triggers, particle counts
            and digitizer ranges reset at boundaries. Use run for continuous traces.
        """
        self._validate_run_time(run_time)
        self._validate_run_time(chunk_duration)
        generator = np.random.default_rng(random_state)
        ratio = float((run_time / chunk_duration).to("").magnitude)
        count = max(1, round(ratio) if math.isclose(ratio, round(ratio), rel_tol=1e-14) else math.ceil(ratio))
        for index in range(count):
            duration = run_time - index * chunk_duration if index == count - 1 else chunk_duration
            yield self.run(run_time=duration, random_state=generator, response_table=response_table)
