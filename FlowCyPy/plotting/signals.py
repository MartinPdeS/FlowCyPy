"""Signal timelines in compact physical units."""

import numpy as np
import plotly.graph_objects as go
from FlowCyPy.units import ureg
from .layout import panels, finish, COLORS


def timeline(
    *,
    record,
    digital,
    detectors=None,
    show_arrivals=True,
    show_threshold=True,
    title=None,
    figure_size=None,
    save_as=None,
    xlim=None,
    ylim=None,
):
    """Render a shared time axis with separate detector and optional arrival rows."""
    data = record.signal.digital if digital else record.signal.analog
    if data is None or not len(data["Time"]):
        raise ValueError(f"No {'digital' if digital else 'analog'} signal is available in this run record.")
    names = record.detector_names if detectors is None else list(detectors)
    if not names or not set(names).issubset(record.detector_names):
        raise ValueError("Select one or more acquired detector names.")
    if digital:
        if isinstance(data, dict):
            time_unit = data["Time"].max().to_compact().units
            times = data["Time"].m_as(time_unit)
            segments = np.asarray(data["segment_id"])
        else:
            unit = data.get_units("Time")
            time_unit = (data["Time"].max() * unit).to_compact().units
            times = data["Time"].to_numpy(dtype=float) * (1 * unit).m_as(time_unit)
            segments = data.index.get_level_values("SegmentID")
        breaks = np.flatnonzero(segments[1:] != segments[:-1]) + 1
        times = np.insert(times, breaks, np.nan)
        label = "ADC counts"
    else:
        time_unit = data["Time"].max().to_compact().units
        times = data["Time"].m_as(time_unit)
        signal_unit = max(abs(data[name]).max() for name in names).to_compact().units
        label = f"{signal_unit:~P}"
    rows = len(names) + int(show_arrivals)
    figure, cells = panels(rows=rows, columns=1, sharex=True, row_heights=[1] * len(names) + [0.55] * int(show_arrivals))
    figure.update_layout(title_text=title, hovermode="x unified")
    if figure_size:
        figure.update_layout(width=round(100 * figure_size[0]), height=round(100 * figure_size[1]))
    for index, name in enumerate(names):
        cell = cells[index]
        values = np.insert(np.asarray(data[name], dtype=float), breaks, np.nan) if digital else data[name].m_as(signal_unit)
        trace = go.Scattergl if len(times) > 10000 else go.Scatter
        cell.add(
            trace(
                x=times,
                y=values,
                mode="lines",
                line=dict(color=COLORS[index % len(COLORS)], shape="hvh" if digital else "linear"),
                name=name,
                showlegend=False,
            )
        )
        cell.axes(ylabel=f"{name} ({label})", ylim=ylim, xlim=xlim)
        discriminator = getattr(record.digital_processing, "discriminator", None)
        if not digital and show_threshold and discriminator and discriminator.trigger_channel == name:
            for field in ("resolved_threshold", "resolved_upper_threshold", "resolved_lower_threshold"):
                level = getattr(discriminator, field, np.nan)
                if np.isfinite(level):
                    figure.add_hline(
                        y=(level * ureg.volt).m_as(signal_unit),
                        line_dash="dash",
                        line_color="#ab4136",
                        row=cell.row,
                        col=1,
                    )
    if show_arrivals:
        for block in record.event_collection:
            if "TimeTrace" in block.metadata:
                cells[-1].add(
                    go.Scatter(
                        x=block.metadata["TimeTrace"].m_as(time_unit),
                        y=block.metadata["ParticleTrace"],
                        name=block.name,
                        mode="lines",
                        fill="tozeroy",
                    )
                )
            elif not block.empty:
                arrivals = block.get_quantity("Time").m_as(time_unit)
                cells[-1].add(
                    go.Scatter(
                        x=arrivals,
                        y=[block.name] * len(arrivals),
                        mode="markers",
                        marker=dict(symbol="line-ns", size=14, line_width=2),
                        name=block.name,
                        showlegend=False,
                    )
                )
        cells[-1].axes(ylabel="Arrivals", xlim=xlim)
    cells[-1].axes(xlabel=f"Time ({time_unit:~P})")
    return finish(figure=figure, save_as=save_as)
