"""Sphinx configuration for FlowCyPy documentation."""

import sys
from pathlib import Path
from martinpdes_docs import configure


sys.path.insert(0, str(Path(__file__).resolve().parent))
import example_catalog  # noqa: E402
import plotly_gallery  # noqa: E402

gallery_sections = ["tutorials", "recipes", "studies", "validation"]


featured = {
    "gallery/tutorials/simulate_ev_lipoprotein_mixture": {
        "title": "Simulate a vesicle mixture",
        "section": "Tutorial",
        "image": "_static/mixture.svg",
    },
    "gallery/tutorials/detect_labeled_beads": {
        "title": "Detect fluorescent beads",
        "section": "Tutorial",
        "image": "_static/beads.svg",
    },
    "gallery/studies/concentration_sweep": {
        "title": "When do counts stop scaling?",
        "section": "Study",
    },
    "gallery/studies/threshold_sensitivity": {
        "title": "Tune the trigger threshold",
        "section": "Study",
        "image": "_static/threshold.svg",
    },
}

globals().update(
    configure(
        project="FlowCyPy",
        package="FlowCyPy",
        version="auto",
        repository="MartinPdeS/FlowCyPy",
        logo="../images/logo-light.svg",
        favicon="_static/favicon.svg",
        docs_root=Path(__file__).resolve().parent,
        profile="scientific-gallery",
        homepage={
            "eyebrow": "Python documentation",
            "description": "Simulate a flow cytometer from particle arrival to detector pulse. Explore how optics, noise and trigger settings shape what you measure.",
            "links": {"Get started": "getting_started", "Explore examples": "examples"},
            "install": "pip install FlowCyPy",
            "image": "_static/flow-cell.svg",
            "image_alt": "A focused stream carries particles through a blue laser beam. A particle at the intersection scatters light toward the collection optics.",
            "featured": list(featured),
        },
        gallery={"index": "examples", "card_width": 238, "max_columns": len(featured), "examples": featured},
        gallery_sections=gallery_sections,
        gallery_default_thumb="_static/gallery-default.png",
        prefer_installed_package=True,
        html_css_files=["homepage.css", "explorer.css"],
        logo_text="",
        logo_alt_text="FlowCyPy logo",
        html_theme_options={
            "logo": {"image_dark": "../images/logo-dark.svg"},
            "collapse_navigation": False,
        },
    )
)


globals()["sphinx_gallery_conf"].update(
    image_scrapers=("plotly_gallery",), reset_modules=(), capture_repr=()
)


def configure_examples(app, pagename, templatename, context, doctree):
    """Load interactive figures on example pages and keep homepage artwork separate."""
    if pagename.startswith("gallery/"):
        app.add_css_file("examples.css")
        app.add_js_file("flowcypy-plotly.min.js", priority=100, loading_method="blocking")
        app.add_js_file("flowcypy-figures.js", loading_method="defer")
    if pagename == "examples":
        context["mpd_gallery"] = {
            **context["mpd_gallery"],
            "examples": {},
            "card_width": 278,
        }


def setup(app):
    """Preserve the curated examples index alongside the shared homepage."""
    app.connect("builder-inited", plotly_gallery.start, priority=10)
    app.connect("build-finished", plotly_gallery.finish)
    app.connect("html-page-context", configure_examples)
    app.connect("html-page-context", example_catalog.render_gallery, priority=900)
