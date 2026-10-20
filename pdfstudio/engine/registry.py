"""Tool registry.

Each tool is a function ``fn(files, opts, workdir) -> Result`` registered with
``@tool(...)``. The registry metadata drives the web UI: the front end renders
the upload box and option fields straight from it.
"""

from dataclasses import dataclass, field

TOOLS = {}

CATEGORIES = [
    ("convert", "Convert"),
    ("organize", "Organize & optimize"),
    ("edit", "Edit"),
    ("security", "Security & signing"),
    ("ai", "AI & scanning"),
    ("image", "Image tools"),
]


@dataclass
class Result:
    files: list = field(default_factory=list)   # output paths
    text: str = ""                               # text/markdown shown in the UI
    html: str = ""                               # rich HTML shown in the UI (e.g. compare report)
    message: str = ""                            # short status line


def opt(name, label, kind="text", default=None, choices=None, help=None, show_if=None, **extra):
    """Describe one option field.

    kind: text | textarea | number | select | checkbox | color | password | file | range
    choices: list of (value, label) for selects.
    show_if: {"other_field": ["value", ...]} -- only shown when the other field matches.
    """
    d = {"name": name, "label": label, "kind": kind, "default": default}
    if choices is not None:
        d["choices"] = [list(c) if isinstance(c, (list, tuple)) else [c, c] for c in choices]
    if help:
        d["help"] = help
    if show_if:
        d["show_if"] = show_if
    d.update(extra)
    return d


def tool(id, name, category, description, accept=".pdf", multiple=False, min_files=1,
         options=(), editor=None, icon="file", needs=None):
    """Register a tool.

    accept: file-input accept string ('' for tools without uploads).
    editor: name of a custom front-end panel (organize, canvas, forms, scan) or None.
    needs: external program the tool depends on, shown as a hint in the UI.
    """
    def wrap(fn):
        TOOLS[id] = {
            "id": id, "name": name, "category": category, "description": description,
            "accept": accept, "multiple": multiple, "min_files": min_files,
            "options": list(options), "editor": editor, "icon": icon, "needs": needs,
            "fn": fn,
        }
        return fn
    return wrap


def public_tools():
    return [{k: v for k, v in t.items() if k != "fn"} for t in TOOLS.values()]
