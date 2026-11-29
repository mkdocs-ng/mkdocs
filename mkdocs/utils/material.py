"""
Read a configuration written for Material for MkDocs when Material isn't installed.

A site that moves to another theme changes `theme.name` and its requirements,
but its `mkdocs.yml` still names three Material things that stop the build
before any theme can help: the emoji functions in `!!python/name:` tags, the
`material.extensions.*` Markdown extensions and plugins written as
`material/<name>`. MkDocs NG reads them as below, with one INFO line each, and
leaves the rest of the configuration to the theme.

Nothing changes for a site whose theme is `material`.
"""

from __future__ import annotations

import functools
import importlib.util
import logging

log = logging.getLogger("mkdocs.config")

# Material's emoji index and generator, and their Python Markdown Extensions
# counterparts. Emoji become Unicode characters, so nothing is loaded from a
# CDN; Material's icon shortcodes, such as `:material-github:`, stay as text
# for the theme to handle.
EMOJI_FUNCTIONS = {
    "material.extensions.emoji.twemoji": "pymdownx.emoji.twemoji",
    "material.extensions.emoji.to_svg": "pymdownx.emoji.to_alt",
}


@functools.cache
def installed() -> bool:
    """Whether Material for MkDocs can be imported."""
    try:
        return importlib.util.find_spec("material") is not None
    except (ImportError, ValueError):
        return False


@functools.cache
def _note(message: str) -> None:
    # Cached, so a message is logged once per process even if the
    # configuration is read again (`mkdocs serve`).
    log.info(message)


def emoji_function(name: str) -> str:
    """The name to import for `!!python/name:<name>`."""
    replacement = EMOJI_FUNCTIONS.get(name)
    if replacement is None or installed():
        return name
    _note(
        "Material for MkDocs is not installed: 'material.extensions.emoji' "
        "is read as 'pymdownx.emoji'."
    )
    return replacement


def skip_extension(name: str) -> bool:
    """Whether to leave out Markdown extension `name`, which needs Material."""
    if not name.startswith("material.") or installed():
        return False
    _note(
        f"Material for MkDocs is not installed: skipping Markdown extension '{name}'."
    )
    return True


def plugin_name(name: str, theme: str | None, installed_plugins) -> str:
    """
    The plugin to load for `material/<plugin>` when the theme isn't Material.

    A theme may register `<theme>/<plugin>` to stand in for one of Material's
    plugins, which render Material's templates and fail with any other theme.
    Without Material installed, `material/search` is the built-in `search`.
    Write `/material/<plugin>` to load Material's own plugin regardless.
    """
    if not name.startswith("material/") or not theme or theme == "material":
        return name
    short = name[len("material/") :]
    replacement = f"{theme}/{short}"
    if replacement in installed_plugins:
        _note(
            f"Plugin '{name}' is read as '{replacement}', which the '{theme}' theme provides."
        )
        return replacement
    if short == "search" and name not in installed_plugins:
        _note(
            f"Material for MkDocs is not installed: plugin '{name}' is read as '{short}'."
        )
        return short
    return name
