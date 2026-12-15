"""Capture explicit Plotly display calls for Sphinx-Gallery."""

from pathlib import Path
from textwrap import indent
import kaleido
import plotly.io as pio
from plotly.io._base_renderers import ExternalRenderer
from plotly.offline import get_plotlyjs

_pending = []
_previous_renderer = None


class GalleryRenderer(ExternalRenderer):
    """Hold only figures shown in the current gallery cell."""

    def render(self, fig_dict):
        """Queue the serialized figure in display order."""
        _pending.append(fig_dict)


def start(app):
    """Capture figure.show() without opening a browser tab for each example."""
    global _previous_renderer
    _previous_renderer = pio.renderers.default
    pio.renderers["flowcypy_gallery"] = GalleryRenderer()
    pio.renderers.default = "flowcypy_gallery"
    kaleido.start_sync_server()


def finish(app, exception):
    """Restore the caller's renderer and publish one offline Plotly bundle."""
    kaleido.stop_sync_server()
    if _previous_renderer is not None:
        pio.renderers.default = _previous_renderer
    if exception is None and app.builder.format == "html":
        target = Path(app.outdir) / "_static" / "flowcypy-plotly.min.js"
        target.write_text(get_plotlyjs(), encoding="utf-8")


def scrape(block, block_vars, gallery_conf):
    """Create static gallery thumbnails and responsive interactive HTML."""
    figures = _pending.copy()
    _pending.clear()
    output = []
    for figure in figures:
        path = Path(next(block_vars["image_path_iterator"]))
        pio.write_image(figure, path, width=figure["layout"].get("width", 940), scale=1.25)
        figure["layout"].pop("width", None)
        html = pio.to_html(
            figure,
            full_html=False,
            include_plotlyjs=False,
            default_height="510px",
            div_id=path.stem,
            config={"responsive": True, "displaylogo": False},
        )
        output.append("\n.. only:: html\n\n   .. raw:: html\n\n" + indent(html, "      ") + "\n\n")
        output.append(f".. only:: not html\n\n   .. image:: images/{path.name}\n\n")
    return "".join(output)


def _get_sg_image_scraper():
    """Return the Sphinx-Gallery image scraper."""
    return scrape
