"""Histograms and linked projections of detector or population data."""

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from .._utils import _gaussian_sum
from .layout import COLORS, Panel, finish, style


def _density(*, samples, points, weights=None, bandwidth_adjust=1.0):
    """Evaluate a weighted Gaussian KDE with Scott's bandwidth.

    Samples and queries are columns in one or two dimensions. Whitening
    uses the unbiased weighted covariance, including axis correlations.
    """
    samples = np.atleast_2d(np.asarray(samples, dtype=float))
    points = np.atleast_2d(np.asarray(points, dtype=float))
    dimensions, count = samples.shape
    if weights is None:
        weights = np.ones(count)
    weights = np.asarray(weights, dtype=float)
    if weights.shape != (count,) or not np.isfinite(weights).all() or np.any(weights < 0):
        raise ValueError("Expected finite nonnegative weights per sample.")
    if np.count_nonzero(weights) <= dimensions:
        raise ValueError("Too few independent samples for density estimation.")
    if not np.isfinite(bandwidth_adjust) or bandwidth_adjust <= 0:
        raise ValueError("Bandwidth adjustment must be finite and positive.")
    weights = weights / weights.sum()
    factor = bandwidth_adjust * (weights @ weights) ** (1 / (dimensions + 4))
    covariance = np.atleast_2d(np.cov(samples, aweights=weights))
    transform = np.linalg.cholesky(covariance) * factor
    center = (samples @ weights)[:, None]
    density = _gaussian_sum(
        np.linalg.solve(transform, samples - center),
        np.linalg.solve(transform, points - center),
        weights,
    )
    return density / ((2 * np.pi) ** (dimensions / 2) * transform.diagonal().prod())


def _edges(*, values, bins, scale, limits=None):
    """Compute histogram edges in the displayed coordinate system."""
    if np.ndim(bins):
        return np.asarray(bins)
    if scale == "log":
        edges = 10 ** np.histogram_bin_edges(np.log10(values), bins=bins, range=None if limits is None else np.log10(limits))
        if limits is not None:
            edges[0], edges[-1] = limits
        else:
            # Roundoff in the logarithmic round trip can exclude an extreme sample.
            edges[0] = min(edges[0], values.min())
            edges[-1] = max(edges[-1], values.max())
        return edges
    return np.histogram_bin_edges(values, bins=bins, range=limits)


def histogram(*, values, edges, horizontal=False, weights=None, per_width=False, **options):
    """Build a Plotly bar trace with exact bin boundaries and optional density scaling."""
    counts, _ = np.histogram(values, bins=edges, weights=weights)
    widths = np.diff(edges)
    if per_width:
        counts = counts / widths
    centers = edges[:-1] + widths / 2
    return go.Bar(
        x=counts if horizontal else centers,
        y=centers if horizontal else counts,
        width=widths,
        orientation="h" if horizontal else "v",
        marker_line_width=0.5,
        marker_line_color="white",
        customdata=np.column_stack([edges[:-1], edges[1:]]),
        hovertemplate="%{customdata[0]:.4g} – %{customdata[1]:.4g}<br>" + ("%{x}" if horizontal else "%{y}"),
        **options,
    )


def distribution(
    *,
    data,
    axes,
    keys=None,
    labels=None,
    color=None,
    color_title=None,
    scale=None,
    xscale="linear",
    yscale="linear",
    xlabel=None,
    ylabel=None,
    zlabel=None,
    title=None,
    figure_size=None,
    xlim=None,
    ylim=None,
    panel=None,
    marginals=None,
    show_marginals=None,
    marginal_nbins=40,
    alpha=0.72,
    scatter_size=6,
    scatter_alpha=None,
    bins=50,
    binrange=None,
    weights=None,
    scale_by_bin=False,
    kde=False,
    plot_type="scatter",
    bandwidth_adjust=1,
    show_scatter=False,
    show_colorbar=True,
    grid_size=45,
    show=False,
    save_as=None,
):
    """Plot one to three columns of aligned measurements.

    Parameters
    ----------
    data : mapping or table
        Rows are observations in display units. The index identifies each point.
    axes : sequence of str
        One to three numeric column names, in display order.
    keys : array_like, optional
        Segment and peak identifiers with shape (observations, 2).
    labels : array_like, optional
        Categories aligned by index. Missing labels remain visible.
    color : str, dict or array_like, optional
        Fixed color, category palette or continuous measurement per row.
    scale : str, optional
        Set both axes to linear or log.
    panel : Panel, optional
        Destination cell for a two-dimensional view without marginals.
    marginals : bool, optional
        Include linked count histograms for standalone scatter plots.
    bins, marginal_nbins : int or array
        Histogram bin counts or explicit edges in data units.
    save_as : path-like, optional
        HTML, JSON or static image destination.

    Returns
    -------
    plotly.graph_objects.Figure
        Plotly figure containing the requested projection.
    """
    dimensions = len(axes)
    if dimensions not in (1, 2, 3):
        raise ValueError("Select one, two or three columns.")
    if scale:
        xscale = scale
        if dimensions > 1:
            yscale = scale
    if plot_type not in ("scatter", "kde", "density"):
        raise ValueError("Choose scatter, kde or density.")
    numeric = {name: np.asarray(data[name], dtype=float) for name in axes}
    count = len(numeric[axes[0]])
    valid = np.ones(count, dtype=bool)
    for name, values in numeric.items():
        if values.shape != (count,):
            raise ValueError("Provide one aligned vector per axis.")
        valid &= np.isfinite(values)
    for name, kind in zip(axes, (xscale, yscale)):
        if kind == "log":
            valid &= numeric[name] > 0
    if not valid.any():
        raise ValueError("No valid data points remain after scale filtering.")
    frame = {name: values[valid] for name, values in numeric.items()}
    row_index = getattr(data, "index", None)
    if keys is None and getattr(row_index, "names", None) is not None and list(row_index.names) == ["SegmentID", "PeakID"]:
        keys = row_index.to_frame(index=False).to_numpy()
    if keys is not None:
        keys = np.asarray(keys)
        if keys.shape != (count, 2):
            raise ValueError("Expected one segment and peak rank per observation.")
        keys = keys[valid]
    continuous = color is not None and not isinstance(color, (str, dict))
    if continuous:
        color_title = color_title or getattr(color, "name", None) or "Value"
    for column, vector in (("_group", labels), ("_value", color if continuous else None), ("_weight", weights)):
        if vector is None:
            continue
        if row_index is not None and hasattr(vector, "reindex"):
            if not vector.index.is_unique:
                raise ValueError("Each observation must have a unique label index.")
            vector = vector.reindex(row_index)
            if column == "_group":
                vector = vector.astype("string").fillna("Unassigned")
        array = np.asarray(vector, dtype=object if column == "_group" else float)
        if array.shape != (count,):
            raise ValueError("Expected one value per observation.")
        frame[column] = array[valid]
    groups = frame.get("_group", np.full(valid.sum(), "Measurements"))
    if labels is not None:
        groups = np.asarray(["Unassigned" if item is None or item != item else str(item) for item in groups])
    if marginals is None:
        marginals = show_marginals if show_marginals is not None else panel is None
    joint = dimensions == 2 and marginals
    if panel is not None and (joint or dimensions == 3):
        raise ValueError("Use a standalone figure for marginals and 3D views.")
    if joint:
        figure = make_subplots(
            rows=2,
            cols=2,
            specs=[[{}, None], [{}, {}]],
            row_heights=[0.2, 0.8],
            column_widths=[0.8, 0.2],
            shared_xaxes=True,
            shared_yaxes=True,
            horizontal_spacing=0.025,
            vertical_spacing=0.025,
        )
        figure.update_xaxes(visible=False, type=xscale, row=1, col=1)
        figure.update_yaxes(visible=False, row=1, col=1)
        figure.update_xaxes(visible=False, row=2, col=2)
        figure.update_yaxes(visible=False, type=yscale, row=2, col=2)
        figure.update_layout(barmode="stack")
        main = Panel(figure, 2, 1)
    elif panel is None:
        figure = make_subplots(specs=[[{"type": "scene" if dimensions == 3 else "xy"}]])
        main = Panel(figure, 1, 1)
    else:
        main = panel
        figure = panel.figure
    if panel is None:
        style(figure=figure, title=title, figure_size=figure_size)
    if dimensions < 3:
        main.axes(
            xlabel=xlabel or axes[0],
            ylabel=ylabel or ("Counts" if dimensions == 1 else axes[1]),
            xscale=xscale,
            yscale=yscale,
            xlim=xlim,
            ylim=ylim,
            title=title if panel else None,
        )
    else:
        figure.update_scenes(
            xaxis_title=xlabel or axes[0],
            yaxis_title=ylabel or axes[1],
            zaxis_title=zlabel or axes[2],
            xaxis_type=xscale,
            yaxis_type=yscale,
        )
    if dimensions == 1 and labels is not None:
        figure.update_layout(barmode="stack")
    if dimensions == 1 or joint:
        bin_count = bins if dimensions == 1 else marginal_nbins
        xedges = _edges(
            values=frame[axes[0]],
            bins=50 if bin_count is None else bin_count,
            scale=xscale,
            limits=binrange,
        )
    if joint:
        yedges = _edges(values=frame[axes[1]], bins=marginal_nbins, scale=yscale)
    if continuous:
        if labels is not None:
            raise ValueError("Choose either categorical labels or a continuous color variable.")
        groups = np.where(np.isfinite(frame["_value"]), "Matched", "Unassigned")
        figure.update_layout(coloraxis=dict(colorscale="Viridis", colorbar_title=color_title))
    for index, name in enumerate(np.unique(groups)):
        selected = groups == name
        group = {key: values[selected] for key, values in frame.items()}
        shade = COLORS[index % len(COLORS)]
        if isinstance(color, str):
            shade = color
        elif isinstance(color, dict):
            shade = color.get(name, shade)
        if name == "Unassigned":
            shade = "#8995a5"
        options = dict(
            name=f"{name} ({len(group[axes[0]]):,})",
            legendgroup=name,
            showlegend=labels is not None or (continuous and name == "Unassigned"),
        )
        x = group[axes[0]]
        if dimensions == 1:
            sample_weights = None if weights is None else group["_weight"]
            main.add(
                histogram(
                    values=x,
                    edges=xedges,
                    weights=sample_weights,
                    per_width=scale_by_bin,
                    marker_color=shade,
                    **options,
                )
            )
            if kde and np.ptp(x) > 0:
                centers = (xedges[1:] + xedges[:-1]) / 2
                density = _density(samples=x, weights=sample_weights, points=centers)
                density *= len(x) if sample_weights is None else sample_weights.sum()
                main.add(
                    go.Scatter(
                        x=centers,
                        y=density if scale_by_bin else density * np.diff(xedges),
                        mode="lines",
                        line_color=shade,
                        showlegend=False,
                        legendgroup=name,
                    )
                )
            continue
        y = group[axes[1]]
        if joint:
            for values, edges, row, col in ((x, xedges, 1, 1), (y, yedges, 2, 2)):
                figure.add_trace(
                    histogram(
                        values=values,
                        edges=edges,
                        horizontal=col == 2,
                        marker_color=shade,
                        showlegend=False,
                        legendgroup=name,
                        name=name,
                    ),
                    row=row,
                    col=col,
                )
        if plot_type == "density":
            main.add(
                go.Histogram2d(
                    x=x,
                    y=y,
                    nbinsx=grid_size,
                    nbinsy=grid_size,
                    colorscale="Viridis",
                    showscale=show_colorbar,
                )
            )
        if plot_type == "kde":
            samples = np.vstack([x, y])
            grid_x, grid_y = np.meshgrid(np.linspace(x.min(), x.max(), grid_size), np.linspace(y.min(), y.max(), grid_size))
            density = _density(
                samples=samples,
                points=np.vstack([grid_x.ravel(), grid_y.ravel()]),
                bandwidth_adjust=bandwidth_adjust,
            ).reshape(grid_x.shape)
            main.add(go.Contour(x=grid_x[0], y=grid_y[:, 0], z=density, colorscale="Viridis", showscale=show_colorbar))
        if plot_type != "scatter" and not show_scatter:
            continue
        marker = dict(size=scatter_size, opacity=alpha if scatter_alpha is None else scatter_alpha, color=shade)
        if continuous and name != "Unassigned":
            marker.update(color=group["_value"], coloraxis="coloraxis")
        if dimensions == 3:
            main.add(go.Scatter3d(x=x, y=y, z=group[axes[2]], marker=marker, mode="markers", **options))
            continue
        trace = go.Scattergl if len(group[axes[0]]) > 2500 else go.Scatter
        hover = f"{xlabel or axes[0]} %{{x:.5g}}<br>{ylabel or axes[1]} %{{y:.5g}}"
        if keys is not None:
            options["customdata"] = keys[selected]
            hover += "<br>Window %{customdata[0]} · Peak %{customdata[1]}"
        if continuous and name != "Unassigned":
            hover += f"<br>{color_title} %{{marker.color:.5g}}"
        main.add(trace(x=x, y=y, mode="markers", marker=marker, hovertemplate=hover, **options))
    return finish(figure=figure, save_as=save_as, show=show)
