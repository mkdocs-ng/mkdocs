#!/usr/bin/env python

import sys
import types
import unittest
from unittest import mock

import yaml

from mkdocs.config import config_options as c
from mkdocs.config.base import Config
from mkdocs.tests.config.config_options_tests import (
    FakeEntryPoint,
    FakePlugin,
)
from mkdocs.tests.config.config_options_tests import TestCase as ConfigTestCase
from mkdocs.tests.config.config_options_tests import (
    ThemePlugin,
)
from mkdocs.utils import material
from mkdocs.utils import yaml as mkdocs_yaml

EMOJI_YAML = """
markdown_extensions:
  - pymdownx.emoji:
      emoji_index: !!python/name:material.extensions.emoji.twemoji
      emoji_generator: !!python/name:material.extensions.emoji.to_svg
"""


def _twemoji(options, md):
    return {}


def _to_alt(*args):
    return ""


# Stands in for Python Markdown Extensions, which the tests don't install.
_PYMDOWNX = types.ModuleType("pymdownx")
_PYMDOWNX_EMOJI = types.ModuleType("pymdownx.emoji")
_PYMDOWNX_EMOJI.twemoji = _twemoji  # type: ignore[attr-defined]
_PYMDOWNX_EMOJI.to_alt = _to_alt  # type: ignore[attr-defined]
_PYMDOWNX.emoji = _PYMDOWNX_EMOJI  # type: ignore[attr-defined]
_FAKE_MODULES = {"pymdownx": _PYMDOWNX, "pymdownx.emoji": _PYMDOWNX_EMOJI}


def _emoji_config(text: str) -> dict:
    return mkdocs_yaml.yaml_load(text)["markdown_extensions"][0]["pymdownx.emoji"]


class MaterialEmojiTests(unittest.TestCase):
    def setUp(self) -> None:
        material._note.cache_clear()

    @mock.patch.dict(sys.modules, _FAKE_MODULES)
    @mock.patch("mkdocs.utils.material.installed", mock.Mock(return_value=False))
    def test_emoji_functions_without_material(self) -> None:
        with self.assertLogs("mkdocs.config", "INFO") as cm:
            cfg = _emoji_config(EMOJI_YAML)
        self.assertIs(cfg["emoji_index"], _twemoji)
        self.assertIs(cfg["emoji_generator"], _to_alt)
        self.assertEqual(len(cm.output), 1)
        self.assertIn(
            "'material.extensions.emoji' is read as 'pymdownx.emoji'", cm.output[0]
        )

    @mock.patch("mkdocs.utils.material.installed", mock.Mock(return_value=True))
    def test_emoji_functions_with_material(self) -> None:
        # The names are imported as written: here that fails, as Material isn't really installed.
        with self.assertRaises(Exception) as cm:
            _emoji_config(EMOJI_YAML)
        self.assertIn("material.extensions.emoji", str(cm.exception))

    def test_other_python_names(self) -> None:
        import os.path

        cfg = mkdocs_yaml.yaml_load("f: !!python/name:os.path.join")
        self.assertIs(cfg["f"], os.path.join)
        with self.assertRaises(Exception):
            mkdocs_yaml.yaml_load("f: !!python/name:material.something.else")

    @mock.patch("mkdocs.utils.material.installed", mock.Mock(return_value=False))
    def test_safe_loader_is_unchanged(self) -> None:
        loader = mkdocs_yaml.get_yaml_loader(yaml.SafeLoader)
        with self.assertRaises(yaml.YAMLError):
            yaml.load(EMOJI_YAML, Loader=loader)


class MaterialExtensionTests(ConfigTestCase):
    def setUp(self) -> None:
        material._note.cache_clear()

    @mock.patch("mkdocs.utils.material.installed", mock.Mock(return_value=False))
    def test_skips_material_extensions_without_material(self) -> None:
        class Schema(Config):
            markdown_extensions = c.MarkdownExtensions()
            mdx_configs = c.Private[dict[str, dict]]()

        config = {
            "markdown_extensions": [
                {"material.extensions.preview": {"targets": {"include": ["*"]}}},
                "toc",
            ]
        }
        with self.assertLogs("mkdocs.config", "INFO") as cm:
            conf = self.get_config(Schema, config)
        self.assertEqual(conf.markdown_extensions, ["toc"])
        self.assertEqual(conf.mdx_configs, {})
        self.assertIn(
            "skipping Markdown extension 'material.extensions.preview'", cm.output[0]
        )

    @mock.patch("mkdocs.utils.material.installed", mock.Mock(return_value=True))
    def test_keeps_material_extensions_with_material(self) -> None:
        class Schema(Config):
            markdown_extensions = c.MarkdownExtensions()
            mdx_configs = c.Private[dict[str, dict]]()

        with self.assertRaises(Exception) as cm:
            self.get_config(
                Schema, {"markdown_extensions": ["material.extensions.preview"]}
            )
        self.assertIn(
            "Failed to load extension 'material.extensions.preview'", str(cm.exception)
        )


@mock.patch(
    "mkdocs.plugins.entry_points",
    mock.Mock(
        return_value=[
            FakeEntryPoint("search", FakePlugin),
            FakeEntryPoint("readthedocs/blog", ThemePlugin),
            FakeEntryPoint("material/blog", FakePlugin),
        ]
    ),
)
class MaterialPluginTests(ConfigTestCase):
    def setUp(self) -> None:
        material._note.cache_clear()

    def config(self, cfg: dict):
        # Built in the test, where the entry points are patched.
        class Schema(Config):
            theme = c.Theme(default="mkdocs")
            plugins = c.Plugins(theme_key="theme")

        return self.get_config(Schema, cfg)

    def test_theme_stands_in_for_material_plugin(self) -> None:
        with self.assertLogs("mkdocs.config", "INFO") as cm:
            conf = self.config({"theme": "readthedocs", "plugins": ["material/blog"]})
        self.assertEqual(set(conf.plugins), {"readthedocs/blog"})
        self.assertIsInstance(conf.plugins["readthedocs/blog"], ThemePlugin)
        self.assertIn("'material/blog' is read as 'readthedocs/blog'", cm.output[0])

    def test_material_theme_keeps_material_plugin(self) -> None:
        installed = {"material/blog"}
        self.assertEqual(
            material.plugin_name("material/blog", "material", installed),
            "material/blog",
        )

    def test_explicit_namespace_loads_material_plugin(self) -> None:
        conf = self.config({"theme": "readthedocs", "plugins": ["/material/blog"]})
        self.assertEqual(set(conf.plugins), {"material/blog"})
        self.assertIsInstance(conf.plugins["material/blog"], FakePlugin)

    def test_theme_without_stand_in(self) -> None:
        conf = self.config({"theme": "mkdocs", "plugins": ["material/blog"]})
        self.assertEqual(set(conf.plugins), {"material/blog"})

    def test_material_search_is_builtin_search(self) -> None:
        with self.assertLogs("mkdocs.config", "INFO") as cm:
            conf = self.config({"theme": "readthedocs", "plugins": ["material/search"]})
        self.assertEqual(set(conf.plugins), {"search"})
        self.assertIn("plugin 'material/search' is read as 'search'", cm.output[0])
