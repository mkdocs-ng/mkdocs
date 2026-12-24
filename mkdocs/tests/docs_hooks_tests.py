#!/usr/bin/env python

from __future__ import annotations

import importlib.util
import types
import unittest
from pathlib import Path

from mkdocs.tests.base import dedent


def _load_docs_hooks():
    hooks_path = Path(__file__).resolve().parents[2] / "docs" / "hooks.py"
    spec = importlib.util.spec_from_file_location("docs_hooks", hooks_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocsHooksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hooks = _load_docs_hooks()

    def test_version_example_tracks_current_release(self):
        import mkdocs

        markdown = dedent(
            """
            ```console
            $ mkdocs --version
            mkdocs, version 0.0.0 from /path/to/mkdocs (Python 3.12)
            ```
            """
        )
        result = self.hooks._update_version_example(markdown)
        self.assertIn(f"mkdocs, version {mkdocs.__version__} from", result)
        self.assertNotIn("version 0.0.0", result)

    def test_markdown_snippets_are_inlined(self):
        root = Path(__file__).resolve().parents[2]
        markdown = (
            '--8<-- ".github/GOVERNANCE.md"\n\n--8<-- "docs/img/plugin-events.svg"\n'
        )
        result = self.hooks._inline_markdown_snippets(markdown, root)
        self.assertTrue(result.startswith("# Governance\n"))
        self.assertNotIn('--8<-- ".github/GOVERNANCE.md"', result)
        self.assertIn('--8<-- "docs/img/plugin-events.svg"', result)

    def test_compat_cases_list_links_each_case_to_pypi(self):
        cases = [
            {"name": "mkdocstrings-python", "install": ["mkdocstrings[python]"]},
            {"name": "mike", "install": ["mike>=2"]},
        ]
        self.assertEqual(
            self.hooks._compat_cases_list(cases),
            "[mike](https://pypi.org/project/mike/), "
            "[mkdocstrings-python](https://pypi.org/project/mkdocstrings/).",
        )

    def test_compat_cases_marker_lists_every_case(self):
        result = self.hooks._insert_compat_cases("Tested:\n\n<!-- compat-cases -->\n")
        self.assertNotIn("<!-- compat-cases -->", result)
        self.assertIn(
            "[mkdocs-material](https://pypi.org/project/mkdocs-material/)", result
        )
        self.assertEqual(self.hooks._insert_compat_cases("no marker"), "no marker")

    def test_release_facts_come_from_the_release_notes(self):
        releases = self.hooks._released_versions()
        self.assertTrue(all(not v.is_prerelease for v, _ in releases))
        self.assertTrue(all(v >= self.hooks.RELEASE_NOTES_CUTOFF for v, _ in releases))
        version, date = releases[0]
        markdown = (
            "Latest: <!-- latest-release -->. "
            "<!-- release-count --> releases, the latest on <!-- latest-release-date -->."
        )
        self.assertEqual(
            self.hooks._insert_release_facts(markdown),
            f"Latest: {version} ({date}). "
            f"{len(releases)} releases, the latest on {date}.",
        )

    def test_release_facts_pages_have_no_hard_coded_ng_version(self):
        docs = Path(__file__).resolve().parents[2] / "docs"
        for src_uri in self.hooks.RELEASE_FACTS_PAGES:
            text = (docs / src_uri).read_text(encoding="utf-8")
            self.assertIn(self.hooks.LATEST_RELEASE_MARKER, text, src_uri)

    def test_release_notes_links_switch_repo_after_fork(self):
        markdown = dedent(
            """
            # Release Notes

            ## Version 1.7.0 (2026-04-23)

            * Current release fix #4
            * Compare: https://github.com/mkdocs/mkdocs/compare/1.6.1...1.7.0
            * Upstream: [#3410](https://github.com/mkdocs/mkdocs/issues/3410)

            ## Version 1.6.1 (2024-08-30)

            * Previous release fix #3795 and (#3809)
            * Compare: https://github.com/mkdocs-ng/mkdocs/compare/1.6.0...1.6.1
            * Existing link: [#3629](https://github.com/mkdocs-ng/mkdocs/issues/3629)

            ```text
            #9999
            https://github.com/mkdocs-ng/mkdocs/issues/9999
            ```
            """
        )
        page = types.SimpleNamespace(
            file=types.SimpleNamespace(src_uri="about/release-notes.md")
        )
        config = types.SimpleNamespace(
            config_file_path=str(Path("mkdocs.yml").resolve())
        )

        rendered = self.hooks.on_page_markdown(markdown, page=page, config=config)

        assert rendered is not None
        self.assertIn("[#4](https://github.com/mkdocs-ng/mkdocs/issues/4)", rendered)
        self.assertIn(
            "https://github.com/mkdocs-ng/mkdocs/compare/1.6.1...1.7.0", rendered
        )
        self.assertIn(
            "Upstream: [#3410](https://github.com/mkdocs/mkdocs/issues/3410)", rendered
        )
        self.assertIn("[#3795](https://github.com/mkdocs/mkdocs/issues/3795)", rendered)
        self.assertIn(
            "([#3809](https://github.com/mkdocs/mkdocs/issues/3809))", rendered
        )
        self.assertIn(
            "https://github.com/mkdocs/mkdocs/compare/1.6.0...1.6.1", rendered
        )
        self.assertIn("[#3629](https://github.com/mkdocs/mkdocs/issues/3629)", rendered)
        self.assertIn(
            "```text\n#9999\nhttps://github.com/mkdocs-ng/mkdocs/issues/9999\n```",
            rendered,
        )

    def test_cli_page_defaults(self):
        import click

        @click.command()
        @click.option("--flag", is_flag=True)
        @click.option("--name")
        @click.option("--mode", "mode", flag_value="dirty")
        @click.option("--count", default=3)
        @click.option("--on/--off", default=True)
        def command(**kwargs):
            pass

        defaults = {
            param.name: self.hooks._documented_default(param)
            for param in command.params
        }
        self.assertEqual(
            defaults,
            {"flag": False, "name": None, "mode": None, "count": 3, "on": True},
        )

    def test_cli_page_has_no_unset_defaults(self):
        try:
            from mkdocs_click._docs import (  # type: ignore[import-not-found]
                make_command_docs,
            )
        except ImportError:
            self.skipTest("mkdocs-click is only installed in the docs environment")

        from mkdocs.__main__ import cli

        self.hooks._fix_cli_page_defaults()
        self.hooks._fix_cli_page_defaults()  # Patching twice is harmless.
        lines = list(
            make_command_docs(
                prog_name="mkdocs", command=cli, style="table", list_subcommands=True
            )
        )
        text = "\n".join(lines)
        self.assertNotIn("UNSET", text)
        self.assertIn(
            "| `-q`, `--quiet` | boolean | Silence warnings | `False` |", text
        )
