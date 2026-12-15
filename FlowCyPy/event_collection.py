"""Utilities for managing and visualizing collections of simulated events.

This module defines :class:`EventCollection`, the high-level container used to
group multiple :class:`PopulationEvents` blocks produced during a single
acquisition. The collection exposes helpers to:

- iterate over population-specific event blocks,
- normalize units across populations,
- concatenate event tables into one dataframe,
- generate 1D, 2D, and 3D visualizations with consistent styling.

The class is intentionally lightweight: it stores the population event blocks
and computes derived dataframes or figures on demand.
"""

from __future__ import annotations
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
import plotly.graph_objects as go
import pandas as pd
from FlowCyPy.sub_frames.events import EventDataFrame
from .plotting import distribution

if TYPE_CHECKING:
    from .fluidics.population_events import PopulationEvents


@dataclass
class EventCollection:
    """
    Container storing all population event blocks for one acquisition.

    Parameters
    ----------
    events_list : list[PopulationEvents], optional
        Population specific event containers.
    """

    events_list: list[PopulationEvents] = field(default_factory=list)

    def __iter__(self) -> Iterator[PopulationEvents]:
        """Iterate over the stored population event blocks."""
        return iter(self.events_list)

    def __len__(self) -> int:
        """Return the number of stored population event blocks."""
        return len(self.events_list)

    def __getitem__(self, index: int) -> PopulationEvents:
        """Return one population event block by index."""
        return self.events_list[index]

    def append(self, events: PopulationEvents) -> None:
        """Append a population event block to the collection.

        Parameters
        ----------
        events : PopulationEvents
            Population-specific event block to append.
        """
        self.events_list.append(events)

    @property
    def empty(self) -> bool:
        """Return ``True`` when all stored event blocks are empty."""
        return all(events.empty for events in self.events_list)

    def copy(self) -> EventCollection:
        """Return a detached copy of the event collection.

        Returns
        -------
        EventCollection
            New collection containing copied population event blocks.
        """
        return EventCollection(
            events_list=[events.copy() for events in self.events_list]
        )

    def convert_units(
        self,
        column_units: dict[str, Any],
        inplace: bool = True,
    ) -> EventCollection:
        """
        Convert stored dataframe columns to the requested units.

        Parameters
        ----------
        column_units : dict[str, Any]
            Mapping from column name to target unit.
        inplace : bool, default=True
            If ``True``, update this collection in place. Otherwise return a copy.

        Returns
        -------
        EventCollection
            Converted collection.

        Raises
        ------
        TypeError
            If ``column_units`` is not a mapping from column names to target units.
        """
        if not isinstance(column_units, Mapping):
            raise TypeError(
                "column_units must be a mapping of column names to target units, "
                "for example {'Diameter': 'nanometer'}."
            )

        converted_collection = self if inplace else self.copy()

        target_units = dict(column_units)
        frames = [events.dataframe_in_units(column_units=target_units) for events in converted_collection]
        for events, frame in zip(converted_collection, frames, strict=True):
            events.dataframe = frame

        return converted_collection

    def to_dataframes(
        self,
        include_metadata_in_attrs: bool = True,
    ) -> list[EventDataFrame]:
        """Export each population block as a standalone dataframe.

        Parameters
        ----------
        include_metadata_in_attrs : bool, default=True
            If ``True``, copy population metadata into ``DataFrame.attrs`` for
            each exported dataframe.

        Returns
        -------
        list[EventDataFrame]
            One dataframe per stored population event block.
        """
        return [
            events.to_dataframe(include_metadata_in_attrs=include_metadata_in_attrs)
            for events in self.events_list
        ]

    def get_population_events(
        self,
        population_name: str,
    ) -> PopulationEvents | None:
        """Return the event block matching a population name.

        Parameters
        ----------
        population_name : str
            Name of the target population.

        Returns
        -------
        PopulationEvents | None
            Matching event block, or ``None`` if the population is not present.
        """
        for events in self.events_list:
            if events.name == population_name:
                return events

        return None

    def _get_selected_events(
        self,
        filter_population: list[str] | None = None,
    ) -> list[PopulationEvents]:
        """Return the non-empty event blocks selected for an operation.

        Parameters
        ----------
        filter_population : list[str] | None, optional
            Optional list of population names to keep. If omitted, all non-empty
            populations are returned.

        Returns
        -------
        list[PopulationEvents]
            Selected non-empty population event blocks.
        """
        selected_events = []

        for events in self.events_list:
            if events.empty:
                continue

            if filter_population is not None and events.name not in filter_population:
                continue

            selected_events.append(events)

        return selected_events

    def _get_target_units(
        self,
        selected_events: list[PopulationEvents],
    ) -> dict[str, Any]:
        """Infer a unit map that can be shared across selected populations.

        The first encountered unit for each column is used as the target unit.

        Parameters
        ----------
        selected_events : list[PopulationEvents]
            Population event blocks that will be aligned together.

        Returns
        -------
        dict[str, Any]
            Mapping from column name to target unit.
        """
        target_units: dict[str, Any] = {}

        for events in selected_events:
            for column_name, unit in events.dataframe.units.items():
                if column_name not in target_units:
                    target_units[column_name] = unit

        return target_units

    def _get_empty_population_dataframe(self) -> pd.DataFrame:
        """Return an empty population-indexed dataframe placeholder.

        Returns
        -------
        pandas.DataFrame
            Empty dataframe with the expected ``Population`` multi-index.
        """
        return pd.DataFrame(
            index=pd.MultiIndex(
                levels=[[]],
                codes=[[]],
                names=["Population"],
            )
        )

    def _build_dataframe_and_units(
        self,
        filter_population: list[str] | None = None,
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        """Build a population-indexed dataframe aligned in common units.

        Parameters
        ----------
        filter_population : list[str] | None, optional
            Optional subset of population names to include.

        Returns
        -------
        tuple[pandas.DataFrame, dict[str, Any]]
            Concatenated dataframe and the unit mapping applied to it.
        """
        selected_events = self._get_selected_events(filter_population=filter_population)

        if not selected_events:
            return self._get_empty_population_dataframe(), {}

        target_units = self._get_target_units(selected_events=selected_events)

        dataframe_blocks = []
        population_names = []

        for events in selected_events:
            converted_dataframe = events.dataframe_in_units(column_units=target_units)
            dataframe_blocks.append(pd.DataFrame(converted_dataframe))
            population_names.append(events.name)

        population_dataframe = pd.concat(
            dataframe_blocks,
            keys=population_names,
            names=["Population"],
        )

        return population_dataframe, target_units

    def _get_axis_label(
        self,
        column_name: str,
        target_units: dict[str, Any],
    ) -> str:
        """Build a human-readable axis label for a column.

        Parameters
        ----------
        column_name : str
            Column displayed on the axis.
        target_units : dict[str, Any]
            Unit mapping used for the plotted dataframe.

        Returns
        -------
        str
            Label with compact unit formatting when unit metadata exists.
        """
        unit = target_units.get(column_name, None)

        if unit is None:
            return column_name

        return f"{column_name} [{unit:~P}]"

    def _get_population_weight_map(
        self,
        filter_population: list[str] | None = None,
    ) -> dict[str, float]:
        """Return concentration-based plotting weights by population.

        Parameters
        ----------
        filter_population : list[str] | None, optional
            Optional subset of populations to include.

        Returns
        -------
        dict[str, float]
            Population name to particle concentration in
            ``particle / milliliter``.
        """
        return {
            events.name: events.metadata["Concentration"].m_as("particle / milliliter")
            for events in self._get_selected_events(filter_population=filter_population)
        }

    def get_concatenated_dataframe(
        self,
        filter_population: list[str] | None = None,
    ) -> EventDataFrame:
        """Return all selected event blocks as one unit-aware dataframe.

        Parameters
        ----------
        filter_population : list[str] | None, optional
            Optional subset of populations to include.

        Returns
        -------
        EventDataFrame
            Concatenated dataframe indexed by population with aligned units.
        """
        population_dataframe, target_units = self._build_dataframe_and_units(
            filter_population=filter_population
        )

        concatenated_dataframe = EventDataFrame(population_dataframe)
        concatenated_dataframe.attrs["units"] = dict(target_units)

        return concatenated_dataframe

    def plot(
        self,
        x: str | None = None,
        y: str | None = None,
        z: str | None = None,
        **kwargs,
    ) -> go.Figure:
        """Dispatch to a 1D, 2D, or 3D plotting helper.

        Parameters
        ----------
        x, y, z : str | None
            Column names defining the requested projection.
        **kwargs
            Additional keyword arguments forwarded to the selected plotting
            method.

        Returns
        -------
        plotly.graph_objects.Figure
            Generated figure.

        Raises
        ------
        ValueError
            If no valid axis combination is provided.
        """
        if x and not y and not z:
            return self.plot_hist(x=x, **kwargs)

        if x and y and not z:
            return self.plot_2d(x=x, y=y, **kwargs)

        if x and y and z:
            return self.plot_3d(x=x, y=y, z=z, **kwargs)

        raise ValueError(
            "At least one of 'x', 'y', or 'z' must be provided for plotting."
        )

    def _projection(
        self, *, axes, filter_population=None, hue="Population", scale_by_concentration=False, **options
    ):
        """Convert selected populations to common units and align display labels."""
        data, units = self._build_dataframe_and_units(filter_population=filter_population)
        if data.empty:
            return go.Figure()
        data = data.reset_index("Population").reset_index(drop=True)
        for axis, name in zip("xyz", axes):
            options.setdefault(axis + "label", self._get_axis_label(name, units))
        if scale_by_concentration:
            weights = self._get_population_weight_map(filter_population=filter_population)
            options["weights"] = data["Population"].map(weights)
            options.setdefault("ylabel", "Weighted count (particles/mL)")
        return distribution(data=data, axes=axes, labels=data[hue] if hue else None, **options)

    def plot_hist(self, x="Diameter", **options) -> go.Figure:
        """Plot population counts using common bins in the selected display units."""
        return self._projection(axes=[x], **options)

    def plot_2d(self, x, y, **options) -> go.Figure:
        """Plot paired event columns grouped by population, with linked marginals."""
        return self._projection(axes=[x, y], **options)

    def plot_3d(self, x, y, z, **options) -> go.Figure:
        """Plot a 3D event projection grouped by the requested hue column."""
        return self._projection(axes=[x, y, z], **options)
