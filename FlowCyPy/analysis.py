"""Analysis helpers for simulated flow-cytometry acquisitions."""


from collections.abc import Iterable, Sequence
import numpy as np
import pandas as pd
from pint import Quantity
from .units import ureg


class DetectionAnalyzer:
    """Relate digital trigger windows to simulated population events.

    The analyzer uses the ground-truth event arrival time and population label
    stored in a :class:`~FlowCyPy.run_record.RunRecord`. An event is considered
    detected when its arrival time falls within a digital trigger segment.

    This measures trigger capture, not successful peak localization.
    """

    @staticmethod
    def _time_quantity(*, values: pd.Series | Quantity, unit) -> Quantity:
        """Read a time column for comparing arrivals with trigger windows.

        Parameters
        ----------
        values : pandas.Series or pint.Quantity
            One-dimensional time column.
        unit : str or pint.Unit
            Unit recorded for bare numeric values.

        Returns
        -------
        pint.Quantity
            Time array in seconds, in the original row order.
        """
        if isinstance(values, Quantity):
            return values.to("second")
        quantity = getattr(values.array, "quantity", None)
        if quantity is not None:
            return quantity.to("second")
        if not pd.api.types.is_numeric_dtype(values.dtype):
            raise TypeError("Time must be a quantity array or a numeric column with time units.")
        return ureg.Quantity(values.to_numpy(dtype=float), unit).to("second")

    @staticmethod
    def _event_dataframe(run_record) -> pd.DataFrame:
        """Return the simulated event table with population labels exposed."""
        return (
            run_record.event_collection
            .get_concatenated_dataframe()
            .reset_index()
        )

    def annotate(self, run_record) -> pd.DataFrame:
        """Annotate events with ``Detected`` and ``TriggerID`` columns.

        Events without a matching trigger segment are retained and marked
        ``Detected=False``. Runs without any digital triggers are supported.

        An event is detected when its simulated arrival time satisfies
        ``segment_start <= event_time <= segment_stop`` for a digital trigger
        segment. If an event falls into more than one segment, the first
        matching segment in the digital table is assigned.
        """
        events = self._event_dataframe(run_record).copy()
        events["Detected"] = False
        events["TriggerID"] = pd.Series(
            pd.NA, index=events.index, dtype="Int64"
        )

        digital = run_record.signal.digital
        if digital is None or "Time" not in events or len(events) == 0:
            return events

        digital_unit = digital.attrs.get("units", {}).get("Time", "second")
        trigger_times = self._time_quantity(values=digital["Time"], unit=digital_unit)
        event_times = self._time_quantity(
            values=events["Time"], unit=events.attrs.get("units", {}).get("Time", "second")
        )
        arrivals = event_times.magnitude
        samples = pd.Series(trigger_times.magnitude, index=digital.index)
        bounds = samples.groupby(level="SegmentID", observed=True, sort=False).agg(["min", "max"]).dropna()
        if bounds.empty:
            return events

        starts = bounds["min"].to_numpy()
        stops = bounds["max"].to_numpy()
        if bounds["min"].is_monotonic_increasing:
            # The first prefix reaching an arrival is its earliest possible window,
            # even for nested windows or shared endpoints.
            indices = np.searchsorted(np.maximum.accumulate(stops), arrivals)
            detected = (indices < len(starts)) & (starts[indices.clip(max=len(starts) - 1)] <= arrivals)
        else:
            order = np.argsort(arrivals)
            sorted_times = arrivals[order]
            indices = np.full(len(arrivals), -1)
            # Reverse writes give the first row in the digital table priority.
            for index in reversed(range(len(bounds))):
                left = np.searchsorted(sorted_times, starts[index])
                right = np.searchsorted(sorted_times, stops[index], side="right")
                indices[order[left:right]] = index
            detected = indices >= 0

        events["Detected"] = detected
        events.loc[detected, "TriggerID"] = bounds.index.to_numpy()[indices[detected]]
        return events

    def summary(
        self,
        run_records: Sequence,
        population_names: Iterable[str] | None = None,
        condition_names: Sequence[str] | None = None,
    ) -> pd.DataFrame:
        """Return simulated counts, detected counts, and efficiencies.

        ``SimulatedEvents`` counts events of the selected population in the
        event collection after the SEC cutoff. ``DetectedEvents`` counts those
        events whose arrival times overlap a digital trigger segment.
        ``DetectionEfficiency`` is calculated as:

        ``DetectedEvents / SimulatedEvents``
        """
        if condition_names is None:
            condition_names = [
                f"Run {index}" for index in range(len(run_records))
            ]
        if len(condition_names) != len(run_records):
            raise ValueError("condition_names must match run_records.")

        selected_names = None if population_names is None else list(population_names)
        rows = []
        for condition, run_record in zip(condition_names, run_records):
            events = self.annotate(run_record)
            selected = selected_names
            if selected is None:
                selected = sorted(events["Population"].dropna().unique())
            for population in selected:
                statistics = self.population_statistics(events=events, population_name=population)
                rows.append({"Condition": condition, **statistics})
        return pd.DataFrame(rows)

    @staticmethod
    def population_statistics(*, events: pd.DataFrame, population_name: str) -> dict:
        """Compute detection and coincidence statistics from annotated events.

        Parameters
        ----------
        events : pandas.DataFrame
            Annotated arrivals for all populations in one acquisition.
        population_name : str
            Population whose statistics are requested.

        Returns
        -------
        dict
            Event counts, efficiency, standard error and coincidence metrics.
        """
        if "Population" not in events:
            raise KeyError("Event data do not contain a 'Population' column.")

        population_events = events[events["Population"] == population_name]
        simulated_events = len(population_events)
        detected_events = int(population_events["Detected"].sum())

        detected = events[
            events["Detected"] & events["TriggerID"].notna()
        ]
        segment_sizes = detected.groupby("TriggerID").size()
        coincident_segments = set(segment_sizes[segment_sizes >= 2].index)
        population_trigger_ids = set(
            population_events.loc[
                population_events["Detected"], "TriggerID"
            ].dropna()
        )
        coincident_events = len(
            population_events[
                population_events["TriggerID"].isin(coincident_segments)
            ]
        )
        partners = detected.loc[
            detected["TriggerID"].isin(population_trigger_ids & coincident_segments)
            & (detected["Population"] != population_name), "Population"
        ].value_counts().to_dict()

        return {
            "Population": population_name,
            "SimulatedEvents": simulated_events,
            "DetectedEvents": detected_events,
            "DetectionEfficiencyStandardError": (
                np.sqrt(
                    (detected_events / simulated_events)
                    * (1 - detected_events / simulated_events)
                    / simulated_events
                )
                if simulated_events
                else np.nan
            ),
            "DetectionEfficiency": (
                detected_events / simulated_events
                if simulated_events
                else np.nan
            ),
            "CoincidentDetectedEvents": coincident_events,
            "CoincidenceParticipationRate": (
                coincident_events / detected_events
                if detected_events
                else np.nan
            ),
            "CoincidencePartners": partners,
        }

    def coincidence_statistics(self, run_record) -> dict:
        """Count trigger segments by the number of assigned simulated arrivals.

        Parameters
        ----------
        run_record : RunRecord
            Acquisition containing simulated arrivals and digital segments.

        Returns
        -------
        dict
            Segment counts, assigned arrival counts, coincidence rate among
            occupied segments, and population combinations.

        Notes
        -----
        Counts follow :meth:`annotate`, including its first-match rule for
        overlapping windows. They describe window occupancy. Peak
        localization is evaluated separately.
        """
        events = self.annotate(run_record)
        detected = events[
            events["Detected"] & events["TriggerID"].notna()
        ]

        by_segment = detected.groupby("TriggerID", dropna=True)
        segment_sizes = by_segment.size()
        coincident_segments = segment_sizes[segment_sizes >= 2]
        combinations = {}

        for _, segment in detected[detected["TriggerID"].isin(coincident_segments.index)].groupby("TriggerID"):
            populations = "+".join(sorted(segment["Population"].astype(str)))
            combinations[populations] = combinations.get(populations, 0) + 1

        digital = run_record.signal.digital
        total_trigger_segments = 0
        if digital is not None:
            total_trigger_segments = digital.groupby(level="SegmentID", observed=True).ngroups

        trigger_segments = len(segment_sizes)
        return {
            "TriggerSegments": trigger_segments,
            "TotalTriggerSegments": total_trigger_segments,
            "EmptySegments": total_trigger_segments - trigger_segments,
            "SingleEventSegments": int((segment_sizes == 1).sum()),
            "DetectedEvents": len(detected),
            "CoincidentSegments": len(coincident_segments),
            "CoincidenceRate": (
                len(coincident_segments) / trigger_segments
                if trigger_segments else np.nan
            ),
            "PopulationCombinations": combinations,
        }
