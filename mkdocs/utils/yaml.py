from __future__ import annotations

import functools
import logging
import os
import os.path
from collections.abc import MutableMapping
from typing import IO, TYPE_CHECKING, Any

import yaml
import yaml.constructor
import yaml_env_tag  # type: ignore

from mkdocs import exceptions
from mkdocs.utils import material

if TYPE_CHECKING:
    from mkdocs.config.defaults import MkDocsConfig

log = logging.getLogger(__name__)


def _deep_merge(
    parent: MutableMapping[Any, Any], child: MutableMapping[Any, Any]
) -> MutableMapping[Any, Any]:
    for key, child_value in child.items():
        parent_value = parent.get(key)
        if isinstance(parent_value, MutableMapping) and isinstance(
            child_value, MutableMapping
        ):
            _deep_merge(parent_value, child_value)
        else:
            parent[key] = child_value
    return parent


def _construct_dir_placeholder(
    config: MkDocsConfig, loader: yaml.BaseLoader, node: yaml.ScalarNode
) -> _DirPlaceholder:
    loader.construct_scalar(node)

    value: str = (node and node.value) or ""
    prefix, _, suffix = value.partition("/")
    if prefix.startswith("$"):
        if prefix == "$config_dir":
            return ConfigDirPlaceholder(config, suffix)
        elif prefix == "$docs_dir":
            return DocsDirPlaceholder(config, suffix)
        else:
            raise exceptions.ConfigurationError(
                f"Unknown prefix {prefix!r} in {node.tag} {node.value!r}"
            )
    else:
        return RelativeDirPlaceholder(config, value)


class _DirPlaceholder(os.PathLike):
    def __init__(self, config: MkDocsConfig, suffix: str = ""):
        self.config = config
        self.suffix = suffix

    def value(self) -> str:
        raise NotImplementedError

    def __fspath__(self) -> str:
        """Can be used as a path."""
        return os.path.join(self.value(), self.suffix)

    def __str__(self) -> str:
        """Can be converted to a string to obtain the current class."""
        return self.__fspath__()


class ConfigDirPlaceholder(_DirPlaceholder):
    """
    A placeholder object that gets resolved to the directory of the config file when used as a path.

    The suffix can be an additional sub-path that is always appended to this path.

    This is the implementation of the `!relative $config_dir/suffix` tag, but can also be passed programmatically.
    """

    def value(self) -> str:
        return os.path.dirname(self.config.config_file_path)


class DocsDirPlaceholder(_DirPlaceholder):
    """
    A placeholder object that gets resolved to the docs dir when used as a path.

    The suffix can be an additional sub-path that is always appended to this path.

    This is the implementation of the `!relative $docs_dir/suffix` tag, but can also be passed programmatically.
    """

    def value(self) -> str:
        return self.config.docs_dir


class RelativeDirPlaceholder(_DirPlaceholder):
    """
    A placeholder object that gets resolved to the directory of the Markdown file currently being rendered.

    This is the implementation of the `!relative` tag, but can also be passed programmatically.
    """

    def __init__(self, config: MkDocsConfig, suffix: str = ""):
        if suffix:
            raise exceptions.ConfigurationError(
                f"'!relative' tag does not expect any value; received {suffix!r}"
            )
        super().__init__(config, suffix)

    def value(self) -> str:
        current_page = self.config._current_page
        if current_page is None:
            raise exceptions.ConfigurationError(
                "The current file is not set for the '!relative' tag. "
                "It cannot be used in this context; the intended usage is within `markdown_extensions`."
            )
        return os.path.dirname(
            os.path.join(self.config.docs_dir, current_page.file.src_path)
        )


def get_yaml_loader(loader=yaml.Loader, config: MkDocsConfig | None = None):
    """Wrap PyYaml's loader so we can extend it to suit our needs."""

    class Loader(loader):
        """
        Define a custom loader derived from the global loader to leave the
        global loader unaltered.
        """

    # Attach Environment Variable constructor.
    # See https://github.com/waylan/pyyaml-env-tag
    Loader.add_constructor("!ENV", yaml_env_tag.construct_env_tag)

    if config is not None:
        Loader.add_constructor(
            "!relative", functools.partial(_construct_dir_placeholder, config)
        )

    if hasattr(Loader, "construct_python_name"):
        # A site leaving Material keeps `!!python/name:material.extensions.emoji.*`.
        Loader.add_multi_constructor(
            "tag:yaml.org,2002:python/name:", _construct_python_name
        )

    return Loader


def _construct_python_name(loader, suffix: str, node: yaml.Node) -> Any:
    return loader.construct_python_name(material.emoji_function(suffix), node)


def yaml_load(
    source: IO | str,
    loader: type[yaml.BaseLoader] | None = None,
    *,
    inherited: list[str] | None = None,
) -> dict[str, Any]:
    """
    Return dict of source YAML file using loader, recursively deep merging inherited parents.

    `INHERIT` names a parent file, or a list of them. Parents are merged in order, each
    overriding the ones before it, and the file itself overrides all of them.
    If `inherited` is given, the absolute paths of all inherited files are appended to it.
    """
    return _yaml_load(source, loader or get_yaml_loader(), inherited, ())


def _yaml_load(
    source: IO | str,
    loader: type[yaml.BaseLoader],
    inherited: list[str] | None,
    chain: tuple[str, ...],
) -> dict[str, Any]:
    try:
        result = yaml.load(source, Loader=loader)
    except yaml.YAMLError as e:
        raise exceptions.ConfigurationError(
            f"MkDocs encountered an error parsing the configuration file: {e}"
        )
    if result is None:
        return {}
    if "INHERIT" in result and not isinstance(source, str):
        # The files being loaded, from the primary one to this one, to detect cycles.
        chain = (*chain, os.path.realpath(source.name))
        parents: dict[str, Any] = {}
        for relpath in _inherit_paths(result.pop("INHERIT")):
            abspath = os.path.normpath(
                os.path.join(os.path.dirname(source.name), relpath)
            )
            if not os.path.exists(abspath):
                raise exceptions.ConfigurationError(
                    f"Inherited config file '{relpath}' does not exist at '{abspath}'."
                )
            if os.path.realpath(abspath) in chain:
                cycle = " -> ".join((*chain, os.path.realpath(abspath)))
                raise exceptions.ConfigurationError(
                    f"Config file '{relpath}' inherits from itself: {cycle}"
                )
            log.debug(f"Loading inherited configuration file: {abspath}")
            if inherited is not None:
                inherited.append(os.path.abspath(abspath))
            with open(abspath, "rb") as fd:
                parent = _yaml_load(fd, loader, inherited, chain)
            _deep_merge(parents, parent)
        result = _deep_merge(parents, result)
    return result


def _inherit_paths(value: object) -> list[str]:
    """Validate the value of `INHERIT`: a path or a list of paths."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    raise exceptions.ConfigurationError(
        f"'INHERIT' must be a path or a list of paths, got: {value!r}"
    )
