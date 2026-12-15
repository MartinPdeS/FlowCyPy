"""Organize the Sphinx-Gallery examples without changing their public paths."""

import ast
from collections import Counter
import json
from pathlib import Path

TOPICS = json.loads(Path(__file__).with_name("topics.json").read_text(encoding="utf-8"))
COURSE = {
    "first_acquisition": "Run your first acquisition",
    "read_a_run": "Read the recorded signals",
    "mixture_proportions": "Mix two bead populations",
    "peak_height_distribution": "Interpret peak heights",
    "trigger_from_blank": "Set a trigger from a blank",
    "first_gate": "Draw your first gate",
    "match_arrivals_and_export_peaks": "Match peaks to ground truth",
    "inspect_fcs": "Write and read an FCS file",
}
TYPES = {"tutorials": "Tutorial", "recipes": "Recipe", "studies": "Study", "validation": "Validation"}


examples_root = Path(__file__).resolve().parents[1] / "examples"
paths = sorted(examples_root.glob("*/*.py"))
scripts = {path.stem: f"gallery/{path.parent.name}/{path.stem}" for path in paths}
if len(paths) != len(scripts):
    raise ValueError("Gallery scripts must have distinct filenames to share a topic index.")
entries = Counter(name for section in TOPICS.values() for name in section)
missing = scripts.keys() - entries.keys()
extra = entries - Counter(scripts.keys())
if missing or extra:
    raise ValueError(
        f"Check topics.json for missing {sorted(missing)} or unexpected {sorted(extra)} examples."
    )
unknown = COURSE.keys() - scripts.keys()
if unknown:
    raise ValueError(f"Unknown course examples {sorted(unknown)}")
EXAMPLES = {
    name: dict(
        doc=scripts[name],
        topic=topic,
        difficulty=level,
        summary=summary,
        kind=TYPES[scripts[name].split("/")[1]],
    )
    for topic, section in TOPICS.items()
    for name, (level, summary) in section.items()
}


for script in paths:
    tree = ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
    references = Counter(
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    )
    for definition in tree.body:
        if not isinstance(definition, (ast.FunctionDef, ast.AsyncFunctionDef)) or definition.decorator_list:
            continue
        # A function passed to an API as a callback has no direct call in the script.
        direct_call = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == definition.name
            for node in ast.walk(tree)
        )
        if references[definition.name] == 0 or (direct_call and references[definition.name] == 1):
            raise ValueError(
                f"{script.name}:{definition.lineno} — inline or remove {definition.name} "
                "so readers can follow the example in order."
            )


def render_gallery(app, pagename, templatename, context, doctree):
    """Render the explorer after MartinPdeS-docs resolves thumbnail paths."""
    if pagename == "getting_started":
        context["body"] += app.builder.templates.render(
            "course.html", dict(context, items=EXAMPLES, course=COURSE)
        )
        return

    if pagename == "examples":
        cards = {card["doc"]: card for card in context["mpd_cards"]}
        items = {name: {**cards[entry["doc"]], **entry} for name, entry in EXAMPLES.items()}
        context["mpd_catalog"] = False
        context["body"] += app.builder.templates.render(
            "explorer.html",
            dict(
                context,
                items=items,
                topics=TOPICS,
                types=TYPES.values(),
            ),
        )
        app.add_js_file("explorer.js", loading_method="defer")
        return

    name = pagename.rsplit("/", 1)[-1]
    if name not in EXAMPLES or EXAMPLES[name]["doc"] != pagename:
        return
    entry = EXAMPLES[name]
    same_topic = list(TOPICS[entry["topic"]])
    position = same_topic.index(name)
    candidates = same_topic[position + 1 :] + same_topic[:position]
    related = sorted(candidates, key=lambda other: name in COURSE and other in COURSE)[:2]
    links = []
    for other in related:
        doc = EXAMPLES[other]["doc"]
        links.append((doc, app.env.titles[doc].astext()))
    step = list(COURSE).index(name) + 1 if name in COURSE else None
    if step:
        for key, index in (("prev", step - 2), ("next", step)):
            if 0 <= index < len(COURSE):
                neighbor = list(COURSE)[index]
                context[key] = dict(
                    link=context["pathto"](EXAMPLES[neighbor]["doc"]), title=COURSE[neighbor]
                )
            else:
                context[key] = dict(
                    link=context["pathto"]("getting_started") + "#course", title="Course overview"
                )
    nav = dict(context, entry=entry, step=step, total=len(COURSE), related=links)
    context["body"] = (
        app.builder.templates.render("example_header.html", nav)
        + context["body"]
        + app.builder.templates.render("example_footer.html", nav)
    )
