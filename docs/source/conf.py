"""Sphinx configuration for FlowCyPy documentation."""

from pathlib import Path
from martinpdes_docs import configure


gallery_sections = ["tutorials", "studies", "validation"]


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
    "gallery/studies/two_particle_resolution": {
        "title": "Resolve overlapping pulses",
        "section": "Study",
        "image": "_static/resolution.svg",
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
        favicon="_static/favicon.ico",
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
        gallery={"index": "examples", "card_width": 238, "examples": featured},
        gallery_sections=gallery_sections,
        gallery_default_thumb="_static/gallery-default.png",
        prefer_installed_package=True,
        html_css_files=["homepage.css"],
        logo_text="",
        logo_alt_text="FlowCyPy logo",
        html_theme_options={
            "logo": {"image_dark": "../images/logo-dark.svg"},
            "collapse_navigation": False,
        },
    )
)


def keep_example_sections(app, pagename, templatename, context, doctree):
    """Keep the topic cards and workflow links on the examples page."""
    if pagename == "examples":
        context["mpd_gallery"] = {}


def setup(app):
    """Preserve the curated examples index alongside the shared homepage."""
    app.connect("html-page-context", keep_example_sections)
