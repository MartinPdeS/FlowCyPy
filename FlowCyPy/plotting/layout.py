"""Shared Plotly layout and trace placement."""

from dataclasses import dataclass
from pathlib import Path
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

COLORS = ("#007d79", "#c55520", "#3458ae", "#9c4680", "#64748b", "#805718", "#6a43b0")


def style(*, figure, title=None, figure_size=None):
    """Apply the FlowCyPy theme to a Plotly figure, with optional size in hundreds of pixels."""
    figure.update_layout(
        template="plotly_white",
        colorway=COLORS,
        title_text=title,
        font=dict(family="Arial, sans-serif", size=13, color="#183957"),
        margin=dict(l=50, r=30, t=65 if title else 45, b=55),
        legend=dict(orientation="h", y=-0.2, yanchor="top", font_size=11),
        hoverlabel=dict(namelength=-1),
        hovermode="closest",
    )
    if figure_size:
        figure.update_layout(width=round(figure_size[0] * 100), height=round(figure_size[1] * 100))
    figure.update_xaxes(automargin=True, gridcolor="#e2e9ef", zerolinecolor="#c8d6df")
    figure.update_yaxes(automargin=True, gridcolor="#e2e9ef", zerolinecolor="#c8d6df")
    return figure


def finish(*, figure, save_as=None, show=False):
    """Return a figure and optionally export HTML, JSON or a Kaleido image."""
    if save_as:
        suffix = Path(save_as).suffix.lower()
        if suffix == ".html":
            figure.write_html(save_as)
        elif suffix == ".json":
            figure.write_json(save_as)
        else:
            figure.write_image(save_as)
    if show:
        figure.show()
    return figure


def axis_options(*, scale=None, limits=None, label=None, ticks=None, ticklabels=None):
    """Convert limits in data units to Plotly axis coordinates."""
    options = {}
    if scale:
        if scale not in ("log", "linear"):
            raise ValueError(f"Unsupported axis scale {scale!r}.")
        options["type"] = scale
    if limits is not None:
        if scale == "log" and np.any(np.asarray(limits) <= 0):
            raise ValueError("Log axis limits must be positive.")
        options["range"] = np.log10(limits).tolist() if scale == "log" else list(limits)
    if label is not None:
        options["title_text"] = label
    if ticks is not None:
        options["tickvals"] = list(ticks)
    if ticklabels is not None:
        options["ticktext"] = list(ticklabels)
    return options


@dataclass(frozen=True)
class Panel:
    """One cell in a Plotly subplot grid, with one-based row and column."""

    figure: go.Figure
    row: int
    col: int

    def add(self, trace):
        """Add a Plotly trace and return the inserted trace for customization."""
        self.figure.add_trace(trace, row=self.row, col=self.col)
        return self.figure.data[-1]

    def axes(
        self,
        *,
        title=None,
        xlabel=None,
        ylabel=None,
        xscale=None,
        yscale=None,
        xlim=None,
        ylim=None,
        xticks=None,
        yticks=None,
        xticklabels=None,
        yticklabels=None,
        aspect=None,
    ):
        """Set axis labels, scales, tick values and ranges in data units."""
        cell = dict(row=self.row, col=self.col)
        self.figure.update_xaxes(
            **axis_options(
                label=xlabel, scale=xscale, limits=xlim, ticks=xticks, ticklabels=xticklabels
            ),
            **cell,
        )
        self.figure.update_yaxes(
            **axis_options(
                label=ylabel, scale=yscale, limits=ylim, ticks=yticks, ticklabels=yticklabels
            ),
            **cell,
        )
        if title:
            title = title.replace("\n", "<br>")
            self.figure.add_annotation(
                x=0.5,
                y=1.02,
                xref="x domain",
                yref="y domain",
                text=f"<b>{title}</b>",
                yanchor="bottom",
                showarrow=False,
                **cell,
            )
        if aspect == "equal":
            reference = self.figure.get_subplot(self.row, self.col).xaxis.plotly_name.replace("axis", "")
            self.figure.update_yaxes(scaleanchor=reference, scaleratio=1, **cell)

    def series(
        self,
        x,
        y,
        *,
        mode="lines",
        name=None,
        color=None,
        symbol="circle",
        size=6,
        opacity=1,
        dash="solid",
        width=2,
        shape="linear",
        fill=None,
        colorscale=None,
    ):
        """Add a named series in display units, using WebGL for dense points.

        Parameters
        ----------
        x, y : array-like
            Paired measurements with matching lengths.
        mode : str
            Plotly scatter mode, such as markers or lines+markers.
        name, color, symbol, size, opacity, dash, width, shape, fill, colorscale : optional
            Plotly trace and marker styling. Numeric colors encode a third measurement.

        Returns
        -------
        plotly.graph_objects.Scatter or plotly.graph_objects.Scattergl
            The inserted trace.
        """
        x, y = np.atleast_1d(x), np.atleast_1d(y)
        if len(x) != len(y):
            raise ValueError("A series needs one y value per x value.")
        trace = go.Scattergl if mode == "markers" and len(x) > 2500 else go.Scatter
        if color is None:
            count = sum(
                1
                for trace in self.figure.select_traces(row=self.row, col=self.col)
                if getattr(trace, "fill", None) != "toself"
            )
            color = COLORS[count % len(COLORS)]
        marker = dict(color=color, size=size, symbol=symbol)
        if not isinstance(color, str):
            marker.update(colorscale=colorscale or "Viridis", showscale=True)
        visible = name is not None and not any(
            existing.legendgroup == name for existing in self.figure.data
        )
        return self.add(
            trace(
                x=x,
                y=y,
                mode=mode,
                name=name,
                legendgroup=name,
                showlegend=visible,
                opacity=opacity,
                marker=marker,
                line=dict(
                    color=color if isinstance(color, str) else None, width=width, dash=dash, shape=shape
                ),
                fill=fill,
            )
        )

    def band(self, x, lower, upper, *, color=COLORS[0], opacity=0.15, name=None):
        """Shade the interval between two curves over the supplied x values."""
        x, lower, upper = np.broadcast_arrays(x, lower, upper)
        return self.series(
            np.r_[x, x[::-1]],
            np.r_[lower, upper[::-1]],
            fill="toself",
            color=color,
            width=0,
            opacity=opacity,
            name=name,
        )

    def reference(
        self, *, axis, start, stop=None, color=COLORS[0], name=None, opacity=1, dash="solid", width=1.5
    ):
        """Mark a reference value or interval on the x or y axis in data units."""
        horizontal = axis == "y"
        span = stop is not None
        bounds = [start, stop if span else start]
        x0, x1 = [0, 1] if horizontal else bounds
        y0, y1 = bounds if horizontal else [0, 1]
        self.shape(
            type="rect" if span else "line",
            x0=x0,
            x1=x1,
            y0=y0,
            y1=y1,
            xref="x domain" if horizontal else "x",
            yref="y" if horizontal else "y domain",
            fillcolor=color,
            opacity=opacity,
            name=name,
            showlegend=name is not None,
            line=dict(width=0 if span else width, color=color, dash=dash),
        )

    def signed_scale(self, *, axis, cofactor, ticks):
        """Apply an arcsinh scale to existing traces, retaining raw values on hover.

        Parameters
        ----------
        axis : str
            Coordinate to transform, x or y.
        cofactor : float
            Positive transition scale in original data units.
        ticks : array-like
            Positions in original units. Add reference shapes after conversion.
        """
        for trace in self.figure.select_traces(row=self.row, col=self.col):
            values = np.asarray(trace[axis])
            trace.customdata = values
            trace[axis] = np.arcsinh(values / cofactor)
            trace.hovertemplate = (
                "x %{customdata:.5g}<br>y %{y:.5g}"
                if axis == "x"
                else "x %{x:.5g}<br>y %{customdata:.5g}"
            )
        update = self.figure.update_xaxes if axis == "x" else self.figure.update_yaxes
        update(
            row=self.row,
            col=self.col,
            tickvals=np.arcsinh(np.array(ticks) / cofactor),
            ticktext=[f"{v:g}" for v in ticks],
        )

    def note(self, *, x, y, text, **options):
        """Annotate a point in data coordinates using Plotly annotation options."""
        self.figure.add_annotation(
            row=self.row, col=self.col, x=x, y=y, text=text, **{"showarrow": False, **options}
        )

    def shape(self, **options):
        """Draw a Plotly shape in this cell."""
        self.figure.add_shape(row=self.row, col=self.col, **options)


def panels(*, rows=1, columns=2, sharex=False, sharey=False, height=None, **options):
    """Create a responsive Plotly figure and a flat tuple of panels.

    Parameters
    ----------
    rows, columns : int
        Number of rows and columns.
    sharex, sharey : bool
        Link the corresponding axis ranges across all panels.
    height : int, optional
        Figure height in pixels.
    **options
        Additional Plotly make_subplots arguments.

    Returns
    -------
    plotly.graph_objects.Figure, tuple of Panel
        Figure and cells in row-major order.
    """
    figure = make_subplots(
        rows=rows,
        cols=columns,
        shared_xaxes="all" if sharex else False,
        shared_yaxes="all" if sharey else False,
        horizontal_spacing=0.14 if columns > 1 else 0,
        vertical_spacing=min(0.16, 0.4 / rows),
        **options,
    )
    style(figure=figure)
    figure.update_layout(height=height or (460 if rows == 1 else 240 * rows + 100))
    return figure, tuple(Panel(figure, i + 1, j + 1) for i in range(rows) for j in range(columns))
