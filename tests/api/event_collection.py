import numpy as np
import pytest
from FlowCyPy.fluidics.population_events import PopulationEvents
from pint import DimensionalityError
from FlowCyPy.event_collection import EventCollection
from FlowCyPy.sub_frames.events import EventDataFrame
from FlowCyPy.units import ureg


def make_population_events(name: str) -> PopulationEvents:
    dataframe = EventDataFrame()
    dataframe.set_column("Time", [0.0, 1.0], unit=ureg.second)
    dataframe.set_column("Diameter", [1000.0, 2500.0], unit=ureg.nanometer)
    dataframe.set_column("Signal", [1.0, 2.0], unit=ureg.volt)

    return PopulationEvents(
        dataframe=dataframe,
        population=object(),
        sampling_method=object(),
        name=name,
        scatterer_type="Sphere",
        metadata={"nested": {"value": 1}},
    )


def make_population_events_with_invalid_values(name: str) -> PopulationEvents:
    dataframe = EventDataFrame()
    dataframe.set_column("Time", [0.0, 1.0, 2.0], unit=ureg.second)
    dataframe.set_column("Diameter", [1000.0, np.inf, 2500.0], unit=ureg.nanometer)
    dataframe.set_column("Signal", [1.0, 2.0, 3.0], unit=ureg.volt)

    return PopulationEvents(
        dataframe=dataframe,
        population=object(),
        sampling_method=object(),
        name=name,
        scatterer_type="Sphere",
        metadata={"nested": {"value": 1}},
    )


def test_convert_units_inplace_updates_population_dataframes() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    converted = collection.convert_units(
        column_units={"Time": ureg.millisecond, "Diameter": ureg.micrometer}
    )

    assert converted is collection
    assert collection[0].dataframe.get_unit("Time") == ureg.millisecond
    assert collection[0].dataframe.get_unit("Diameter") == ureg.micrometer
    assert collection[0].dataframe.get_unit("Signal") == ureg.volt
    assert np.allclose(collection[0].get_quantity("Time").magnitude, [0.0, 1000.0])
    assert np.allclose(collection[0].get_quantity("Diameter").magnitude, [1.0, 2.5])


def test_convert_units_with_copy_leaves_original_unchanged() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    converted = collection.convert_units(
        column_units={"Diameter": ureg.micrometer},
        inplace=False,
    )

    assert converted is not collection
    assert converted[0] is not collection[0]
    assert collection[0].dataframe.get_unit("Diameter") == ureg.nanometer
    assert converted[0].dataframe.get_unit("Diameter") == ureg.micrometer
    assert np.allclose(collection[0].get_quantity("Diameter").magnitude, [1000.0, 2500.0])
    assert np.allclose(converted[0].get_quantity("Diameter").magnitude, [1.0, 2.5])
    assert converted[0].metadata is not collection[0].metadata
    assert converted[0].metadata["nested"] is not collection[0].metadata["nested"]


def test_unit_conversion_failure_preserves_every_block():
    """An incompatible unit in a later population leaves earlier frames intact."""
    first = make_population_events(name="A")
    second = make_population_events(name="B")
    second.dataframe.set_column("Signal", [1.0, 2.0], unit=ureg.second)
    collection = EventCollection(events_list=[first, second])

    with pytest.raises(DimensionalityError):
        collection.convert_units(column_units={"Signal": ureg.millivolt})

    assert first.get_quantity("Signal").units == ureg.volt
    assert second.get_quantity("Signal").units == ureg.second


def test_convert_units_requires_mapping_input() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    with pytest.raises(TypeError, match="column_units must be a mapping"):
        collection.convert_units({"Diameter", "nanometer"})


def test_plot_2d_hides_all_marginal_ticks_and_labels() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_2d(x="Diameter", y="Signal")
    for axis in (figure.layout.xaxis, figure.layout.yaxis, figure.layout.xaxis3, figure.layout.yaxis3):
        assert axis.visible is False
    assert figure.layout.xaxis2.visible is not False
    assert figure.layout.yaxis2.visible is not False


def test_plot_2d_applies_requested_axis_scales() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
        xscale="log",
        yscale="linear",
    )
    joint_ax = figure.layout

    assert joint_ax.xaxis2.type == "log"
    assert joint_ax.yaxis2.type == "linear"
    assert figure.layout.xaxis.type == "log"
    assert figure.layout.yaxis3.type == "linear"


def test_plot_2d_filters_non_finite_values_for_log_scale() -> None:
    collection = EventCollection(events_list=[make_population_events_with_invalid_values(name="A")])

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
        xscale="log",
    )
    joint_ax = figure.layout

    figure.to_json()

    assert joint_ax.xaxis2.type == "log"


def test_plot_2d_applies_optional_layout_arguments() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
        figure_size=(7, 5),
        title="Custom Title",
        xlabel="Custom X",
        ylabel="Custom Y",
        xlim=(900, 3000),
        ylim=(0.5, 3.0),
    )
    joint_ax = figure.layout

    assert (figure.layout.width / 100, figure.layout.height / 100) == pytest.approx((7.0, 5.0))
    assert figure.layout.title.text == "Custom Title"
    assert joint_ax.xaxis2.title.text == "Custom X"
    assert joint_ax.yaxis2.title.text == "Custom Y"
    assert joint_ax.xaxis2.range == pytest.approx((900.0, 3000.0))
    assert joint_ax.yaxis2.range == pytest.approx((0.5, 3.0))


def test_plot_2d_applies_requested_marginal_bin_count() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
        marginal_nbins=5,
    )
    marginal_x_ax, marginal_y_ax = figure.data[:2]

    assert len(marginal_x_ax.x) == 5
    assert len(marginal_y_ax.y) == 5


def test_plot_2d_marginals_have_visible_bar_edges() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
    )
    marginal_x_ax, marginal_y_ax = figure.data[:2]

    assert marginal_x_ax.marker.line.width > 0
    assert marginal_y_ax.marker.line.width > 0


def test_plot_2d_can_save_figure(tmp_path) -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])
    output_path = tmp_path / "event_collection_plot.html"

    figure = collection.plot_2d(
        x="Diameter",
        y="Signal",
        save_as=str(output_path),
    )

    assert figure.data
    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_plot_hist_applies_requested_axis_scales() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_hist(
        x="Diameter",
        xscale="log",
        yscale="linear",
    )
    ax = figure.layout

    assert ax.xaxis.type == "log"
    assert ax.yaxis.type == "linear"


def test_plot_hist_applies_optional_layout_arguments() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_hist(
        x="Diameter",
        figure_size=(7, 5),
        title="Custom Hist Title",
        xlabel="Custom Hist X",
        ylabel="Custom Hist Y",
        xlim=(900, 3000),
        ylim=(0.5, 3.0),
    )
    ax = figure.layout

    assert (figure.layout.width / 100, figure.layout.height / 100) == pytest.approx((7.0, 5.0))
    assert ax.title.text == "Custom Hist Title"
    assert ax.xaxis.title.text == "Custom Hist X"
    assert ax.yaxis.title.text == "Custom Hist Y"
    assert ax.xaxis.range == pytest.approx((900.0, 3000.0))
    assert ax.yaxis.range == pytest.approx((0.5, 3.0))


def test_plot_hist_filters_non_finite_values_for_log_scale() -> None:
    collection = EventCollection(events_list=[make_population_events_with_invalid_values(name="A")])

    figure = collection.plot_hist(
        x="Diameter",
        xscale="log",
    )
    ax = figure.layout

    figure.to_json()

    assert ax.xaxis.type == "log"


def test_plot_hist_has_visible_bar_edges() -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])

    figure = collection.plot_hist(x="Diameter")
    assert figure.data[0].marker.line.width > 0


def test_plot_hist_can_save_figure(tmp_path) -> None:
    collection = EventCollection(events_list=[make_population_events(name="A")])
    output_path = tmp_path / "event_collection_hist.html"

    figure = collection.plot_hist(
        x="Diameter",
        save_as=str(output_path),
    )

    assert figure.data
    assert output_path.exists()
    assert output_path.stat().st_size > 0
