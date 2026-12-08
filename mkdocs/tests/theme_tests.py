import os
import shutil
import subprocess
import unittest
from unittest import mock

import mkdocs
from mkdocs.config.base import ValidationError
from mkdocs.localization import parse_locale
from mkdocs.tests.base import tempdir
from mkdocs.theme import Theme

abs_path = os.path.abspath(os.path.dirname(__file__))
mkdocs_dir = os.path.abspath(os.path.dirname(mkdocs.__file__))
mkdocs_templates_dir = os.path.join(mkdocs_dir, "templates")
theme_dir = os.path.abspath(os.path.join(mkdocs_dir, "themes"))


class ThemeTests(unittest.TestCase):
    def test_simple_theme(self):
        theme = Theme(name="mkdocs")
        self.assertEqual(
            theme.dirs,
            [os.path.join(theme_dir, "mkdocs"), mkdocs_templates_dir],
        )
        self.assertEqual(theme.static_templates, {"404.html", "sitemap.xml"})
        self.assertEqual(
            dict(theme),
            {
                "name": "mkdocs",
                "color_mode": "light",
                "user_color_mode_toggle": False,
                "locale": parse_locale("en"),
                "include_search_page": False,
                "search_index_only": False,
                "copy_markdown": False,
                "analytics": {"gtag": None},
                "highlightjs": True,
                "hljs_style": "github",
                "hljs_style_dark": "github-dark",
                "hljs_languages": [],
                "navigation_depth": 2,
                "nav_style": "primary",
                "shortcuts": {"help": 191, "next": 78, "previous": 80, "search": 83},
            },
        )

    @tempdir()
    def test_custom_dir(self, custom):
        theme = Theme(name="mkdocs", custom_dir=custom)
        self.assertEqual(
            theme.dirs,
            [
                custom,
                os.path.join(theme_dir, "mkdocs"),
                mkdocs_templates_dir,
            ],
        )

    @tempdir()
    def test_custom_dir_only(self, custom):
        theme = Theme(name=None, custom_dir=custom)
        self.assertEqual(
            theme.dirs,
            [custom, mkdocs_templates_dir],
        )

    def static_templates(self):
        theme = Theme(name="mkdocs", static_templates="foo.html")
        self.assertEqual(
            theme.static_templates,
            {"404.html", "sitemap.xml", "foo.html"},
        )

    def test_vars(self):
        theme = Theme(name="mkdocs", foo="bar", baz=True)
        self.assertEqual(theme["foo"], "bar")
        self.assertEqual(theme["baz"], True)
        self.assertTrue("new" not in theme)
        with self.assertRaises(KeyError):
            theme["new"]
        theme["new"] = 42
        self.assertTrue("new" in theme)
        self.assertEqual(theme["new"], 42)

    @mock.patch("yaml.load", return_value={})
    def test_no_theme_config(self, m):
        theme = Theme(name="mkdocs")
        self.assertEqual(m.call_count, 1)
        self.assertEqual(theme.static_templates, {"sitemap.xml"})

    def test_inherited_theme(self):
        m = mock.Mock(
            side_effect=[
                {"extends": "readthedocs", "static_templates": ["child.html"]},
                {"static_templates": ["parent.html"]},
            ]
        )
        with mock.patch("yaml.load", m) as m:
            theme = Theme(name="mkdocs")
            self.assertEqual(m.call_count, 2)
            self.assertEqual(
                theme.dirs,
                [
                    os.path.join(theme_dir, "mkdocs"),
                    os.path.join(theme_dir, "readthedocs"),
                    mkdocs_templates_dir,
                ],
            )
            self.assertEqual(
                theme.static_templates, {"sitemap.xml", "child.html", "parent.html"}
            )

    def test_empty_config_file(self):
        # Test for themes with *empty* mkdocs_theme.yml.
        # See https://github.com/mkdocs-ng/mkdocs/issues/3699
        m = mock.Mock(
            # yaml.load returns "None" for an empty file
            side_effect=[None]
        )
        with mock.patch("yaml.load", m) as m:
            theme = Theme(name="mkdocs")
            # Should only have the default name and locale __vars set in
            # Theme.__init__()
            self.assertEqual(
                dict(theme),
                {
                    "name": "mkdocs",
                    "locale": parse_locale("en"),
                },
            )

    def test_vars_mapping_protocol(self):
        theme = Theme(name="mkdocs", foo="bar")
        size = len(theme)
        self.assertEqual(size, len(dict(theme)))
        del theme["foo"]
        self.assertNotIn("foo", theme)
        self.assertEqual(len(theme), size - 1)
        with self.assertWarnsRegex(DeprecationWarning, r"Do not access Theme\._vars"):
            theme_vars = theme._vars
        self.assertEqual(theme_vars, dict(theme))

    @tempdir()
    def test_theme_without_config_file(self, theme_path):
        with mock.patch("mkdocs.utils.get_theme_dir", return_value=theme_path):
            with self.assertRaisesRegex(
                ValidationError,
                "^The theme 'mytheme' does not appear to have a configuration file. "
                "Please upgrade to a current version of the theme.$",
            ):
                Theme(name="mytheme")

    @tempdir(files={"mkdocs_theme.yml": "extends: missing-theme\n"})
    def test_theme_extends_uninstalled_theme(self, theme_path):
        with mock.patch("mkdocs.utils.get_theme_dir", return_value=theme_path):
            with self.assertRaisesRegex(
                ValidationError,
                "^The theme 'mytheme' inherits from 'missing-theme', which does not "
                "appear to be installed. The available installed themes are: ",
            ):
                Theme(name="mytheme")

    def test_highlightjs_assets_are_vendored(self):
        """Built-in themes must serve highlight.js locally, not from a CDN."""
        for theme_name in ("mkdocs", "readthedocs"):
            base = os.path.join(theme_dir, theme_name, "base.html")
            with open(base, encoding="utf-8") as f:
                content = f.read()
            self.assertNotIn("cdnjs", content)
            self.assertNotIn("cloudflare", content)
            self.assertIn("highlight/highlight.min.js", content)
            # The files referenced by the default theme config must exist.
            for rel in (
                "highlight/highlight.min.js",
                "highlight/styles/github.min.css",
                "highlight/styles/github-dark.min.css",
                "highlight/LICENSE",
            ):
                self.assertTrue(
                    os.path.isfile(os.path.join(theme_dir, theme_name, rel)),
                    f"{theme_name} theme is missing vendored file {rel}",
                )

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_darkmode_without_highlightjs_stylesheets(self):
        darkmode_js = os.path.join(theme_dir, "mkdocs", "js", "darkmode.js")
        script = f"""
            global.localStorage = {{ getItem: () => null, setItem: () => {{}} }};
            global.window = {{
                matchMedia: () => ({{
                    matches: false,
                    addEventListener: () => {{}},
                    removeEventListener: () => {{}},
                }}),
            }};
            global.document = {{
                documentElement: {{
                    getAttribute: () => 'light',
                    setAttribute: () => {{}},
                }},
                getElementById: () => null,
                querySelectorAll: () => [],
            }};
            require({darkmode_js!r});
        """

        subprocess.run(["node", "-e", script], check=True)
